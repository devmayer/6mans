// Part of My stats: a session's recap with one graph for every stat, how your wins differ from your losses, and your habits.
import { $, esc, get, SITE, mean, sd, won, when, has, per5, fmt, average, STATS, HELP } from './util.js';
import { sessions } from './insights.js';
import { coachPage } from './coach.js';
import { placeLinks, dot, full, gainCards, gainOf, gains, rankChip, sign } from './rankcards.js';
import { graph } from './graph.js';
import { perGame, toggle } from './drill.js';

const TABS = ['recap', 'playstyle', 'habits'], SIZES = [['', 'All'], [1, '1v1'], [2, '2v2'], [3, '3v3']];
const CHART = ['held', 'on_ball', 'score', 'goals', 'shots', 'saves', 'avg_boost', 'bpm', 'pct_zero_boost', 'avg_speed', 'pct_supersonic', 'touches'];
const one = v => v == null ? '-' : Math.abs(v) < 10 ? (Math.round(v * 10) / 10).toString() : String(Math.round(v)), plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const state = { size: '', metric: '', vs: false }, good = (k, v) => STATS[k][2] * v > 0 ? 'win' : STATS[k][2] * v < 0 ? 'loss' : '';
const sizeOf = g => Math.min(3, g.size), bar = (w, l) => `<i class="wlbar" aria-hidden="true"><u style="width:${w + l ? 100 * w / (w + l) : 0}%"></u></i>`;
const record = gs => [gs.filter(g => won(g) === true).length, gs.filter(g => won(g) === false).length];

const chips = () => `<div class="seg" id="isize" role="group" aria-label="Team size">${SIZES.map(([v, t]) => `<button data-size="${v}" aria-pressed="${String(v) === String(state.size)}" class="${String(v) === String(state.size) ? 'on' : ''}">${t}</button>`).join('')}</div>`;

export async function insightsPage(app, lib, scope, tab, alive) {
  tab = scope === 'voice' ? 'habits' : TABS.includes(tab) ? tab : 'recap';
  if (tab === 'habits') { coachPage(app, lib, scope); if (scope === 'voice') $('#voicebox')?.scrollIntoView({ block: 'center' }); return; }
  const all = lib.games.filter(g => g.me && g.team != null && g.duration > 60), ranks = Object.fromEntries(all.filter(g => g.rank).map(g => [g.id, { list: g.playlist, ...g.rank }]));
  if (!all.length) { app.innerHTML = `<h1>${tab === 'recap' ? 'Recap' : 'Wins vs losses'}</h1><div class="card empty">${SITE ? 'This needs a <a href="#/live/add"><u>replay</u></a> of a game you played.' : 'This needs a saved replay. Save one in Rocket League and it appears here.'}</div>`; return; }
  (tab === 'recap' ? recap : playstyle)(app, all, lib, scope, ranks);
}

// ---------- Recap ----------
function recap(app, all, lib, scope, ranks) {
  const ses = sessions(all), id = scope || String(ses.at(-1)[0].epoch), lasts = { last20: 20, last50: 50, last200: 200 }, at = ses.findIndex(s => String(s[0].epoch) === id), base = lasts[id] ? [...all].sort((a, b) => a.epoch - b.epoch).slice(-lasts[id]) : ses[at] || ses.at(-1);
  const day = s => new Date(s[0].epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }), step = (s, t, none, cls) => s ? `<a class="btn ${cls}" href="#/coach/${s[0].epoch}/recap"><b>${t}</b><small>${day(s)}, ${plural(s.length, 'game')}</small></a>` : `<span class="btn off ${cls}" aria-disabled="true"><b>${t}</b><small>${none}</small></span>`;
  app.innerHTML = `<div class="top"><div><h1>Recap</h1></div><select id="scope" aria-label="Games">${[...Object.entries(lasts).map(([k, n]) => `<option value="${k}"${k === id ? ' selected' : ''}>Last ${n} games</option>`), ...[...ses].reverse().map(s => `<option value="${s[0].epoch}"${s === base ? ' selected' : ''}>${when(s[0].epoch)} (${plural(s.length, 'game')})</option>`)].join('')}</select></div>
    ${lasts[id] ? '' : `<nav class="sesnav" aria-label="Play sessions">${step(ses[at - 1], 'Previous session', "This is your first", 'prev')}<p><b>${when(base[0].epoch)}</b><small>Session ${at + 1} of ${ses.length}. A session is games played in one sitting.</small></p>${step(ses[at + 1], 'Next session', "You're on the latest", 'next')}</nav>`}<div class="row">${chips()}</div><div id="recap"></div>`;
  $('#scope').onchange = e => { location.hash = `#/coach/${e.target.value}/recap`; };
  const box = $('#recap'); let pick = null, span = null, gr = null;

  const draw = () => {
    gr?.close(); const gs = base.filter(g => !state.size || sizeOf(g) === +state.size);
    if (!gs.length) { box.innerHTML = '<div class="card empty">No games of that size here. Pick another size or session.</div>'; return; }
    pick = gs.findIndex(g => g.id === state.opened); if (pick < 0) pick = gs.length - 1; span = null;
    // MMR only makes sense within one playlist, so it follows the one you played most here.
    const count = {}; gs.forEach(g => { const r = ranks[g.id]; if (r?.after) count[r.list] = (count[r.list] || 0) + 1; }); const list = Object.keys(count).sort((a, b) => count[b] - count[a])[0], hasMmr = count[list] > 0;
    const can = [...(hasMmr ? ['mmr'] : []), ...CHART.filter(k => gs.some(g => has(g.me, k)))], [w, l] = record(gs);
    if (!can.includes(state.metric)) state.metric = count[list] * 2 > gs.length ? 'mmr' : can.find(k => k !== 'mmr') || can[0];
    box.innerHTML = `${gainCards(gs)}<div class="recap card"><div class="rmain"><div class="rtop"><p class="big"><b class="win">${w}W</b> <b class="loss">${l}L</b><small>${plural(gs.length, 'game')}</small></p><p><b>${w + l ? Math.round(100 * w / (w + l)) : 0}%</b><small>Win rate</small></p>${average(gs, 'me', 'held') == null ? '' : `<p><b>${one(average(gs, 'me', 'held'))}%</b><small>Possession</small></p><p><b>${one(mean(gs.filter(g => has(g.me, 'on_ball')).map(g => g.me.on_ball)))} s</b><small>On the ball a game</small></p>`}</div>
      <div class="row rpick"><label>Show <select id="rmetric">${can.map(k => `<option value="${k}"${k === state.metric ? ' selected' : ''}>${k === 'mmr' ? 'MMR' : STATS[k][0]}</option>`).join('')}</select></label><label class="opt" id="rvs"><input type="checkbox"${state.vs ? ' checked' : ''}> Compare with opponents</label><span class="muted" id="rspan"></span></div>
      <div id="rgraph"></div><p class="muted rhelp">Each point is a game: green won, red lost.${list ? ` MMR is for ${esc(list)}.` : ''} Click one to open that match, or drag across a few to zoom in on them.</p></div><aside id="rgame" aria-live="polite"></aside></div>
      <h2>By playlist</h2><div class="card plays">${Object.entries(gs.reduce((m, g) => { (m[g.playlist] ||= []).push(g); return m; }, {})).sort((a, b) => b[1].length - a[1].length).map(([p, xs]) => { const [a, b] = record(xs), r = gains(xs)[0], d = r?.by; return `<div><b>${r ? dot(r.to[0]) : ''}${esc(p)}${r ? `<small>${full(r.to)}, ${r.to[2]} MMR</small>` : ''}</b>${bar(a, b)}<span>${a} - ${b}</span><span>${average(xs, 'me', 'held') == null ? '' : `${one(average(xs, 'me', 'held'))}% possession`}</span><span class="${d > 0 ? 'win' : d < 0 ? 'loss' : ''}">${d == null ? '' : `${sign(d)} MMR`}</span></div>`; }).join('')}</div>${each(gs)}`;
    if (gs.length === 1) { alone(gs[0]); game(gs); return; }
    gr = graph($('#rgraph')); chart(gs, list); game(gs);
    $('#rmetric').onchange = e => { state.metric = e.target.value; chart(gs, list); }; $('#rvs input').onchange = e => { state.vs = e.target.checked; chart(gs, list); };
  };
  /** Every game in one table, newest first. */
  const each = list => `<h2>Game by game</h2><div class="card scroll"><table class="each"><thead><tr><th>#</th><th>Time</th><th>Playlist</th><th>Result</th><th>MMR</th><th>Goals</th><th>Assists</th><th>Saves</th><th><span class="sr">Links</span></th></tr></thead><tbody>${list.map((g, i) => ({ g, i })).reverse().map(({ g, i }) => `<tr><td>${i + 1}</td><td>${new Date(g.epoch * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</td><td>${esc(g.playlist)}</td><td><b class="${won(g) ? 'win' : won(g) === false ? 'loss' : ''}">${won(g) ? 'Won' : won(g) === false ? 'Lost' : 'No result'}</b> ${g.score[g.team]}-${g.score[1 - g.team]}</td><td>${rankChip(g) || '<span class="muted">-</span>'}</td><td>${g.me.goals}</td><td>${g.me.assists}</td><td>${g.me.saves}</td><td class="go"><a class="btn" href="#/replay/${esc(g.id)}${g.live ? '/results' : ''}">${g.live ? 'Results' : 'Watch'}</a>${placeLinks(g, 'btn')}</td></tr>`).join('')}</tbody></table></div>`;
  // One game has nothing to draw a line through, so it's put next to your usual game instead.
  function alone(g) {
    const older = all.filter(x => x.id !== g.id && sizeOf(x) === sizeOf(g)), rows = CHART.filter(k => STATS[k] && has(g.me, k)).map(k => [k, g.me[k], older.length < 3 ? null : average(older, 'me', k) * (STATS[k][3] ? g.me.time / 300 : 1)]), name = `${sizeOf(g)}v${sizeOf(g)}`;
    box.querySelector('.rpick').hidden = true; box.querySelector('.rhelp').textContent = older.length < 3 ? `Once you have a few more ${name} games, this shows how each one compares with your usual.` : `Your usual is the average of your other ${older.length} ${name} games, adjusted to how long this one lasted.`;
    $('#rgraph').innerHTML = `<div class="alone">${rows.map(([k, a, b]) => { const top = Math.max(a, b || 0) || 1, line = (t, v, c) => `<div class="vs ${c}"><span>${t}</span><i><u style="width:${100 * v / top}%"></u></i><b>${fmt(k, v, c ? 1 : 0)}</b></div>`; return `<div><b>${STATS[k][0]}</b>${line('This game', a, '')}${b == null ? '' : line('Your usual', b, 'usual')}</div>`; }).join('')}</div>`;
  }
  function chart(gs, list) {
    const k = state.metric, mmr = k === 'mmr', value = g => mmr ? ranks[g.id]?.after && ranks[g.id].list === list ? ranks[g.id].after[2] : null : has(g.me, k) ? per5(g.me, k) : null, show = v => mmr ? `${Math.round(v)} MMR` : fmt(k, v, 1);
    const older = all.filter(g => !gs.includes(g) && (!state.size || sizeOf(g) === +state.size)), usual = mmr || older.length < 10 ? null : average(older, 'me', k), vs = state.vs && !mmr && k !== 'held';
    $('#rvs').hidden = mmr || k === 'held';
    gr.set({ n: gs.length, keep: gs[0].id + gs.length, selected: pick, area: true, label: mmr ? 'Your MMR after each game' : `${STATS[k][0]} in each game`, format: show, axis: v => mmr ? String(Math.round(v)) : fmt(k, v, 1).replace(/ .*/, '').replace(/\.0(?=%|$)/, ''), min: k === 'held' ? 0 : undefined, max: k === 'held' ? 100 : undefined,
      series: [{ join: mmr, name: mmr ? 'MMR' : 'You', color: 'var(--blue)', values: gs.map(value) }, ...(vs ? [{ name: 'Opponents', color: 'var(--orange)', dash: true, values: gs.map(g => g.opp && g.opp[k] != null ? per5({ ...g.opp, time: g.opp.time || g.me.time }, k) : null) }] : [])],
      lines: k === 'held' ? [[50, 'Even']] : usual == null ? [] : [[usual, `Your usual: ${show(usual)}`]], dots: i => won(gs[i]) ? 'win' : won(gs[i]) === false ? 'loss' : 'none', tick: i => `Game ${i + 1}`,
      title: i => `Game ${i + 1}: ${won(gs[i]) ? 'win' : won(gs[i]) === false ? 'loss' : 'no result'} ${gs[i].score[gs[i].team]}-${gs[i].score[1 - gs[i].team]}`, about: i => `${gs[i].playlist}, ${gs[i].map}. Click to open the match.`, pick: i => { state.opened = gs[i].id; location.hash = `#/replay/${gs[i].id}/results`; }, range: (a, b) => { span = a == null ? null : [a, b]; range(gs, value, show); } });
    range(gs, value, show);
  }
  function range(gs, value, show) { const s = $('#rspan'); if (!span) { s.textContent = ''; return; } const part = gs.slice(span[0], span[1] + 1), [w, l] = record(part), v = part.map(value).filter(x => x != null); s.innerHTML = `Games ${span[0] + 1} to ${span[1] + 1}: <b>${w} - ${l}</b>${v.length ? `, average <b>${show(mean(v))}</b>` : ''}`; }
  function game(gs) {
    const g = gs[pick], res = won(g), mates = g.players.filter(p => p.team === g.team && p.id !== lib.me).map(p => esc(p.name)), r = ranks[g.id], part = (x, t) => t ? 100 * (x.goals + x.assists) / t : null;
    const rows = ['goals', 'assists', 'saves', 'shots', 'on_ball', 'held'].filter(k => gs.some(x => has(x.me, k))).map(k => [STATS[k][0], has(g.me, k) ? fmt(k, g.me[k]) : '-', ['on_ball', 'held'].includes(k) ? fmt(k, mean(gs.filter(x => has(x.me, k)).map(x => x.me[k])), 1) : String(gs.reduce((a, x) => a + (x.me[k] || 0), 0))]), tg = gs.reduce((a, x) => a + x.score[x.team], 0), mine = gs.reduce((a, x) => a + x.me.goals + x.me.assists, 0);
    rows.push(['Part in goals', part(g.me, g.score[g.team]) == null ? '-' : `${Math.round(part(g.me, g.score[g.team]))}%`, tg ? `${Math.round(100 * mine / tg)}%` : '-']);
    $('#rgame').innerHTML = `<div class="dh"><h3>Game ${pick + 1}: <span class="${res ? 'win' : res === false ? 'loss' : ''}">${res ? 'Win' : res === false ? 'Loss' : 'No result'} ${g.score[g.team]}-${g.score[1 - g.team]}</span></h3><span><button data-step="-1" aria-label="Previous game"${pick ? '' : ' disabled'}>‹</button> <button data-step="1" aria-label="Next game"${pick < gs.length - 1 ? '' : ' disabled'}>›</button></span></div>
      <p class="muted">${esc(g.map)}${mates.length ? `, with ${mates.join(' and ')}` : ''}</p>${r?.after ? `<p class="mmrnow">${dot(r.after[0])}<b>${r.after[2]} MMR</b>${r.before ? `<span class="${r.after[2] >= r.before[2] ? 'good' : 'bad'}">${sign(r.after[2] - r.before[2])}</span>` : ''}<span class="muted">${full(r.after)}</span></p>` : ''}
      <table data-fixed><thead><tr><th>${esc(g.players.find(p => p.id === lib.me)?.name || 'You')}</th><th>Game</th><th data-tip="Totals for these games. Possession and time on ball are averages.">All ${gs.length}</th></tr></thead><tbody>${rows.map(x => `<tr><td>${x[0]}</td><td><b>${x[1]}</b></td><td>${x[2]}</td></tr>`).join('')}</tbody></table><div class="row"><a class="btn" href="#/replay/${esc(g.id)}/results">See the match results</a>${g.live ? '' : `<a class="btn" href="#/replay/${esc(g.id)}">Watch it in 3D</a>`}${placeLinks(g, 'btn')}</div>`;
    $('#rgame').querySelectorAll('[data-step]').forEach(b => b.onclick = () => { const d = +b.dataset.step; pick += d; state.opened = gs[pick].id; gr.select(pick); game(gs); $(`#rgame [data-step="${d}"]`).focus(); });
  }
  $('#isize').onclick = e => { const b = e.target.closest('[data-size]'); if (!b) return; state.size = b.dataset.size; $('#isize').outerHTML = chips(); $('#isize').onclick = again; draw(); };
  const again = $('#isize').onclick; draw();
}

// ---------- Playstyle ----------
/** What to say about each stat: in wins you ..., in losses. */
const SAY = {
  held: ['your team holds', 'possession'], on_ball: ['you are on the ball for', 'a game'], pct_supersonic: ['you spend', 'of the time supersonic'], pct_zero_boost: ['you spend', 'of the time with no boost'], pct_full_boost: ['you spend', 'of the time on a full tank'],
  pct_slow: ['you spend', 'of the time driving slowly'], goals: ['you average', 'goals'], assists: ['you average', 'assists'], saves: ['you average', 'saves'], shots: ['you take', 'shots'], touches: ['you touch the ball', 'times'], first_touches: ['you get to the ball first', 'times'],
  avg_speed: ['you average', ''], bpm: ['you use', 'boost a minute'], pct_behind_ball: ['you spend', 'of the time behind the ball'], small_pads: ['you pick up', 'small pads'], demos: ['you demo', 'cars'], whiffs: ['you miss the ball', 'times'], beaten: ['you are beaten to the ball', 'times'], deaths: ['you get demoed', 'times'], aerial_touches: ['you hit the ball in the air', 'times'], passes: ['you make', 'passes'], fifty_wins: ['you win', '50/50s'], fifty_losses: ['you lose', '50/50s'], boost_stolen: ['you steal', 'boost'], kickoff_misses: ['you miss the ball on', 'kickoffs'], hard_hits: ['you hit it hard', 'times'],
};
function playstyle(app, all, lib, scope) {
  const draw = () => {
    const gs = all.filter(g => !state.size || sizeOf(g) === +state.size).sort((a, b) => b.epoch - a.epoch), [w, l] = record(gs), now = gs.slice(0, 10), before = gs.slice(10, 50);
    const gaps = Object.entries(SAY).map(([k, [a, b]]) => {
      const pull = r => gs.filter(g => won(g) === r && has(g.me, k)).map(g => per5(g.me, k)), x = pull(true), y = pull(false); if (x.length < 8 || y.length < 8) return null;
      const s = Math.sqrt((sd(x) ** 2 + sd(y) ** 2) / 2), d = s ? (mean(x) - mean(y)) / s : 0; return { k, a, b, x: mean(x), y: mean(y), xs: x, ys: y, d, n: x.length + y.length };
    }).filter(r => r && Math.abs(r.d) >= .2).sort((p, q) => Math.abs(q.d) - Math.abs(p.d)).slice(0, 10);
    const size = d => Math.abs(d) >= .8 ? 'Big difference' : Math.abs(d) >= .5 ? 'Medium difference' : 'Small difference';
    // Your average in wins and in losses, as two bars on one scale that starts at zero.
    const pair = r => { const top = Math.max(r.x, r.y) || 1, line = (t, v, c) => `<span class="wlrow"><small>${t}</small><i><u class="${c}" style="width:${(100 * v / top).toFixed(1)}%"></u></i><b>${fmt(r.k, v, 1)}</b></span>`; return `<span class="wlpair">${line('Wins', r.x, 'w')}${line('Losses', r.y, 'l')}</span>`; };
    const gap = r => { const d = r.x - r.y, pct = r.y ? Math.round(100 * d / r.y) : null; return pct == null || Math.abs(pct) > 300 ? `${d > 0 ? 'More' : 'Less'} in wins` : `${Math.abs(pct)}% ${d > 0 ? 'more' : 'less'} in wins`; };
    const tile = k => { const a = average(now, 'me', k), b = average(before, 'me', k); if (a == null) return ''; const d = b == null ? null : a - b; return `<div class="card tile" data-tip="${esc(HELP[k] || '')}"><span class="muted">${STATS[k][0]}</span><b>${fmt(k, a, 1)}</b><span class="split"><span class="muted">${b == null ? 'No earlier games' : `before: ${fmt(k, b, 1)}`}</span>${d == null ? '' : `<span class="${good(k, d)}">${d > 0 ? '+' : d < 0 ? '−' : ''}${/[^\d.,-]/.test(fmt(k, a, 1)) ? fmt(k, Math.abs(d), 1) : one(Math.abs(d))}</span>`}</span></div>`; };
    $('#style').innerHTML = `<p class="muted">Based on ${plural(gs.length, 'game')} (${w} won, ${l} lost).</p><h2>Recent form</h2><p class="muted">Your last ${now.length} games next to the ${before.length} before them. Counts are for a five-minute game.</p><div class="tiles">${['held', 'on_ball', 'bpm', 'pct_supersonic', 'touches', 'pct_zero_boost'].map(tile).join('')}</div>
      <h2>Wins against losses</h2><p class="muted">Your average in games you won and games you lost, biggest difference first. It may not be why you won. Click a row for every game.</p><div class="legend"><span><i style="background:var(--good)"></i>Games you won</span><span><i style="background:var(--bad)"></i>Games you lost</span></div>
      <div class="card gaps">${gaps.map(r => `<div data-k="${r.k}" role="button" tabindex="0" aria-expanded="false" data-tip="From ${r.n} games with this stat"><span class="wlname"><b>${STATS[r.k][0]}</b><small>${gap(r)}</small></span>${pair(r)}<span class="wlsize" data-n="${Math.abs(r.d) >= .8 ? 3 : Math.abs(r.d) >= .5 ? 2 : 1}"><i></i><i></i><i></i><small>${size(r.d)}</small></span></div>`).join('') || `<p class="muted" style="white-space:normal">${w < 8 || l < 8 ? `You have ${w} wins and ${l} losses here. This fills in at 8 of each.` : 'Nothing stands out: you play about the same when you win and when you lose.'}</p>`}</div>`;
    $('#style').onclick = e => { const k = !e.target.closest('a') && e.target.closest('.gaps [data-k]'); if (k) toggle(k, perGame(gs, k.dataset.k)); };
  };
  app.innerHTML = `<div class="top"><div><h1>Wins vs losses</h1></div></div><div class="row" id="pick">${chips()}</div><div id="style"></div>`;
  $('#pick').onclick = e => { const b = e.target.closest('[data-size]'); if (!b) return; state.size = b.dataset.size; $('#pick').innerHTML = chips(); draw(); }; draw();
}
