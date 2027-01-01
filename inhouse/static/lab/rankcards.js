// Rank pictures and cards, shared by this PC's own version and the one on 6mans. Nothing here looks ranks up.
import { $, esc, get, SITE } from './util.js';

const TIERS = ['Bronze', 'Silver', 'Gold', 'Platinum', 'Diamond', 'Champion', 'Grand Champion'], ROMAN = ['I', 'II', 'III'];
/** A tier number as players say it: 15 is Diamond III. */
export const tierName = t => !t ? 'Unranked' : t >= 22 ? 'Supersonic Legend' : `${TIERS[Math.floor((t - 1) / 3)]} ${ROMAN[(t - 1) % 3]}`;
export const full = ([t, d]) => t && t < 22 ? `${tierName(t)} Div ${d + 1}` : tierName(t);
// The pictures in static/rank are named by tier, 0 is unranked.
export const pic = t => `${SITE ? '/static/tiers/' : '/rank/'}${t >= 1 && t <= 22 ? t : 0}.png`;
export const dot = t => `<img class="rki" src="${pic(t)}" alt="">`;
/** 15 is D3, 19 is GC1. */
export const short = t => !t ? 'None' : t > 21 ? 'SSL' : ['B', 'S', 'G', 'P', 'D', 'C', 'GC'][Math.floor((t - 1) / 3)] + ((t - 1) % 3 + 1);
export const SHORT = { 'Ranked Duel': '1v1', 'Ranked Doubles': '2v2', 'Ranked Standard': '3v3' }, BEHIND = 'Ranks lag behind: this is the last one seen, and it may have changed since.';
/** How far the next rank is, as an estimate: a usual ranked win is worth about 9 MMR. */
export const upNext = r => r[4] ? `<span class="upnext" data-tip="An estimate from what a win is usually worth and where players' ranks have been seen to change. Losses add to it.">About ${r[4][1]} win${r[4][1] === 1 ? '' : 's'} to ${tierName(r[4][0])}</span>` : '';
export const seen = s => new Date(s * 1000).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
export const latest = async () => { try { const all = await (await get('/api/ranks')).json(), by = Object.entries(SHORT);
  return !SITE ? all : Object.fromEntries(Object.entries(all).map(([id, r]) => [`discord:${id}`, Object.fromEntries(by.filter(([, t]) => r[t[0]]).map(([k, t]) => [k, r[t[0]]]))]));; } catch { return {}; } };

/** For the player cards: the last rank seen for each of them. */
export async function cardRanks() {
  const all = await latest();
  return { note: Object.keys(all).length ? 'Ranks lag behind. Each card shows the last one seen, so it may have changed since.' : '', card: id => {
    const mine = Object.entries(SHORT).filter(([k]) => all[id]?.[k]); if (!mine.length) return '';
    return `<span class="prank" data-tip="${BEHIND}">${mine.map(([k, t]) => { const r = all[id][k]; return `<span><small>${t}</small>${dot(r[0])}<em>${short(r[0])}</em> <b>${r[2]}${SITE ? ' MMR' : ''}</b></span>`; }).join('')}<small class="when">Last seen ${seen(Math.max(...mine.map(([k]) => all[id][k][3])))}. May have changed.</small></span>`;
  } };
}
/** On one player's page. */
export async function playerRank(app, id) {
  const under = $('.vname + .row', app); if (!under) return;
  const mine = Object.entries((await latest())[id] || {}); if (!mine.length || !under.isConnected) return;
  const box = document.createElement('div'); box.className = 'rkbox'; box.innerHTML = `<div class="rkhead"><h3>Rocket League ranks</h3><span>Last seen ${seen(Math.max(...mine.map(([, r]) => r[3])))}, may have changed</span></div><div class="rkcards">${mine.map(([k, r]) => `<div class="rkcard" data-tip="Last seen ${seen(r[3])}"><img src="${pic(r[0])}" alt=""><div><small>${esc(SHORT[k] || k)}</small><b>${tierName(r[0])}</b><span>${r[0] && r[0] < 22 ? `Div ${r[1] + 1}, ` : ''}${r[2]} MMR</span>${upNext(r)}</div></div>`).join('')}</div>`; under.after(box);
}
/** On 6mans: puts a rank beside every name marked with data-rank, whenever the page draws one. */
export async function rankNames(app) {
  const all = await latest(); if (!Object.keys(all).length) return;
  const fill = () => app.querySelectorAll('[data-rank]').forEach(s => {
    const size = +s.dataset.size, id = s.dataset.rank; s.removeAttribute('data-rank'); const mine = all[id.startsWith('discord:') ? id : `discord:${id}`]; if (!mine) return;
    const k = Object.keys(SHORT).find(x => +SHORT[x][0] === size && mine[x]) || Object.keys(mine).sort((a, b) => mine[b][0] - mine[a][0])[0]; if (!k) return;
    s.className = 'nrank'; s.dataset.tip = `Rocket League ${SHORT[k]} rank: ${full(mine[k])}, ${mine[k][2]} MMR. Last seen ${seen(mine[k][3])}, so it may have changed.`; s.innerHTML = `${dot(mine[k][0])}${short(mine[k][0])}`;
  });
  new MutationObserver(fill).observe(app, { childList: true, subtree: true }); fill();
}
/** On My stats, By playlist: your own rank in each ranked playlist. */
export async function playlistRanks(box, me) {
  const mine = (await latest())[me] || {};
  box.querySelectorAll('[data-pl]').forEach(c => { const r = mine[c.dataset.pl]; if (r && !$('.plmmr', c)) $('.dh', c).insertAdjacentHTML('afterend', `<div class="plmmr" data-tip="Last seen ${seen(r[3])}">${dot(r[0])}${full(r)}<b>${r[2]} MMR</b>${upNext(r)}</div>`); });
}

// ---------- What your ranked games did to your rank. Every game in the library carries rank: {before, after} when it's known. ----------
export const sign = n => n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0';
const tone = n => n > 0 ? 'win' : n < 0 ? 'loss' : 'muted';
/** The MMR one game gave or took, or nothing when it isn't known. */
export const gainOf = g => g.rank?.before && g.rank.after ? g.rank.after[2] - g.rank.before[2] : null;
/** For these games: each ranked playlist, where you started and ended, most played first. */
export function gains(gs) {
  const by = {}; [...gs].sort((a, b) => a.epoch - b.epoch).filter(g => g.rank?.after).forEach(g => (by[g.playlist] ||= []).push(g));
  return Object.entries(by).map(([list, xs]) => ({ list, n: xs.length, from: xs[0].rank.before, to: xs.at(-1).rank.after })).map(c => ({ ...c, by: c.from ? c.to[2] - c.from[2] : null })).sort((a, b) => b.n - a.n);
}
/** One game: your rank picture, MMR after it, and the change. */
export const rankChip = g => { const r = g.rank, d = gainOf(g); return r?.after ? `<span class="rchip" data-tip="${esc(g.playlist)}: ${r.before ? `${full(r.before)}, ${r.before[2]} MMR, to ` : ''}${full(r.after)}, ${r.after[2]} MMR">${dot(r.after[0])}${r.after[2]}${d == null ? '' : ` <b class="${tone(d)}">${sign(d)}</b>`}</span>` : ''; };
/** A sitting in small: one chip for each playlist. */
export const gainChips = gs => gains(gs).filter(c => c.by != null).map(c => `<span class="rchip" data-tip="${esc(c.list)}: ${full(c.from)}, ${c.from[2]} MMR, to ${full(c.to)}, ${c.to[2]} MMR">${dot(c.to[0])}${SHORT[c.list] || esc(c.list.replace('Ranked ', ''))} <b class="${tone(c.by)}">${sign(c.by)}</b></span>`).join('');
/** The same in large, for the top of a page. */
export const gainCards = gs => { const list = gains(gs); return list.length ? `<div class="rcards">${list.map(c => `<div class="rcard"><img src="${pic(c.to[0])}" alt=""><div><small>${esc(c.list)}</small><b>${full(c.to)}</b><span>${c.to[2]} MMR</span></div>${c.by == null ? '' : `<strong class="${tone(c.by)}">${sign(c.by)}<small>in ${c.n} game${c.n === 1 ? '' : 's'}</small></strong>`}${c.from && full(c.from) !== full(c.to) ? `<p>${dot(c.from[0])}Started at ${full(c.from)}</p>` : ''}</div>`).join('')}</div>` : ''; };
export const ballUrl = id => `https://ballchasing.com/replay/${encodeURIComponent(id)}`;
/** Links to the same match on 6mans and on ballchasing, where it's there. */
export const placeLinks = (g, cls = 'ln') => [[g.six, '6mans'], [g.ball && ballUrl(g.ball), 'ballchasing']].filter(x => x[0]).map(([to, name]) => `<a class="${cls}" href="${to}"${to[0] === '/' ? '' : ' target="_blank" rel="noopener noreferrer"'}>${name}</a>`).join(' ');
