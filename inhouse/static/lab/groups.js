import { $, esc, SITE, clock, STATS, fmt, get, send, saveCsv } from './util.js';
import { swingTag } from './swings.js';
import { GROUPS } from './replay.js';

const TABS = [['core', 'Core'], ['official', 'Mechanics'], ['advanced', 'Detected mechanics'], ['boost', 'Boost'], ['positioning', 'Positioning'], ['movement', 'Movement'], ['demos', 'Demos']];

const PAIR = (g, t) => g.players.filter(p => p[1] === t).map(p => esc(p[0])).join(', ');
/** On 6mans: matches with replays, and the games players made public, in one list. */
async function everyone(app) {
  const [ms, own] = await Promise.all([get('/api/groups').then(r => r.json()), SITE.example ? [] : get('/api/shared').then(r => r.json())]);
  const all = [...ms.map(m => ({ kind: 'six', at: m.created, to: `#/groups/${m.id}`, name: m.name, what: `${m.n} game${m.n === 1 ? '' : 's'}`, by: '6mans match' })), ...own.map(g => ({ kind: 'own', at: g.epoch, to: `#/replay/${g.id}`, name: `${g.playlist}, ${g.score.join(' - ')}`, what: `${PAIR(g, 0)} <i>vs</i> ${PAIR(g, 1)}`, by: `Shared by ${esc(g.by)}` }))].sort((a, b) => b.at - a.at);
  app.innerHTML = `<h1>Everyone's games</h1><p class="muted">6mans matches with replays, and other games players made public. Open one to watch it in 3D.</p>
    ${own.length ? '<div class="row"><select id="kind" aria-label="Which games"><option value="">All games</option><option value="six">6mans matches</option><option value="own">Shared by players</option></select></div>' : ''}<div id="all"></div>`;
  const draw = () => { const k = $('#kind')?.value, rows = all.filter(x => !k || x.kind === k); $('#all').innerHTML = rows.length ? `<div class="scroll"><table class="all"><thead><tr><th>Game</th><th class="l">Played</th><th class="l">From</th><th class="l">What's in it</th></tr></thead><tbody>${rows.map(x => `<tr class="link" data-to="${esc(x.to)}"><td><a href="${esc(x.to)}">${esc(x.name)}</a></td><td class="l">${new Date(x.at * 1000).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })}</td><td class="l">${x.by}</td><td class="l">${x.what}</td></tr>`).join('')}</tbody></table></div>` : '<div class="card empty">No games with replays yet.</div>'; };
  if (own.length) $('#kind').onchange = draw; draw();
  app.onclick = e => { const r = e.target.closest('[data-to]'); if (r && !e.target.closest('a')) location.hash = r.dataset.to; };
}

export async function groupList(app) {
  if (SITE) return everyone(app);
  const gs = await (await get('/api/groups')).json();
  app.innerHTML = `<h1>${SITE ? "Everyone's games" : 'Groups'}</h1><p class="muted">${SITE ? 'Every match on this server with replays. Open one to watch its games and see totals for the whole series.' : 'Combine replays, such as a series or a tournament run, to see totals and averages. Select replays on the Replays page to make one.'}</p>
    ${gs.length ? `<div class="scroll"><table><thead><tr><th>${SITE ? 'Match' : 'Group'}</th><th>${SITE ? 'Games' : 'Replays'}</th><th>${SITE ? 'Played' : 'Created'}</th></tr></thead><tbody>${gs.map(g => `<tr class="link" data-g="${g.id}"><td><a href="#/groups/${g.id}">${esc(g.name)}</a></td><td>${g.n}</td><td>${new Date(g.created * 1000).toLocaleDateString()}</td></tr>`).join('')}</tbody></table></div>` : `<div class="card empty">No ${SITE ? 'matches with replays' : 'groups'} yet.</div>`}`;
  app.onclick = e => { const r = e.target.closest('[data-g]'); if (r) location.hash = `#/groups/${r.dataset.g}`; };
}

/** Sum counts, and weight averages and percentages by time played. */
function combine(entries) {
  const s = {}, time = entries.reduce((a, e) => a + e.s.time, 0);
  for (const k of Object.keys(STATS)) {
    const has = entries.filter(e => e.s[k] != null);
    if (!has.length) { s[k] = null; continue; }
    if (STATS[k][3]) s[k] = has.reduce((a, e) => a + e.s[k], 0);
    else if (k === 'longest_first_man') s[k] = Math.max(...has.map(e => e.s[k]));
    else { const t = has.reduce((a, e) => a + e.s.time, 0); s[k] = t ? has.reduce((a, e) => a + e.s[k] * e.s.time, 0) / t : 0; }
  }
  s.shooting_pct = s.shots ? 100 * s.goals / s.shots : 0; s.time = time;
  return s;
}

function build(games) {
  const players = new Map(), teams = new Map();
  const add = (m, key, name, team, g, s) => {
    const r = m.get(key) || { key, name, entries: [], n: 0, w: 0, tracked: 0 }; m.set(key, r);
    r.n++; if (g.winner === team) r.w++; r.entries.push(...s);
    if (s[0].s.o_clears != null) r.tracked++; // games recent enough to hold the official counters
  };
  for (const g of games) for (const t of [0, 1]) {
    const side = g.players.filter(p => p.team === t); if (!side.length) continue;
    for (const p of side) add(players, p.id, p.name, t, g, [p]);
    // Replays carry no team names here, so a team is the same set of players.
    add(teams, side.map(p => p.id).sort().join('|'), side.map(p => p.name).join(', '), t, g, side);
  }
  const done = m => [...m.values()].map(r => ({ ...r, s: combine(r.entries) })).sort((a, b) => b.n - a.n || b.s.score - a.s.score);
  return { players: done(players), teams: done(teams) };
}

export async function groupPage(app, id, me, current) {
  const g = await (await get(`/api/group/${encodeURIComponent(id)}`)).json();
  if (!current()) return;
  // Several people can save the same match; count each match once.
  const seen = new Set(), games = g.games.filter(x => { const k = `${x.guid}-${x.epoch}`; if (x.guid && seen.has(k)) return false; seen.add(k); return true; });
  const data = build(games); let tab = 'core', who = 'players', per = 'game';
  app.innerHTML = `<div class="row" style="margin-top:0;justify-content:space-between"><div><h1>${esc(g.name)}</h1>${SITE ? `<a class="ln" href="/match/${esc(id)}">Open the match page</a> · ` : ''}<span class="muted">${games.length} game${games.length === 1 ? '' : 's'}${games.length < g.games.length ? ` from ${g.games.length} replays (copies of the same match count once)` : ''} · ${clock(games.reduce((a, x) => a + x.duration, 0))} played</span></div>
    <div class="row" style="margin:0"><button id="c1">Export totals CSV</button><button id="c2">Export game by game CSV</button>${SITE ? `<a class="btn" href="/match/${g.id}">Match page</a>` : '<button id="gdel">Delete group</button>'}</div></div>
    ${games.length ? `<div class="row"><div class="tabs" id="tabs">${TABS.map(([k, t]) => `<button data-t="${k}">${t}</button>`).join('')}</div></div>
    <div class="row"><select id="who" aria-label="Rows"><option value="players">Players</option><option value="teams">Teams (same line-up)</option></select><select id="per" aria-label="Values"><option value="game">Per game</option><option value="total">Totals</option></select></div><div id="gt"></div>` : ''}
    <h2>Replays</h2>${g.games.length ? `<div class="scroll"><table><thead><tr><th>Played</th><th class="l">Playlist</th><th>Score</th><th class="l">Blue</th><th class="l">Orange</th><th></th></tr></thead><tbody>${g.games.map(x => `<tr><td><a href="#/replay/${esc(x.id)}">${new Date(x.epoch * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</a></td><td class="l">${esc(x.playlist)}</td><td>${x.score.join(' - ')}${x.overtime ? ' OT' : ''} ${swingTag(x, null)}</td>${[0, 1].map(t => `<td class="l"><i class="dot t${t}"></i>${x.players.filter(p => p.team === t).map(p => esc(p.name)).join(', ')}</td>`).join('')}<td>${SITE ? '' : `<button data-rm="${esc(x.id)}">Take out</button>`}</td></tr>`).join('')}</tbody></table></div>` : '<div class="card empty">This group is empty.</div>'}`;
  const value = (r, k) => r.s[k] != null && STATS[k][3] && per === 'game' ? r.s[k] / (k.startsWith('o_') ? r.tracked : r.n) : r.s[k];
  const draw = () => {
    if (!games.length) return;
    app.querySelectorAll('[data-t]').forEach(b => b.classList.toggle('on', b.dataset.t === tab));
    const keys = GROUPS[tab], rows = data[who];
    $('#gt').innerHTML = `<div class="scroll"><table><thead><tr><th>${who === 'players' ? 'Player' : 'Team'}</th><th>Games</th><th>Wins</th><th>Win %</th>${keys.map(k => `<th>${STATS[k][0]}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr><td class="${r.key === me ? 'isme' : ''}">${esc(r.name)}</td><td>${r.n}</td><td>${r.w}</td><td>${Math.round(100 * r.w / r.n)}%</td>${keys.map(k => `<td>${fmt(k, value(r, k), per === 'game' && STATS[k][3])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  };
  draw();
  if (games.length) { $('#who').onchange = e => { who = e.target.value; draw(); }; $('#per').onchange = e => { per = e.target.value; draw(); }; }
  const keys = Object.keys(STATS), r2 = v => v == null ? '' : +v.toFixed(2);
  $('#c1').onclick = () => saveCsv(`group-${g.id}-${who}.csv`, [['name', 'id', 'games', 'wins', 'win percentage', ...keys], ...data[who].map(r => [r.name, who === 'players' ? r.key : '', r.n, r.w, r2(100 * r.w / r.n), ...keys.map(k => r2(r.s[k]))])]);
  $('#c2').onclick = () => saveCsv(`group-${g.id}-games.csv`, [['replay id', 'title', 'map', 'date', 'result', 'player', 'player id', ...keys], ...games.flatMap(x => x.players.map(p => [x.id, x.title, x.map, new Date(x.epoch * 1000).toISOString(), x.winner == null ? 'draw' : x.winner === p.team ? 'win' : 'loss', p.name, p.id, ...keys.map(k => r2(p.s[k]))]))]);
  if (!SITE) $('#gdel').onclick = async e => {
    if (!e.target.dataset.sure) { e.target.dataset.sure = 1; e.target.textContent = 'Click again to delete'; return; }
    await send('group-delete', { group: g.id }); location.hash = '#/groups';
  };
  app.onclick = async e => {
    const t = e.target.closest('[data-t]'), rm = e.target.closest('[data-rm]');
    if (t) { tab = t.dataset.t; draw(); }
    if (rm) { await send('group-remove', { group: g.id, replays: [rm.dataset.rm] }); if (current()) groupPage(app, id, me, current); }
  };
}
