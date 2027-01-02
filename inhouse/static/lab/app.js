import { adorn } from './icons.js';
import { $, esc, place, SITE, example, STATS, WINS, HELP, TIPS, fmt, get, post, send, mean, sd, won, when, per5, has, average } from './util.js';
import { sessionPage, playerPage, sessions } from './insights.js';
import { pressure } from './pressure.js';
import { livePage } from './live.js';
import { liveScreen } from './now.js';
import { getCoach } from './getcoach.js';
import { sections, signedIn } from './sections.js';
import { workOn } from './coach.js';
import { gap } from './gaps.js';
import { view } from './view.js';
import { howPage } from './how.js';
import { perGame, toggle, sortable } from './drill.js';
import { loadingBar, readJson } from './loading.js';
import { insightsPage } from './recap.js';
import { renderReplay } from './replay.js';
import { groupList, groupPage } from './groups.js';
import { swing, swings, swingTag } from './swings.js';
import { peoplePage } from './versus.js';
import { boardPage, banner, held, forgetBoard, face } from './board.js';
import { placeLinks, gainChips, rankChip } from './rankcards.js';
import { longList } from './longlist.js';

if (SITE && !location.hash) try { const back = sessionStorage.getItem('back'); sessionStorage.removeItem('back'); if (back) history.replaceState(null, '', back); } catch {}
const app = $('#app');
let lib = null, cleanup = null, token = 0, came = performance.getEntriesByType('navigation')[0]?.type === 'reload' ? 'replay' : null;   // came: the page before this one
history.scrollRestoration = 'manual';   // route() and the game list put the page where it belongs
const filters = { playlist: '', result: '', q: '', last: '0', stat: '', tab: 'overview' };
const HEAD = { overview: 'My stats', why: 'Why you win', clutch: 'Under pressure' };

const result = g => g.team == null ? '' : won(g) == null ? (g.live ? 'Unknown' : 'Draw') : won(g) ? 'Win' : 'Loss';
const day = e => new Date(e * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
const options = (list, cur) => list.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(t)}</option>`).join('');
const playlistOptions = () => {
  const c = {}; lib.games.forEach(g => c[g.playlist] = (c[g.playlist] || 0) + 1);
  const own = SITE && !SITE.example ? lib.games.filter(g => !g.site).length : 0; // on 6mans, their own games next to the 6mans ones
  return [['', 'All playlists'], ...(own && own < lib.games.length ? [['@6mans', `6mans matches (${lib.games.length - own})`], ['@own', `My other games (${own})`]] : []), ...Object.entries(c).sort((a, b) => b[1] - a[1]).map(([p, n]) => [p, `${p} (${n})`])];
};
const inList = g => !filters.playlist || (filters.playlist[0] === '@' ? !!g.site === (filters.playlist === '@6mans') : g.playlist === filters.playlist);
function bind(name, sel, redraw) { const el = $(sel); el.oninput = () => { filters[name] = el.value; redraw(); }; }

async function loadLibrary(part) {
  lib = await readJson('/api/library', typeof part === 'function' ? part : null);
  for (const g of lib.games) { const r = lib.mmr?.[g.id]; if (r) g.rank = { before: r[0], after: r[1] }; if (lib.ball?.[g.id]) g.ball = lib.ball[g.id]; if (lib.six?.[g.id]) g.six = lib.six[g.id]; else if (SITE && !SITE.example && g.site) g.six = `/match/${g.site}`; }
  if (!SITE) $('#me').innerHTML = options(lib.top.map(p => [p.id, `${p.name} (${p.games})`]), lib.me);
}

// Everything about a game you can search for. Every word has to be in there somewhere, in any order.
const words = new WeakMap(), tidy = s => s.toLowerCase().replace(/(\d)\s*[-–:]\s*(\d)/g, '$1-$2');
function about(g) {
  if (!words.has(g)) { const d = new Date(g.epoch * 1000), t = g.team ?? 0; words.set(g, tidy([g.title, g.map, place(g.map), g.playlist, g.size ? `${g.size}v${g.size}` : '', g.site && `#${g.site}`, `${g.score[t]}-${g.score[1 - t]}`, { Win: 'win won', Loss: 'loss lost' }[result(g)], g.overtime && 'overtime', g.forfeit && 'forfeit', g.mvp && 'mvp', g.live && 'live',
    d.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }), d.toLocaleDateString([], { month: 'short', day: 'numeric' }), d.toLocaleDateString(), ...g.players.map(p => p.name)].filter(Boolean).join('\n'))); }
  return words.get(g);
}
const fits = (g, q) => { const all = tidy(q).split(/\s+/).filter(Boolean); return g.players.some(p => p.id === q.trim()) || all.every(w => /^\d{1,2}$/.test(w) ? new RegExp(`(?<![\\d-])${w}(?![\\d-])`).test(about(g)) : about(g).includes(w)); };

function library(back = false) {
  app.innerHTML = `<h1>${SITE ? 'My games' : 'My games'}</h1><p class="muted">Pick a game to watch it in 3D and see how you played.${SITE && !SITE.example ? ' <a href="#/live/add"><u>Add replays</u></a> yourself, or let <a href="#/live"><u>the app</u></a> send them. New here? <a href="#/how"><u>Take a look around</u></a>.' : ''}</p>${SITE ? banner(lib) : `<div id="share6"></div><div id="epic"></div>${banner(lib)}`}<div class="row gamebar">
    <input id="f3" type="search" placeholder="Search players, maps, dates or scores" value="${esc(filters.q)}" aria-label="Search your games">
    <select id="f1" aria-label="Playlist">${options(playlistOptions(), filters.playlist)}</select>
    <select id="f2" aria-label="Result">${options([['', 'Wins and losses'], ['Win', 'Wins'], ['Loss', 'Losses'], ['comeback', 'Comebacks'], ['throw', 'Throws'], ['psycho', 'Psychos']], filters.result)}</select>
    <span id="count" class="muted" role="status"></span>${SITE && !SITE.example ? '<span class="grow"></span><a class="btn main" href="#/live/add">Add a game</a>' : ''}${lib.hidden ? `<button id="restore">Restore ${lib.hidden} removed</button>` : ''}</div>
    <div id="pick" class="row card" hidden><b id="picked"></b><select id="pg" aria-label="Group"></select><input id="pn" type="search" placeholder="New group name" aria-label="New group name"><button id="padd">Add to group</button><button id="prem">Remove from library</button></div>${!lib.games.length && SITE ? '' : lib.errors.length ? `<p class="muted">Could not read ${lib.errors.length} file${lib.errors.length === 1 ? '' : 's'}: ${lib.errors.map(e => esc(e.file)).join(', ')}</p>` : ''}${SITE ? '' : '<label class="pickall"><input type="checkbox" id="all"> Select all shown</label>'}<div id="list"></div>`;
  if (SITE) held(lib.me); else import('./epic.js').then(m => m.epicCard($('#epic')));
  if (!SITE) import('./sixmans.js').then(m => m.shareCard($('#share6')));
  const chosen = new Set(); let list = null, shown = [];
  const pick = () => { $('#pick').hidden = !chosen.size; $('#picked').textContent = `${chosen.size} selected`; };
  if (!SITE) get('/api/groups').then(r => r.json()).then(gs => { if ($('#pg')) { $('#pg').innerHTML = options([['', 'New group'], ...gs.map(g => [g.id, g.name])], ''); $('#pg').onchange = e => { $('#pn').hidden = !!e.target.value; }; } });
  $('#padd').onclick = async () => { const group = $('#pg').value, name = $('#pn').value.trim(); if (!group && !name) return $('#pn').focus(); const r = await send('group-add', { group, name, replays: [...chosen] }); location.hash = `#/groups/${r.group}`; };
  $('#prem').onclick = async () => { await send('hide', { replays: [...chosen] }); await loadLibrary(); cleanup?.(); library(true); };
  if (lib.hidden) $('#restore').onclick = async () => { await send('restore', {}); await loadLibrary(); cleanup?.(); library(true); };
  const draw = () => {
    const rows = lib.games.filter(g => inList(g) && (!filters.result || result(g) === filters.result || swing(g)?.kind === filters.result || filters.result === 'psycho' && g.me?.psychos) &&
      (!filters.q.trim() || fits(g, filters.q))); shown = rows;
    const lv = rows.filter(g => g.live).length; $('#count').textContent = rows.length < lib.games.length ? `${rows.length} of ${lib.games.length} games` : `${rows.length - lv} replay${rows.length - lv === 1 ? '' : 's'}${lv ? ` and ${lv} recorded live` : ''}`;
    const names = (g, t) => g.players.filter(p => p.team === t).map(p => `<span class="${p.id === lib.me ? 'isme' : ''}">${esc(p.id === lib.me ? 'You' : p.name)}</span>`).join(', ') || '-';
    const days = []; rows.forEach(g => { const d = new Date(g.epoch * 1000).toDateString(); if (days.at(-1)?.d !== d) days.push({ d, gs: [] }); days.at(-1).gs.push(g); });
    const row = g => { const t = g.team ?? 0, res = result(g), tone = { Win: 'w', Loss: 'l' }[res] || ''; return `
      <div class="match ${tone}" data-id="${esc(g.id)}"><input type="checkbox"${SITE ? ' hidden' : ''} data-pick="${esc(g.id)}" aria-label="Select match"${g.live ? ' disabled title="Recorded live: there is no replay file to group"' : ''}${chosen.has(g.id) ? ' checked' : ''}>
        <b class="res">${res || 'Watched'}</b><a class="sc" href="#/replay/${esc(g.id)}">${g.score[t]} - ${g.score[1 - t]}</a>
        <div class="who"><div><i class="dot t${t}"></i>${names(g, t)}</div><div><i class="dot t${1 - t}"></i>${names(g, 1 - t)}</div></div>
        <div class="about"><b>${esc(g.playlist)}${g.site ? ` #${g.site}` : ''}</b><span>${esc(place(g.map))} · ${new Date(g.epoch * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span>${g.ball || g.six ? `<span class="lns">${placeLinks(g)}</span>` : ''}</div>
        <div class="tags">${rankChip(g)}${swingTag(g)}${g.me?.psychos ? '<span class="tag gold" data-tip="You scored off your own backboard, the length of the field">Psycho</span>' : ''}${g.mvp ? '<span class="tag gold">MVP</span>' : ''}${g.overtime ? '<span class="tag">Overtime</span>' : ''}${g.forfeit ? '<span class="tag">Forfeit</span>' : ''}${g.live ? '<span class="tag">Live</span>' : ''}${lib.shared?.[g.id] && !g.site ? `<span class="tag">${lib.shared[g.id] === 'public' ? 'Public' : 'Unlisted'}</span>` : ''}</div></div>`; };
    const head = ({ d, gs }) => { const w = gs.filter(won).length, l = gs.filter(g => won(g) === false).length; return `<h2 class="dayhead">${new Date(d).toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}<span>${w} won, ${l} lost${gainChips(gs)}</span></h2>`; };
    if (!SITE) $('#all').checked = false, $('.pickall').hidden = !rows.length;
    if (rows.length) {   // one row per day heading and per game; only the ones near the window are drawn
      const lines = days.flatMap(x => [x, ...x.gs]);
      if (list) list.set(lines); else list = longList($('#list'), lines, { id: 'games', key: x => x.id || x.d, html: x => x.gs ? head(x) : row(x), estimate: x => x.gs ? 66 : 84, back });
      return;
    }
    list?.close(); list = null;
    $('#list').innerHTML = `<div class="card empty">${lib.games.length ? 'No games fit. <button id="nofit">Show all games</button>' : SITE ? `No games yet. <a href="#/live/add"><u>Add a replay</u></a> of any game you played, and it shows up here about a minute later.` : 'No matches yet. Save a replay in Rocket League, play a match while this is open, or drop .replay files here.'}</div>`;
    if ($('#nofit')) $('#nofit').onclick = () => { Object.assign(filters, { q: '', playlist: '', result: '' }); for (const s of ['#f1', '#f2', '#f3']) $(s).value = ''; draw(); $('#f3').focus(); };
  };
  if (!SITE) $('#all').onchange = e => { for (const g of shown) if (!g.live) e.target.checked ? chosen.add(g.id) : chosen.delete(g.id); list.refresh(); pick(); };
  $('#list').onchange = e => {
    const set = b => b.checked ? chosen.add(b.dataset.pick) : chosen.delete(b.dataset.pick);
    set(e.target);
    pick();
  };
  $('#list').onclick = e => { if (e.target.matches('input') || e.target.closest('a, button')) return; const r = e.target.closest('[data-id]'); if (r) location.hash = `#/replay/${r.dataset.id}`; };
  bind('playlist', '#f1', draw); bind('result', '#f2', draw); bind('q', '#f3', draw); draw(); cleanup = () => list?.close();
}

const SETS = [['Attack', ['goals', 'shots', 'shooting_pct', 'assists', 'hard_hits']], ['Defence', ['saves', 'pct_behind_ball', 'beaten', 'fifty_wins', 'deaths']], ['Boost', ['avg_boost', 'pct_zero_boost', 'small_pads', 'boost_stolen', 'overfill']], ['Speed', ['avg_speed', 'pct_supersonic', 'boost_supersonic', 'pct_slow', 'distance']]];
const MORE = ['pct_full_boost', 'bpm', 'aerial_touches', 'passes', 'fifty_losses', 'demos', 'first_touches', 'touches', 'held', 'on_ball', 'kickoff_misses'];
const SAYS = { overview: 'Your numbers next to your opponents\' ("them") in your own games.', why: "What is different in the games you win. It may not be why you won, but it's the best place to start. Counts are for a five-minute game.", clutch: 'What a goal, a lead, overtime or a long session does to your games.' };

function stats(tab) {
  if (tab === 'trends') tab = 'why';   // the old address
  filters.tab = HEAD[tab] ? tab : 'overview';
  app.innerHTML = `<h1>${HEAD[filters.tab]}</h1><p class="muted">${SAYS[filters.tab]}${SITE && lib.games.some(g => g.site) && lib.games.some(g => !g.site) ? ' This counts your 6mans games and the others you added. Pick "6mans matches" to see only those.' : ''}</p>
    <div class="row"><select id="f1" aria-label="Playlist">${options(playlistOptions(), filters.playlist)}</select>
    <select id="f2" aria-label="Range">${options([['0', 'All games'], ['20', 'Last 20 games'], ['50', 'Last 50 games'], ['100', 'Last 100 games']], filters.last)}</select></div><div id="mmr"></div><div id="body"></div>`;
  if (filters.tab === 'overview') import('./mmr.js').then(m => m.mmrPanel($('#mmr'), lib));
  const draw = () => {
    let gs = lib.games.filter(g => g.me && g.opp && g.duration > 60 && inList(g));
    if (+filters.last) gs = gs.slice(0, +filters.last);
    if (gs.length < 2) { $('#body').innerHTML = '<div class="card empty">Not enough games match these filters.</div>'; return; }
    const w = gs.filter(g => won(g)), l = gs.filter(g => won(g) === false), rate = w.length + l.length ? Math.round(100 * w.length / (w.length + l.length)) : 0;
    $('#body').onclick = e => {
      if (e.target.closest('a')) return;
      const k = e.target.closest('[data-k]');
      if (k) toggle(k, perGame(gs, k.dataset.k));
    };
    ({ overview, why, clutch: () => pressure($('#body'), lib.games.filter(g => g.team != null), gs, played) })[filters.tab]();

    function only(p) { filters.playlist = p; $('#f1').value = p; draw(); scrollTo(0, 0); }
    function played(g) { return { at: g.epoch, to: `#/replay/${encodeURIComponent(g.id)}/results`, won: won(g), score: `${g.score[g.team]} - ${g.score[1 - g.team]}`, list: g.playlist, ot: !!g.overtime }; }
    function overview() {
      $('#body').innerHTML = `<div class="card" id="form"></div>
        <a class="card sn-go" href="#/stats/season"><span><b>See your season in 3D</b><small>Boost traffic, every shot, every scoreline and a tunnel of your form.</small></span><span class="btn">Open</span></a>
        ${workOn(lib, () => '')}
        <h2>You against them</h2><p class="muted">Numbers are for a five-minute game. "Better" or "Worse" means the gap is too big to be luck. Click a stat for every game.</p>
        <div class="card" id="duels"></div>${new Set(gs.map(g => g.playlist)).size > 1 ? '<h2>By playlist</h2><p class="muted">Goals, assists, saves and shots are for a five-minute game. Games under a minute are left out.</p><div class="card" id="lists"></div>' : ''}`;
      const seq = gs.filter(g => won(g) != null).reverse(), to = g => `#/replay/${encodeURIComponent(g.id)}/results`, score = g => `${g.score[g.team]} - ${g.score[1 - g.team]}`;
      view($('#form'), 'form', { name: `${filters.playlist} ${filters.last}`, note: (s => `${s.comeback} comeback${s.comeback === 1 ? '' : 's'} and ${s.throw} throw${s.throw === 1 ? '' : 's'} from 3 or more goals.`)(swings(gs)), games: seq.map(played) }, 340);
      view($('#duels'), 'duels', { say: (k, v) => fmt(k, v, 1), stats: SETS.flatMap(([topic, ks]) => ks.map(k => ({ k, topic, name: STATS[k][0], help: (HELP[k] || '') + (gap(gs, k) * STATS[k][2] <= -2.5 && TIPS[k] ? ` ${TIPS[k]}` : ''), dir: STATS[k][2], a: average(gs, 'me', k), b: average(gs, 'opp', k), t: gap(gs, k),
        games: gs.filter(g => has(g.me, k) && has(g.opp, k)).map(g => ({ at: g.epoch, to: to(g), you: per5(g.me, k), them: per5(g.opp, k), won: won(g), score: score(g) })) }))).filter(s => s.a != null && s.b != null) }, 1300);
      import('./rankcards.js').then(async m => { const all = await m.latest().catch(() => ({})); if ($('#lists')) playlists({ mine: all[lib.me], SHORT: m.SHORT, pic: m.pic }); });
    }
    /** What is different when you win, and the same number over time. */
    function why() {
      const keys = [...new Set([...WINS, ...SETS.flatMap(s => s[1]), ...MORE])], list = [...gs].reverse();
      $('#body').innerHTML = '<div id="why"></div>';
      const stats = keys.map(k => { const pull = r => gs.filter(g => won(g) === r && has(g.me, k)).map(g => per5(g.me, k)), x = pull(true), y = pull(false), s = x.length > 2 && y.length > 2 ? Math.sqrt((sd(x) ** 2 + sd(y) ** 2) / 2) : 0;
        return { k, name: STATS[k][0], help: HELP[k] || '', dir: STATS[k][2], d: s ? (mean(x) - mean(y)) / s : null, games: list.filter(g => has(g.me, k)).map(g => ({ ...played(g), you: per5(g.me, k), them: has(g.opp, k) ? per5(g.opp, k) : null })) }; }).filter(s => s.games.length > 1);
      view($('#why'), 'why', { name: `${filters.playlist} ${filters.last}`, stats, start: filters.stat, onPick: k => { filters.stat = k; }, say: (k, v) => fmt(k, v, 1) }, 900);
    }
    function playlists(ranks = {}) {
      const by = Object.entries(Object.groupBy(gs, g => g.playlist)); if (by.length < 2) return;
      view($('#lists'), 'lists', { only, rows: by.map(([key, x]) => { const sizes = [...new Set(x.map(g => g.size))], r = ranks.mine?.[key]; return { key, name: ranks.SHORT?.[key] ? `Ranked ${ranks.SHORT[key]}` : key, short: sizes.length > 1 ? 'Mix' : `${sizes[0]}v${sizes[0]}`, icon: r && ranks.pic(r[0]), total: x.length, games: x.filter(g => won(g) != null).reverse().map(played), stats: ['goals', 'assists', 'saves', 'shots'].map(k => { const v = average(x, 'me', k); return { name: STATS[k][0], v, say: fmt(k, v, 1) }; }) }; }) }, 620);
    }
  };
  bind('playlist', '#f1', draw); bind('last', '#f2', draw); draw();
}

document.addEventListener('newgames', () => { lib = null; });   // read the list again next time
async function route() {
  const mine = ++token;
  cleanup?.(); cleanup = null; app.onclick = null;
  const [, page = '', id, at] = location.hash.split('/'), from = came; came = page;
  document.body.classList.toggle('faint', page === 'board' || page === 'ranked' || page === 'players'); // text sits right on the moving background there
  document.body.classList.toggle('fit', page === 'live' && !SITE); // the live screen fits the window, whatever its size
  scrollTo(0, 0); app.classList.remove('enter');
  try {
    if (SITE && !entered) { const beta = await import('./beta.js'); try { await get('/api/status'); beta.leaveLine(); } catch (e) { if (e.status !== 403 || SITE.example) throw e; example(); await get('/api/status'); await beta.exampleLine(app); } entered = true; document.body.classList.remove('waiting'); import('./rankcards.js').then(m => m.rankNames(app)); import('./qnote.js'); if (mine !== token) return; } // anyone who hasn't joined the beta gets the example games
    sections(page, id, at);
    if (SITE?.example && (page === 'join' || page === 'live')) { await (await import('./beta.js')).offer(app, page === 'live'); return; }
    if (SITE && page === 'live') { getCoach(app, id); return; }
    if (SITE?.example && page === 'replay' && !id?.startsWith('EEEE')) { await (await import('./beta.js')).offer(app); return; } // a link someone sent them: real games need the beta
    if (page === 'how') { await howPage(app, id, () => mine === token); return; }
    if (!lib) await loadLibrary(loadingBar(app, 'Loading your matches'));
    if (page === 'replay' && id?.startsWith('live-')) await livePage(app, id, lib.me, lib.games, () => mine === token, async () => { await loadLibrary(); location.hash = '#/'; });
    else if (page === 'replay') {
      const c = await renderReplay(app, id, lib.me, () => mine === token, loadLibrary, at);
      if (mine === token) cleanup = c; else c?.();
    } else if (page === 'groups') await (id ? groupPage(app, id, lib.me, () => mine === token) : groupList(app));
    else if (page === 'live') { cleanup = liveScreen(app, lib, loadLibrary); if (!SITE) import('./ranks.js').then(m => m.lobbyCard($('#l-lobby'), lib.me)); }
    else if ((page === 'board' || page === 'ranked') && SITE) await boardPage(app, lib.me, () => mine === token, page === 'ranked');
    else if (page === 'coach') { await insightsPage(app, lib, id, at, () => mine === token); if (mine !== token) return; }
    else if (page === 'sessions') { sessionPage(app, lib, id); }
    else if (page === 'players' && id) playerPage(app, lib, decodeURIComponent(id), q => { Object.assign(filters, { q, playlist: '', result: '' }); location.hash = '#/'; }), SITE ? import('./mmr.js').then(m => m.mmrPanel($('#mmr'), lib, decodeURIComponent(id))) : Promise.all([import('./ranks.js'), import('./notes.js')]).then(async ([r, n]) => { await n.playerNote(app, decodeURIComponent(id)); r.playerRank(app, decodeURIComponent(id)); });
    else if (page === 'players') await peoplePage(app, lib, () => mine === token, await (await import('./rankcards.js')).cardRanks());
    else if (page === 'stats' && id === 'season') await (await import('./season.js')).seasonPage(app, lib, () => mine === token);
    else if (page === 'stats') stats(id);
    else library(from === 'replay' || from === '');   // back from a game, or drawn again: same place in the list
    if (mine === token) { app.classList.add('enter'); setTimeout(() => { if (mine === token) app.classList.remove('enter'); }, 900); }
  } catch (e) {
    if (mine !== token) return;
    app.innerHTML = `<div class="card empty">${SITE && e.status === 401 ? `<h1>Sign in to see replays and stats</h1><p>Sign in to look around with example games.</p><a class="btn" href="/auth/login?lab=1">Sign in with Discord</a>` : SITE && e.status === 403 ? `<h1>You don't have access any more</h1><p>${esc(e.message)}</p><a class="btn" href="/">Back to 6Mans</a>` : esc(e.message)}</div>`;
    if (SITE && e.status === 401 && location.hash.length > 2) try { sessionStorage.setItem('back', location.hash); } catch {} // signing in comes back to this page
  }
}

let count = null, entered = false;
async function poll() {
  if (SITE && !entered) { setTimeout(poll, 300); return; }
  let wait = 5000;
  try {
    const s = await (await get('/api/status')).json();
    if (SITE && s.name) signedIn(s, face({ people: { [s.id]: [s.name, s.avatar] } }, s.id));
    $('#status').textContent = SITE ? s.busy ? 'Reading a new game' : '' : s.busy ? `Reading replays: ${s.done} of ${s.total}` : s.live?.score ? `Recording live: ${s.live.score.join(' - ')}` : s.live ? 'Connected to Rocket League' : '';
    if (!SITE) $('#reading').hidden = !s.busy; if (s.busy && !SITE) { wait = 1000; $('#reading u').style.width = `${100 * s.done / Math.max(1, s.total)}%`; }
    if (count !== null && s.count + s.failed !== count) {
      forgetBoard(); await loadLibrary();
      // Redraw lists only, and never while a filter is being typed into.
      if (!/^#\/(replay|live)/.test(location.hash) && !app.contains(document.activeElement)) { const y = scrollY, games = location.hash.split('/').length < 2 || location.hash === '#/'; await route(); if (!games) scrollTo(0, y); }
    }
    count = s.count + s.failed;
  } catch { $('#status').textContent = !SITE ? 'The app has stopped. Run start.bat to reconnect.' : lib ? "Can't reach the site. Trying again." : ''; }
  setTimeout(poll, SITE ? 30000 : wait);
}

async function upload(files) {
  for (const f of files) if (f.name.toLowerCase().endsWith('.replay')) {
    $('#status').textContent = `Adding ${f.name}`;
    const r = await post(`/api/upload?name=${encodeURIComponent(f.name)}`, f);
    if (!r.ok) $('#status').textContent = `Could not add ${f.name}`;
  }
}
if (!SITE) $('#file').onchange = e => { upload([...e.target.files]); e.target.value = ''; };
let depth = 0;
addEventListener('dragenter', e => { if (!SITE && e.dataTransfer?.types.includes('Files')) { depth++; $('#drop').hidden = false; } });
addEventListener('dragleave', () => { if (depth && !--depth) $('#drop').hidden = true; });
addEventListener('dragover', e => { if (!SITE) e.preventDefault(); });
addEventListener('drop', e => { if (SITE) return; e.preventDefault(); depth = 0; $('#drop').hidden = true; upload([...e.dataTransfer.files]); });
if (!SITE) $('#me').onchange = async e => { await send('settings', { me: e.target.value }); await loadLibrary(); route(); };
sortable(app);
// Anything that acts like a button also works from the keyboard.
app.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[role=button]')) { e.preventDefault(); e.target.click(); } });
addEventListener('hashchange', route);
route().then(poll).then(() => { // get the 3D engine once the page is up, so the first replay opens faster
  if (!navigator.connection?.saveData) (window.requestIdleCallback || setTimeout)(() => import('./viewer.js').catch(() => {}), { timeout: 4000 });
});

/* The highlight glides to the tab you pick. Most tabs redraw themselves, so this finds the new one by its words. */
document.addEventListener('click', e => {
  const tab = e.target.closest('.seg :is(button, a.btn)'), old = tab?.closest('.seg').querySelector('.on'); if (!old || old === tab || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const from = old.getBoundingClientRect(), words = tab.textContent, near = tab.getBoundingClientRect(), end = performance.now() + 400;
  (function look() {
    const on = [...document.querySelectorAll('.seg .on')].find(x => x.textContent === words && Math.abs(x.getBoundingClientRect().top - near.top) < 40);
    if (!on) return performance.now() < end && requestAnimationFrame(look);
    const to = on.getBoundingClientRect(); on.animate([{ transform: `translate(${from.left - to.left}px, ${from.top - near.top}px) scaleX(${from.width / to.width})` }, { transform: 'none' }], { duration: 250, easing: 'cubic-bezier(.22, 1, .36, 1)', pseudoElement: '::before' });
  })();
}, true);
if (!SITE) { import('./epic.js').then(m => m.epicWarning()); import('./notes.js').then(m => m.noteAlert()); }
adorn(); // an icon on every button that has one
