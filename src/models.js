// models.js — the furniture and mannequins made in Blender by
// tools/build_models.py. One file holds every model, twice: once for close up
// and once, much simpler, for far away. There are no image textures; colour,
// roughness, metalness and contact shading are stored on the vertices.
import * as THREE from 'three';
import './lightfield.js';                      // must be in place before any material is made

const FAR = 10;                     // metres: swap to the simple version
const GONE = 90, LOST = 38;         // stop drawing it: anywhere, and where there is no light
const models = new Map();
let solidMat, thinMat, envMap = null, envLevel = 1;

const toLinear = new Uint16Array(256);
for (let i = 0; i < 256; i++) {
  const c = i / 255;
  toLinear[i] = Math.round((c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4) * 65535);
}

function material(side) {
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 1, side, envMap });
  const shared = m.onBeforeCompile;            // lightfield.js hooks every material
  m.onBeforeCompile = function (shader, renderer) {
    shared.call(this, shader, renderer);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec2 finish; varying vec2 vFinish;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvFinish = finish;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec2 vFinish;')
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vFinish.x;')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vFinish.y;');
  };
  m.customProgramCacheKey = () => 'model';
  return m;
}

function readGeometry(buf, at, l) {
  const n = l.verts, g = new THREE.BufferGeometry();
  const q = new Uint16Array(buf, at + l.pos, n * 4), nm = new Int8Array(buf, at + l.nor, n * 4), c = new Uint8Array(buf, at + l.col, n * 4);
  const pos = new Float32Array(n * 3), nor = new Int8Array(n * 4), col = new Uint16Array(n * 4), fin = new Uint8Array(n * 2);
  for (let i = 0; i < n; i++) {
    for (let k = 0; k < 3; k++) {
      pos[i * 3 + k] = l.lo[k] + q[i * 4 + k] / 65535 * l.size;
      nor[i * 4 + k] = nm[i * 4 + k];
      col[i * 4 + k] = toLinear[c[i * 4 + k]];
    }
    fin[i * 2] = c[i * 4 + 3];
    fin[i * 2 + 1] = nm[i * 4 + 3] * 255 / 127;
  }
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  // three components each, padded to four bytes as graphics cards prefer
  g.setAttribute('normal', new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(nor, 4), 3, 0, true));
  g.setAttribute('color', new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(col, 4), 3, 0, true));
  g.setAttribute('finish', new THREE.BufferAttribute(fin, 2, true));
  g.setIndex(new THREE.BufferAttribute(new Uint16Array(buf.slice(at + l.idx, at + l.idx + l.tris * 6)), 1));
  g.computeBoundingSphere();
  g.userData.shared = true;                    // outlives any one chunk
  return g;
}

// the soft shadow a thing leaves on the floor
function shadow(buf, at, s) {
  const src = new Uint8Array(buf, at + s.at, s.n * s.n), px = new Uint8Array(s.n * s.n * 4);
  for (let i = 0; i < src.length; i++) px[i * 4 + 3] = src[i];
  const tex = new THREE.DataTexture(px, s.n, s.n);
  tex.magFilter = tex.minFilter = THREE.LinearFilter; tex.needsUpdate = true;
  const g = new THREE.PlaneGeometry(s.x1 - s.x0, s.z1 - s.z0);
  g.rotateX(Math.PI / 2);                      // first row of the picture at the smallest z
  g.translate((s.x0 + s.x1) / 2, 0.006, (s.z0 + s.z1) / 2);
  g.userData.shared = true;
  const m = new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.85, depthWrite: false, side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  return { g, m };
}

export async function loadModels(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  const buf = await res.arrayBuffer();
  const len = new DataView(buf).getUint32(0, true), at = 4 + len;
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, len)));
  solidMat = material(THREE.FrontSide); thinMat = material(THREE.DoubleSide);
  for (const [name, m] of Object.entries(head)) {
    models.set(name, {
      mat: m.double ? thinMat : solidMat,
      lods: m.lods.map(l => readGeometry(buf, at, l)),
      shadow: m.shadow && shadow(buf, at, m.shadow),
    });
  }
}

// something for the chrome to reflect: a room much like all the others
export function makeReflections(renderer) {
  const room = new THREE.Scene();
  const add = (color, w, h, d, x, y, z) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide, fog: false }));
    m.position.set(x, y, z); room.add(m);
  };
  add(new THREE.Color(0.42, 0.43, 0.43), 8, 5, 12, 0, 0.5, 0);
  add(new THREE.Color(0.34, 0.35, 0.35), 7.9, 0.1, 11.9, 0, -1.9, 0);
  for (const z of [-4, 0, 4]) add(new THREE.Color(6, 6.1, 5.8), 1.8, 0.05, 1.0, 0, 2.9, z);
  add(new THREE.Color(0.02, 0.02, 0.02), 1.4, 2.6, 0.05, -1.5, -0.6, -5.9);
  const gen = new THREE.PMREMGenerator(renderer);
  envMap = gen.fromScene(room, 0.03).texture;
  gen.dispose();
  room.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
  for (const m of [solidMat, thinMat]) if (m) { m.envMap = envMap; m.needsUpdate = true; }
  setReflections(envLevel);
}
export function setReflections(v) {
  envLevel = v;
  for (const m of [solidMat, thinMat]) if (m) m.envMapIntensity = v * 0.8;
}

// an unlit thing is lost in the dark long before it is out of sight
export function setLit(group, lit) {
  for (const o of group.children) if (o.isLOD) o.levels[o.levels.length - 1].distance = lit ? GONE : LOST;
}

// just the shape, for whoever has a material of their own; level 0 is the detailed one
export function geometry(name, level) { return models.get(name).lods[level]; }

export function model(name) {
  const m = models.get(name), lod = new THREE.LOD();
  m.lods.forEach((g, i) => {
    const mesh = new THREE.Mesh(g, m.mat);
    if (m.shadow) {
      const s = new THREE.Mesh(m.shadow.g, m.shadow.m);
      s.matrixAutoUpdate = false; mesh.add(s);
    }
    mesh.matrixAutoUpdate = false;
    lod.addLevel(mesh, i * FAR);
  });
  lod.addLevel(new THREE.Object3D(), GONE);
  return lod;
}
