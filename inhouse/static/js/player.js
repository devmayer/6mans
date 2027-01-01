// ---------- player stats ----------
const avg = list => list.reduce((a, x) => a + x, 0) / list.length;
// Where a number came from: the title of its list, and the matches in it. Lists that need more than the graph wait for page.extra.
const more = () => (page.extra && page.extra.rows) || null;
const extraFor = () => { const p = page.player, q = p.queues.find(x => x.id === page.pq) || p.queues[0]; return `${encodeURIComponent(p.id)}/matches/${q.id}`; };
const extras = async () => { const about = extraFor(); return { about, rows: await api(`/api/players/${about}`) }; };
const perGame = (s, k) => (s[k] / s.games).toFixed(k === "score" ? 0 : 1);
function longest(g, ok) { let run = [], best = []; for (const m of g) { run = ok(m) ? [...run, m] : []; if (run.length > best.length) best = run; } return best; }
const PART = t => ["Night", "Morning", "Afternoon", "Evening"][Math.floor(new Date(t * 1000).getHours() / 6)], DAY = t => new Date(t * 1000).toLocaleDateString([], { month: "short", day: "numeric" });
const isWin = m => m.won > 0, isLoss = m => m.won < 0;
function behind(q, key) {
  const g = q.graph, prev = ok => g.filter((m, i) => i && ok(g[i - 1])), [kind, ...rest] = key.split("="), arg = rest.join("=");
  if (kind === "wins") return { title: "Wins", list: g.filter(isWin), of: q.wins };
  if (kind === "losses") return { title: "Losses", list: g.filter(isLoss), of: q.losses };
  if (kind === "games") return { title: "Every match", list: g, of: q.games };
  if (kind === "all") return { title: "Every match", list: g };
  if (kind === "day") return { title: "Past 24 hours", list: q.day && q.day.points.length ? g.slice(-q.day.points.length) : [] };
  if (kind === "last") return { title: "Latest matches", list: g.slice(-10) };
  if (kind === "streak") { const ok = q.streak > 0 ? isWin : isLoss, n = Math.abs(q.streak); let i = g.length; while (i && g.length - i < n && ok(g[i - 1])) i--; return { title: q.streak > 0 ? "Current win streak" : "Current loss streak", list: g.slice(i), of: n }; }
  if (kind === "best") { const list = longest(g, isWin); return { title: "Best win streak", list, note: list.length < q.best_streak ? `Their best is ${q.best_streak} in a row, but it's from the old bot or a staff edit. This is the longest one with matches here.` : "" }; }
  if (kind === "worst") return { title: "Worst loss streak", list: longest(g, isLoss) };
  if (kind === "peak") { const m = g.find(x => x.after === q.peak); return { title: `The match that got them to ${q.peak}`, list: m ? [m] : [], note: m ? "" : "That peak is from the old bot or a staff edit, so there's no match for it." }; }
  if (kind === "postloss") return { title: "Matches right after a loss", list: prev(isLoss) };
  if (kind === "postwin") return { title: "Matches right after a win", list: prev(isWin) };
  if (kind === "tilt") return { title: "Matches after 3 or more losses in a row", list: g.filter((m, i) => i > 2 && [1, 2, 3].every(k => isLoss(g[i - k]))) };
  if (kind === "time") return { title: `${arg} matches`, list: g.filter(m => PART(m.finished_at) === arg) };
  if (kind === "date") return { title: `Matches on ${arg}`, list: g.filter(m => DAY(m.finished_at) === arg) };
  const x = more(); if (!x || page.extra.about !== extraFor()) return null;
  if (kind === "mvps") return { title: "Matches they were MVP", list: g.filter(m => x[m.id] && x[m.id].mvp), of: q.mvps };
  if (["beat", "lost", "faced", "team"].includes(kind)) {
    const p = q.matchups.find(y => y.id === arg), side = kind === "team" ? "with" : "vs";
    return p && { title: `${{ beat: "Wins against", lost: "Losses to", faced: "Matches against", team: "Matches with" }[kind]} ${p.name}`, list: g.filter(m => x[m.id] && x[m.id][side].includes(arg) && (kind === "beat" ? isWin(m) : kind === "lost" ? isLoss(m) : true)) };
  }
  if (kind === "met") { const p = q.matchups.find(y => y.id === arg); return p && { title: `Matches with or against ${p.name}`, list: g.filter(m => x[m.id] && [...x[m.id].with, ...x[m.id].vs].includes(arg)), extra: m => x[m.id].with.includes(arg) ? "Same team" : "Against" }; }
  const stat = GAME.find(([k]) => k === arg), list = g.filter(m => x[m.id] && x[m.id].stats), games = m => count(x[m.id].stats.games, "game"), counted = list.reduce((a, m) => a + x[m.id].stats.games, 0);
  const note = q.game_stats && counted < q.game_stats.games ? "Games from matches with MMR off aren't listed." : "";
  return stat ? { title: `${stat[1]} per game, best first`, sorted: true, note, list: [...list].sort((a, b) => x[b.id].stats[arg] / x[b.id].stats.games - x[a.id].stats[arg] / x[a.id].stats.games), extra: m => h`<b>${perGame(x[m.id].stats, arg)}</b> over ${games(m)}` }
    : { title: "Matches with stats", list, note, extra: games };
}
/* A number that opens its matches. "where" is the group it sits in, since the list opens right under that. */
const opens = (where, key) => new Safe(put(h`type="button" data-act="list" data-arg="${where}:${key}" aria-expanded="${page.list === `${where}:${key}`}"`));
function numberTile(where, name, value, { main, key, tip } = {}) {
  const inside = h`<span class="cap">${tip && !key ? hint(name, tip) : name}</span><b>${value}</b>`, about = tip ? h` data-tip="${tip}"` : "";
  return key ? h`<button class="${main ? "main" : ""}" ${opens(where, key)}${about}>${inside}</button>` : h`<div class="${main ? "main" : ""}">${inside}</div>`;
}
function listBox(q, where, day) {   // day is a player on the leaderboard, whose past 24 hours has its own place there
  const [at, key] = day ? [where, "day"] : (page.list || "").split(/:(.*)/s); if (at !== where) return "";
  const found = behind(q, key), close = h`<button type="button" class="chip" data-act="${day ? "day" : "list"}" data-arg="${day || page.list}">Close</button>`;
  if (!found) return h`<div class="blist" data-slide="list-${where}"><p class="muted">Loading…</p></div>`;
  const list = found.sorted ? found.list : [...found.list].reverse(), shown = page.all || list.length < 13 ? list : list.slice(0, 10), short = found.of > list.length;
  const row = m => h`<a class="mrow" href="/match/${m.id}"><b class="${m.won > 0 ? "up" : m.won < 0 ? "down" : ""}">${m.won > 0 ? "Win" : m.won < 0 ? "Loss" : "Tie"}</b><span class="grow">#${m.id} <span class="muted">· ${when(m.finished_at)}</span></span>${found.extra ? h`<span class="ex">${found.extra(m)}</span>` : ""}<span class="mm">${signed(m.delta)} <span class="muted">to ${m.after}</span></span></a>`;
  return h`<div class="blist" data-slide="list-${where}"><div class="row"><h3 class="grow">${found.title}</h3>${close}</div>
    ${found.note ? h`<p class="muted small">${found.note}</p>` : short ? h`<p class="muted small">Showing ${list.length} of ${found.of}. The rest are from the old bot, a staff edit, or a match with MMR off.</p>` : ""}
    ${shown.map(row)}${list.length > shown.length ? h`<button type="button" class="chip" data-act="listall">Show all ${list.length}</button>` : ""}</div>`;
}
function analytics(q) {
  const g = q.graph, last = g.slice(-10), wins = g.filter(m => m.won > 0), losses = g.filter(m => m.won < 0), next = g.filter((m, i) => i && g[i - 1].won < 0), after = g.filter((m, i) => i && g[i - 1].won > 0);
  const tilt = g.filter((m, i) => i > 2 && [1, 2, 3].every(k => g[i - k].won < 0)), rate = l => l.filter(m => m.won > 0).length / l.length;
  // Sessions are the viewer's own days, and times of day are their own too.
  const by = f => { const out = new Map(); for (const m of g) { const k = f(m.finished_at); out.set(k, [...(out.get(k) || []), m]); } return [...out]; };
  const times = by(PART).filter(([, l]) => l.length >= 3).sort((a, b) => rate(b[1]) - rate(a[1]) || b[1].length - a[1].length);
  const days = by(DAY).map(([k, l]) => [k, l.reduce((a, m) => a + m.delta, 0)]).sort((a, b) => b[1] - a[1]);
  let run = 0, worst = 0; for (const m of g) { run = m.won < 0 ? run + 1 : 0; worst = Math.max(worst, run); }
  const net = g.reduce((a, m) => a + m.delta, 0), one = n => plus(+n.toFixed(1)), w = last.filter(m => m.won > 0).length, l = last.filter(m => m.won < 0).length;
  const box = (key, name, value, tone, note) => h`<button class="${tone > 0 ? "good" : tone < 0 ? "poor" : ""}" ${opens("ins", key)}><span class="cap">${name}</span><b>${value}</b>${note ? h`<span class="small muted">${note}</span>` : ""}</button>`;
  const n = (k, word) => `${k} ${word}${k === 1 ? "" : word === "match" ? "es" : word === "loss" ? "es" : "s"}`;
  return h`<div class="insights">${box("last", `Last ${n(last.length, "match")}`, `${w}W - ${l}L`, w - l)}${!q.best_streak ? "" : box("best", "Best win streak", q.best_streak, q.best_streak)}${!worst ? "" : box("worst", "Worst loss streak", worst, -worst)}
    ${wins.length ? box("wins", "Avg MMR gain", one(avg(wins.map(m => m.delta))), 1, `from ${n(wins.length, "win")}`) : ""}${losses.length ? box("losses", "Avg MMR loss", one(avg(losses.map(m => m.delta))), -1, `from ${n(losses.length, "loss")}`) : ""}
    ${box("all", "Total MMR change", plus(net), net, `over ${n(g.length, "match")}`)}${next.length ? box("postloss", "After a loss", one(avg(next.map(m => m.delta))), avg(next.map(m => m.delta)), "avg MMR next match") : ""}
    ${after.length ? box("postwin", "After a win", one(avg(after.map(m => m.delta))), avg(after.map(m => m.delta)), "avg MMR next match") : ""}${tilt.length ? box("tilt", "After 3+ losses in a row", `${Math.round(100 * rate(tilt))}%`, rate(tilt) - .5, `won, ${n(tilt.length, "match")}`) : ""}
    ${times.length ? box(`time=${times[0][0]}`, "Best time", times[0][0], 0, `${Math.round(100 * rate(times[0][1]))}% won, ${n(times[0][1].length, "match")}`) : ""}${days.length && days[0][1] > 0 ? box(`date=${days[0][0]}`, "Best day", plus(days[0][1]), 1, days[0][0]) : ""}</div>${listBox(q, "ins")}`;
}
// Who they do best and worst with, from at least this many matches, and who they keep running into.
const LEAST = 2;
function standouts(q) {
  const card = (name, x, tone, kind, note) => h`<div class="${tone}"><span class="cap">${name}</span><a class="who" href="/player/${x.id}">${avatar(x)}<span><b>${x.name}</b>${real(x)}<span class="small muted">${note}</span></span></a><button class="chip" ${opens("riv", `${kind}=${x.id}`)}>${page.list === `riv:${kind}=${x.id}` ? "Hide matches" : "See matches"}</button></div>`;
  const rate = x => x.with.wins / x.with.games, mates = q.matchups.filter(x => x.with.games >= LEAST).sort((a, b) => rate(b) - rate(a) || b.with.games - a.with.games);
  const team = (name, x, tone) => card(name, x, tone, "team", `${Math.round(100 * rate(x))}% won, ${x.with.games} matches`);
  const together = mates.length < 2 || rate(mates[0]) === rate(mates.at(-1)) ? [] : [team("Best teammate", mates[0], "good"), team("Worst teammate", mates.filter(x => rate(x) === rate(mates.at(-1)))[0], "poor")];
  // Rivals go by how often it happened, so one lucky win doesn't make someone a rival.
  const most = key => q.matchups.filter(x => x.vs[key] >= LEAST).sort((a, b) => b.vs[key] - a.vs[key] || a.vs.games - b.vs.games)[0], beat = most("wins"), lost = most("losses");
  const close = q.matchups.filter(x => x.vs.games >= 3 && Math.abs(x.vs.wins - x.vs.losses) <= 1).sort((a, b) => b.vs.games - a.vs.games)[0];
  const cards = [beat && card("Beats the most", beat, "good", "beat", `${beat.vs.wins} wins in ${beat.vs.games} matches`), lost && card("Loses to the most", lost, "poor", "lost", `${lost.vs.losses} losses in ${lost.vs.games} matches`),
    close && card("Closest rival", close, "", "faced", `${close.vs.wins}-${close.vs.losses} against each other`), ...together].filter(Boolean);
  return cards.length ? h`<div class="insights standouts">${cards}</div>${listBox(q, "riv")}` : h`<p class="muted small">Rivals and teammates show up after ${LEAST} matches with the same people.</p>`;
}
const MATCHUPS = [["gw", "Games with", p => p.with.games], ["ww", "Wins with", p => p.with.wins], ["lw", "Losses with", p => p.with.losses], ["rw", "Win % with", p => p.with.games ? p.with.wins / p.with.games : -1],
  ["gv", "Games vs", p => p.vs.games], ["wv", "Wins vs", p => p.vs.wins], ["lv", "Losses vs", p => p.vs.losses], ["rv", "Win % vs", p => p.vs.games ? p.vs.wins / p.vs.games : -1], ["all", "Total", p => p.with.games + p.vs.games]];
function matchups(q) {
  const sort = page.msort || { key: "all", down: true }, value = MATCHUPS.find(c => c[0] === sort.key)[2];
  const rows = [...q.matchups].sort((a, b) => (value(a) - value(b)) * (sort.down ? -1 : 1));
  const cell = (k, v) => k[0] === "r" ? h`<td class="n ${v < 0 ? "muted" : v >= .5 ? "up" : "down"}">${v < 0 ? "–" : `${Math.round(100 * v)}%`}</td>` : h`<td class="n ${k[0] === "w" ? "up" : k[0] === "l" ? "down" : ""}">${v}</td>`;
  return h`<div class="scroll board tall"><table><thead><tr><th>Player</th>${MATCHUPS.map(([k, l]) => h`<th class="n" aria-sort="${sort.key === k ? (sort.down ? "descending" : "ascending") : "none"}"><button type="button" data-act="msort" data-arg="${k}">${l}${sort.key === k ? (sort.down ? " ↓" : " ↑") : ""}</button></th>`)}<th></th></tr></thead>
    <tbody>${rows.map(x => { const key = `met=${x.id}`, open = page.list === `mu:${key}`; return h`<tr class="line" data-row="${x.id}" data-act="list" data-arg="mu:${key}"><td><a class="who" href="/player/${x.id}">${avatar(x)}<span><b>${x.name}</b>${real(x)}</span></a></td>${MATCHUPS.map(([k, , f]) => cell(k, f(x)))}<td class="n"><button class="more" ${opens("mu", key)} aria-label="Matches with or against ${x.name}">${open ? "▴" : "▾"}</button></td></tr>${open ? h`<tr class="detail"><td colspan="${MATCHUPS.length + 2}">${listBox(q, "mu")}</td></tr>` : ""}`; })}</tbody></table></div>`;
}
function playerMatch(p, m) {
  const me = m.players.find(x => x.id === p.id), tie = m.winner === -1, won = m.winner === me.team, open = page.mopen === m.id;
  // Records around this match, counted back from today's totals.
  const q = p.queues.find(x => x.id === m.queue_id), later = q ? q.graph.slice(q.graph.findIndex(x => x.id === m.id) + 1) : [], known = q && q.graph.some(x => x.id === m.id);
  const step = (name, before, after) => h`<div><span class="cap">${name}</span><b>${before} → ${after}</b></div>`, count = (total, w) => total - later.filter(x => x.won === w).length;
  return h`<div class="pm ${tie ? "" : won ? "good" : "poor"}"><button type="button" data-act="mopen" data-arg="${m.id}" aria-expanded="${open}"><b class="${tie ? "" : won ? "up" : "down"}">${tie ? "Tie" : won ? "Win" : "Loss"}</b><span class="grow muted">${m.queue} #${m.id} · ${when(m.finished_at)}</span>${me.delta === null ? h`<span class="muted">MMR off</span>` : signed(me.delta)}<span>${open ? "▴" : "▾"}</span></button>
    ${open ? h`<div class="pmore" data-slide="m${m.id}">${matchCard(m)}${known ? h`<div class="tiles">${step("MMR", me.mmr, me.after)}<div><span class="cap">${sigma("Sigma going in")}</span><b>${me.sigma ?? "–"}</b></div>${step("Wins", count(q.wins, 1) - (won ? 1 : 0), count(q.wins, 1))}${step("Losses", count(q.losses, -1) - (!won && !tie ? 1 : 0), count(q.losses, -1))}${step("Games", q.games - later.length - 1, q.games - later.length)}</div>` : ""}</div>` : ""}</div>`;
}
/* What Replay Copilot adds to these stats: numbers only a replay has, from 6mans games. People in the beta see it. */
let labKept = null;
const labBoard = async () => { if (!labKept || Date.now() - labKept.at > 60000) labKept = { at: Date.now(), d: await api("/api/lab/board").catch(() => null) }; return labKept.d; };
const LABS = [["avg_speed", "Average speed", v => `${Math.round(v * .036)} km/h`], ["pct_supersonic", "Time at top speed", v => `${Math.round(v)}%`], ["on_ball", "Time on the ball", v => `${v.toFixed(1)} s`], ["held", "Team possession", v => `${Math.round(v)}%`],
  ["boost_stolen", "Boost stolen", v => Math.round(v)], ["high_aerials", "High aerials", v => v.toFixed(1)], ["demos", "Demos", v => v.toFixed(1)]];
function labStats(p) {
  const d = page.labs; if (!d || !d.games) return "";
  const rows = d.games.flatMap(g => g.p), mine = rows.filter(r => r[0] === p.id); if (!mine.length) return "";
  const mean = (list, k) => { const at = 3 + d.keys.indexOf(k), v = list.map(r => r[at]).filter(x => x != null); return v.length ? avg(v) : null; };
  return h`<section><h2>From Replay Copilot</h2><p class="muted small">What the scoreboard doesn't show, per game, from ${count(mine.length, "game")} in 6mans matches. Ranked and casual games aren't in here.</p>
    <div class="insights">${LABS.map(([k, name, show]) => { const v = mean(mine, k), all = mean(rows, k); return v == null ? "" : h`<div><span class="cap">${name}</span><b>${show(v)}</b><span class="small muted">${show(all)} on average here</span></div>`; })}</div>
    <div class="actions"><a class="btn" href="/lab#/${p.id === S.me.id ? "stats" : `players/${encodeURIComponent(`discord:${p.id}`)}`}">${p.id === S.me.id ? "My stats in Replay Copilot" : "Compare in Replay Copilot"}</a><a class="btn" href="/lab#/board">Stat leaders</a></div></section>`;
}
function playerPage(p, vs) {
  const q = p.queues.find(x => x.id === page.pq) || p.queues[0], list = p.matches.filter(m => !page.mq || m.queue_id === page.mq);
  const tile = (name, value, more) => numberTile("top", name, value, more), stat = (name, value, more) => numberTile("game", name, value, more), has = (n, key) => n ? { key } : {};
  const pick = (act, id, name, on) => h`<button type="button" class="chip" data-act="${act}" data-arg="${id}" aria-pressed="${on}">${name}</button>`;
  return h`<h1 class="lined">Player stats</h1>
  <div class="row hero">${avatar(p)}<div class="grow"><h2>${p.name}</h2><span class="muted">${p.ign ? `${p.ign} · ` : ""}${p.queues.length} queue${p.queues.length === 1 ? "" : "s"}</span></div>${q && S.me && S.me.staff ? btn("Edit stats", "managing", p.id, "chip") : ""}${q ? h`<a class="btn chip" href="/leaderboard/${q.id}">Leaderboard</a>` : ""}${S.me && S.me.lab ? p.id === S.me.id ? h`<a class="btn chip" href="/lab#/stats">Replay stats</a><a class="btn chip" href="/lab#/coach//habits">What to work on</a>` : h`<a class="btn chip" href="/lab#/players/discord%3A${p.id}">Replays with them</a>` : ""}</div>${realAll(p)}
  ${q ? h`<div class="chips">${p.queues.map(x => pick("pq", x.id, x.name, x === q))}</div>
  ${q.climb ? rankBar(q.climb) : h`<p>${rank(q)}</p>`}<div class="tiles">${tile("Rank", q.position ? `#${q.position}` : "–")}${tile("MMR", q.mmr, { main: true })}${tile("Past 24h", q.day ? spark(q) : "–", has(q.day && q.day.points.length, "day"))}${tile("W/L", `${q.wins} - ${q.losses}${q.ties ? ` - ${q.ties}` : ""}`)}${tile("Win rate", winRate(q))}${tile("Peak MMR", q.peak, has(q.graph.length, "peak"))}${tile(sigma("Sigma"), q.sigma)}${tile("Wins", q.wins, has(q.wins, "wins"))}${tile("Losses", q.losses, has(q.losses, "losses"))}${tile("Streak", q.streak, { ...has(q.streak, "streak"), tip: STREAK })}${tile("Best win streak", q.best_streak, has(q.best_streak, "best"))}${tile("Games", q.games, has(q.games, "games"))}${tile("MVPs", q.mvps, has(q.mvps, "mvps"))}</div>${listBox(q, "top")}
  <p class="muted small">Click a number to see the matches behind it.</p>
  ${q.game_stats ? h`<div class="tiles" style="margin-top:4px">${GAME.map(([k, l]) => stat(`${l} per game`, perGame(q.game_stats, k), { key: `stat=${k}` }))}${stat("Games with stats", q.game_stats.games, { key: "stats", tip: "Games the bot has full stats for, from\nreplays or scoreboard screenshots.\nThe per game numbers average these." })}</div>${listBox(q, "game")}` : ""}
  ${perfBox(q.graph)}
  ${labStats(p)}
  ${q.graph.length ? h`<section><h2>Analytics</h2>${analytics(q)}</section>` : ""}
  ${q.matchups.length ? h`<section><h2>Rivals and teammates</h2>${standouts(q)}<p class="muted small">Everyone they've played with or against. Click a row to see those matches.</p>${matchups(q)}</section>` : ""}` : h`<p class="muted">No matches this season.</p>`}
  ${vs ? versus(vs) : ""}
  ${p.matches.length ? h`<section><h2>Match history</h2>${p.queues.length > 1 ? h`<div class="chips" style="margin-bottom:12px">${pick("mq", 0, "All queues", !page.mq)}${p.queues.map(x => pick("mq", x.id, x.name, page.mq === x.id))}</div>` : ""}
    ${list.length ? list.map(m => playerMatch(p, m)) : h`<p class="muted">None of the latest matches were in this queue.</p>`}<div class="actions"><a class="btn" href="/matches?player=${p.id}">All matches</a></div></section>` : ""}`;
}
