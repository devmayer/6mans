// The cards on the live screen, in columns you can rearrange. Each window shape keeps its own layout, on this computer.
import { esc } from './util.js';

const KEY = 'live-layout', read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const copy = x => JSON.parse(JSON.stringify(x));

/** deck(box, names, needs): box holds elements with data-c, names says what to call each, needs how much room each wants, [width, height] in letters. presets: { name: [columns] }, a column is [width, [card, height], ...]. */
export const MOST = 7, LEAST = .6; // columns, and how small a card's text may get before the card stops shrinking
export function deck(box, names, needs, changed) {
  let shape = '', presets = {}, L = null, editing = false, drag = null, G = [], tall = 0;
  const el = k => box.querySelector(`:scope > [data-c="${k}"]`), there = k => !!el(k) && !el(k).hidden;
  const save = () => { const all = read(); if (L.name) delete all[shape]; else all[shape] = { cols: L.cols }; if (L.name && L.name !== Object.keys(presets)[0]) all[shape] = { name: L.name }; all.text = L.text; try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* not kept */ } };
  const use = name => ({ name, cols: presets[name].map(([w, ...cards]) => ({ w, cards: cards.map(c => [...c]) })) });
  const live = () => L.cols.map(c => ({ c, cards: c.cards.filter(x => there(x[0])) })).filter(x => x.cards.length || editing);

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
  function place() {
    if (!L || !box.clientWidth) return; box.style.setProperty('--text', L.text); box.querySelectorAll(':scope > :is(.grab, .slot)').forEach(x => x.remove());
    const em = parseFloat(getComputedStyle(box).fontSize), gap = parseFloat(getComputedStyle(box).paddingLeft) || 0, cols = live(), used = new Set(), want = k => needs[k] || [16, 9];
    const ws = divide(cols.map(x => x.c.w), cols.map(x => Math.max(8, ...x.cards.map(y => want(y[0])[0])) * em * LEAST + gap), box.clientWidth);
    const lows = cols.map(x => x.cards.map(y => want(y[0])[1] * em * LEAST + gap)); tall = Math.max(box.clientHeight, ...lows.map(l => l.reduce((a, b) => a + b, 0))); box.classList.toggle('tall', tall > box.clientHeight + 1);
    let left = 0;
    G = cols.map(({ c, cards }, n) => {
      const w = ws[n], hs = divide(cards.map(x => x[1]), lows[n], tall), col = { c, left, w, cards: [] }; let top = 0;
      cards.forEach((x, i) => {
        const h = hs[i], e = el(x[0]), [nw, nh] = want(x[0]), f = Math.max(LEAST, Math.min(1, (w - gap) / (nw * em), (h - gap) / (nh * em))); used.add(x[0]);
        e.style.cssText = `position:absolute;left:${left.toFixed(1)}px;top:${top.toFixed(1)}px;width:${(w - gap).toFixed(1)}px;height:${(h - gap).toFixed(1)}px;font-size:${f.toFixed(3)}em`; col.cards.push({ x, top, h }); top += h;
      });
      left += w; return col;
    });
    if (editing) G.forEach((g, n) => {
      if (!g.cards.length) { const s = document.createElement('div'); s.className = 'slot'; s.textContent = 'Drop a card here'; s.style.cssText = `left:${g.left}px;top:0;width:${g.w - gap}px;height:${tall - gap}px`; box.append(s); }
      g.cards.slice(1).forEach((y, i) => grab('row', `left:${g.left}px;top:${y.top - gap}px;width:${g.w - gap}px`, n, i));
      if (n) grab('col', `left:${g.left - gap}px;top:0;height:${tall - gap}px`, n - 1);
    });
    box.querySelectorAll(':scope > [data-c]').forEach(e => { if (!used.has(e.dataset.c)) e.style.cssText = 'display:none'; });
    box.querySelectorAll(':scope > [data-c] > .movecard').forEach(x => x.remove());
    if (editing) for (const k of used) el(k).insertAdjacentHTML('beforeend', `<div class="movecard" data-k="${k}"><b>${esc(names[k])}</b><span>${[['left', '←'], ['up', '↑'], ['down', '↓'], ['right', '→']].map(([d, t]) => `<button type="button" data-go="${d}" aria-label="Move ${esc(names[k])} ${d}">${t}</button>`).join('')}<button type="button" data-go="hide">Hide</button></span></div>`);
  }
  /** What's on the screen becomes what's kept, so a drag starts from what you see. */
  function settle() { G.forEach(g => { g.c.w = g.w; const was = g.cards.reduce((a, y) => a + y.x[1], 0) || 1, now = g.cards.reduce((a, y) => a + y.h, 0); g.c.cards.forEach(x => { if (!there(x[0])) x[1] *= now / was; }); g.cards.forEach(y => { y.x[1] = y.h; }); }); L.cols.forEach(c => { if (!G.some(g => g.c === c)) c.w = box.clientWidth / L.cols.length; }); }
  /** The bars between cards: drag one to give a card more room. It catches when it lines up with a neighbour. */
  function grab(kind, css, n, i) {
    const g = document.createElement('div'); g.className = `grab ${kind}`; g.style.cssText = css; box.append(g);
    g.onpointerdown = e => {
      e.preventDefault(); e.stopPropagation(); settle(); const row = kind === 'row', a = row ? G[n].cards[i].x : G[n].c, b = row ? G[n].cards[i + 1].x : G[n + 1].c, f = row ? 1 : 'w', both = a[f] + b[f], was = a[f], start = row ? e.clientY : e.clientX, from = row ? G[n].cards[i].top : G[n].left;
      const lines = row ? G.flatMap((g, k) => k === n ? [] : g.cards.slice(1).map(y => y.top)) : [from + both / 2, ...G.map((_, k) => box.clientWidth * k / G.length)];
      const move = m => { let v = was + (row ? m.clientY : m.clientX) - start; const near = lines.find(y => Math.abs(y - from - v) < 12); if (near != null) v = near - from; v = Math.max(20, Math.min(both - 20, v)); a[f] = v; b[f] = both - v; L.name = ''; place(); changed(); };
      const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); settle(); save(); }; addEventListener('pointermove', move); addEventListener('pointerup', up);
    };
  }
  const where = k => { for (const [c, col] of L.cols.entries()) { const i = col.cards.findIndex(x => x[0] === k); if (i >= 0) return [c, i]; } return null; };
  function put(k, c, i) { const [fc, fi] = where(k), [x] = L.cols[fc].cards.splice(fi, 1); const to = L.cols[c]; x[1] = to.cards.length ? to.cards.reduce((a, y) => a + y[1], 0) / to.cards.length : 1; to.cards.splice(Math.max(0, Math.min(i, to.cards.length)), 0, x); L.name = ''; }
  const done = () => { save(); place(); changed(); };
  function go(k, d) {
    const [c, i] = where(k);
    if (d === 'hide') { L.cols[c].cards.splice(i, 1); L.name = ''; }
    else if (d === 'up' || d === 'down') { const j = i + (d === 'up' ? -1 : 1), cards = L.cols[c].cards; if (j < 0 || j >= cards.length) return; [cards[i], cards[j]] = [cards[j], cards[i]]; L.name = ''; }
    else { const j = c + (d === 'left' ? -1 : 1); if (j < 0 || j >= L.cols.length) return; put(k, j, i); }
    done(); box.querySelector(`[data-k="${k}"] [data-go="${d}"]`)?.focus();
  }
  box.addEventListener('click', e => { if (!editing) return; const b = e.target.closest('[data-go]'); e.stopPropagation(); if (b) go(b.closest('[data-k]').dataset.k, b.dataset.go); }, true);
  box.addEventListener('pointerdown', e => {
    const lay = editing && e.target.closest('.movecard'); if (!lay || e.target.closest('button') || e.button) return; e.preventDefault();
    const k = lay.dataset.k; drag = k; el(k).classList.add('lifted');
    const move = m => {
      const r = box.getBoundingClientRect(), px = m.clientX - r.left, py = m.clientY - r.top + box.scrollTop, g = G.findLast(x => px >= x.left) || G[0], c = L.cols.indexOf(g.c), others = g.cards.filter(y => y.x[0] !== k).map(y => y.x); let i = 0;
      for (const y of g.cards) if (y.x[0] !== k && py > y.top + y.h / 2) i++;
      const before = others[i]?.[0], now = where(k), to = before ? L.cols[c].cards.filter(y => y[0] !== k).findIndex(y => y[0] === before) : 99, same = now[0] === c && Math.min(to, L.cols[c].cards.length - 1) === now[1];
      if (!same) { if (now[0] === c) { const [x2] = L.cols[c].cards.splice(now[1], 1); L.cols[c].cards.splice(Math.min(to, L.cols[c].cards.length), 0, x2); L.name = ''; } else put(k, c, to); place(); el(k).classList.add('lifted'); changed(); }
    };
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); box.querySelectorAll('.lifted').forEach(x => x.classList.remove('lifted')); drag = null; done(); }; addEventListener('pointermove', move); addEventListener('pointerup', up);
  });

  return {
    /** shape: which saved layout to use. off: the cards go back to what the stylesheet says. */
    use(next, all) {
      if (!next) { if (L) box.querySelectorAll(':scope > [data-c]').forEach(e => { e.style.cssText = ''; }); L = null; shape = ''; return; }
      if (next !== shape) { shape = next; presets = all; const kept = read(), mine = kept[shape]; L = mine?.cols ? copy({ name: '', cols: mine.cols }) : use(presets[mine?.name] ? mine.name : Object.keys(presets)[0]); L.text = +kept.text || 1; }
      place();
    },
    edit(on) { editing = on; if (!on && L && L.cols.some(c => !c.cards.length)) { L.cols = L.cols.filter(c => c.cards.length); save(); } box.classList.toggle('editing', on); place(); },
    /** The bar above the cards while you edit. */
    tools(bar, end) {
      const shownCards = new Set(L.cols.flatMap(c => c.cards.map(x => x[0]))), gone = Object.keys(names).filter(k => there(k) && !shownCards.has(k));
      bar.innerHTML = `<b>Edit layout</b><span class="muted">Drag a card to move it. Drag the gap between two cards to resize them.</span><label>Layout <select data-t="preset">${Object.keys(presets).map(n => `<option${n === L.name ? ' selected' : ''}>${esc(n)}</option>`).join('')}${L.name ? '' : '<option selected value="">Your own</option>'}</select></label><label>Columns <select data-t="cols">${Array.from({ length: MOST }, (_, i) => i + 1).map(n => `<option${n === L.cols.length ? ' selected' : ''}>${n}</option>`).join('')}</select></label><label>Text <select data-t="text">${[[.85, 'Small'], [1, 'Normal'], [1.15, 'Large'], [1.3, 'Larger']].map(([v, t]) => `<option value="${v}"${v === L.text ? ' selected' : ''}>${t}</option>`).join('')}</select></label>${gone.length ? `<select data-t="add" aria-label="Show a hidden card"><option value="">Show a card</option>${gone.map(k => `<option value="${k}">${esc(names[k])}</option>`).join('')}</select>` : ''}<button type="button" class="main" data-end>Done</button>`;
      bar.onchange = e => {
        const t = e.target.dataset.t, v = e.target.value;
        if (t === 'preset' && v) L = { ...use(v), text: L.text };
        if (t === 'text') L.text = +v;
        if (t === 'add' && v) { const col = [...L.cols].sort((x, y) => x.cards.length - y.cards.length)[0]; col.cards.push([v, col.cards.length ? col.cards.reduce((s, y) => s + y[1], 0) / col.cards.length : 1]); L.name = ''; }
        if (t === 'cols') { // every column gets its fair share of the cards, and they all start the same size
          const n = +v; L.name = ''; while (L.cols.length > n) { const last = L.cols.pop(); last.cards.forEach(x => [...L.cols].sort((x2, y) => x2.cards.length - y.cards.length)[0].cards.push(x)); }
          while (L.cols.length < n) L.cols.push({ w: 1, cards: [] });
          const seen = c => c.cards.filter(x => there(x[0])); // cards that can't show right now don't count
          for (;;) { const by = [...L.cols].sort((x, y) => seen(x).length - seen(y).length), few = by[0], many = by.at(-1); if (seen(many).length - seen(few).length < 2) break; const x = seen(many).at(-1); many.cards.splice(many.cards.indexOf(x), 1); few.cards.push(x); }
          L.cols.forEach(c => { c.w = 1; c.cards.forEach(x => { x[1] = 1; }); });
        }
        done();
      };
      bar.onclick = e => { if (e.target.closest('[data-end]')) end(); };
    },
    editing: () => editing, dragging: () => !!drag,
  };
}
