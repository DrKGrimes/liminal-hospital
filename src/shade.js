// shade.js — the figure. A Blender model (tools/build_models.py, 'shade') that
// is hardly there: it comes up out of its own shadow without quite having feet,
// and smokes at the edges. Its eyes are holes. Its legs walk; its arms do not.
import * as THREE from 'three';
import { geometry } from './models.js';

const SHELLS = 8;                // layers of smoke
const STRIDE = 1.9;              // metres for two steps

const NOISE = `
  float hash3( vec3 p ) { p = fract( p * 0.3183099 + 0.1 ); p *= 17.0; return fract( p.x * p.y * p.z * ( p.x + p.y + p.z ) ); }
  float wisp( vec3 x ) {
    vec3 i = floor( x ), f = fract( x ); f = f * f * ( 3.0 - 2.0 * f );
    return mix( mix( mix( hash3( i ), hash3( i + vec3( 1, 0, 0 ) ), f.x ), mix( hash3( i + vec3( 0, 1, 0 ) ), hash3( i + vec3( 1, 1, 0 ) ), f.x ), f.y ),
      mix( mix( hash3( i + vec3( 0, 0, 1 ) ), hash3( i + vec3( 1, 0, 1 ) ), f.x ), mix( hash3( i + vec3( 0, 1, 1 ) ), hash3( i + vec3( 1, 1, 1 ) ), f.x ), f.y ), f.z );
  }`;

// front faces +z. Legs are whatever is low and near the middle; see the model
const POSE = `
  vRest = position;
  {
    float side = transformed.x > 0.0 ? 1.0 : -1.0;
    float leg = 1.0 - smoothstep( 0.165, 0.195, abs( transformed.x ) );
    float swing = sin( uStep ) * side;
    // the shin trails as the leg comes through
    float shin = leg * uWalk * 0.75 * max( 0.0, cos( uStep ) * side ) * ( 1.0 - smoothstep( 0.50, 0.64, transformed.y ) );
    vec2 k = transformed.yz - vec2( 0.575, 0.0 );
    transformed.yz = vec2( 0.575, 0.0 ) + vec2( cos( shin ) * k.x + sin( shin ) * k.y, cos( shin ) * k.y - sin( shin ) * k.x );
    float hip = leg * uWalk * 0.40 * swing * ( 1.0 - smoothstep( 0.98, 1.12, transformed.y ) );
    vec2 h = transformed.yz - vec2( 1.06, 0.0 );
    transformed.yz = vec2( 1.06, 0.0 ) + vec2( cos( hip ) * h.x + sin( hip ) * h.y, cos( hip ) * h.y - sin( hip ) * h.x );
    // the head goes slowly over to one side
    float tip = uTilt * smoothstep( 1.66, 1.82, transformed.y );
    vec2 n = transformed.xy - vec2( 0.0, 1.70 );
    transformed.xy = vec2( 0.0, 1.70 ) + vec2( cos( tip ) * n.x - sin( tip ) * n.y, cos( tip ) * n.y + sin( tip ) * n.x );
  }`;

function hook(mat, name, uniforms, vertexPars, vertex, fragmentPars, fragment) {
  const shared = mat.onBeforeCompile;          // lightfield.js hooks every material
  mat.onBeforeCompile = function (shader, renderer) {
    shared.call(this, shader, renderer);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\n${vertexPars}`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>\n${vertex}`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\n${NOISE}\n${fragmentPars}`)
      .replace('#include <alphatest_fragment>', fragment);
  };
  mat.customProgramCacheKey = () => name;
  return mat;
}

export function shade() {
  const group = new THREE.Group();
  const u = { uTime: { value: 0 }, uStep: { value: 0 }, uWalk: { value: 0 }, uTilt: { value: 0.05 } };
  const pars = 'uniform float uTime, uStep, uWalk, uTilt; varying vec3 vRest;';

  // All three share one position, and three.js draws equals in the order they
  // were made: pool, body, smoke. That way glass in front still sorts properly.
  // the pool it stands in
  const flat = new THREE.PlaneGeometry(2.2, 2.2).rotateX(-Math.PI / 2).translate(0, 0.008, 0);
  const pool = new THREE.Mesh(flat, hook(
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    'shade-pool', u, 'varying vec3 vRest;', 'vRest = position;',
    'uniform float uTime; varying vec3 vRest;',
    `{
      float r = length( vRest.xz ) / ( 0.72 + 0.36 * wisp( vec3( normalize( vRest.xz + 1e-4 ) * 2.2, uTime * 0.25 ) ) );
      diffuseColor.a = 0.88 * pow( max( 0.0, 1.0 - r ), 1.3 );
    }`));

  // the body: solid, but lost towards the floor
  const body = new THREE.Mesh(geometry('shade', 0), hook(
    new THREE.MeshLambertMaterial({ vertexColors: true, transparent: true }), 'shade-body', u, pars, POSE,
    'uniform float uTime; varying vec3 vRest;',
    `{
      float w = wisp( vec3( vRest.x * 26.0, vRest.y * 9.0 - uTime * 0.7, vRest.z * 26.0 ) );
      diffuseColor.a = smoothstep( 0.02, 0.55, vRest.y + ( w - 0.5 ) * 0.3 );
      if ( diffuseColor.a < 0.02 ) discard;
    }`));

  // the smoke: the same shape again and again, each a little larger and thinner
  const smoke = new THREE.InstancedMesh(geometry('shade', 1), hook(
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, depthWrite: false }), 'shade-smoke', u,
    pars + ' varying float vLayer; varying vec3 vN, vEye;' + NOISE,
    `${POSE}
    vLayer = ( float( gl_InstanceID ) + 1.0 ) / ${SHELLS.toFixed(1)};
    float drift = wisp( vec3( position.x * 7.0, position.y * 5.0 - uTime * 0.9, position.z * 7.0 + 3.0 ) );
    float low = 1.0 - smoothstep( 0.0, 0.7, position.y );
    transformed += normal * vLayer * ( 0.022 + 0.05 * drift + 0.05 * low );
    transformed.y += vLayer * vLayer * 0.05 * drift;
    vN = normalMatrix * normal; vEye = ( modelViewMatrix * vec4( transformed, 1.0 ) ).xyz;`,
    'uniform float uTime; varying vec3 vRest; varying float vLayer; varying vec3 vN, vEye;',
    `{
      float facing = max( 0.0, dot( normalize( vN ), normalize( - vEye ) ) );
      float w = wisp( vec3( vRest.x * 16.0, vRest.y * 9.0 - uTime * 0.8, vRest.z * 16.0 ) + vLayer * 1.7 );
      float face = smoothstep( 1.74, 1.84, vRest.y ) * smoothstep( 0.05, 0.11, vRest.z );
      float low = 1.0 - smoothstep( 0.1, 0.8, vRest.y );
      diffuseColor.a = ( 0.34 + 0.12 * low ) * ( 1.0 - vLayer * 0.75 ) * smoothstep( 0.0, 0.75, facing ) * smoothstep( 0.15, 0.7, w ) * ( 1.0 - 0.93 * face );
    }`), SHELLS);
  const same = new THREE.Matrix4();
  for (let i = 0; i < SHELLS; i++) smoke.setMatrixAt(i, same);

  // the legs swing outside the shape the bounds were measured from
  for (const m of [body, smoke]) m.frustumCulled = false;
  group.add(pool, body, smoke);

  const last = new THREE.Vector3(NaN, 0, 0);
  // call every frame; it walks if it has been moved
  group.userData.update = dt => {
    u.uTime.value += dt;
    const d = Math.hypot(group.position.x - last.x, group.position.z - last.z);
    last.copy(group.position);
    const speed = dt > 0 && d < 1 ? d / dt : 0;              // further than that, it was put there
    u.uWalk.value += (Math.min(1, speed / 1.5) - u.uWalk.value) * Math.min(1, dt * 9);
    if (speed) u.uStep.value += d / STRIDE * Math.PI * 2;
    // left alone to look at you, its head tips further and further over
    const to = speed > 0.2 ? 0.05 : 0.38;
    u.uTilt.value += Math.sign(to - u.uTilt.value) * Math.min(Math.abs(to - u.uTilt.value), dt * (speed > 0.2 ? 0.5 : 0.045));
  };
  group.userData.reset = () => { last.x = NaN; u.uTilt.value = 0.05; u.uWalk.value = 0; };
  return group;
}
