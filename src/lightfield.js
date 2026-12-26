// lightfield.js — which parts of the building are properly lit.
//
// Corridors fade into the dark with distance. Light that belongs to a place (a
// lit ward, a bay, reception, a vending machine) is worked out once per chunk,
// on a half-metre grid, with walls and doorways casting shadows. Every material
// reads it, both to be lit by it and to be spared the darkness.
import * as THREE from 'three';
import { CELL, P, cellInfo, walkable, edge, roomDoorEdges, roomLit, bayLit, bayVending, RECEPTION } from './gen.js';

const SPAN = 96;                 // cells each way before the grid repeats; more than is ever loaded
const N = 9;                     // samples along a cell, both edges included, so nothing leaks through walls
const SIZE = SPAN * N;
const REACH = 15;                // metres any lamp can carry
const DOOR_HALF = 0.55;

// ---------------------------------------------------------------- shaders
const uniforms = { houseLight: { value: null }, houseLevel: { value: 1 } };
const C = THREE.ShaderChunk;
C.fog_pars_vertex = C.fog_pars_vertex.replace('varying float vFogDepth;', 'varying float vFogDepth;\n varying vec3 vPlace;');
C.fog_vertex = `#ifdef USE_FOG
  vFogDepth = - mvPosition.z;
  vec4 place = vec4( transformed, 1.0 );
  #ifdef USE_INSTANCING
    place = instanceMatrix * place;
  #endif
  vPlace = ( modelMatrix * place ).xyz;
#endif`;
C.fog_pars_fragment = C.fog_pars_fragment.replace('varying float vFogDepth;', `varying float vFogDepth;
  varying vec3 vPlace;
  uniform sampler2D houseLight;
  uniform float houseLevel;
  vec3 lightOfPlace() {
    vec2 c = vPlace.xz / ${CELL.toFixed(1)}, cell = floor( c );
    vec2 t = mod( cell, ${SPAN.toFixed(1)} ) * ${N.toFixed(1)} + 0.5 + ( c - cell ) * ${(N - 1).toFixed(1)};
    return texture2D( houseLight, t / ${SIZE.toFixed(1)} ).rgb * houseLevel;
  }`);
C.lights_fragment_maps = `#if defined( USE_FOG ) && defined( RE_IndirectDiffuse )
  irradiance += lightOfPlace() * 2.0;
#endif
` + C.lights_fragment_maps;
// distance darkens everything except what has light of its own
C.fog_fragment = `#ifdef USE_FOG
  vec3 own = lightOfPlace();
  float spared = smoothstep( 0.0, 0.6, max( own.r, max( own.g, own.b ) ) ) * exp( - vFogDepth * 0.006 );
  float fogFactor = ( 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth ) ) * ( 1.0 - spared );
  gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
#endif`;
THREE.Material.prototype.onBeforeCompile = function (shader) {
  shader.uniforms.houseLight = uniforms.houseLight;
  shader.uniforms.houseLevel = uniforms.houseLevel;
};

// ---------------------------------------------------------------- lamps
const wx = c => c * CELL + CELL / 2;
const FLUORESCENT = [1.0, 0.985, 0.93], COLD = [0.55, 0.92, 1.0];

// ceiling panels of a lit room or bay, evenly spread
export function panelsOf(x0, z0, x1, z1) {
  const w = (x1 - x0 + 1) * CELL, d = (z1 - z0 + 1) * CELL;
  const nx = Math.ceil(w / CELL / 2), nz = Math.ceil(d / CELL / 2), out = [];
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
    out.push({ x: x0 * CELL + (i + 0.5) / nx * w, z: z0 * CELL + (j + 0.5) / nz * d });
  }
  return out;
}
const blockLamps = new Map();
function lampsOfBlock(bx, bz) {
  const key = bx + ',' + bz;
  if (blockLamps.has(key)) return blockLamps.get(key);
  if (blockLamps.size > 4000) blockLamps.clear();
  const lamps = [], seen = new Set();
  const flood = (x0, z0, x1, z1) => {
    for (const p of panelsOf(x0, z0, x1, z1)) lamps.push({ ...p, power: 0.62, c: FLUORESCENT });
  };
  for (const ox of [1, P - 1]) for (const oz of [1, P - 1]) {
    const c = cellInfo(bx * P + ox, bz * P + oz);
    if (!c.key || seen.has(c.key)) continue;
    seen.add(c.key);
    if (c.kind === 'bay') {
      if (bayLit(c)) flood(bx * P + 1, bz * P + 1, bx * P + P - 1, bz * P + P - 1);
      if (bayVending(c)) lamps.push({ x: (bx * P + 1) * CELL + 1.6, z: (bz * P + 1) * CELL + 1.6, power: 0.4, c: COLD });
    } else if (c.kind === 'room' && roomLit(c)) {
      flood(c.rx0, c.rz0, c.rx1, c.rz1);
      // light bounced off the floor in the doorway softens the edge of the beam
      for (const [x, z, ox2, oz2] of roomDoorEdges(c)) {
        lamps.push({ x: wx(x) + (ox2 - x) * (CELL / 2 + 0.5), z: wx(z) + (oz2 - z) * (CELL / 2 + 0.5), power: 0.30, c: FLUORESCENT });
      }
    }
  }
  if (bx === 0 && bz === 0) {
    const R = RECEPTION.room;
    flood(R.x0, R.z0, R.x1, R.z1);
    lamps.push({ x: wx(3) + 0.4, z: R.z0 * CELL + 6, power: 0.4, c: COLD });
  }
  blockLamps.set(key, lamps);
  return lamps;
}

// ---------------------------------------------------------------- what light passes
const edges = new Map();         // 0 wall, 1 open or glass, 2 a doorway in a wall
function passing(x, z, axis) {   // between a cell and the next one along x (0) or z (1)
  const key = ((x + 32768) * 65536 + (z + 32768)) * 2 + axis;
  let v = edges.get(key);
  if (v === undefined) {
    if (edges.size > 200000) edges.clear();
    const t = edge(x, z, x + (axis ? 0 : 1), z + (axis ? 1 : 0)).type;
    v = t === 'wall' || t === 'none' ? 0 : t === 'door' ? 2 : 1;
    edges.set(key, v);
  }
  return v;
}
function lightReaches(x0, z0, x1, z1) {
  let cx = Math.floor(x0 / CELL), cz = Math.floor(z0 / CELL);
  const ex = Math.floor(x1 / CELL), ez = Math.floor(z1 / CELL);
  const dx = x1 - x0, dz = z1 - z0, sx = Math.sign(dx), sz = Math.sign(dz);
  for (let guard = 0; (cx !== ex || cz !== ez) && guard < 24; guard++) {
    const tx = cx === ex ? Infinity : ((sx > 0 ? cx + 1 : cx) * CELL - x0) / dx;
    const tz = cz === ez ? Infinity : ((sz > 0 ? cz + 1 : cz) * CELL - z0) / dz;
    if (tx <= tz) {
      const v = passing(sx > 0 ? cx : cx - 1, cz, 0);
      if (!v || (v === 2 && Math.abs(z0 + dz * tx - wx(cz)) > DOOR_HALF)) return false;
      cx += sx;
    } else {
      const v = passing(cx, sz > 0 ? cz : cz - 1, 1);
      if (!v || (v === 2 && Math.abs(x0 + dx * tz - wx(cx)) > DOOR_HALF)) return false;
      cz += sz;
    }
  }
  return true;
}

// ---------------------------------------------------------------- the grid
const data = new Uint8Array(SIZE * SIZE * 4);
const texture = new THREE.DataTexture(data, SIZE, SIZE);
texture.magFilter = texture.minFilter = THREE.LinearFilter;
texture.needsUpdate = true;
uniforms.houseLight.value = texture;
const wrap = n => ((n % SPAN) + SPAN) % SPAN;

export const lightField = {
  setLevel(v) { uniforms.houseLevel.value = v; },

  // work out the light in a square of cells
  bake(x0, z0, cells) {
    const near = [], pad = Math.ceil(REACH / CELL);
    for (let bx = Math.floor((x0 - pad) / P); bx <= Math.floor((x0 + cells + pad) / P); bx++) {
      for (let bz = Math.floor((z0 - pad) / P); bz <= Math.floor((z0 + cells + pad) / P); bz++) near.push(...lampsOfBlock(bx, bz));
    }
    for (let x = x0; x < x0 + cells; x++) for (let z = z0; z < z0 + cells; z++) {
      const info = cellInfo(x, z), ox = wrap(x) * N, oz = wrap(z) * N;
      const lamps = !walkable(info) || info.kind === 'outside' ? [] : near.filter(l => Math.hypot(l.x - wx(x), l.z - wx(z)) < REACH + 3);
      for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
        const at = ((oz + j) * SIZE + ox + i) * 4;
        // a hair inside the cell, so the edge belongs to this side of the wall
        const px = x * CELL + Math.min(CELL - 0.02, Math.max(0.02, i / (N - 1) * CELL));
        const pz = z * CELL + Math.min(CELL - 0.02, Math.max(0.02, j / (N - 1) * CELL));
        let r = 0, g = 0, b = 0;
        if (info.kind === 'outside') r = g = b = 3;
        for (const l of lamps) {
          const d2 = (l.x - px) ** 2 + (l.z - pz) ** 2;
          if (d2 > REACH * REACH) continue;
          const e = l.power / (1 + d2 / 9) * (1 - d2 / (REACH * REACH)) ** 2;
          if (e < 0.004 || !lightReaches(px, pz, l.x, l.z)) continue;
          r += e * l.c[0]; g += e * l.c[1]; b += e * l.c[2];
        }
        data[at] = 255 * (1 - Math.exp(-r)); data[at + 1] = 255 * (1 - Math.exp(-g)); data[at + 2] = 255 * (1 - Math.exp(-b));
        data[at + 3] = 255;
      }
    }
    texture.needsUpdate = true;
  },

  // 0 dark to 1 fully lit, by the building rather than by whatever is near you
  at(px, pz) {
    const x = Math.floor(px / CELL), z = Math.floor(pz / CELL);
    const i = Math.round((px / CELL - x) * (N - 1)), j = Math.round((pz / CELL - z) * (N - 1));
    return data[((wrap(z) * N + j) * SIZE + wrap(x) * N + i) * 4 + 1] / 255;
  },
};
