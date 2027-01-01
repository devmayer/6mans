// Your MMR, match by match, on My stats.
import { $, esc, get, SITE, lineChart } from './util.js';
import { dot, full } from './rankcards.js';

/** Your MMR, match by match. */
export async function mmrCard(box, lib, filters) {
  let all, lines = {};
  if (SITE) all = lib.games.filter(g => g.rank?.after).sort((a, b) => a.epoch - b.epoch).map(g => [g.epoch, g.playlist, g.rank.before, g.rank.after, g.id]);
  else try { ({ games: all, lines } = await (await get(`/api/ranks/${encodeURIComponent(lib.me)}`)).json()); } catch { return; }
  if (!box?.isConnected) return;
  const lists = [...new Set(all.map(x => x[1]))].map(l => [l, all.filter(x => x[1] === l)]).sort((a, b) => b[1].length - a[1].length);
  if (!lists.length) return;
  let pick = lists.some(l => l[0] === filters.playlist) ? filters.playlist : lists[0][0];
  const day = s => new Date(s * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
  const draw = () => {
    const gs = lists.find(l => l[0] === pick)[1], last = gs.at(-1), first = gs[0][2] || gs[0][3], ch = last[3][2] - first[2], best = Math.max(...gs.map(g => g[3][2])), n = gs.length, now = last[3], spot = now[0] * 4 + now[1];
    // The line above and the one below, when enough players' ranks have been seen to place them.
    const near = now[0] ? (lines[pick] || []).filter(l => l[3] <= 30 && (l[1] * 4 + l[2] === spot + 1 && l[0] > now[2] || l[1] * 4 + l[2] === spot && l[0] <= now[2])) : [], up = near.find(l => l[1] * 4 + l[2] === spot + 1), about = l => l[3] < 5 ? '' : 'about ';
    const next = up && `${about(up)}${up[0] - now[2]} MMR to ${full(up.slice(1))}`;
    box.innerHTML = `<div class="card"><div class="dh"><h3>Your MMR</h3><div class="seg">${lists.map(([l]) => `<button data-l="${esc(l)}" class="${l === pick ? 'on' : ''}">${esc(l.replace('Ranked ', ''))}</button>`).join('')}</div></div>
      <p class="mmrnow">${dot(last[3][0])}<b>${full(last[3])}</b><span>${last[3][2]} MMR</span><span class="${ch > 0 ? 'good' : ch < 0 ? 'bad' : ''}">${ch > 0 ? '+' : ''}${ch} over ${n} match${n === 1 ? '' : 'es'}</span><span class="muted">Highest ${best}</span>${next ? `<span class="tag gold">${next[0].toUpperCase() + next.slice(1)}</span>` : ''}</p>
      <div id="mmrline"></div><p class="muted" style="margin-bottom:0">${n < 3 ? 'This fills in as you play. ' : ''}One point for each ranked match whose MMR is known. Click a point to open the match. ${SITE ? '' : near.length ? 'Dashed lines show where a division starts, worked out from the ranks of players in your matches.' : 'Lines for the next division appear once enough ranks near yours have been seen.'}</p></div>`;
    const v = [gs[0][2], ...gs.map(g => g[3])], at = i => gs[Math.max(0, i - 1)], skip = v[0] ? 0 : 1, pts = v.slice(skip);
    lineChart($('#mmrline', box), [{ name: 'MMR', color: 'var(--blue)', values: pts.map(x => x[2]) }], { height: 220, marks: near.map(l => [l[0], `${full(l.slice(1))}: ${about(l)}${l[0]}`]), format: x => String(Math.round(x)), labels: i => i + skip ? `${new Date(at(i + skip)[0] * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}\n${full(pts[i])}` : `Before the first match\n${full(pts[i])}`,
      pick: i => { const id = at(i + skip)[4]; if (id) location.hash = `#/replay/${id}/results`; }, xticks: pts.length > 1 ? [[0, day(gs[0][0])], [pts.length - 1, day(last[0])]] : [] });
    box.querySelectorAll('[data-l]').forEach(b => b.onclick = () => { pick = b.dataset.l; draw(); });
  };
  draw();
}
