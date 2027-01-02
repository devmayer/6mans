// Part of My stats: a session's recap next to your usual, and your habits.
import { $, esc, SITE, mean, sd, won, when, has, per5, fmt, average, STATS, HELP } from './util.js';
import { sessions } from './insights.js';
import { coachPage } from './coach.js';
import { placeLinks, dot, gainCards, gains, rankChip } from './rankcards.js';
import { view } from './view.js';

const SIZES = [['', 'All'], [1, '1v1'], [2, '2v2'], [3, '3v3']];
const CHART = ['held', 'on_ball', 'score', 'goals', 'shots', 'saves', 'avg_boost', 'bpm', 'pct_zero_boost', 'avg_speed', 'pct_supersonic', 'touches'];
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const state = { size: '' };
const sizeOf = g => Math.min(3, g.size), bar = (w, l) => `<i class="wlbar" aria-hidden="true"><u style="width:${w + l ? 100 * w / (w + l) : 0}%"></u></i>`;
const record = gs => [gs.filter(g => won(g) === true).length, gs.filter(g => won(g) === false).length];

const chips = () => `<div class="seg" id="isize" role="group" aria-label="Team size">${SIZES.map(([v, t]) => `<button data-size="${v}" aria-pressed="${String(v) === String(state.size)}" class="${String(v) === String(state.size) ? 'on' : ''}">${t}</button>`).join('')}</div>`;

export async function insightsPage(app, lib, scope, tab, alive) {
  if (tab === 'playstyle') { location.replace('#/stats/why'); return; }   // the old address
  tab = scope === 'voice' ? 'habits' : tab === 'habits' ? tab : 'recap';
  if (tab === 'habits') { coachPage(app, lib, scope); if (scope === 'voice') $('#voicebox')?.scrollIntoView({ block: 'center' }); return; }
  const all = lib.games.filter(g => g.me && g.team != null && g.duration > 60);
  if (!all.length) { app.innerHTML = `<h1>Recap</h1><div class="card empty">${SITE ? 'This needs a <a href="#/live/add"><u>replay</u></a> of a game you played.' : 'This needs a saved replay. Save one in Rocket League and it appears here.'}</div>`; return; }
  recap(app, all, scope);
}

/** Your usual for the same mix of team sizes as these games, because a duel and a 3v3 give very different numbers. */
export function usual(gs, older, k) {
  const now = gs.filter(g => has(g.me, k)); if (!now.length) return null; let at = 0, v = 0;
  for (const [n, some] of Map.groupBy(now, sizeOf)) { const x = older.filter(g => sizeOf(g) === n && has(g.me, k)).map(g => per5(g.me, k)); if (x.length < 5) return null; const part = some.length / now.length; at += part * mean(x); v += part * sd(x) ** 2; }
  return { at, spread: Math.sqrt(v / now.length) };
}
// ---------- Recap ----------
function recap(app, all, scope) {
  const ses = sessions(all), id = scope || String(ses.at(-1)[0].epoch), lasts = { last20: 20, last50: 50, last200: 200 }, at = ses.findIndex(s => String(s[0].epoch) === id), base = lasts[id] ? [...all].sort((a, b) => a.epoch - b.epoch).slice(-lasts[id]) : ses[at] || ses.at(-1);
  const day = s => new Date(s[0].epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }), step = (s, t, none, cls) => s ? `<a class="btn ${cls}" href="#/coach/${s[0].epoch}/recap"><b>${t}</b><small>${day(s)}, ${plural(s.length, 'game')}</small></a>` : `<span class="btn off ${cls}" aria-disabled="true"><b>${t}</b><small>${none}</small></span>`;
  app.innerHTML = `<div class="top"><div><h1>Recap</h1></div><select id="scope" aria-label="Games">${[...Object.entries(lasts).map(([k, n]) => `<option value="${k}"${k === id ? ' selected' : ''}>Last ${n} games</option>`), ...[...ses].reverse().map(s => `<option value="${s[0].epoch}"${s === base ? ' selected' : ''}>${when(s[0].epoch)} (${plural(s.length, 'game')})</option>`)].join('')}</select></div>
    ${lasts[id] ? '' : `<nav class="sesnav" aria-label="Play sessions">${step(ses[at - 1], 'Previous session', "This is your first", 'prev')}<p><b>${when(base[0].epoch)}</b><small>Session ${at + 1} of ${ses.length}. A session is games played in one sitting.</small></p>${step(ses[at + 1], 'Next session', "You're on the latest", 'next')}</nav>`}<div class="row">${chips()}</div><div id="recap"></div>`;
  $('#scope').onchange = e => { location.hash = `#/coach/${e.target.value}/recap`; };
  const box = $('#recap');
  const draw = () => {
    const gs = base.filter(g => !state.size || sizeOf(g) === +state.size);
    if (!gs.length) { box.innerHTML = '<div class="card empty">No games of that size here. Pick another size or session.</div>'; return; }
    const [w, l] = record(gs), sizes = new Set(gs.map(sizeOf)), older = all.filter(g => !gs.includes(g) && sizes.has(sizeOf(g))), kind = [...sizes].sort().map(n => `${n}v${n}`).join(' and '), lists = Object.entries(Object.groupBy(gs, g => g.playlist)).sort((a, b) => b[1].length - a[1].length);
    box.innerHTML = `${gainCards(gs)}<div class="card recapcard"><div class="rtop">${gs.length === 1 ? `<p class="big"><b class="${w ? 'win' : l ? 'loss' : ''}">${w ? 'Won' : l ? 'Lost' : 'No result'} ${gs[0].score[gs[0].team]}-${gs[0].score[1 - gs[0].team]}</b></p>` : `<p class="big"><b class="win">${w}W</b> <b class="loss">${l}L</b></p><p><b>${w + l ? Math.round(100 * w / (w + l)) : 0}%</b><small>Win rate</small></p>`}</div><div id="rusual"></div></div>
      ${lists.length > 1 ? `<h2>By playlist</h2><div class="card plays">${lists.map(([p, xs]) => { const [a, b] = record(xs), r = gains(xs)[0]; return `<div><b>${r ? dot(r.to[0]) : ''}${esc(p)}</b>${bar(a, b)}<span>${a} - ${b}</span></div>`; }).join('')}</div>` : ''}${each(gs)}`;
    const enough = older.length >= 10, rows = CHART.filter(k => gs.some(g => has(g.me, k))).map(k => { const u = usual(gs, older, k); return { k, name: STATS[k][0], help: HELP[k] || '', dir: STATS[k][2], now: average(gs, 'me', k), usual: u?.at ?? null, spread: u?.spread ?? 0,
      games: gs.map(g => ({ at: g.epoch, to: `#/replay/${encodeURIComponent(g.id)}/results`, won: won(g), score: `${g.score[g.team]} - ${g.score[1 - g.team]}`, you: has(g.me, k) ? per5(g.me, k) : null, them: has(g.opp, k) ? per5(g.opp, k) : null })) }; });
    view($('#rusual'), 'usual', { name: gs[0].id + gs.length, rows, label: gs.length === 1 ? 'This game' : 'Average', say: (k, v) => fmt(k, v, 1), note: enough ? `Your usual is the average of your other ${older.length} ${kind} games. Counts are for a five-minute game. The shaded part is normal ups and downs.` : `Once you have 10 other ${kind} games, this shows how these compare with your usual.` }, 520);
  };
  /** Every game in one table, newest first. */
  const each = list => `<h2>Game by game</h2><div class="card scroll"><table class="each"><thead><tr><th>#</th><th>Time</th><th>Playlist</th><th>Result</th><th>MMR</th><th>Goals</th><th>Assists</th><th>Saves</th><th>Shots</th><th>On the ball</th><th>Possession</th><th><span class="sr">Links</span></th></tr></thead><tbody>${list.map((g, i) => ({ g, i })).reverse().map(({ g, i }) => `<tr><td>${i + 1}</td><td>${new Date(g.epoch * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</td><td>${esc(g.playlist)}</td><td><b class="${won(g) ? 'win' : won(g) === false ? 'loss' : ''}">${won(g) ? 'Won' : won(g) === false ? 'Lost' : 'No result'}</b> ${g.score[g.team]}-${g.score[1 - g.team]}</td><td>${rankChip(g) || '<span class="muted">-</span>'}</td><td>${g.me.goals}</td><td>${g.me.assists}</td><td>${g.me.saves}</td><td>${g.me.shots}</td><td>${has(g.me, 'on_ball') ? fmt('on_ball', g.me.on_ball) : '-'}</td><td>${has(g.me, 'held') ? fmt('held', g.me.held) : '-'}</td><td class="go"><a class="btn" href="#/replay/${esc(g.id)}${g.live ? '/results' : ''}">${g.live ? 'Results' : 'Watch'}</a>${placeLinks(g, 'btn')}</td></tr>`).join('')}</tbody></table></div>`;
  $('#isize').onclick = e => { const b = e.target.closest('[data-size]'); if (!b) return; state.size = b.dataset.size; $('#isize').outerHTML = chips(); $('#isize').onclick = again; draw(); };
  const again = $('#isize').onclick; draw();
}
