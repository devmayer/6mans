// The cards on the live screen. A ready-made layout is columns that fill the window. Once you change something, every card has its
// own place and size: it can be resized by itself, and the others make room. Each window shape keeps its own layout, on this computer.
import { esc } from './util.js';

const KEY = 'live-layout', read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const copy = x => JSON.parse(JSON.stringify(x));

/** deck(box, names, needs): box holds elements with data-c, names says what to call each, needs how much room each wants, [width, height] in letters. presets: { name: [columns] }, a column is [width, [card, height], ...]. */
const GRID = 96; // steps across the window, and down it
export const MOST = 7, LEAST = .6; // columns, and how small a card's text may get before the card stops shrinking
export function deck(box, names, needs, changed) {
  let shape = '', presets = {}, L = null, editing = false, drag = null, tall = 0, past = [], next = [], last = '';
  const el = k => box.querySelector(`:scope > [data-c="${k}"]`), there = k => !!el(k) && !el(k).hidden;
  const save = () => { const all = read(); if (L.name) delete all[shape]; else all[shape] = { cols: L.cols, free: L.free }; if (L.name && L.name !== Object.keys(presets)[0]) all[shape] = { name: L.name }; all.text = L.text; try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* not kept */ } const now = state(); if (editing && now !== last) { past.push(last); next = []; last = now; } };
  // Undo: every change that is kept goes on a list, as the whole layout before it.
  const state = () => JSON.stringify(L);
  function step(from, to) { if (!from.length) return; to.push(last); last = from.pop(); L = JSON.parse(last); done(); }
  const use = name => ({ name, cols: presets[name].map(([w, ...cards]) => ({ w, cards: cards.map(c => [...c]) })) });
  const live = () => L.cols.map(c => ({ c, cards: c.cards.filter(x => there(x[0])) })).filter(x => x.cards.length);

  /** Shares `room` out by weight, but nobody gets less than they need. When there isn't room for that, everyone gives up the same part. */
  function divide(weights, least, room) {
    const need = least.reduce((a, b) => a + b, 0); if (need >= room) return least.map(x => x * room / need);
    const out = weights.map(() => 0), stuck = new Set();
    for (;;) {
      const free = weights.map((_, i) => i).filter(i => !stuck.has(i)), left = room - [...stuck].reduce((a, i) => a + least[i], 0), W = free.reduce((a, i) => a + weights[i], 0) || 1;
      const short = free.filter(i => left * weights[i] / W < least[i] - .01);
      if (!short.length) { free.forEach(i => { out[i] = left * weights[i] / W; }); stuck.forEach(i => { out[i] = least[i]; }); return out; }
      short.forEach(i => stuck.add(i));
    }
  }
  const sizes = () => { const em = parseFloat(getComputedStyle(box).fontSize), gap = parseFloat(getComputedStyle(box).paddingLeft) || 0; return [em, gap, box.clientWidth / GRID, box.clientHeight / GRID]; }, want = k => needs[k] || [16, 9];
  /** Where the columns of a ready-made layout put every card. */
  function columns() {
    const em = parseFloat(getComputedStyle(box).fontSize), gap = parseFloat(getComputedStyle(box).paddingLeft) || 0, cols = live(), used = [];
    const ws = divide(cols.map(x => x.c.w), cols.map(x => Math.max(8, ...x.cards.map(y => want(y[0])[0])) * em * LEAST + gap), box.clientWidth);
    const lows = cols.map(x => x.cards.map(y => want(y[0])[1] * em * LEAST + gap)); tall = Math.max(box.clientHeight, ...lows.map(l => l.reduce((a, b) => a + b, 0))); box.classList.toggle('tall', tall > box.clientHeight + 1);
    let left = 0;
    cols.forEach(({ cards }, n) => { const w = ws[n], hs = divide(cards.map(x => x[1]), lows[n], tall); let top = 0; cards.forEach((x, i) => { used.push([x[0], left, top, w, hs[i]]); top += hs[i]; }); left += w; });
    return used;
  }
  /** The same places as steps of the grid, so each card can go its own way from there. */
  function loosen() {
    const [, , ux, uy] = sizes(), free = {}; for (const [k, x, y, w, h] of columns()) { const a = Math.round(x / ux), b = Math.round(y / uy); free[k] = [a, b, Math.round((x + w) / ux) - a, Math.round((y + h) / uy) - b]; }
    for (const [k] of L.cols.flatMap(c => c.cards)) free[k] ||= [0, 9999, 32, 28]; // can't show right now
    L.free = free;
  }
  const meet = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
  /** Nothing overlaps and nothing floats: every card moves up as far as it can. `k`, the one being moved, goes first; `way` is where it's going. */
  function tidy(free, k, way) {
    const order = Object.keys(free).filter(there), rank = i => i === k ? free[i][1] + (way > 0 ? free[i][3] : 0) : free[i][1] + free[i][3] / 2, out = {}, set = [];
    for (const i of order.sort((a, b) => rank(a) - rank(b) || (a === k ? -1 : b === k ? 1 : 0))) { const q = [...free[i]]; while (q[1] > 0 && !set.some(o => meet(o, [q[0], q[1] - 1, q[2], q[3]]))) q[1]--; for (let o; (o = set.find(o2 => meet(o2, q)));) q[1] = o[1] + o[3]; set.push(q); out[i] = q; }
    return { ...free, ...out };
  }
  function place() {
    if (!L || !box.clientWidth) return; box.style.setProperty('--text', L.text); if (editing && !L.free) loosen();
    const [em, gap, ux, uy] = sizes(), used = new Set(); let list;
    if (L.free) { const now = drag ? L.free : tidy(L.free); list = Object.entries(now).filter(([k]) => there(k)).map(([k, [x, y, w, h]]) => [k, x * ux, y * uy, w * ux, h * uy]); tall = Math.max(box.clientHeight, ...list.map(([, , y, , h]) => y + h)); } else list = columns();
    box.classList.toggle('tall', tall > box.clientHeight + 1);
    for (const [k, x, y, w, h] of list) { const [nw, nh] = want(k), f = Math.max(LEAST, Math.min(1, (w - gap) / (nw * em), (h - gap) / (nh * em))); used.add(k); el(k).style.cssText = `position:absolute;left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;width:${(w - gap).toFixed(1)}px;height:${(h - gap).toFixed(1)}px;font-size:${f.toFixed(3)}em`; }
    box.querySelectorAll(':scope > [data-c]').forEach(e => { if (!used.has(e.dataset.c)) e.style.cssText = 'display:none'; });
    box.querySelectorAll(':scope > [data-c] > .movecard').forEach(x => { if (!editing || !used.has(x.dataset.k)) x.remove(); });
    if (editing) for (const k of used) if (!el(k).querySelector(':scope > .movecard')) el(k).insertAdjacentHTML('beforeend', `<div class="movecard" data-k="${k}"><b>${esc(names[k])}</b><span>${[['left', '←'], ['up', '↑'], ['down', '↓'], ['right', '→']].map(([d, t]) => `<button type="button" data-go="${d}" aria-label="Move ${esc(names[k])} ${d}">${t}</button>`).join('')}<button type="button" data-go="hide">Hide</button></span>${['l', 'r', 'b', 'bl', 'br'].map(s => `<i class="edge ${s}" data-edge="${s}"></i>`).join('')}</div>`);
  }
  /** How many cards stand next to each other at the top. */
  const wide = () => L.free ? Object.entries(tidy(L.free)).filter(([k, q]) => there(k) && !q[1]).length : L.cols.length;
  const done = () => { save(); place(); changed(); };
  /** The arrows: swap places with the nearest card on that side. */
  function go(k, d) {
    const free = copy(tidy(L.free)), a = free[k], side = d === 'left' || d === 'right', [p, n] = side ? [1, 0] : [0, 1], up = d === 'left' || d === 'up'; L.name = '';
    if (d === 'hide') delete free[k];
    else {
      const near = Object.keys(free).filter(i => i !== k && there(i) && free[i][p] < a[p] + a[p + 2] && a[p] < free[i][p] + free[i][p + 2] && (up ? free[i][n] + free[i][n + 2] <= a[n] : free[i][n] >= a[n] + a[n + 2])).sort((i, j) => up ? free[j][n] + free[j][n + 2] - free[i][n] - free[i][n + 2] : free[i][n] - free[j][n])[0]; if (!near) return;
      const b = free[near], first = up ? b : a, then = up ? a : b, at = first[n]; then[n] = at; first[n] = at + then[n + 2]; if (side) { [a[1], b[1]] = [b[1], a[1]]; for (const q of [a, b]) q[0] = Math.max(0, Math.min(GRID - q[2], q[0])); }
    }
    L.free = tidy(free, d === 'hide' ? null : k); done(); box.querySelector(`[data-k="${k}"] [data-go="${d}"]`)?.focus();
  }
  box.addEventListener('click', e => { if (!editing) return; const b = e.target.closest('[data-go]'); e.stopPropagation(); if (b) go(b.closest('[data-k]').dataset.k, b.dataset.go); }, true);
  box.addEventListener('pointerdown', e => {
    const lay = editing && e.target.closest('.movecard'); if (!lay || e.target.closest('button') || e.button) return; e.preventDefault();
    const k = lay.dataset.k, edge = e.target.dataset.edge || '', from = copy(tidy(L.free)), a = from[k], [em, gap, ux, uy] = sizes(), [nw, nh] = want(k), x0 = e.clientX, y0 = e.clientY + box.scrollTop, clampTo = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const small = [Math.min(GRID, Math.ceil((Math.max(8, nw) * em * LEAST + gap) / ux)), Math.ceil((nh * em * LEAST + gap) / uy)], others = Object.keys(from).filter(i => i !== k && there(i)).map(i => from[i]), snap = (v, n) => { const line = [...others.flatMap(o => [o[n], o[n] + o[n + 2]]), GRID].find(y => Math.abs(y - v) < 1.5); return line ?? Math.round(v); }; // it catches when it lines up with another card
    const width = Math.min(small[0], a[2]), height = Math.min(small[1], a[3]); L.free = from; drag = k; place(); el(k).classList.add('lifted');
    const move = m => {
      const dx = (m.clientX - x0) / ux, dy = (m.clientY + box.scrollTop - y0) / uy, q = [...a];
      if (edge) { if (edge.includes('r')) q[2] = clampTo(snap(a[0] + a[2] + dx, 0), a[0] + width, GRID) - a[0]; if (edge.includes('l')) { q[0] = clampTo(snap(a[0] + dx, 0), 0, a[0] + a[2] - width); q[2] = a[0] + a[2] - q[0]; } if (edge.includes('b')) q[3] = Math.max(height, snap(a[1] + a[3] + dy, 1) - a[1]); }
      else { q[0] = clampTo(snap(a[0] + dx, 0), 0, GRID - a[2]); q[1] = Math.max(0, Math.round(a[1] + dy)); }
      const now = tidy({ ...from, [k]: q }, k, edge ? 0 : q[1] - a[1]); if (JSON.stringify(now) === JSON.stringify(L.free)) return; L.free = now; L.name = ''; place(); el(k).classList.add('lifted'); changed();
    };
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); box.querySelectorAll('.lifted').forEach(x => x.classList.remove('lifted')); drag = null; done(); }; addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', up);
  });
  addEventListener('keydown', e => { if (!editing || !box.isConnected || !(e.ctrlKey || e.metaKey) || e.target.matches?.('input, textarea')) return; const z = e.key.toLowerCase(); if (z === 'z' && !e.shiftKey) { e.preventDefault(); step(past, next); } else if (z === 'y' || z === 'z') { e.preventDefault(); step(next, past); } });

  return {
    /** shape: which saved layout to use. off: the cards go back to what the stylesheet says. */
    use(to, all) {
      if (!to) { if (L) box.querySelectorAll(':scope > [data-c]').forEach(e => { e.style.cssText = ''; }); L = null; shape = ''; return; }
      if (to !== shape) { shape = to; past = []; next = []; presets = all; const kept = read(), mine = kept[shape]; L = mine?.cols ? copy({ name: '', cols: mine.cols, free: mine.free }) : use(presets[mine?.name] ? mine.name : Object.keys(presets)[0]); L.text = +kept.text || 1; if (editing) loosen(); last = state(); }
      place();
    },
    edit(on) {
      editing = on; box.classList.toggle('editing', on); past = []; next = []; if (!L) return;
      if (on) { place(); last = state(); } else { if (L.name) delete L.free; place(); }
    },
    /** The bar above the cards while you edit. */
    tools(bar, end) {
      const shownCards = new Set(L.free ? Object.keys(L.free) : L.cols.flatMap(c => c.cards.map(x => x[0]))), gone = Object.keys(names).filter(k => there(k) && !shownCards.has(k));
      bar.innerHTML = `<b>Edit layout</b><span class="muted">Drag a card to move it. Drag its edges to resize it.</span><label>Layout <select data-t="preset">${Object.keys(presets).map(n => `<option${n === L.name ? ' selected' : ''}>${esc(n)}</option>`).join('')}${L.name ? '' : '<option selected value="">Your own</option>'}</select></label><label>Columns <select data-t="cols">${Array.from({ length: MOST }, (_, i) => i + 1).map(n => `<option${n === wide() ? ' selected' : ''}>${n}</option>`).join('')}</select></label><label>Text <select data-t="text">${[[.85, 'Small'], [1, 'Normal'], [1.15, 'Large'], [1.3, 'Larger']].map(([v, t]) => `<option value="${v}"${v === L.text ? ' selected' : ''}>${t}</option>`).join('')}</select></label>${gone.length ? `<select data-t="add" aria-label="Show a hidden card"><option value="">Show a card</option>${gone.map(k => `<option value="${k}">${esc(names[k])}</option>`).join('')}</select>` : ''}<span class="ends"><button type="button" data-t="undo" title="Ctrl+Z"${past.length ? '' : ' disabled'}>Undo</button><button type="button" data-t="redo" title="Ctrl+Y"${next.length ? '' : ' disabled'}>Redo</button><button type="button" class="main" data-end>Done</button></span>`;
      bar.onchange = e => {
        const t = e.target.dataset.t, v = e.target.value;
        if (t === 'preset' && v) { L = { ...use(v), text: L.text }; loosen(); }
        if (t === 'text') L.text = +v;
        if (t === 'add' && v) { const [em, gap, ux, uy] = sizes(), [nw, nh] = want(v); L.free = tidy({ ...tidy(L.free), [v]: [0, 9999, Math.min(GRID, Math.max(24, Math.ceil((nw * em * LEAST + gap) / ux))), Math.max(24, Math.ceil((nh * em * LEAST + gap) / uy))] }); L.name = ''; }
        if (t === 'cols') { // every column gets its fair share of the cards, and they all start the same size
          const n = +v, on = Object.keys(L.free).sort((x, y) => L.free[x][0] - L.free[y][0] || L.free[x][1] - L.free[y][1]); L.name = ''; L.cols = [{ w: 1, cards: on.map(k => [k, 1]) }]; while (L.cols.length > n) { const last = L.cols.pop(); last.cards.forEach(x => [...L.cols].sort((x2, y) => x2.cards.length - y.cards.length)[0].cards.push(x)); }
          while (L.cols.length < n) L.cols.push({ w: 1, cards: [] });
          const seen = c => c.cards.filter(x => there(x[0])); // cards that can't show right now don't count
          for (;;) { const by = [...L.cols].sort((x, y) => seen(x).length - seen(y).length), few = by[0], many = by.at(-1); if (seen(many).length - seen(few).length < 2) break; const x = seen(many).at(-1); many.cards.splice(many.cards.indexOf(x), 1); few.cards.push(x); }
          L.cols.forEach(c => { c.w = 1; c.cards.forEach(x => { x[1] = 1; }); }); L.cols = L.cols.filter(c => c.cards.length); loosen();
        }
        done();
      };
      bar.onclick = e => { const t = e.target.closest('button')?.dataset.t; if (t === 'undo') step(past, next); if (t === 'redo') step(next, past); if (t) bar.querySelector(`[data-t=${t}]:not(:disabled)`)?.focus(); if (e.target.closest('[data-end]')) end(); };
    },
    editing: () => editing, dragging: () => !!drag,
  };
}
