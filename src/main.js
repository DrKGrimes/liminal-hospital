// main.js — Liminal Hospital
import * as THREE from 'three';
import { setSeed, getSeed, CELL, P, cellInfo, zoneOfDist, roomReachable, roomStyle, RECEPTION, WALL_H } from './gen.js';
import { World, zoneColor, zoneName } from './world.js';
import { Player } from './player.js';
import { AudioEngine } from './audio.js';
import { UI } from './ui.js';
import { Dread } from './dread.js';
import { Album } from './album.js';
import { Camera35, FILM_START, FILM_ROLL } from './photo.js';
import { Notes } from './notes.js';
import * as PR from './props.js';
import { loadModels, makeReflections, setReflections } from './models.js';
import { lightField } from './lightfield.js';

const params = new URLSearchParams(location.search);
const TEST = params.has('test');

// ---------------------------------------------------------------- saved progress
// One save per hospital, plus a note of the last one visited. LAYOUT changes
// whenever generation does, so an old save can't leave you inside a wall.
const LAYOUT = 2;
const SAVE = 'liminal-hospital:';
const SAVING = !TEST || params.has('save');
function readSave(s) {
  try {
    const d = JSON.parse(localStorage.getItem(SAVE + s));
    return d && d.layout === LAYOUT && Number.isFinite(d.x) && Number.isFinite(d.z) ? d : null;
  } catch { return null; }
}
let lastSeed = null;
try { lastSeed = SAVING ? localStorage.getItem(SAVE + 'last') : null; } catch { /* storage blocked */ }
const seed = params.get('seed') ? (parseInt(params.get('seed'), 10) >>> 0)
  : lastSeed !== null && readSave(lastSeed) ? (+lastSeed >>> 0)
  : (Math.random() * 0xffffffff) >>> 0;
const saved = SAVING ? readSave(seed) : null;
setSeed(seed);
document.getElementById('seedlabel').textContent = 'SEED ' + seed;

// ---------------------------------------------------------------- renderer
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
document.getElementById('app').appendChild(renderer.domElement);

// everything else waits for the furniture
const startLabel = document.querySelector('#overlay .start'), startText = startLabel.textContent;
startLabel.textContent = 'one moment';
try {
  await loadModels('assets/models.bin');
} catch (e) {
  startLabel.textContent = 'some of the hospital is missing: please refresh';
  throw e;
}
startLabel.textContent = startText;
makeReflections(renderer);

// distance is dark; lightfield.js decides what is spared
const scene = new THREE.Scene();
const DARK = new THREE.Color(0x060809), DARKNESS = 0.045;
scene.background = DARK.clone();
scene.fog = new THREE.FogExp2(DARK.clone(), DARKNESS);

// outside there is a sky of sorts: pale, and with nothing in it
const SKY = new THREE.Color(0xe9edee);
const sky = new THREE.Mesh(new THREE.BoxGeometry(CELL * 7.4, 60, CELL * 3.4),
  new THREE.MeshBasicMaterial({ color: SKY, side: THREE.BackSide, fog: false, toneMapped: false }));
{
  const pad = RECEPTION.pad;           // sits on top of the walls, so indoors the ceiling hides it
  sky.position.set((pad.x0 + pad.x1 + 1) / 2 * CELL, WALL_H + 30, (pad.z0 + pad.z1 + 1) / 2 * CELL);
  scene.add(sky);
}

const camera = new THREE.PerspectiveCamera(72, innerWidth / innerHeight, 0.05, 220);
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

// base light — sterile, even
const ambient = new THREE.AmbientLight(0xf2f4f2, 0.42);
scene.add(ambient);
const hemi = new THREE.HemisphereLight(0xf4f6f2, 0x8e9696, 0.55);
scene.add(hemi);

// ---------------------------------------------------------------- systems
const world = new World(scene);
const player = new Player(camera, world, renderer.domElement);
const audio = new AudioEngine();
const ui = new UI();

player.pos.set(2, 1.62, 33.5);
player.setFacing(0); // facing -z: the entrance doors
player.onStep = running => audio.footstep(running);

// pooled point lights that follow the nearest ceiling panels
const LIGHTS = 6;
const pool = [];
for (let i = 0; i < LIGHTS; i++) {
  const l = new THREE.PointLight(0xfff6e6, 9, 13, 2);
  l.position.y = 2.85;
  scene.add(l);
  pool.push({ light: l, panel: null });
}

const dread = new Dread({
  scene, camera, player, world, audio, ui,
  status: () => ({ zone: currentZone, relics: relicsCarried }),
  wake,
});
if (TEST) dread.auto = params.has('dread');      // play-tests trigger things by hand
const photosBtn = document.getElementById('photos');
const album = new Album({
  keep: SAVING,
  onCount: n => { photosBtn.hidden = n === 0; photosBtn.textContent = `photographs (${n})`; },
  onClose: resume => { if (resume && albumFromPlay) start(); },
});
let albumFromPlay = false;       // opened mid-walk, so closing it goes back to walking
const notes = new Notes({
  seed,
  facts: () => ({
    shots: photo.shots, strange: photo.strange, relics: relicsCarried, caught: timesCaught,
    minutes: Math.max(1, Math.round(dread.played / 60)),
  }),
});
const photo = new Camera35({
  renderer, scene, camera, player, world, audio, ui, dread, album, notes,
  nextTier: () => { let t = 1; while (cards.has(t)) t++; return t; },
});

// ---------------------------------------------------------------- inventory
const cards = new Set();
const relics = [];            // {type, id}, in the order they were taken
let relicsCarried = 0;
let timesCaught = 0;
let fogDarken = 0;
world.hasCard = tier => cards.has(tier);

function refreshInv() {
  ui.setInventory([...cards].sort((a, b) => a - b), relicsCarried, zoneColor);
  audio.setRelicsCarried(relicsCarried);
  document.getElementById('vignette').style.opacity = String(Math.min(1, 0.85 + relicsCarried * 0.05));
  fogDarken = Math.min(0.6, relicsCarried * 0.08);         // the dark comes closer
  ui.setFilm(photo.film);
}

// one dial for every light in the building
function applyLight(v) {
  ambient.intensity = 0.42 * v;
  hemi.intensity = 0.55 * v;
  world.setPanelLight(v);
  lightField.setLevel(v);
  setReflections(v);
  scene.fog.density = DARKNESS * (1 + fogDarken);
  sky.material.color.copy(SKY).multiplyScalar(0.03 + 0.97 * v);
}

const RELIC_LINES = [
  'A black orb, heavier than it looks. It is looking back.',
  'A brass knot that cannot be untied. It turns when you aren’t watching.',
  'A small obelisk of wet stone. It is always wet.',
  'A porcelain eye. The pupil follows the corridor lights.',
  'A bell with no clapper. You can hear it anyway.',
];

// ---------------------------------------------------------------- world events
let lastSlideTick = -10;
world.events = {
  doorLocked(d) {
    audio.lockedBeep();
    ui.say(`The reader blinks red. WARD ${zoneName(d.tier)} needs a card you don’t have.`);
  },
  doorOpen() { audio.doorHiss(); },
  slideStart() { ui.say('The doors are trying.', 3500); },
  slideTick(d, stall) { lastSlideTick = nowSec; audio.slideMotor(true, stall === 0); },
};

// ---------------------------------------------------------------- flicker
const flicker = { panel: null, until: 0, next: 3, state: 1 };
function updateFlicker(dt, t) {
  if (flicker.panel) {
    if (t > flicker.until) {
      setPanel(flicker.panel, 1);
      flicker.panel = null;
      flicker.next = t + 3 + Math.random() * 11;
    } else if (Math.random() < 0.45) {
      flicker.state = flicker.state === 1 ? 0.12 + Math.random() * 0.2 : 1;
      setPanel(flicker.panel, flicker.state);
    }
  } else if (t > flicker.next && !dread.quiet) {   // steady light is part of the quiet
    const near = world.panelsNear(player.pos.x, player.pos.z, 17);
    if (near.length) {
      flicker.panel = near[Math.floor(Math.random() * Math.min(near.length, 8))];
      flicker.until = t + 0.4 + Math.random() * 0.9;
      audio.flickerBuzz();
    } else flicker.next = t + 4;
  }
}
const _c = new THREE.Color();
function setPanel(p, v) {
  _c.setRGB(0.96 * v, 0.97 * v, 0.94 * v);
  p.mesh.setColorAt(p.i, _c);
  p.mesh.instanceColor.needsUpdate = true;
  flicker.lightScale = v;
}

function updateLightPool() {
  const near = world.panelsNear(player.pos.x, player.pos.z, 18);
  // each fades out before it is dropped, so nothing blinks on or off as you walk
  const reach = near.length > LIGHTS ? Math.sqrt(near[LIGHTS].d2) : 18;
  for (let i = 0; i < LIGHTS; i++) {
    const slot = pool[i];
    const p = near[i];
    if (p) {
      slot.panel = p;
      slot.light.position.set(p.x, 2.85, p.z);
      const isFlick = flicker.panel && flicker.panel.mesh === p.mesh && flicker.panel.i === p.i;
      const fade = 1 - THREE.MathUtils.smoothstep(Math.sqrt(p.d2), reach * 0.55, reach);
      slot.light.intensity = 9 * p.near * fade * dread.light * (isFlick ? flicker.state : 1);
    } else {
      slot.light.intensity = 0;          // not hidden: a changed number of lights recompiles every shader
      slot.panel = null;
    }
  }
}

// ---------------------------------------------------------------- caught
// You come round in somebody's bed, in the same ward, one object lighter. The
// object goes back to where you found it.
function wake() {
  timesCaught++;
  const zone = Math.max(0, currentZone), here = player.pos;
  const bx0 = Math.floor(here.x / CELL / P), bz0 = Math.floor(here.z / CELL / P);
  const rooms = new Map();
  for (let bx = bx0 - 6; bx <= bx0 + 6; bx++) for (let bz = bz0 - 6; bz <= bz0 + 6; bz++) {
    for (const ox of [1, 5]) for (const oz of [1, 5]) {
      const c = cellInfo(bx * P + ox, bz * P + oz);
      if (c.kind !== 'room' || c.zone !== zone || rooms.has(c.key)) continue;
      const cx = (c.rx0 + c.rx1 + 1) / 2 * CELL, cz = (c.rz0 + c.rz1 + 1) / 2 * CELL;
      const d = Math.hypot(cx - here.x, cz - here.z);
      if (d < 26 || d > 130 || !['vacated', 'exam', 'ward'].includes(roomStyle(c).style)) continue;
      if (roomReachable(c, zone)) rooms.set(c.key, { c, cx, cz, sort: Math.random() });
    }
  }
  const from = { x: here.x, z: here.z };
  let found = null;
  for (const r of [...rooms.values()].sort((a, b) => a.sort - b.sort).slice(0, 8)) {
    world.ensure(r.cx, r.cz); world.buildAllPending();
    const inside = b => cellInfo(Math.floor(b.x / CELL), Math.floor(b.z / CELL)).key === r.c.key;
    for (const ch of world.chunks.values()) for (const b of ch.beds) {
      if (found || !inside(b)) continue;
      for (const [ox, oz] of [[1, 0], [-1, 0], [0, 1.6], [0, -1.6], [1.6, 0], [-1.6, 0]]) {
        if (!found && world.spotFree(b.x + ox, b.z + oz, 0.4) && inside({ x: b.x + ox, z: b.z + oz })) {
          found = { x: b.x + ox, z: b.z + oz, bed: b };
        }
      }
    }
    if (found) break;
  }
  if (found) {
    player.pos.x = found.x; player.pos.z = found.z;
    player.yaw = found.bed.ry + Math.PI;           // looking past the foot of the bed
  } else { world.ensure(from.x, from.z); world.buildAllPending(); }

  let line = 'Nothing is missing. You check twice.';
  if (relicsCarried > 0) {
    const lost = relics.pop();
    relicsCarried--;
    line = lost ? `The ${PR.RELIC_NAMES[lost.type]} is gone. You know where it went.` : 'One of your objects is gone.';
    if (lost) world.restore(lost.id);
  }
  refreshInv();
  dread.after(2.5, () => ui.say('You are in a bed. It is still warm.', 4200));
  dread.after(5, () => ui.say(line, 4800));
  dread.after(4.6, saveGame);
}

// ---------------------------------------------------------------- interaction
let promptTarget = null;
let blankSeen = false;
function updateInteraction() {
  promptTarget = null;
  const near = world.pickupsNear(player.pos.x, player.pos.z, 2.7);
  const fwd = player.forwardDir();
  for (const entry of near) {
    const dx = entry.p.x - player.pos.x, dz = entry.p.z - player.pos.z;
    const dist = Math.sqrt(entry.d2) || 1;
    const dot = (dx / dist) * fwd.x + (dz / dist) * fwd.z;
    if (dot > 0.55 || dist < 0.9) { promptTarget = entry; break; }
  }
  if (promptTarget) {
    const p = promptTarget.p;
    const label = p.type === 'card' ? `staff card — ward ${zoneName(p.tier)}`
      : p.type === 'film' ? 'roll of film' : PR.RELIC_NAMES[p.relic];
    ui.setPrompt(`E — take the ${label}`);
  } else ui.setPrompt('');

  if (!blankSeen && !notes.count && world.notesNear(player.pos.x, player.pos.z, 2.6).some(n => dread.canRead(n, 2.6))) {
    blankSeen = true;
    ui.say('A sheet of paper, taped up with care. Blank, to look at.');
  }

  // relic proximity drone
  let closeness = 0;
  for (const entry of near.length ? near : world.pickupsNear(player.pos.x, player.pos.z, 12)) {
    if (entry.p.type === 'relic') closeness = Math.max(closeness, 1 - Math.sqrt(entry.d2) / 12);
  }
  audio.setRelicProximity(closeness);
}
window.addEventListener('keydown', e => {
  if (e.code === 'KeyE' && promptTarget && player.enabled && !player.frozen) {
    const p = world.collect(promptTarget);
    audio.pickup();
    if (p.type === 'card') {
      cards.add(p.tier);
      ui.say(`STAFF CARD — WARD ${zoneName(p.tier)}. The photo shows no one.`);
    } else if (p.type === 'film') {
      photo.film += FILM_ROLL;
      ui.say(`A roll of film. ${FILM_ROLL} exposures, unless someone has used it.`);
    } else {
      relicsCarried++;
      relics.push({ type: p.relic, id: p.id });
      ui.say(RELIC_LINES[p.relic] || 'You should not have this.');
      if (relicsCarried === 3) setTimeout(() => ui.say('Three. The hum has changed key.'), 7000);
    }
    refreshInv();
    saveGame();
    promptTarget = null;
  }
});

// ---------------------------------------------------------------- captions & zones
let currentZone = -1;
let visitedReception = false, visitedCorridor = false;
let maxDepth = 0;
const depthMilestones = [
  [120, 'The exit is 120 metres behind you. Probably behind you.'],
  [250, 'A quarter kilometre in. Every clock still says 3:33.'],
  [450, 'You have walked further than the building is.'],
  [800, 'The stripes have repeated. You are sure the stripes have repeated.'],
];
function updateNarrative() {
  const d = Math.hypot(player.pos.x, player.pos.z);
  const z = zoneOfDist(d);
  if (z !== currentZone) {
    if (currentZone >= 0) {
      if (z > currentZone) ui.say(`WARD ${zoneName(z)}. The stripe on the wall has changed colour.`);
    }
    currentZone = z;
    ui.setZone('WARD ' + zoneName(z));
  }
  if (!visitedReception && player.pos.z < 23 && Math.abs(player.pos.x - 2) < 13) {
    visitedReception = true;
    ui.say('Reception is unstaffed. The phone is off the hook.');
  }
  if (!visitedCorridor && player.pos.z < 4) {
    visitedCorridor = true;
    setTimeout(() => ui.say('The corridor smells of nothing at all.'), 2500);
  }
  if (d > maxDepth) {
    maxDepth = d;
    for (const m of depthMilestones) {
      if (m[0] < d + 1 && !m.done && Math.abs(d - m[0]) < 6) { m.done = true; ui.say(m[1]); }
    }
  }
}

// ---------------------------------------------------------------- save & resume
if (saved) {
  player.pos.x = saved.x; player.pos.z = saved.z;
  player.yaw = saved.yaw || 0; player.pitch = saved.pitch || 0;
  for (const t of saved.cards || []) cards.add(t);
  for (const id of saved.collected || []) world.collected.add(id);
  relicsCarried = saved.relics || 0;
  relics.push(...(saved.relicList || []));
  photo.film = saved.film ?? FILM_START;
  photo.signSeen = !!saved.signSeen;
  photo.shots = saved.shots || 0; photo.strange = saved.strange || 0;
  photo.strangeAt = saved.strangeAt ?? photo.strangeAt;
  Object.assign(notes.found, saved.notes); timesCaught = saved.caught || 0;
  dread.played = saved.played || 0; dread.taught = !!saved.taught;
  maxDepth = saved.maxDepth || 0;
  visitedReception = !!saved.reception; visitedCorridor = !!saved.corridor;
  depthMilestones.forEach((m, i) => { m.done = !!(saved.milestones || [])[i]; });
}
let forgetting = false;
function saveGame() {
  if (!SAVING || !started || forgetting || player.frozen) return;
  try {
    localStorage.setItem(SAVE + seed, JSON.stringify({
      layout: LAYOUT,
      x: player.pos.x, z: player.pos.z, yaw: player.yaw, pitch: player.pitch,
      cards: [...cards], collected: [...world.collected], relics: relicsCarried,
      relicList: relics, film: photo.film, signSeen: photo.signSeen,
      shots: photo.shots, strange: photo.strange, strangeAt: photo.strangeAt,
      notes: notes.found, caught: timesCaught,
      played: Math.round(dread.played), taught: dread.taught,
      maxDepth, reception: visitedReception, corridor: visitedCorridor,
      milestones: depthMilestones.map(m => !!m.done),
    }));
    localStorage.setItem(SAVE + 'last', String(seed));
  } catch { /* storage full or blocked: play on without saving */ }
}
addEventListener('pagehide', saveGame);

// ---------------------------------------------------------------- photo mode
window.addEventListener('keydown', e => {
  if (e.code !== 'KeyP' || e.repeat || !started || !player.enabled || player.frozen) return;
  if (photo.shoot()) { ui.setFilm(photo.film); saveGame(); }
});
function pause() {
  player.enabled = false;
  saveGame();
  ui.showOverlay();
  overlay.querySelector('.start').textContent = 'click to resume';
  again.hidden = !SAVING; again.textContent = 'begin again'; delete again.dataset.sure;
}
window.addEventListener('keydown', e => {
  if (e.repeat || e.metaKey || e.ctrlKey || e.altKey) return;
  if (album.key(e)) { e.preventDefault(); return; }
  if (e.code !== 'KeyO' || album.isOpen || player.frozen) return;
  albumFromPlay = started && player.enabled;
  if (albumFromPlay) { pause(); document.exitPointerLock(); }
  album.open();
});
photosBtn.addEventListener('click', e => {
  e.stopPropagation();
  albumFromPlay = false;
  album.open();
});

// ---------------------------------------------------------------- start flow
let started = false;
const overlay = document.getElementById('overlay');
const again = document.getElementById('again');
if (saved) {
  overlay.querySelector('.start').textContent = 'click to return';
  again.hidden = false;
}
// leaving for good takes two clicks
again.addEventListener('click', e => {
  e.stopPropagation();
  if (!again.dataset.sure) { again.dataset.sure = '1'; again.textContent = 'forget everything but the photographs? click again'; return; }
  forgetting = true;
  try { localStorage.removeItem(SAVE + seed); localStorage.removeItem(SAVE + 'last'); } catch { /* nothing saved */ }
  location.reload();
});
function start() {
  audio.init(); audio.resume();
  audio.setRelicsCarried(relicsCarried);
  if (!TEST) renderer.domElement.requestPointerLock()?.catch?.(() => {});
  ui.hideOverlay();
  player.enabled = true;
  if (!started) {
    started = true;
    ui.fadeIn();
    setTimeout(() => ui.say('ST. CURWEN GENERAL HOSPITAL', 4000), 1200);
    setTimeout(() => ui.say(saved ? 'You never left.' : 'Visiting hours ended some time ago.', 4500), 6200);
  }
}
overlay.addEventListener('click', start);
document.addEventListener('pointerlockchange', () => {
  if (!TEST && started && player.enabled && document.pointerLockElement === null) pause();
});
// the browser can refuse to take the mouse back: wait on the pause screen
document.addEventListener('pointerlockerror', () => { if (!TEST && started) pause(); });
if (TEST) { setTimeout(start, 300); }

// build the immediate surroundings before first frame
world.ensure(player.pos.x, player.pos.z);
world.processQueue(9);

// ---------------------------------------------------------------- loop
let nowSec = 0;
let last = performance.now();
let fovTarget = 72;
const clockEl = { acc: 0, save: 0 };

function frame(nowMs) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.05, (nowMs - last) / 1000);
  last = nowMs;
  nowSec += dt;
  const t = nowSec;

  if (started || TEST) {
    player.update(dt);
    world.update(dt, player.pos, t);
    if (player.enabled) {
      dread.update(dt);
      if (dread.auto) photo.watch(dt);
    }
    applyLight(dread.light);
    updateFlicker(dt, t);
    updateLightPool();
    updateInteraction();
    updateNarrative();

    // streaming, throttled
    clockEl.acc += dt;
    if (clockEl.acc > 0.5) {
      clockEl.acc = 0;
      world.ensure(player.pos.x, player.pos.z);
    }
    clockEl.save += dt;
    if (clockEl.save > 5) { clockEl.save = 0; saveGame(); }

    // distant sounds
    const ev = dread.quiet ? null : audio.maybeDistant(dt, currentZone);
    if (ev === 'announcement' && Math.random() < 0.5) {
      setTimeout(() => ui.say('The tannoy says a name. Not yours. Not quite anyone’s.', 4000), 800);
    }
    if (relicsCarried >= 3 && Math.random() < dt * 0.01) audio.whisper();

    // motor cut-off when the entrance door stops
    if (nowSec - lastSlideTick > 0.25) audio.slideMotor(false);

    // sprint fov
    const running = !player.frozen && (player.keys['ShiftLeft'] || player.keys['ShiftRight']) &&
      (player.keys['KeyW'] || player.keys['KeyA'] || player.keys['KeyS'] || player.keys['KeyD']);
    fovTarget = running ? 78 : 72;
    camera.fov += (fovTarget - camera.fov) * Math.min(1, dt * 5);
    camera.updateProjectionMatrix();
  }

  renderer.render(scene, camera);
}
requestAnimationFrame(frame);
refreshInv();
ui.setZone('');

// ---------------------------------------------------------------- debug api
import * as GEN from './gen.js';
window.__game = {
  player, world, audio, seed: getSeed(), gen: GEN,
  teleport(x, z) { player.pos.x = x; player.pos.z = z; world.ensure(x, z); world.buildAllPending(); },
  state() {
    return {
      pos: { x: +player.pos.x.toFixed(1), z: +player.pos.z.toFixed(1) },
      yaw: +player.yaw.toFixed(2),
      zone: currentZone, cards: [...cards], relics: relicsCarried,
      chunks: world.chunks.size, started,
    };
  },
  look(yaw, pitch = 0) { player.yaw = yaw; player.pitch = pitch; },
  press(code, down = true) { player.keys[code] = down; },
  dread, lightField, renderer, scene, camera35: photo, album, notes,
  photo: save => photo.take(!!save)?.canvas ?? null,
};
