// album.js — the photographs you have taken. Kept in the browser (IndexedDB)
// between visits, and only downloaded if you ask for one.
const DB = 'liminal-hospital-album', STORE = 'prints';

const done = req => new Promise((ok, no) => { req.onsuccess = () => ok(req.result); req.onerror = () => no(req.error); });

export class Album {
  // keep: store prints between visits. onClose(resume): resume is true when the
  // player asked to go straight back to walking.
  constructor({ keep, onClose, onCount }) {
    this.prints = [];            // {id, name, caption, blob, writing?, strange?}, oldest first
    this.onClose = onClose; this.onCount = onCount;
    this.index = -1;             // which print is enlarged, -1 for the grid
    this.urls = new Map();
    this.root = document.getElementById('album');
    this.grid = this.root.querySelector('.grid');
    this.view = this.root.querySelector('.view');
    this.big = this.view.querySelector('img');
    this.words = this.view.querySelector('.words');
    this.root.addEventListener('click', e => {
      const act = e.target.closest('[data-act]')?.dataset.act;
      if (act === 'close') this.close(true);
      else if (act === 'back') this.show(-1);
      else if (act === 'prev') this.step(-1);
      else if (act === 'next') this.step(1);
      else if (act === 'save') this.download();
    });
    this.ready = keep ? this._load() : Promise.resolve();
  }
  get isOpen() { return !this.root.hidden; }

  async _load() {
    try {
      const open = indexedDB.open(DB, 1);
      open.onupgradeneeded = () => open.result.createObjectStore(STORE, { keyPath: 'id' });
      this.db = await done(open);
      const old = await done(this.db.transaction(STORE).objectStore(STORE).getAll());
      this.prints = [...old, ...this.prints];
    } catch { this.db = null; /* storage blocked: the album lasts for this visit */ }
    this._changed();
  }
  _changed() {
    this.onCount(this.prints.length);
    if (this.isOpen) this._render();
  }

  // extra: writing — what the notes in it say; strange — you didn't take it
  async add(blob, name, caption, extra = {}) {
    const print = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, name, caption, blob, ...extra };
    this.prints.push(print);
    this._changed();
    await this.ready;
    if (!this.db) return;
    try { await done(this.db.transaction(STORE, 'readwrite').objectStore(STORE).put(print)); }
    catch { /* storage full: still in the album until the page closes */ }
  }

  _url(p) {
    if (!this.urls.has(p.id)) this.urls.set(p.id, URL.createObjectURL(p.blob));
    return this.urls.get(p.id);
  }

  open() {
    this.root.hidden = false;
    this._render(); this.show(-1);
    this.root.querySelector('[data-act=close]').focus();
  }
  close(resume) {
    this.root.hidden = true;
    document.activeElement?.blur();
    this.grid.replaceChildren(); this.big.removeAttribute('src');
    for (const u of this.urls.values()) URL.revokeObjectURL(u);
    this.urls.clear();
    this.onClose(resume);
  }

  _render() {
    this.root.querySelector('.none').hidden = this.prints.length > 0;
    this.grid.replaceChildren(...this.prints.map((p, i) => {
      const b = document.createElement('button'), im = document.createElement('img');
      b.type = 'button';
      im.src = this._url(p); im.alt = `Photograph, ${p.caption}`;
      b.append(im); b.addEventListener('click', () => this.show(i));
      return b;
    }).reverse());                // newest first
  }
  show(i) {
    const was = this.index;
    this.index = i;
    this.view.hidden = i < 0; this.grid.hidden = i >= 0;
    const n = this.prints.length;
    if (i >= 0) {
      const p = this.prints[i];
      this.big.src = this._url(p); this.big.alt = `Photograph, ${p.caption}`;
      this.words.textContent = p.writing || (p.strange ? 'You didn’t take this one.' : '');
      this.words.hidden = !this.words.textContent;
      this.view.querySelector('[data-act=next]').disabled = i === 0;
      this.view.querySelector('[data-act=prev]').disabled = i === n - 1;
      if (was < 0) this.view.querySelector('[data-act=back]').focus();
    } else if (was >= 0) this.grid.children[n - 1 - was]?.focus();
  }
  // 1 moves on through the grid, which runs from newest to oldest
  step(d) {
    const i = this.index - d;
    if (this.index >= 0 && i >= 0 && i < this.prints.length) this.show(i);
  }
  download() {
    const p = this.prints[this.index];
    if (!p) return;
    const a = document.createElement('a');
    a.href = this._url(p); a.download = p.name;
    a.click();
  }

  // true if the album used the key
  key(e) {
    if (!this.isOpen) return false;
    if (e.code === 'KeyO') this.close(true);
    else if (e.code === 'Escape') { if (this.index >= 0) this.show(-1); else this.close(false); }
    else if (e.code === 'ArrowLeft') this.step(-1);
    else if (e.code === 'ArrowRight') this.step(1);
    else return false;
    return true;
  }
}
