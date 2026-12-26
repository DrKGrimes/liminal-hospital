// photo.js — the camera. The film records what is actually there, which is not
// always what you saw: clocks keep the right time, signs tell the truth,
// mannequins look at the lens, and sometimes somebody else is in the picture.
import * as THREE from 'three';
import { CELL, cellInfo, guaranteedCard } from './gen.js';
import * as PR from './props.js';

export const FILM_START = 8;
export const FILM_ROLL = 6;
const STRANGE_GAPS = [7, 5, 3.2, 1.7];   // metres behind you

function ordinal(n) {
  if (n % 100 >= 11 && n % 100 <= 13) return 'th';
  return ['th', 'st', 'nd', 'rd'][n % 10] || 'th';
}
const two = n => String(n).padStart(2, '0');
function photoCaption(d) {
  const ampm = d.getHours() >= 12 ? 'pm' : 'am';
  const days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  return `St Curwen's   ${two(d.getHours() % 12 || 12)}:${two(d.getMinutes())} ${ampm}   ${days[d.getDay()]} ${d.getDate()}${ordinal(d.getDate())} ${months[d.getMonth()]}, ${d.getFullYear()}`;
}

export class Camera35 {
  // deps: renderer, scene, camera, player, world, audio, ui, dread, album, notes, nextTier()
  constructor(deps) {
    Object.assign(this, deps);
    this.film = FILM_START;
    this.dull = 0;             // prints since something odd was in one
    this.signSeen = false;
    this.shots = 0;            // photographs taken in this hospital
    this.strange = 0;          // photographs taken by somebody else
    this.strangeAt = 330;      // seconds inside before the next of those
    this._wait = 0;
    this.lens = new THREE.PerspectiveCamera(50, 1, 0.05, 220);
    this.self = PR.you(); this.self.visible = false;
    this.scene.add(this.self);
    this.ghost = PR.figure(); this.ghost.visible = false;
    this.scene.add(this.ghost);
  }

  // what a sign says on film: the way to the card you still need
  _truth(sign) {
    const g = guaranteedCard(this.nextTier());
    if (!g) return 'THERE IS NO WAY →';
    const pos = sign.position, fy = sign.rotation.y;
    const vx = g[0] * CELL + CELL / 2 - pos.x, vz = g[1] * CELL + CELL / 2 - pos.z;
    const fx = -Math.sin(fy), fz = -Math.cos(fy);           // the way a reader faces
    const ahead = vx * fx + vz * fz, right = vx * -fz + vz * fx;
    const arrow = Math.abs(right) >= Math.abs(ahead) * 0.6 ? (right > 0 ? '→' : '←') : (ahead > 0 ? '↑' : '↓');
    const steps = Math.max(5, Math.round(Math.hypot(vx, vz) / 0.75 / 5) * 5);
    return `THE CARD ${arrow} ${steps} STEPS`;
  }

  // change the scene into what the film sees; returns how to change it back
  _reveal(now) {
    const undo = [], p = this.player.pos;
    const writing = [];
    let signs = 0, odd = false;
    this.dread._updateView();
    for (const ch of this.world.chunks.values()) ch.group.traverse(o => {
      const u = o.userData;
      if (u.setTime) { u.setTime(now.getHours(), now.getMinutes()); undo.push(() => u.setTime(3, 33)); }
      if (u.way && Math.hypot(o.position.x - p.x, o.position.z - p.z) < 16 && this.dread.sees(o.position.x, o.position.z, 16)) {
        const old = o.material.map;
        o.material.map = PR.signTexture(this._truth(o), { bg: '#46555c', size: 44 });
        undo.push(() => { o.material.map = old; });
        signs++;
      }
    });
    for (const n of this.world.notesNear(p.x, p.z, 5)) {
      if (!this.dread.canRead(n, 5)) continue;
      const text = this.notes.read(n.id), blank = n.sheet.material, written = this.notes.material(text);
      n.sheet.material = written; writing.push(text);
      undo.push(() => { n.sheet.material = blank; written.map.dispose(); written.dispose(); });
    }
    for (const m of this.world.mannequinsNear(p.x, p.z, 30)) {
      if (!this.dread.sees(m.x, m.z, 30)) continue;
      const old = m.group.rotation.y;
      m.group.rotation.y = Math.atan2(p.x - m.x, p.z - m.z);
      undo.push(() => { m.group.rotation.y = old; });
      odd = true;
    }
    const f = this.dread.fig;
    if (f.mode && this.dread.mesh.visible && this.dread.sees(f.x ?? this.dread.mesh.position.x, f.z ?? this.dread.mesh.position.z)) odd = true;
    else if (Math.random() < 0.18 + this.dread.stage() * 0.12 + this.dull * 0.2) {
      const spot = this._ghostSpot();
      if (spot) {
        this.ghost.position.set(spot.x, 0, spot.z);
        this.ghost.rotation.y = Math.atan2(p.x - spot.x, p.z - spot.z);
        this.ghost.visible = true;
        undo.push(() => { this.ghost.visible = false; });
        odd = true;
      }
    }
    this.dull = odd ? 0 : this.dull + 1;
    return { signs, odd, writing, undo: () => undo.forEach(u => u()) };
  }
  _ghostSpot() {
    const p = this.player.pos, spots = [];
    for (let d = 4; d <= 13; d += 1) for (let a = -0.42; a <= 0.43; a += 0.14) {
      const yaw = this.player.yaw + a, x = p.x - Math.sin(yaw) * d, z = p.z - Math.cos(yaw) * d;
      if (cellInfo(Math.floor(x / CELL), Math.floor(z / CELL)).kind === 'outside') continue;
      if (this.world.spotFree(x, z, 0.3) && this.dread.sees(x, z, 16)) spots.push({ x, z });
    }
    return spots[Math.floor(Math.random() * spots.length)] || null;
  }

  // P: spends a frame, shows the print, puts it in the album
  shoot() {
    if (this.film <= 0) { this.audio.dryClick(); this.ui.say('The camera is empty.', 2500); return null; }
    const firstNote = this.notes.count === 0;
    this.shots++;
    const shot = this.take(true);
    if (!shot) { this.shots--; return null; }
    this.film--;
    if (!this.album.prints.length) this.after(1, () => this.ui.say('O — look at your photographs.', 2400));
    if (shot.writing.length) {
      this.after(3, () => this.ui.say(firstNote ? 'The paper is blank. In the photograph, it isn’t.' : 'There is writing in the photograph.', 3500));
    }
    if (shot.signs && !this.signSeen) {
      this.signSeen = true;
      this.after(3.5, () => this.ui.say('The sign says something else in the photograph.', 5000));
    }
    if (this.film === 0) this.after(1, () => this.ui.say('That was the last exposure.', 3500));
    return shot;
  }
  after(sec, fn) { setTimeout(fn, sec * 1000); }

  take(save) {
    const src = this.renderer.domElement, w = src.width, hgt = src.height;
    if (!w || !hgt) return null;                  // window currently has no size
    const now = new Date();
    this.camera.updateMatrixWorld();
    const seen = this._reveal(now);
    this.renderer.render(this.scene, this.camera);  // fresh frame so the buffer is readable
    const cv = this._print(src, w, hgt, now);
    seen.undo();
    this.renderer.render(this.scene, this.camera);  // and put the world back before anyone looks
    if (save) {
      this._keep(cv, now, seen.writing.length ? { writing: seen.writing.join('\n\n') } : {});
      this.audio.shutter();
      this.ui.flash();
      this.ui.showPrint(cv);
    }
    return { canvas: cv, signs: seen.signs, odd: seen.odd, writing: seen.writing };
  }
  _keep(cv, now, extra) {
    const name = `st-curwens-${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}-${two(now.getHours())}${two(now.getMinutes())}${two(now.getSeconds())}.jpg`;
    cv.toBlob(b => b && this.album.add(b, name, photoCaption(now).replace(/ {2,}/g, ', '), extra), 'image/jpeg', 0.92);
  }

  // ---------------------------------------------------------------- not yours
  // Now and then somebody behind you takes one. Each is from closer than the last.
  watch(dt) {
    if (this.strange >= STRANGE_GAPS.length || this.dread.played < this.strangeAt) return;
    this._wait -= dt;
    if (this._wait > 0) return;
    this._wait = 0.5;
    const d = this.dread;
    if (d.phase !== 'calm' || d.fig.mode || d.light < 1 || this.player.moved < 0.5) return;
    if (this.notes.count < 2 && d.played < 900) return;
    this.beTaken();
  }
  beTaken() {
    const gap = STRANGE_GAPS[Math.min(this.strange, STRANGE_GAPS.length - 1)], d = this.dread, p = this.player.pos;
    if (d._trailLength() < gap + 0.5) return false;
    const at = d._trailAt(d.trail[d.trail.length - 1].s - gap);
    if (Math.hypot(at.x - p.x, at.z - p.z) < gap * 0.8 || !this.world.walkClear(at.x, at.z, p.x, p.z, 0.15)) return false;
    const src = this.renderer.domElement, w = src.width, hgt = src.height, now = new Date();
    if (!w || !hgt) return false;
    const last = this.strange === STRANGE_GAPS.length - 1;
    this.lens.aspect = w / hgt; this.lens.updateProjectionMatrix();
    this.lens.position.set(at.x, 1.58, at.z); this.lens.lookAt(p.x, 1.25, p.z);
    this.self.position.set(p.x, 0, p.z);
    // walking away; in the last one, looking straight back
    this.self.rotation.y = last ? Math.atan2(at.x - p.x, at.z - p.z) : this.player.yaw + Math.PI;
    this.self.visible = true;
    this.renderer.render(this.scene, this.lens);
    const cv = this._print(src, w, hgt, now);
    this.self.visible = false;
    this.renderer.render(this.scene, this.camera);
    this._keep(cv, now, { strange: true });
    this.audio.shutter(true);
    if (!this.strange) this.after(2.5, () => this.ui.say('That was a shutter. You didn’t press anything.', 4500));
    this.strange++;
    this.strangeAt = d.played + 400 + Math.random() * 300;
    return true;
  }

  _print(src, w, hgt, now) {
    const side = Math.round(w * 0.045), top = side, bottom = Math.round(w * 0.10);
    const cv = document.createElement('canvas');
    cv.width = w + side * 2; cv.height = hgt + top + bottom;
    const ctx = cv.getContext('2d');
    // aged mount
    ctx.fillStyle = '#ece4d0';
    ctx.fillRect(0, 0, cv.width, cv.height);
    for (let i = 0; i < 160; i++) {
      ctx.fillStyle = `rgba(150,120,80,${0.02 + (i % 5) * 0.008})`;
      ctx.fillRect((i * 67) % cv.width, (i * 113) % cv.height, 2, 2);
    }
    // the photograph, sepia-leaning
    if ('filter' in ctx) ctx.filter = 'sepia(0.38) saturate(0.88) contrast(0.96) brightness(1.02)';
    ctx.drawImage(src, side, top, w, hgt);
    ctx.filter = 'none';
    // warm wash + vignette
    ctx.fillStyle = 'rgba(185,135,65,0.09)';
    ctx.fillRect(side, top, w, hgt);
    const vg = ctx.createRadialGradient(side + w / 2, top + hgt / 2, Math.min(w, hgt) * 0.4, side + w / 2, top + hgt / 2, Math.max(w, hgt) * 0.72);
    vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, 'rgba(60,40,20,0.28)');
    ctx.fillStyle = vg;
    ctx.fillRect(side, top, w, hgt);
    // a hairline around the print
    ctx.strokeStyle = 'rgba(110,90,60,0.45)';
    ctx.lineWidth = Math.max(1, w / 800);
    ctx.strokeRect(side - 0.5, top - 0.5, w + 1, hgt + 1);
    // caption
    ctx.fillStyle = '#5a4a36';
    ctx.font = `italic ${Math.round(w * 0.022)}px Georgia, 'Times New Roman', serif`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(photoCaption(now), cv.width / 2, hgt + top + bottom * 0.52);
    return cv;
  }
}
