// Which team had the edge, and when: one line for the whole match, with the goals on it.
import { esc, clock } from './util.js';

const KINDS = {
  boost: { more: 'more boost', gap: v => `${Math.round(v)} more boost each`, top: 60, least: 3 },
  speed: { more: 'more speed', gap: v => `${Math.round(v)} km/h faster`, top: 45, least: 2 },
  back: { more: 'more players behind the ball', gap: v => `${v.toFixed(1)} more behind the ball`, top: 0, least: .15 },
};

/** Draws into box. Clicking a point has data-exact, which the match page already knows how to play. */
export function edge(box, kind, r, fr, ps, me) {
  const K = KINDS[kind], mine = ps.find(p => p.id === me), up = mine ? mine.team : 0, name = t => mine ? (t === up ? 'Your team' : 'Their team') : t ? 'Orange' : 'Blue', D = fr.data, S = fr.stride;
  const cars = ps.map(p => [p.team, 3 + 8 * fr.players.indexOf(p.id)]).filter(c => c[1] >= 3), STEP = 1000, len = fr.play[fr.n - 1], N = Math.max(2, Math.ceil(len / STEP)), sum = new Float64Array(N), had = new Uint32Array(N), real = new Float64Array(N).fill(-1), size = Math.max(...[0, 1].map(t => ps.filter(p => p.team === t).length));
  for (let i = 0; i < fr.n; i++) {
    if (!fr.live[i]) continue; const a = i * S, tot = [0, 0], n = [0, 0], next = (i + 1) * S, dt = i + 1 < fr.n ? (fr.t[i + 1] - fr.t[i]) / 1000 : 0;
    for (const [t, o] of cars) { const c = a + o; if (D[c] === -32768) continue;
      if (kind === 'boost') { tot[t] += (D[c + 7] & 255) / 2.55; n[t]++; }
      else if (kind === 'back') { if (D[a] === -32768) continue; const way = t ? -1 : 1; tot[t] += D[c + 1] * way < D[a + 1] * way ? 1 : 0; n[t]++; }
      else if (dt > 0 && dt < .2 && D[next + o] !== -32768) { const v = Math.hypot(D[next + o] - D[c], D[next + o + 1] - D[c + 1], D[next + o + 2] - D[c + 2]) / dt; if (v < 3000) { tot[t] += v * .036; n[t]++; } } }
    if (!n[0] || !n[1]) continue; const b = Math.min(N - 1, Math.floor(fr.play[i] / STEP)), side = t => kind === 'back' ? tot[t] : tot[t] / n[t];
    sum[b] += side(up) - side(1 - up); had[b]++; if (real[b] < 0) real[b] = fr.t[i] / 1000;
  }
  const raw = Array.from(sum, (v, i) => had[i] ? v / had[i] : null), gap = raw.map((_, i) => { const w = raw.slice(Math.max(0, i - 2), i + 3).filter(v => v != null); return w.length ? w.reduce((a, b) => a + b, 0) / w.length : 0; }), top = K.top || size, seen = raw.filter(v => v != null).length || 1;
  const ahead = Math.round(100 * gap.filter((v, i) => raw[i] != null && v > 0).length / seen), goals = r.events.filter(e => e.k === 'goal' && e.team != null), before = e => { const b = Math.min(N - 1, Math.floor(e.t * 1000 / STEP)), w = raw.slice(Math.max(0, b - 5), b).filter(v => v != null); return w.length ? w.reduce((a, c) => a + c, 0) / w.length * (e.team === up ? 1 : -1) : 0; };
  const clear = goals.map(before).filter(v => Math.abs(v) >= K.least), won = clear.filter(v => v > 0).length; let worst = -1; gap.forEach((v, i) => { if (raw[i] != null && (worst < 0 || (mine ? v < gap[worst] : Math.abs(v) > Math.abs(gap[worst])))) worst = i; });
  const Y = v => 50 - 46 * Math.max(-1, Math.min(1, v / top)), line = gap.map((v, i) => `${i} ${Y(v).toFixed(1)}`).join('L'), at = e => 100 * Math.min(1, e.t * 1000 / STEP / (N - 1)), said = i => `${clock(i * STEP / 1000)}\n${Math.abs(gap[i]) < K.least ? 'About even' : `${name(gap[i] > 0 ? up : 1 - up)}: ${K.gap(Math.abs(gap[i]))}`}\nClick to watch`, color = t => t ? 'var(--orange)' : 'var(--blue)';
  box.innerHTML = `<p><b>${name(up)} had ${K.more} for ${ahead}% of the match.</b> ${clear.length ? `${won} of ${clear.length} ${clear.length === 1 ? 'goal' : 'goals'} went to the team with ${K.more} in the 5 seconds before${clear.length < goals.length ? '. The rest were about even' : ''}.` : goals.length ? 'The goals all came when it was about even.' : ''}</p>
    <div class="edge"><small>${name(up)} ahead</small><div><svg viewBox="0 0 ${N - 1} 100" preserveAspectRatio="none" role="img" aria-label="Which team had ${K.more} through the match"><clipPath id="ea"><rect width="${N}" height="50"/></clipPath><clipPath id="eb"><rect y="50" width="${N}" height="50"/></clipPath>${[['ea', up], ['eb', 1 - up]].map(([c, t]) => `<g clip-path="url(#${c})"><path d="M0 50L${line}L${N - 1} 50Z" fill="${color(t)}" fill-opacity=".28"/><path d="M${line}" fill="none" stroke="${color(t)}" stroke-width="2" vector-effect="non-scaling-stroke"/></g>`).join('')}<path d="M0 50H${N - 1}" stroke="var(--axis)" vector-effect="non-scaling-stroke"/></svg><i class="now" hidden></i>${goals.map(e => `<button class="${e.team === up ? 'u' : 'd'}" style="left:${at(e).toFixed(2)}%;--c:${color(e.team)}" data-exact="${Math.max(0, e.rt - 5)}" aria-label="Watch the goal at ${clock(e.t)}" data-tip="${clock(e.t)}, goal for ${name(e.team).toLowerCase()}${e.p ? `\n${esc(ps.find(p => p.id === e.p)?.name || '')}` : ''}\nClick to watch the 5 seconds before"></button>`).join('')}</div><small>${name(1 - up)} ahead</small></div>
    ${worst >= 0 && Math.abs(gap[worst]) >= K.least ? `<button data-exact="${Math.max(0, real[worst] - 2)}">${mine && gap[worst] < 0 ? 'Watch your worst moment' : 'Watch the biggest gap'}, ${clock(worst * STEP / 1000)}</button>` : ''}`;
  const plot = box.querySelector('svg'), now = box.querySelector('.now');
  plot.onpointermove = e => { const q = plot.getBoundingClientRect(), i = Math.max(0, Math.min(N - 1, Math.round((e.clientX - q.left) / q.width * (N - 1)))); plot.dataset.tip = said(i); let j = i; while (j > 0 && real[j] < 0) j--; plot.dataset.exact = Math.max(0, real[j] - 1); now.hidden = false; now.style.left = `${100 * i / (N - 1)}%`; };
  plot.onpointerleave = () => { now.hidden = true; };
}
