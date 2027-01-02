// One MMR panel, the same on My stats and on a player's page: a card for each ranked playlist and 6mans queue, and the graph of the one you pick.
import { $, esc, get, SITE } from './util.js';
import { view } from './view.js';
import { SHORT, full, latest, pic, tierName, upNext } from './rankcards.js';

const moment = s => new Date(s * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
const AWAIT = SITE ? 'No MMR history yet. Each ranked match sent by the app, with ranks turned on, becomes a point here.' : 'No MMR history yet. Each ranked match whose MMR is known becomes a point here.';
let picked = '';

/** The last rank looked up, or the one after the newest game if that came later. */
function newest(r, g) {
  const a = g?.after; if (!a || r && r[3] >= g.at) return r;
  const next = r?.[4] && r[0] === a[0] ? [r[4][0], Math.max(1, r[4][1] - Math.round((a[2] - r[2]) / 9))] : null;
  return [a[0], a[1], a[2], g.at, next];
}
/** Every line there is to draw. Each point: when, MMR before and after, and the match it opens. */
async function gather(id, lib) {
  const mine = id === lib.me, uid = SITE && !SITE.example && id.startsWith('discord:') ? id.slice(8) : null, json = async path => { try { return await (await get(path)).json(); } catch { return null; } };
  const [ranks, six, moves] = await Promise.all([latest(), uid && fetch(`/api/players/${encodeURIComponent(uid)}`).then(r => r.ok ? r.json() : null).catch(() => null), uid ? json(`/api/mmr/${encodeURIComponent(uid)}`) : SITE ? null : json(`/api/ranks/${encodeURIComponent(id)}`)]);
  const games = mine && SITE ? lib.games.filter(g => g.rank?.after).map(g => [g.epoch, g.playlist, g.rank.before, g.rank.after, g.id]) : moves?.games || [], out = [];  // your own games are in the library already, but where the divisions start is not
  for (const list of [...new Set([...Object.keys(SHORT), ...games.map(g => g[1])])]) {
    const pts = games.filter(g => g[1] === list).sort((a, b) => a[0] - b[0]).map(([at, , before, after, guid]) => ({ at, before, after, to: guid && `#/replay/${encodeURIComponent(guid)}/results` })), r = newest(ranks[id]?.[list], pts.at(-1));
    const played = mine ? lib.games.filter(g => g.playlist === list && !g.site && g.winner != null && g.team != null) : [], w = played.filter(g => g.winner === g.team).length;
    if (!r && !pts.length && !played.length) continue;
    out.push({ key: list, name: SHORT[list] ? `Ranked ${SHORT[list]}` : list, pic: `<img src="${pic(r?.[0] || 0)}" alt="">`, title: r ? tierName(r[0]) : 'Rank not known', now: r && `${r[0] && r[0] < 22 ? `Div ${r[1] + 1}, ` : ''}${r[2]} MMR`, record: played.map(g => ({ at: g.epoch, to: `#/replay/${encodeURIComponent(g.id)}/results`, won: g.winner === g.team, score: `${g.score[g.team]} - ${g.score[1 - g.team]}` })).sort((a, b) => a.at - b.at), mmr: r?.[2], more: played.length ? `${w} won, ${played.length - w} lost` : '', next: r ? upNext(r) : '',
      icon: pic(r?.[0] || 0), div: r?.[0] && r[0] < 22 ? `, Div ${r[1] + 1}` : '', tip: r ? `Last seen ${moment(r[3])}. It may have changed since.` : 'Nobody has looked this rank up yet.', pts: pts.map(p => ({ at: p.at, to: p.to, v: p.after[2], rank: full(p.after) })), first: pts[0]?.before && { v: pts[0].before[2], rank: full(pts[0].before) }, bands: divisions(moves?.lines?.[list]) });
  }
  for (const q of [...six?.queues || []].sort((a, b) => b.games - a.games)) {
    const g = q.graph || [];
    out.push({ key: `q${q.id}`, name: q.name, six: true, pic: q.rank?.icon ? `<img src="/static/ranks/${esc(q.rank.icon)}.png" alt="">` : `<i>${q.placement ? `${q.placement[0]}/${q.placement[1]}` : '?'}</i>`, title: q.rank ? `Rank ${q.rank.name}` : q.placement ? 'Placing' : 'No rank yet', now: `${q.mmr} MMR${q.position ? `, #${q.position}` : ''}`, more: `${q.wins} won, ${q.losses} lost`,
      next: q.climb?.next ? `<span class="upnext">About ${q.climb.wins} win${q.climb.wins === 1 ? '' : 's'} to ${esc(q.climb.next)}</span>` : '', icon: q.rank?.icon ? `/static/ranks/${q.rank.icon}.png` : '/static/tiers/0.png', tip: '6mans matches only, this season', pts: g.map(p => ({ at: p.finished_at, v: p.after, say: `Match #${p.id}`, to: `/match/${p.id}` })), first: g.length && { v: g[0].after - g[0].delta }, bands: q.climb?.ranks.map((r, i, a) => ({ from: r.from, to: a[i + 1]?.from ?? Infinity, color: r.color, name: `Rank ${r.name}`, pic: r.icon && `/static/ranks/${r.icon}.png` })) });
  }
  return out;
}
/** Every division whose start is known well enough, as colored bands for the graph. */
const DIVS = ['#8fa3c7', '#4db2ff', '#b08cff', '#ffc24d'];
function divisions(all) {
  const ok = (all || []).filter(l => l[3] <= 30); if (!ok.length) return null;
  return ok.map(([from, t, d], i) => ({ from, to: ok[i + 1]?.[0] ?? Infinity, color: DIVS[d] || DIVS[3], name: d || t >= 22 ? `Div ${d + 1}` : tierName(t).replace('Grand Champion', 'GC') }));
}
export async function mmrPanel(box, lib, id = lib.me) {
  if (!box) return;
  const all = await gather(id, lib); if (!box.isConnected || !all.length) return;
  if (!all.some(x => x.key === picked)) picked = [...all].sort((a, b) => b.pts.length - a.pts.length)[0].key;
  const mine = id === lib.me, card = x => `<button type="button" class="rkcard" data-plain data-mmr="${esc(x.key)}" data-tip="${esc(x.tip)}">${x.pic}<div><small>${esc(x.name)}</small><b>${esc(x.title)}</b>${x.now ? `<span>${x.now}</span>` : ''}${x.more ? `<span>${x.more}</span>` : ''}${x.next}</div></button>`;
  box.className = 'mmrbox'; box.innerHTML = `<div class="rkhead"><h2>MMR</h2><span>${all.some(x => x.six) ? 'Ranked and 6mans are counted apart. ' : ''}Pick a card to see its graph.</span></div><div class="rkcards">${all.map(card).join('')}</div><div class="card mmrgraph"><p class="muted mmrnone">${AWAIT}</p><div class="mmrline"></div></div>`;
  const empty = $('.mmrnone', box), line = $('.mmrline', box);
  function draw() {
    const x = all.find(y => y.key === picked); box.querySelectorAll('[data-mmr]').forEach(b => b.setAttribute('aria-pressed', b.dataset.mmr === picked));
    const some = x.pts.length || x.record?.length > 2; line.hidden = !some; empty.hidden = !!some; if (!some) return;
    view(line, 'mmr', { name: x.name, icon: x.icon, title: x.title + (x.six ? '' : x.div || ''), pts: x.pts, start: x.first, record: x.record, now: x.mmr, bands: x.bands, open: to => { location.href = to; } }, 640);
  }
  box.onclick = e => { const b = e.target.closest('[data-mmr]'); if (b) { picked = b.dataset.mmr; draw(); } };
  draw();
}
