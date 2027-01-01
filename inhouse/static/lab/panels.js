// The 3D view's panels: drag them anywhere, resize the map. Places are kept as parts of the view, so they still fit when the window changes.
const START = 5; // dots a mouse has to move before it counts as a drag

/** list: { name: element }. kept: saved places, changed in place. save() stores them. map: the panel with a corner to resize. */
export function movable(box, list, kept, save, map) {
  const grown = el => parseFloat(getComputedStyle(el).zoom) || 1; // on big screens the panels are drawn larger, and offsets inside them count in that larger pixel
  const set = el => { const at = kept[el.dataset.panel] || [0, 0]; return [at[0] * box.clientWidth, at[1] * box.clientHeight]; };
  /** Puts a panel in its place, and back inside the view if it would stick out. */
  const place = (el, [x, y] = set(el)) => {
    const k = grown(el); el.style.translate = `${x / k}px ${y / k}px`; if (!el.offsetParent) return [x, y];
    const b = box.getBoundingClientRect(), r = el.getBoundingClientRect(), fix = (lo, hi, a, z) => a < lo || z - a > hi - lo ? lo - a : z > hi ? hi - z : 0;
    const dx = fix(b.left, b.right, r.left, r.right), dy = fix(b.top, b.bottom, r.top, r.bottom); if (dx || dy) { x += dx; y += dy; el.style.translate = `${x / k}px ${y / k}px`; } return [x, y];
  };
  const size = w => { const most = Math.max(90, Math.min(box.clientWidth * .6, box.clientHeight * .7 * 132 / 162) / grown(map)); w = Math.max(90, Math.min(most, w)); map.style.width = `${w}px`; box.style.setProperty('--mapw', `${w}px`); map.style.height = `${w * 162 / 132}px`; return w; };
  const all = () => { size(kept.map_size || 132); for (const el of Object.values(list)) place(el); };
  const keep = (el, [x, y]) => { kept[el.dataset.panel] = [x / box.clientWidth, y / box.clientHeight]; save(); };

  for (const [name, el] of Object.entries(list)) {
    el.dataset.panel = name; el.classList.add('movable'); let from = null, moved = false;
    el.addEventListener('pointerdown', e => {
      if (e.button || e.target.closest('input, select, .grip') || el.classList.contains('vwin') && (!e.target.closest('.wh') || e.target.closest('button'))) return; // windows are dragged by their title, so what's in them can scroll
      moved = false; from = { x: e.clientX, y: e.clientY, at: (el.style.translate || '0 0').split(' ').map(v => parseFloat(v) * grown(el)), id: e.pointerId }; if (from.at.length < 2) from.at.push(0);
      addEventListener('pointermove', move); addEventListener('pointerup', end); addEventListener('pointercancel', end); // on the window, so a quick drag can't slip off a small panel
    });
    const move = e => {
      if (!from || e.pointerId !== from.id) return; const dx = e.clientX - from.x, dy = e.clientY - from.y;
      if (!moved) { if (Math.hypot(dx, dy) < START) return; moved = true; el.classList.add('moving'); }
      from.now = place(el, [from.at[0] + dx, from.at[1] + dy]);
    };
    const end = e => { if (from && e.pointerId !== from.id) return; for (const k of ['pointerup', 'pointercancel']) removeEventListener(k, end); removeEventListener('pointermove', move); if (moved && from?.now) keep(el, from.now); from = null; el.classList.remove('moving'); };
    el.addEventListener('click', e => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true); // letting go of a player's row shouldn't also follow them
  }

  const grip = document.createElement('i'); grip.className = 'grip'; grip.dataset.tip = 'Drag to resize'; map.append(grip); let was = null;
  grip.addEventListener('pointerdown', e => { if (e.button) return; e.preventDefault(); e.stopPropagation(); grip.setPointerCapture(e.pointerId); const r = map.getBoundingClientRect(); was = { x: e.clientX, y: e.clientY, w: r.width, h: r.height }; });
  grip.addEventListener('pointermove', e => { if (!was) return; kept.map_size = size((was.w + Math.max(was.x - e.clientX, (was.y - e.clientY) * 132 / 162)) / grown(map)); place(map); }); // it grows up and to the left, away from its corner
  const done = () => { if (was) { was = null; save(); } }; grip.addEventListener('pointerup', done); grip.addEventListener('pointercancel', done);

  const ro = new ResizeObserver(all); ro.observe(box); for (const el of Object.values(list)) ro.observe(el); all();
  return { all, size: w => { kept.map_size = size(w); place(map); save(); }, reset() { for (const k of Object.keys(kept)) delete kept[k]; save(); all(); }, stop: () => ro.disconnect() };
}
