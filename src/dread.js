// dread.js — the part of the hospital that notices you.
//
// A small director builds quiet, cuts the hum, and then something happens (or
// doesn't). It owns the figure, the mannequins that move when unwatched, the
// lights, and what happens when you are caught. How far things go depends on
// depth, objects carried and time spent inside.
import * as THREE from 'three';
import { CELL, cellInfo, edge, roomDoorEdges } from './gen.js';
import * as PR from './props.js';
import { lightField } from './lightfield.js';

const pick = (a, b) => a + Math.random() * (b - a);
const wx = c => c * CELL + CELL / 2;

const START_GAP = 14;        // metres behind you when it starts to follow
const FOLLOW_GAP = 7;        // a follower comes no closer than this
const CATCH = 1.15;
const ESCAPE = 27;
const MURK = 17;             // further off than this a dark shape is lost in the dark, unless it stands in light
const HUNT_SPEED = 3.45;     // you walk at 3.1 and run at 5.0
const CREEP_SPEED = 1.0;     // when you stand still

export class Dread {
  // deps: scene, camera, player, world, audio, ui, status() -> {zone, relics}, wake()
  constructor(deps) {
    Object.assign(this, deps);
    this.auto = true;
    this.clock = 0;
    this.played = 0;            // seconds inside, saved between visits
    this.taught = false;        // has the player been told how it behaves
    this.light = 1; this._lightTo = 1; this._lightRate = 4;
    this.timers = [];
    this.phase = 'calm'; this.until = pick(35, 60);
    this.quiet = false;         // suppress random distant noises
    this.mercyUntil = 150;      // nothing hunts before this
    this.trail = [];            // where the player has walked
    this.fig = { mode: null };
    this.mesh = PR.figure(); this.mesh.visible = false;
    this.scene.add(this.mesh);
    this.visitor = null;        // a mannequin that was not there before
    this._frustum = new THREE.Frustum(); this._m = new THREE.Matrix4(); this._s = new THREE.Sphere();
  }

  // 0 glimpses · 1 it stands and watches · 2 it follows · 3 it hunts
  stage() {
    const { zone, relics } = this.status();
    const s = Math.max(0, zone) + relics * 0.6 + Math.min(1, this.played / 900);
    return s < 0.5 ? 0 : s < 1.2 ? 1 : s < 2 ? 2 : 3;
  }
  after(sec, fn) { this.timers.push({ at: this.clock + sec, fn }); }

  // ---------------------------------------------------------------- seeing
  _updateView() {
    this.camera.updateMatrixWorld();
    this._m.multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse);
    this._frustum.setFromProjectionMatrix(this._m);
  }
  inFrame(x, z, r = 0.6) {
    this._s.center.set(x, 1.0, z); this._s.radius = r;
    return this._frustum.intersectsSphere(this._s);
  }
  // is this sheet of paper close enough, and square enough, to read?
  canRead(n, max) {
    const p = this.player.pos, dx = p.x - n.x, dz = p.z - n.z, d = Math.hypot(dx, dz);
    if (d > max || (dx * n.nx + dz * n.nz) < d * 0.4) return false;
    this._s.center.set(n.x, n.y, n.z); this._s.radius = 0.1;
    return this._frustum.intersectsSphere(this._s) && this.world.sightClear(p.x, p.z, n.x + n.nx * 0.2, n.z + n.nz * 0.2);
  }
  sees(x, z, max = 32) {
    const p = this.player.pos;
    return Math.hypot(x - p.x, z - p.z) < max && this.inFrame(x, z)
      && this.world.sightClear(p.x, p.z, x, z);
  }

  // ---------------------------------------------------------------- lights
  blackout(dur, whenDark) {
    this._lightTo = 0.04; this._lightRate = 14;
    this.audio.clunk(false);
    this.after(0.25, () => whenDark && whenDark());
    this.after(0.25 + dur, () => { this._lightTo = 1; this._lightRate = 5; this.audio.clunk(true); });
  }

  // ---------------------------------------------------------------- main update
  update(dt) {
    this.clock += dt; this.played += dt;
    this._updateView();
    for (const t of this.timers.filter(t => this.clock >= t.at)) {
      this.timers.splice(this.timers.indexOf(t), 1);
      t.fn();
    }
    const d = this._lightTo - this.light;
    this.light += Math.sign(d) * Math.min(Math.abs(d), this._lightRate * dt);
    this._recordTrail();
    if (this.phase === 'caught') return;
    this._updateMannequins(dt);
    this._updateFigure(dt);
    this.mesh.userData.update(dt);
    // the dot in the middle of the screen would look like an eye
    this.ui.crosshair.classList.toggle('gone', this.mesh.visible && this.inFrame(this.mesh.position.x, this.mesh.position.z));
    this._direct();
  }

  _recordTrail() {
    const { x, z } = this.player.pos, tr = this.trail, last = tr[tr.length - 1];
    if (!last) { tr.push({ x, z, s: 0 }); return; }
    const step = Math.hypot(x - last.x, z - last.z);
    if (step > 3) { this.trail = [{ x, z, s: 0 }]; return; }   // moved by other means
    if (step >= 0.3) tr.push({ x, z, s: last.s + step });
    if (tr.length > 260) tr.splice(0, 40);
  }
  _trailLength() { const t = this.trail; return t.length ? t[t.length - 1].s - t[0].s : 0; }
  _trailAt(s) {
    const t = this.trail;
    let i = t.length - 1;
    while (i > 0 && t[i - 1].s > s) i--;
    if (i === 0) return t[0];
    const a = t[i - 1], b = t[i], k = Math.min(1, Math.max(0, (s - a.s) / (b.s - a.s)));
    return { x: a.x + (b.x - a.x) * k, z: a.z + (b.z - a.z) * k };
  }

  // ---------------------------------------------------------------- pacing
  _direct() {
    if (!this.auto || this.clock < this.until) return;
    switch (this.phase) {
      case 'calm':
        this.phase = 'build'; this.until = this.clock + pick(13, 22);
        this.quiet = true; this.audio.setHumLevel(1.5, 5);
        break;
      case 'build':
        this.phase = 'hush'; this.until = this.clock + pick(2.2, 5);
        this.audio.setHumLevel(0, 0.05);
        break;
      case 'hush':
        this._payoff();
        break;
      case 'event':
        if (!this.fig.mode) this.release();
        break;
    }
  }
  release() {
    this.phase = 'calm'; this.quiet = false;
    this.until = this.clock + pick(40, 85) - this.stage() * 7;
    this.audio.setHumLevel(1, 1.2);
  }
  _payoff() {
    const st = this.stage();
    const menu = [
      { cross: 5, nothing: 5 },
      { stand: 4, visitor: 3, cross: 2, nothing: 2 },
      { follow: 4, visitor: 2, stand: 2, nothing: 2 },
      { hunt: 4, follow: 2, visitor: 2, stand: 1, nothing: 1 },
    ][st];
    const options = { ...menu };
    while (Object.keys(options).length) {
      const total = Object.values(options).reduce((a, b) => a + b, 0);
      let r = Math.random() * total, name;
      for (name of Object.keys(options)) { r -= options[name]; if (r <= 0) break; }
      if (this.force(name)) return;
      delete options[name];
    }
    this.release();
  }
  // try to make one thing happen now; false if there is nowhere for it
  force(name) {
    let ok = false;
    if (name === 'cross') ok = this._cross();
    else if (name === 'stand') ok = this._stand();
    else if (name === 'follow') ok = this._stalk('follow');
    else if (name === 'hunt') ok = this.clock > this.mercyUntil && this._stalk('hunt');
    else if (name === 'visitor') ok = this._bringVisitor();
    else if (name === 'nothing') { ok = true; if (Math.random() < 0.5) this.audio.doorSlam(2); }
    if (!ok) return false;
    if (this.fig.mode) {
      this.phase = 'event'; this.quiet = true; this.until = 0;
      this.audio.setHumLevel(name === 'cross' ? 0.8 : 0.3, 1);
    } else this.release();
    return true;
  }

  // ---------------------------------------------------------------- the figure
  _place(x, z, faceX, faceZ) {
    this.mesh.position.set(x, 0, z);
    this.mesh.rotation.y = Math.atan2(faceX - x, faceZ - z);
    this.mesh.visible = true;
  }
  dismiss() { this.fig = { mode: null }; this.mesh.visible = false; this.mesh.userData.reset(); }

  _cross() {
    const p = this.player.pos, dir = this.player.forwardDir();
    for (let d = 12; d <= 30; d += 2) {
      const cx = Math.floor((p.x + dir.x * d) / CELL), cz = Math.floor((p.z + dir.z * d) / CELL);
      const c = cellInfo(cx, cz);
      if (c.kind !== 'corridor' || !c.onX || !c.onZ) continue;
      const mx = wx(cx), mz = wx(cz);
      if (d > MURK && lightField.at(mx, mz) < 0.3) continue;
      if (!this.world.sightClear(p.x, p.z, mx, mz)) continue;
      const alongX = Math.abs(dir.z) >= Math.abs(dir.x), s = Math.random() < 0.5 ? 1 : -1;
      const o = CELL * 0.9 * s;
      this.fig = {
        mode: 'cross', t: 0,
        from: { x: mx - (alongX ? o : 0), z: mz - (alongX ? 0 : o) },
        to: { x: mx + (alongX ? o : 0), z: mz + (alongX ? 0 : o) },
      };
      this._place(this.fig.from.x, this.fig.from.z, this.fig.to.x, this.fig.to.z);
      this.audio.figurePass();
      return true;
    }
    return false;
  }

  // it appears during a blackout, far down the corridor, and simply looks
  _stand() {
    const p = this.player.pos, dir = this.player.forwardDir(), spots = [];
    for (let d = 12; d <= 26; d += 1) {
      const x = p.x + dir.x * d, z = p.z + dir.z * d;
      const c = cellInfo(Math.floor(x / CELL), Math.floor(z / CELL));
      if (c.kind !== 'corridor' && c.kind !== 'bay') continue;
      if (d > MURK && lightField.at(x, z) < 0.3) continue;
      if (this.world.spotFree(x, z, 0.3) && this.world.sightClear(p.x, p.z, x, z)) spots.push({ x, z });
    }
    if (!spots.length) return false;
    const at = spots[Math.floor(Math.random() * spots.length)];
    this.fig = { mode: 'stand', x: at.x, z: at.z, age: 0, seen: false, unseen: 0, leaving: false };
    this.blackout(0.5, () => { if (this.fig.mode === 'stand') this._place(at.x, at.z, p.x, p.z); });
    return true;
  }

  // it walks the path you walked
  _stalk(mode) {
    if (this._trailLength() < START_GAP + 1) return false;
    const head = this.trail[this.trail.length - 1].s, s = head - START_GAP, at = this._trailAt(s);
    if (this.sees(at.x, at.z)) return false;
    // half a stride out of step with you
    this.fig = { mode, s, x: at.x, z: at.z, age: 0, stride: 0.9, seenFor: 0, blink: pick(5, 8), gone: false,
      life: mode === 'hunt' ? 48 : pick(22, 38) };
    this._place(at.x, at.z, this.player.pos.x, this.player.pos.z);
    return true;
  }

  _updateFigure(dt) {
    const f = this.fig, p = this.player.pos;
    if (!f.mode) return;
    if (f.mode === 'cross') {
      f.t += dt / 1.5;
      if (f.t >= 1) { this.dismiss(); return; }
      this.mesh.position.set(f.from.x + (f.to.x - f.from.x) * f.t, 0, f.from.z + (f.to.z - f.from.z) * f.t);
      return;
    }
    const dist = Math.hypot(f.x - p.x, f.z - p.z);
    f.age += dt;

    if (f.mode === 'stand') {
      if (!this.mesh.visible || f.leaving) return;
      this.mesh.rotation.y = Math.atan2(p.x - f.x, p.z - f.z);
      const seen = this.sees(f.x, f.z);
      if (seen) { f.seen = true; f.unseen = 0; } else f.unseen += dt;
      if (f.seen && dist < 8 && seen) {           // it does not let you get close
        f.leaving = true; this.blackout(0.35, () => this.dismiss());
      } else if ((f.seen && f.unseen > 0.6) || f.age > 25) this.dismiss();
      return;
    }

    // follow / hunt
    if (f.gone) return;
    const leave = () => { f.gone = true; this.blackout(0.4, () => this.dismiss()); };
    const seen = this.sees(f.x, f.z);
    const head = this.trail[this.trail.length - 1].s;
    const gap = head - f.s;
    if (gap < 0 || f.s < this.trail[0].s) { this.dismiss(); return; }   // the player was moved
    const moving = this.player.moved > 0.2;       // metres per second, actual
    if (seen) f.seenFor += dt;

    let v = 0;
    if (f.mode === 'follow') {
      if (f.seenFor > 0.55) { leave(); return; }
      if (!seen && gap > FOLLOW_GAP) v = moving ? Math.max(this.player.moved, 3.2) : 1.8;
    } else {
      if (seen && !this.taught) { this.taught = true; this.ui.say('It stops when you look at it.', 3500); }
      if (!seen) v = moving ? HUNT_SPEED : CREEP_SPEED;
      // you cannot watch it for ever: the lights fail, and it uses them
      f.blink -= dt;
      if (f.blink <= 0 && dist > 3.5) {
        f.blink = pick(5, 8);
        this.blackout(0.3, () => {
          if (this.fig === f && !f.gone) { f.s = Math.min(head - 2.2, f.s + 2.4); this._stepTo(f); }
        });
      }
      if (dist < CATCH && this.world.sightClear(p.x, p.z, f.x, f.z)) { this._caught(); return; }
      if (gap > ESCAPE) { this.dismiss(); return; }
    }
    if (f.age > f.life) { if (seen) leave(); else this.dismiss(); return; }
    if (v > 0) {
      f.s = Math.min(f.s + v * dt, f.mode === 'follow' ? head - FOLLOW_GAP : head);
      f.stride += v * dt;
      if (f.stride > 1.85) { f.stride = 0; this.audio.stepBehind(this._pan(f.x, f.z), dist); }
    }
    this._stepTo(f);
  }
  _stepTo(f) {
    const at = this._trailAt(f.s); f.x = at.x; f.z = at.z;
    this._place(f.x, f.z, this.player.pos.x, this.player.pos.z);
  }
  _pan(x, z) {
    const p = this.player.pos, d = Math.hypot(x - p.x, z - p.z) || 1, f = this.player.forwardDir();
    return ((x - p.x) * -f.z + (z - p.z) * f.x) / d;
  }

  // ---------------------------------------------------------------- caught
  _caught() {
    this.phase = 'caught'; this.timers.length = 0;
    this.quiet = true;
    this.dismiss();
    this.ui.crosshair.classList.remove('gone');
    this.player.frozen = true;
    this.light = this._lightTo = 0;
    this.ui.black(true);
    this.audio.caught(); this.audio.setHumLevel(0, 0.02);
    this.after(3.2, () => {
      this.wake();                                 // moves the player, takes the object
      this.trail.length = 0;
      this.player.lie(3.5);
      this.audio.monitor();
      this.after(1.2, () => {
        this._lightTo = 1; this._lightRate = 0.45;
        this.ui.black(false);
        this.phase = 'calm';
        this.release();
        this.until = this.clock + pick(70, 110);
        this.mercyUntil = this.clock + 150;
      });
      this.after(4.4, () => { this.player.frozen = false; });
    });
  }

  // ---------------------------------------------------------------- mannequins
  _face(m, x, z) { m.group.rotation.y = Math.atan2(x - m.x, z - m.z); }

  _updateMannequins(dt) {
    const p = this.player.pos, bold = this.stage() >= 1;
    for (const m of this.world.mannequinsNear(p.x, p.z, 18)) {
      if (this.sees(m.x, m.z, 18)) { m.seen = true; m.unseen = 0; continue; }
      if (!m.seen) continue;
      m.unseen = (m.unseen || 0) + dt;
      if (m.unseen < (m.wait || 1.4)) continue;
      m.unseen = 0; m.wait = pick(1.6, 5);
      m.seen = false;                              // one move per glance
      if (Math.random() < 0.3) continue;           // sometimes it really was nothing
      this._face(m, p.x, p.z);
      if (!bold || Math.random() < 0.4) continue;
      const d = Math.hypot(p.x - m.x, p.z - m.z), step = Math.min(1.3, d - 2.4);
      if (step < 0.4) continue;
      const nx = m.x + (p.x - m.x) / d * step, nz = m.z + (p.z - m.z) / d * step;
      if (this.inFrame(nx, nz) || !this.world.walkClear(m.x, m.z, nx, nz, 0.26, m.collider)) continue;
      if (this.world.spotFree(nx, nz, 0.26, m.collider)) this.world.moveMannequin(m, nx, nz);
    }
    const v = this.visitor;
    if (v) {
      const d = Math.hypot(p.x - v.x, p.z - v.z);
      if (!v.chunk.live || (d > 24 && !this.sees(v.x, v.z, 60))) {
        this.world.removeMannequin(v); this.visitor = null;
      }
    }
  }

  // a mannequin outside the door you came in by, or behind you in the corridor
  _bringVisitor() {
    if (this.visitor) return false;
    const p = this.player.pos;
    const here = cellInfo(Math.floor(p.x / CELL), Math.floor(p.z / CELL));
    const spots = [];
    if (here.kind === 'room') {
      for (const [x, z, ox, oz] of roomDoorEdges(here)) {
        if (edge(x, z, ox, oz).type !== 'door') continue;
        const dx = ox - x, dz = oz - z;
        spots.push({ x: wx(x) + dx * (CELL / 2 + 1.45), z: wx(z) + dz * (CELL / 2 + 1.45) });
      }
    } else if (this._trailLength() > 6) {
      const head = this.trail[this.trail.length - 1].s;
      for (const back of [4, 5, 6]) spots.push(this._trailAt(head - back));
    }
    for (const s of spots) {
      if (Math.hypot(s.x - p.x, s.z - p.z) < 2.2) continue;
      if (this.inFrame(s.x, s.z, 0.9) || !this.world.spotFree(s.x, s.z, 0.28)) continue;
      const m = this.world.addMannequin(s.x, s.z);
      if (!m) continue;
      this._face(m, p.x, p.z);
      this.visitor = m;
      return true;
    }
    return false;
  }
}
