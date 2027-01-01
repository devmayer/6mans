// On 6mans only: someone's 6mans rank and record, shown in Replay Copilot and always named as such, next to their Rocket League rank.
import { esc } from './util.js';
import { SHORT, latest, pic, tierName, upNext } from './rankcards.js';

const kept = {};
const load = uid => kept[uid] ||= fetch(`/api/players/${encodeURIComponent(uid)}`).then(r => r.ok ? r.json() : null).catch(() => null);

/** A small graph of `v` with the newest results under it. Each point and each letter is a match. */
function line(v, note, games) {
  if (v.length < 2) return '';
  const lo = Math.min(...v), hi = Math.max(...v), x = i => (100 * i / (v.length - 1)).toFixed(1), y = n => (hi === lo ? 20 : 37 - 34 * (n - lo) / (hi - lo)).toFixed(1), d = v.map((n, i) => `${i ? 'L' : 'M'}${x(i)} ${y(n)}`).join(''), cls = v.at(-1) < v[0] ? 'down' : 'up';
  return `<div class="rkline"><span>${note}</span><svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="${note}"><path d="${d}L100 40L0 40Z" class="${cls}"/><path d="${d}" class="${cls}"/></svg><div class="pips">${games.slice(-8).map(g => `<a href="${g.to}" data-tip="${esc(g.tip)}\nClick to open"><i class="${g.won > 0 ? 'w' : g.won < 0 ? 'l' : ''}">${g.won > 0 ? 'W' : g.won < 0 ? 'L' : 'T'}</i></a>`).join('')}</div></div>`;
}
const plus = n => `${n > 0 ? '+' : ''}${n}`;
/** Their 6mans MMR over this season's matches. */
function form(q) {
  const g = q.graph || []; if (!g.length) return '';
  const v = [g[0].after - g[0].delta, ...g.map(p => p.after)];
  return line(v, `${plus(Math.round(v.at(-1) - v[0]))} MMR this season`, g.map(p => ({ won: p.won, to: `/match/${p.id}`, tip: `${p.won > 0 ? 'Win' : p.won < 0 ? 'Loss' : 'Tie'}, ${plus(p.delta)} MMR` })));
}

/** The last rank looked up, or the one after your newest game if that came later. */
function newest(r, g) {
  const a = g?.rank.after; if (!a || r && r[3] >= g.epoch + (g.duration || 300)) return r;
  const next = r?.[4] && r[0] === a[0] ? [r[4][0], Math.max(1, r[4][1] - Math.round((a[2] - r[2]) / 9))] : null;
  return [a[0], a[1], a[2], g.epoch, next];
}
/** Your Rocket League ranks with your own ranked games behind them, in the same cards. */
export async function rankedCards(box, lib) {
  if (!box) return;
  const all = (await latest())[lib.me] || {}; if (!box.isConnected) return;
  const cards = Object.entries(SHORT).map(([list, size]) => {
    const gs = lib.games.filter(g => g.playlist === list && !g.site && g.winner != null && g.team != null).sort((a, b) => a.epoch - b.epoch), w = gs.filter(g => g.winner === g.team).length;
    const known = gs.filter(g => g.rank?.after), r = newest(all[list], known.at(-1)); if (!gs.length && !r) return '';
    const mmr = known.length > 1 || known[0]?.rank.before, v = mmr ? [...(known[0].rank.before ? [known[0].rank.before[2]] : []), ...known.map(g => g.rank.after[2])] : gs.reduce((a, g) => [...a, a.at(-1) + (g.winner === g.team ? 1 : -1)], [0]);
    const note = mmr ? `${plus(v.at(-1) - v[0])} MMR in ${known.length} match${known.length === 1 ? '' : 'es'}` : 'Wins minus losses', games = gs.map(g => ({ won: g.winner === g.team ? 1 : -1, to: `#/replay/${esc(g.id)}/results`, tip: `${g.winner === g.team ? 'Win' : 'Loss'} ${g.score[g.team]} - ${g.score[1 - g.team]}` }));
    return `<div class="rkcard"${r ? '' : ' data-tip="Nobody has looked this rank up yet."'}><img src="${pic(r?.[0] || 0)}" alt=""><div><small>Ranked ${size}</small><b>${r ? tierName(r[0]) : 'Rank not known'}</b>${r ? `<span>${r[0] && r[0] < 22 ? `Div ${r[1] + 1}, ` : ''}${r[2]} MMR</span>` : ''}<span>${w} won, ${gs.length - w} lost</span>${r ? upNext(r) : ''}</div>${line(v, note, games)}</div>`;
  }).filter(Boolean);
  if (cards.length) { box.className = 'rkbox'; box.innerHTML = `<div class="rkhead"><h3>Ranked</h3><span>Rocket League ranks as last seen, and the ranked games you have here</span></div><div class="rkcards">${cards.join('')}</div>`; }
}

/** Fills `box` with their 6mans rank in each queue, or leaves it empty if they have none. */
export async function sixRank(box, id, mine) {
  if (!box || !id?.startsWith('discord:')) return;
  const uid = id.slice(8), p = await load(uid); if (!p?.queues?.length || !box.isConnected) return;
  const mark = q => q.rank?.icon ? `<img src="/static/ranks/${esc(q.rank.icon)}.png" alt="">` : `<i>${q.placement ? `${q.placement[0]}/${q.placement[1]}` : '?'}</i>`, title = q => q.rank ? `Rank ${esc(q.rank.name)}` : q.placement ? 'Placing' : 'No rank yet';
  box.className = 'rkbox'; box.innerHTML = `<div class="rkhead"><h3>6mans ranks</h3><span>From 6mans matches only</span><div class="row" style="margin:0">${mine ? `<a class="btn" href="/player/${esc(uid)}">My 6mans page</a>` : ''}<a class="btn" href="/leaderboard">All 6mans stats</a></div></div><div class="rkcards">${[...p.queues].sort((a, b) => b.games - a.games).slice(0, 6).map(q =>
    `<div class="rkcard${q.rank ? '' : ' placing'}"${q.placement ? ` data-tip="${q.placement[0]} of ${q.placement[1]} placement matches played"` : ''}>${mark(q)}<div><small>${esc(q.name)}</small><b>${title(q)}</b><span>${q.mmr} MMR${q.position ? `, #${q.position}` : ''}</span><span>${q.wins} won, ${q.losses} lost</span>${q.climb?.next ? `<span class="upnext">About ${q.climb.wins} win${q.climb.wins === 1 ? '' : 's'} to ${esc(q.climb.next)}</span>` : ''}</div>${form(q)}</div>`).join('')}</div>`;
}
