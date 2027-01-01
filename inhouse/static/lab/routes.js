// Boost routes: which pads you link together, as a map with a table.
import { esc } from './util.js';
import { field, outline, viewBox } from './replay.js';
import { goalLines } from './shots.js';

/** Where a pad is, in words. You attack towards positive y, and positive x is then on your left. */
const place = ([x, y, big]) => {
  const side = x > 1000 ? 'left' : x < -1000 ? 'right' : '', zone = y < -3500 ? 'by your goal' : y < -1100 ? 'your half' : y <= 1100 ? 'midfield' : y <= 3500 ? 'their half' : 'by their goal';
  if (big) return Math.abs(y) < 1100 ? `Big boost, ${side} side` : `Big boost, ${y < 0 ? 'your' : 'their'} ${side} corner`;
  return `${zone[0].toUpperCase()}${zone.slice(1)}${side ? `, ${side}` : Math.abs(x) < 300 ? ', middle' : x > 0 ? ', left of middle' : ', right of middle'}`;
};
const legsOf = gs => {
  const legs = new Map(), pads = new Map();
  for (const g of gs) {
    const m = g.team ? -1 : 1, pt = s => { const [x, y, b] = s.split(',').map(Number); return [x * m || 0, y * m || 0, b]; };
    for (const [leg, n] of Object.entries(g.routes || {})) {
      const [a, b] = leg.split('>').map(pt), there = String(a) < String(b), key = there ? `${a}>${b}` : `${b}>${a}`, o = legs.get(key) || { a: there ? a : b, b: there ? b : a, go: 0, back: 0 };
      o[there ? 'go' : 'back'] += n; legs.set(key, o);
      for (const p of [a, b]) { const q = pads.get(String(p)) || { p, n: 0 }; q.n += n; pads.set(String(p), q); }
    }
  }
  return { legs: [...legs.values()].map(l => ({ ...l, n: l.go + l.back, big: l.a[2] || l.b[2] })).sort((x, y) => y.n - x.n), pads };
};

/** gs: the games shown. all: every game, to know where the other pads are. shots.js does the picking out. */
export function routeMap(gs, all) {
  const { legs, pads } = legsOf(gs), known = legsOf(all).pads, f = field(false); if (!legs.length) return '<p class="muted">No boost routes recorded.</p>';
  const total = legs.reduce((a, l) => a + l.n, 0), games = gs.filter(g => Object.keys(g.routes || {}).length).length, list = legs.slice(0, 30).map((l, i) => { const [from, to] = l.go >= l.back ? [l.a, l.b] : [l.b, l.a]; return { ...l, from, to, i: i + 1, main: Math.max(l.go, l.back) }; }), top = list[0].n;
  const skip = [...known.values()].filter(({ p }) => !pads.has(String(p))), part = t => Math.round(100 * legs.reduce((a, l) => a + (t(l) ? l.n : 0), 0) / total), fact = (n, v) => `<div><dt>${n}</dt><dd>${v}</dd></div>`;
  const avg = `<b>${total} trips from pad to pad</b><dl>${fact('Per game', (total / games).toFixed(1))}${fact('Small pads only', `${part(l => !l.big)}%`)}${fact('In your own half', `${part(l => l.a[1] < 0 && l.b[1] < 0)}%`)}${fact('Pads never used', skip.length)}</dl>`;
  const ink = l => l.big ? 'var(--gold, #e0a82e)' : 'var(--blue)', wide = l => Math.round(30 + 130 * l.n / top);
  const line = l => { const [a, b] = [l.from, l.to], x = (a[1] + b[1]) / 2 + (b[0] - a[0]) * .1, y = -(a[0] + b[0]) / 2 + (b[1] - a[1]) * .1, d = `M${a[1]} ${-a[0]}Q${Math.round(x)} ${Math.round(y)} ${b[1]} ${-b[0]}`;
    return `<g class="sm rline" data-n="${l.i}" data-g="${l.big ? 'big' : 'small'}" style="--c:${ink(l)}" data-tip="${l.i}. ${place(a)}\nto ${place(b).replace(/^./, c => c.toLowerCase())}\n${l.n} time${l.n === 1 ? '' : 's'}${l.main < l.n ? `, ${l.n - l.main} the other way` : ''}"><path class="hit" d="${d}"/><path class="way" style="stroke-width:${wide(l)}" d="${d}"/><path class="flow" d="${d}"/></g>`; };
  const pad = ({ p, n }) => `<circle class="rpad${n ? '' : ' off'}" cx="${p[1]}" cy="${-p[0]}" r="${p[2] ? 170 : 90}" data-tip="${place(p)}\n${n ? 'Part of ' + n + ' trips' : 'Not part of any trip in these games'}"/>`;
  const row = l => `<tr data-n="${l.i}" data-g="${l.big ? 'big' : 'small'}" data-facts="${esc(`<b>${place(l.from)} to ${place(l.to).replace(/^./, c => c.toLowerCase())}</b><dl>${fact('Times', l.n)}${fact('Per game', (l.n / games).toFixed(1))}${fact('Of all your trips', `${Math.round(100 * l.n / total)}%`)}${fact('The other way', l.n - l.main)}</dl>`)}"><td data-v="${l.i}"><button class="num" aria-pressed="false" aria-label="Pick out route ${l.i}">${l.i}</button></td><td class="l"><span class="res" style="--c:${ink(l)}"><i></i>${place(l.from)}</span></td><td class="l">${place(l.to)}</td><td data-v="${l.n}"><span class="pcbar"><i><u style="width:${Math.round(100 * l.n / top)}%;background:${ink(l)}"></u></i>${l.n}</span></td></tr>`;
  const count = k => list.filter(l => !!l.big === k).length;
  return `<div class="shotlab routelab"><div class="labbar"><div class="lay">${[[false, 'small', 'Small pads only', 'var(--blue)'], [true, 'big', 'To or from a big boost', 'var(--gold, #e0a82e)']].filter(([k]) => count(k)).map(([k, g, t, c]) => `<button class="tog" data-grp="${g}" aria-pressed="true" style="--c:${c}"><i></i>${t} <b>${count(k)}</b></button>`).join('')}</div></div>
    <div class="cols2"><div class="labmap"><svg class="shots" viewBox="${viewBox(f)}" role="img" aria-label="Your boost routes. The table lists each one."><g class="faint">${outline(f)}</g>${goalLines(f)}${[...list].reverse().map(line).join('')}${skip.map(({ p }) => pad({ p, n: 0 })).join('')}${[...pads.values()].map(pad).join('')}</svg>
    <div class="facts" data-avg="${esc(avg)}" aria-live="polite">${avg}</div><p class="muted">Your goal is on the left. Thicker means more often. Dashed pads are ones you never used. Pick a route to see which way you drive it.</p></div>
    <div class="scroll shotrows"><table><thead><tr><th>#</th><th class="l">From</th><th class="l">To</th><th>Times</th></tr></thead><tbody>${list.map(row).join('')}</tbody></table></div></div>${legs.length > list.length ? `<p class="muted">The ${list.length} you drive most, out of ${legs.length}.</p>` : ''}</div>`;
}
