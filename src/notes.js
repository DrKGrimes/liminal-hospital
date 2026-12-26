// notes.js — the patient notes. In the building they are blank sheets of paper;
// only the camera can read them. Pages come in the order they are found, not
// where they hang, so the story always unfolds the same way.
import * as THREE from 'three';
import { agedPaper } from './props.js';

const s = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;

// f: {shots, relics, caught, minutes, strange}
const PAGES = [
  () => 'Found at the entrance, 3:33. No name. No coat. Says they are only visiting.',
  () => 'Bed made up on this ward. Patient not in it. Do not wake the others.',
  () => 'Patient walks the corridors. Stops when spoken to. We have stopped speaking.',
  () => 'Asks for the way out. Was shown the stripe on the wall. Follows it.',
  f => `Carries a camera. ${s(f.shots, 'photograph')} so far. We hold still for them.`,
  f => f.relics
    ? `Has taken ${s(f.relics, 'object')} from the wards. Not theft. They were left out to see.`
    : 'Pockets empty. Objects have been left out for the patient. Give it time.',
  f => f.caught
    ? `Put back to bed ${f.caught === 1 ? 'once' : `${f.caught} times`}. Does not remember being carried.`
    : 'Has not needed putting back to bed. Night staff are keeping close.',
  f => `Believes this is minute ${f.minutes} of the visit. Nobody has corrected them.`,
  () => 'The number above is also written where the patient comes in. They have read it many times.',
  f => `Patient is reading this. It is their photograph number ${f.shots}. ${f.strange ? 'We have sent some of ours.' : 'We have some of our own.'}`,
];
const LATER = f => `Minute ${f.minutes}. ${s(f.shots, 'photograph')}. No change. Still says they are only visiting.`;

export class Notes {
  constructor({ seed, facts }) {
    this.facts = facts;
    this.found = {};             // where a sheet hangs -> which page it turned out to be
    const n = String(seed).padStart(10, '0');
    this.number = `${n.slice(0, 3)} ${n.slice(3, 6)} ${n.slice(6)}`;
  }
  get count() { return Object.keys(this.found).length; }

  // what this sheet says on film, now
  read(id) {
    if (!(id in this.found)) this.found[id] = this.count;
    return (PAGES[this.found[id]] || LATER)(this.facts());
  }

  // the sheet as the film sees it
  material(text) {
    const w = 512, h = 704, cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    const ctx = cv.getContext('2d');
    agedPaper(ctx, w, h, '#f4f0e4');
    ctx.fillStyle = '#4b565a'; ctx.textBaseline = 'alphabetic';
    ctx.font = '600 25px Helvetica, Arial, sans-serif';
    ctx.fillText('ST CURWEN’S — PATIENT NOTES', 38, 62);
    ctx.font = '24px Helvetica, Arial, sans-serif';
    ctx.fillText(`Hospital no.  ${this.number}`, 38, 100);
    ctx.fillRect(38, 120, w - 76, 2);
    ctx.fillStyle = '#1f2f55';
    let size = 58, lines;
    do {
      size -= 2;
      ctx.font = `${size}px "Bradley Hand", "Segoe Print", "Comic Sans MS", cursive`;
      lines = [];
      for (const word of text.split(' ')) {
        const last = lines[lines.length - 1];
        if (last && ctx.measureText(`${last} ${word}`).width <= w - 76) lines[lines.length - 1] = `${last} ${word}`;
        else lines.push(word);
      }
    } while (size > 26 && lines.length * size * 1.25 > h - 190);
    lines.forEach((l, i) => ctx.fillText(l, 38, 185 + i * size * 1.25));
    const map = new THREE.CanvasTexture(cv);
    map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8;
    return new THREE.MeshLambertMaterial({ map });
  }
}
