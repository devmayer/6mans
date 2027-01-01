// ---------- match history ----------
// How far MMR moved in a match, and how unsure the bot was of everyone's before it.
const SIGMA = "Sigma (σ): how unsure the bot is of an MMR.\nStarts at 167, drops towards 50 as you play.\nHigher means each match moves you more.";
const STREAK = "Wins in a row right now.\nBelow zero means losses in a row.";
const hint = (label, about) => h`<span class="hint" tabindex="0" data-tip="${about}">${label}</span>`, sigma = label => hint(label, SIGMA);
function swing(m) {
  const deltas = m.players.map(p => p.delta).filter(x => x !== null);
  return m.phase !== "done" ? "" : !m.ranked || !deltas.length ? "MMR was off"
    : h`<span>Avg MMR change <b>±${(deltas.reduce((a, x) => a + Math.abs(x), 0) / deltas.length).toFixed(1)}</b></span> <span>${sigma("Avg sigma")} <b>${m.sigma ?? "–"}</b></span>`;
}
// The match someone clicked to get here, as in /matches#m73.
const picked = () => place().startsWith("/matches") && +(/^#m(\d+)$/.exec(location.hash) || [])[1] || 0;
function matchCard(m) {
  const over = m.phase === "done";
  const side = t => h`<div class="team t${t}"><span class="tag ${!over || m.winner === -1 ? "" : m.winner === t ? "up" : "down"}">${!over || m.winner === -1 ? "" : h`${m.winner === t ? "Winner" : "Loser"}<i class="sep"> · </i>`}<span class="c${t}">${TEAMS[t]}</span></span>
    ${m.players.filter(p => p.team === t).map(p => h`<a class="slot" href="/player/${p.id}"><span>${p.name}${real(p, m.players.length / 2)}${m.mvp === p.id ? h` <span class="mvp">MVP</span>` : ""}</span>${p.delta === null ? "" : signed(p.delta)}</a>`)}</div>`;
  return h`<article class="mcard ${over && m.winner !== -1 ? `w${m.winner}` : ""} ${picked() === m.id ? "picked" : ""}" id="m${m.id}"><div class="mtop"><span>${m.queue} · Match #${m.id}</span><span>${over ? when(m.finished_at) : "Live now"}</span></div>
    <h2 class="${over && m.winner !== -1 ? `c${m.winner}` : ""}">${!over ? PHASE[m.phase] : m.winner === -1 ? "Tie" : `${TEAMS[m.winner]} wins${score(m)}`}</h2>
    ${m.players.every(p => p.team === null) ? h`<p class="muted">${m.players.map((p, i) => h`${i ? ", " : ""}${p.name}${real(p, m.players.length / 2)}`)}</p>` : h`<div class="sides">${side(0)}<span class="versus">vs</span>${side(1)}</div>`}
    <div class="mfoot"><span class="cap swing">${swing(m)}</span>
      <div class="chips">${m.transcript && S.me && !place().startsWith("/transcript/") ? h`<a class="btn chip" href="/transcript/${m.id}">Transcript</a>` : ""}<a class="btn chip whole" href="/match/${m.id}">Details</a></div></div></article>`;
}
// Dates in the address are the viewer's own days; the server gets exact times.
const day = (text, add) => { const d = new Date(text + "T00:00"); d.setDate(d.getDate() + add); return d / 1000 || 0; };
function historyQuery(path, start) {
  const f = new URLSearchParams(location.search), out = new URLSearchParams(start);
  for (const k of ["queue", "player"]) if (f.get(k)) out.set(k, f.get(k));
  if (f.get("from")) out.set("since", day(f.get("from"), 0));
  if (f.get("to")) out.set("until", day(f.get("to"), 1));
  return `${path}?${out}`;
}
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
/* The graph covers the picked dates, or the 30 days up to the last one. */
function graphQuery() {
  const f = new URLSearchParams(location.search), q = new URLSearchParams(historyQuery("").slice(1));
  if (!f.get("from")) q.set("since", day(f.get("to") || iso(new Date()), -29));
  return `/api/matches/graph?${q}`;
}
/* A weekday and hour picked on the graph, like 3-21 for Wednesdays at 9 PM in the viewer's timezone, or x-21 for any day. */
const slot = () => /^[0-6x]-(1?\d|2[0-3])$/.test(new URLSearchParams(location.search).get("time") || "") ? new URLSearchParams(location.search).get("time") : "";
const inSlot = m => { const [d, hour] = slot().split("-"), x = new Date(m.at * 1000); return !slot() || (d === "x" || +d === x.getDay()) && +hour === x.getHours(); };
/* A kind of result picked on the graph. "Higher" is matches the team with more MMR won. */
const RESULTS = { blue: ["Blue wins", m => m.winner === 0], orange: ["Orange wins", m => m.winner === 1], higher: ["Higher MMR team won", m => uneven(m) && m.mmr[m.winner] > m.mmr[1 - m.winner]] };
const uneven = m => m.winner !== -1 && m.mmr[0] !== null && m.mmr[1] !== null && m.mmr[0] !== m.mmr[1];
const result = () => { const r = new URLSearchParams(location.search).get("result"); return Object.hasOwn(RESULTS, r) ? r : ""; }, inResult = m => !result() || RESULTS[result()][1](m);
const picky = () => slot() || result();
const dayName = i => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: "short" }), hourName = i => new Date(2000, 0, 1, i).toLocaleTimeString([], { hour: "numeric" });
/* One page of the matches in that slot or with that result. The graph already knows which ones they are. */
async function slotMatches(graph, n) {
  const ids = graph.matches.filter(m => inSlot(m) && inResult(m)).map(m => m.id).reverse(), here = ids.slice(n * 20, n * 20 + 20);
  return { matches: here.length ? (await api(`/api/matches?ids=${here}`)).matches : [], more: ids.length > n * 20 + 20 };
}
const count = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`, share = (n, all) => all ? `${Math.round(100 * n / all)}%` : "–";
const mean = list => list.length ? Math.round(list.reduce((a, x) => a + x, 0) / list.length) : null;
/* When matches end: the busiest three hours in words, then one day's hours as bars. A bar shows only that hour's matches below. */
function busiest(heat, at, f) {
  const hours = Array.from({ length: 24 }, (_, j) => heat.reduce((a, r) => a + r[j], 0)), days = heat.map(r => r.reduce((a, v) => a + v, 0)), dayTop = Math.max(...days);
  const long = i => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: "long" }), to = (a, b) => `${hourName(a % 24)} to ${hourName(b % 24)}`;
  const run = (row, j) => row[j] + row[j + 1] + row[j + 2], peak = row => Array.from({ length: 22 }, (_, j) => j).reduce((a, j) => run(row, j) > run(row, a) ? j : a, 0);
  const tops = heat.map(peak), best = heat.reduce((a, r, i) => run(r, tops[i]) > run(heat[a], tops[a]) ? i : a, 0);
  const day = at ? (at[0] === "x" ? "all" : +at[0]) : page.mday ?? "all", row = day === "all" ? hours : heat[day], most = Math.max(...row), from = peak(row), where = day === "all" ? "any day" : `${long(day)}s`;
  const pick = (k, label, tip) => h`<button type="button" data-act="matchday" data-arg="${k}" aria-pressed="${k === day}" data-tip="${tip}"><span>${label}</span><i style="--s:${k === "all" ? 0 : Math.round(100 * days[k] / (dayTop || 1))}%"></i></button>`;
  const bar = (v, j) => { const key = `${day === "all" ? "x" : day}-${j}`, on = at === key, q = new URLSearchParams(f), about = `${to(j, j + 1)}: ${count(v, "match", "matches")}`; on ? q.delete("time") : q.set("time", key);
    const inside = h`<em>${v && (v === most || on) ? v : ""}</em><i style="--s:${most ? Math.round(100 * v / most) : 0}%"></i><small>${j % 6 ? "" : hourName(j)}</small>`, cls = `${v && j >= from && j < from + 3 ? "good" : ""}${on ? " picked" : ""}`;
    return v ? h`<a class="${cls}" href="/matches${`${q}` ? `?${q}` : ""}${on ? "" : "#list"}" data-tip="${about}\n${on ? "Click to show every time" : "Click to see them"}" aria-label="${about} on ${where}. ${on ? "Show every time" : "Show only these"}.">${inside}</a>` : h`<div>${inside}</div>`; };
  return h`<div class="busy"><h3>Busiest times</h3><p class="says">Busiest stretch of the week: <b>${long(best)}s, ${to(tops[best], tops[best] + 3)}</b></p>
    <div class="daypick" role="group" aria-label="Day">${pick("all", "All", "Every day added together")}${days.map((v, i) => pick(i, dayName(i), `${long(i)}: ${count(v, "match", "matches")}`))}</div>
    ${most ? h`<div class="hoursbars" role="group" aria-label="Matches by hour on ${where}">${row.map(bar)}</div><p class="muted small">${day === "all" ? "With every day added up" : `On ${where}`}, ${to(from, from + 3)} is busiest, with ${count(run(row, from), "match", "matches")}. Times are in your timezone. Click a bar to see only those matches.</p>` : h`<p class="muted small">No matches ended on ${where}.</p>`}</div>`;
}
/* Every match is one block, stacked on the day it ended. Longer ranges stack by week or month, and a single day by hour. */
function matchGraph(d) {
  const f = new URLSearchParams(location.search), every = d.matches, at = slot(), timed = every.filter(inSlot), all = timed.filter(inResult), one = !!f.get("player");
  if (!all.length) return h`<section class="mgraph"><h2>Matches over time</h2><p class="muted">No matches ${f.get("from") || f.get("to") || f.get("queue") || one || picky() ? "fit those filters" : "in the last 30 days"}.</p></section>`;
  const fmt = (x, o) => x.toLocaleDateString([], o), MD = { month: "short", day: "numeric" };
  const today = new Date(day(iso(new Date()), 0) * 1000), end = f.get("to") ? new Date(Math.min(today, day(f.get("to"), 0) * 1000)) : today;
  const first = new Date(every[0].at * 1000); first.setHours(0, 0, 0, 0);
  const least = new Date(end); least.setDate(least.getDate() - 6);
  const start = f.get("from") && f.get("from") === f.get("to") ? end : !f.get("from") && first > least ? least : first;
  const span = Math.round((end - start) / 864e5) + 1, unit = f.get("from") && f.get("from") === f.get("to") ? "hour" : span <= 31 ? "day" : span <= 217 ? "week" : "month";
  const floor = x => { const y = new Date(x); unit === "hour" ? y.setMinutes(0, 0, 0) : y.setHours(0, 0, 0, 0); if (unit === "week") y.setDate(y.getDate() - y.getDay()); if (unit === "month") y.setDate(1); return y; };
  const next = x => { const y = new Date(x); unit === "hour" ? y.setHours(y.getHours() + 1) : unit === "month" ? y.setMonth(y.getMonth() + 1) : y.setDate(y.getDate() + (unit === "week" ? 7 : 1)); return y; };
  const cols = new Map(), stop = new Date(end); stop.setDate(stop.getDate() + 1);
  for (let x = floor(start); x < stop; x = next(x)) cols.set(+x, []);
  for (const m of all) cols.get(+floor(m.at * 1000))?.push(m);
  // Blocks are colored by who won, or by whether the picked player did.
  const KINDS = one ? [["won", "Won"], ["lost", "Lost"], ["tie", "Tie"]] : [["blue", "Blue won"], ["orange", "Orange won"], ["tie", "Tie"]];
  const kind = m => m.winner === -1 ? 2 : one ? +(m.winner !== m.team) : m.winner;
  const tally = list => { const n = [0, 0, 0]; for (const m of list) n[kind(m)]++; return n; };
  const words = list => { const n = tally(list); return KINDS.map(([, l], i) => i < 2 || n[i] ? `${l} ${n[i]}` : "").filter(Boolean).join(" · "); };
  const top = Math.max(1, ...[...cols.values()].map(x => x.length)), step = unit === "hour" ? 6 : cols.size > 7 ? Math.ceil(cols.size / 4) : 1;
  const tip = m => [`Match #${m.id} · ${d.queues[m.queue]}`, `${m.winner === -1 ? "Tie" : `${TEAMS[m.winner]} won${score(m)}`} · ${when(m.at)}`,
    m.mmr[0] !== null && m.mmr[1] !== null ? `Average MMR: Blue ${m.mmr[0]}, Orange ${m.mmr[1]}` : "", one && m.change !== null ? `Their MMR: ${m.change < 0 ? "−" : "+"}${Math.abs(m.change)}` : m.swing ? `Average change: ±${m.swing} MMR` : "",
    m.minutes !== null ? `${count(m.minutes, "minute")} from queue to result` : ""].filter(Boolean).join("\n");
  const block = m => h`<a class="${KINDS[kind(m)][0]}" data-tip="${tip(m)}" href="/match/${m.id}" tabindex="-1" aria-hidden="true"></a>`;
  const column = ([t, list], i) => {
    const x = new Date(+t), last = next(x); last.setDate(last.getDate() - 1);
    const name = unit === "hour" ? x.toLocaleTimeString([], { hour: "numeric" }) : unit === "day" ? fmt(x, { weekday: "short", ...MD }) : unit === "week" ? `${fmt(x, MD)} to ${fmt(last, MD)}` : fmt(x, { month: "long", year: "numeric" });
    const label = unit === "hour" ? name : unit === "month" ? fmt(x, { month: "short", year: "2-digit" }) : fmt(x, MD), about = `${name}\n${count(list.length, "match", "matches")}\n${words(list)}`;
    const q = new URLSearchParams(f); q.set("from", iso(x)); q.set("to", iso(unit === "day" ? x : last));
    const shown = (unit === "hour" ? i : cols.size - 1 - i) % step === 0;
    return h`<div>${!list.length ? "" : unit === "hour" ? h`<b data-tip="${about}">${list.length}</b>` : h`<a class="n" href="/matches?${q}" data-tip="${about}" aria-label="${about.replace(/\n/g, ", ")}. Show only these.">${list.length}</a>`}
      <div class="stack" style="--n:${top}">${top <= 60 ? list.map(block) : tally(list).map((n, k) => n ? h`<i class="${KINDS[k][0]}" style="height:${(258 * n / top).toFixed(1)}px" data-tip="${about}"></i>` : "")}</div><span>${shown ? label : ""}</span></div>`; };
  const n = tally(all), decided = n[0] + n[1], times = all.filter(m => m.minutes !== null && m.minutes < 360).map(m => m.minutes);
  // These shares stay the same when one of them is picked.
  const won = k => timed.filter(RESULTS[k][1]).length, settled = won("blue") + won("orange"), fair = timed.filter(uneven).length;
  const to = (key, value) => { const q = new URLSearchParams(f), on = q.get(key) === `${value}`; on ? q.delete(key) : q.set(key, value); return { on, href: `/matches${`${q}` ? `?${q}` : ""}${on ? "" : "#list"}` }; };
  const net = all.reduce((a, m) => a + (m.change || 0), 0), swing = mean(all.filter(m => m.swing !== null).map(m => m.swing)), unsure = mean(all.filter(m => m.sigma !== null).map(m => m.sigma));
  const both = new Set(timed.map(m => m.queue)).size > 1 ? ", all queues" : "";
  const facts = [["Matches", d.more ? `${all.length}+` : all.length], ...at && !one ? [] : [["Players", d.players]].filter(() => !one), ...one ? [["Record", `${n[0]}-${n[1]}${n[2] ? `-${n[2]}` : ""}`], ["Win rate", share(n[0], decided)], ["MMR change", signed(net)]] : [[`Blue wins${both}`, share(won("blue"), settled), won("blue") && "blue"], [`Orange wins${both}`, share(won("orange"), settled), won("orange") && "orange"], ["Higher MMR team won", share(won("higher"), fair), won("higher") && "higher"], ["Average MMR change", swing === null ? "–" : `±${swing}`]],
    [sigma("Average sigma"), unsure ?? "–"], [hint("Average match time", "From the queue filling up to the result."), times.length ? `${mean(times)} min` : "–"]];
  const heat = Array.from({ length: 7 }, () => Array(24).fill(0)); for (const m of every.filter(inResult)) { const x = new Date(m.at * 1000); heat[x.getDay()][x.getHours()]++; }
  const busy = unit === "hour" ? "" : busiest(heat, at, f);
  const queues = Object.entries(d.queues).map(([id, name]) => [name, all.filter(m => m.queue === +id), to("queue", id)]).filter(x => x[1].length).sort((a, b) => b[1].length - a[1].length);
  const spot = at && `${at[0] === "x" ? "every day at" : dayName(+at[0])} ${hourName(+at.split("-")[1])}`, about = [result() && RESULTS[result()][0], spot].filter(Boolean).join(", ");
  return h`<section class="mgraph"><h2>Matches over time${about ? `: ${about}` : ""}</h2><p class="muted small">${unit === "hour" ? fmt(end, { weekday: "long", month: "long", day: "numeric" }) + ", by the hour each match ended." : `${top > 60 ? "Matches" : "Each block is one match"}, by ${unit}${f.get("from") || f.get("to") ? "" : ", for the last 30 days"}.`} Point at a block for details${top > 60 ? "" : ", or click it to open the match"}.${unit === "hour" ? "" : " Click a number to zoom in."}</p>
    ${d.more ? h`<p class="muted small">Only the newest ${all.length} matches are shown. Pick a shorter range to see older ones.</p>` : ""}
    <div class="tiles">${facts.map(([l, v, key]) => { const inside = h`<span class="cap">${l}</span><b>${v}</b>`; if (!key) return h`<div>${inside}</div>`; const { on, href } = to("result", key); return h`<a class="${on ? "picked" : ""}" href="${href}" data-tip="${on ? "Click to show every match" : "Click to see only these"}">${inside}</a>`; })}</div>
    <div class="key small">${KINDS.map(([c, l], i) => i < 2 || n[i] ? h`<span><i class="${c}"></i>${l}</span>` : "")}</div>
    <div class="cols">${[...cols].map(column)}</div>
    <div class="two">${unit === "hour" ? "" : h`${busy}`}
    <div><h3>By queue</h3><p class="muted small">Matches in each queue, and ${one ? "how they went" : "who won them"}. Click a queue to ${f.get("queue") ? "show them all" : "see only its matches"}.</p>${queues.map(([name, list, { href }]) => h`<a class="qrow" href="${href}"><span>${name}</span><b class="num">${list.length}</b><div style="width:${(100 * list.length / queues[0][1].length).toFixed(1)}%">${tally(list).map((v, k) => v ? h`<i class="${KINDS[k][0]}" style="flex:${v}" data-tip="${KINDS[k][1]} ${v} of ${list.length} ${name} ${list.length === 1 ? "match" : "matches"} (${share(v, list.length)})"></i>` : "")}</div></a>`)}</div></div></section>`;
}
const SCORED = h`<p class="muted small">A score like 2-1 only shows if someone added the match's replays. Without them, the bot only knows which team won.</p>`;
/* What signed-out visitors get in place of the match cards: the same matches, without who played. */
function openList(graph) {
  const list = graph.matches.filter(m => inSlot(m) && inResult(m)).reverse(), shown = page.all || list.length < 24 ? list : list.slice(0, 20);
  return h`<h2 class="mlist" id="list">Matches</h2>${list.length ? h`${SCORED}<div class="blist open">${shown.map(m => h`<a class="mrow" href="/match/${m.id}"><b class="${m.winner === -1 ? "" : `c${m.winner}`}">${m.winner === -1 ? "Tie" : `${TEAMS[m.winner]} won${score(m)}`}</b><span class="grow">${graph.queues[m.queue]} #${m.id} <span class="muted">· ${when(m.at)}</span></span><span class="mm">${m.swing ? `±${m.swing} MMR` : ""}</span></a>`)}
    ${list.length > shown.length ? h`<button type="button" class="chip" data-act="listall">Show all ${list.length}</button>` : ""}</div>
    ${stranger() ? "" : h`<p class="muted">Click a match to open it. You'll need to <a href="${login()}">sign in</a> to see who played.</p>`}` : h`<p class="muted">No matches fit those filters.</p>`}`;
}
function historyPage(d, people, n, graph) {
  const f = new URLSearchParams(location.search), at = i => `/matches/${i}${location.search}`;
  // A deleted queue isn't in the list, unless it's the one being shown.
  const gone = graph ? Object.entries(graph.queues).filter(([id]) => id === f.get("queue") && !(S.queues || S.boards).some(q => q.id === +id)) : [];
  return h`<h1 class="lined">Match history</h1><p class="muted">${S.locked ? h`Match results are open to everyone. ${stranger() ? "Only members" : h`<a href="${login()}">Sign in</a> to`} see who played.` : "Finished and live matches."}</p>
  <form data-form="history" class="tools"><label>Queue<select name="queue">${options([["", "All queues"], ...(S.queues || S.boards).map(q => [q.id, q.name]), ...gone], f.get("queue") || "")}</select></label>
    ${S.locked ? "" : h`<label>Player<select name="player">${options([["", "Everyone"], ...people.map(p => [p.id, p.name])], f.get("player") || "")}</select></label>`}
    <label>From<input type="date" name="from" value="${f.get("from") || ""}"></label><label>To<input type="date" name="to" value="${f.get("to") || ""}"></label>
    <div class="chips">${slot() ? h`<input type="hidden" name="time" value="${slot()}">` : ""}${result() ? h`<input type="hidden" name="result" value="${result()}">` : ""}${!S.me || picky() ? "" : h`<a class="btn chip" href="${historyQuery("/api/matches/export")}" download>Export CSV</a>`}${location.search ? h`<a class="btn chip" href="/matches">Clear</a>` : ""}</div></form>
  ${graph ? matchGraph(graph) : ""}${S.locked ? graph ? openList(graph) : "" : h`${graph ? h`<h2 class="mlist" id="list">Matches</h2>` : ""}${d.matches.length ? SCORED : ""}
  ${!location.search && !n && S.active.length ? h`<div class="mcards">${S.active.map(matchCard)}</div>` : ""}
  <div class="${d.matches.length ? "mcards" : ""}">${d.matches.length ? d.matches.map(matchCard) : h`<p class="muted">${location.search ? "No matches fit those filters." : "No finished matches yet."}</p>`}</div>
  <div class="actions">${n > 0 ? h`<a class="btn" href="${at(n - 1)}">Newer</a>` : ""}${d.more ? h`<a class="btn" href="${at(n + 1)}">Older</a>` : ""}</div>`}`;
}
function versus(c) {
  const [a, b] = c.players, t = c.together, g = c.against;
  return h`<section><h2>You and ${b.name}</h2>${t.games || g.games ? h`<p class="muted small">Every queue added together.</p><div class="stat"><div><span class="muted small">Won together</span><b>${t.wins} of ${t.games}</b></div>
    <div><span class="muted small">Against each other</span><b>${g.wins[0]} - ${g.wins[1]}</b></div></div>` : h`<p class="muted">You haven't played a rated match together yet.</p>`}</section>`;
}
const bars = (list, label) => { const top = Math.max(1, ...list.map(x => x[1])); return h`<div class="bars" role="${list.some(x => x[3]) ? "group" : "img"}" aria-label="${label}">${list.map(([l, n, tip, to]) => { const inside = h`${n && top < 100 ? h`<b>${n}</b>` : ""}<i style="height:calc((100% - 36px) * ${(n / top).toFixed(3)})"></i><span>${l}</span>`, about = `${tip || l}: ${n}`;
  return !to || !n ? h`<div data-tip="${about}">${inside}</div>` : to.href ? h`<a href="${to.href}" data-tip="${about}\nClick to see them" aria-label="${about}">${inside}</a>` : h`<button type="button" class="${page.range === to.range ? "picked" : ""}" data-act="range" data-arg="${to.range}" aria-expanded="${page.range === to.range}" data-tip="${about}\nClick to see who" aria-label="${about}">${inside}</button>`; })}</div>`; };
/* Whether MMR predicts results. Small differences are normal luck, so it only speaks up when they aren't. */
function fairness(f) {
  const verdict = !f.matches ? "" : f.off === 0 ? "That's within normal luck, so the teams look fair." : f.off > 0 ? "That's more than luck explains: favorites win too often, so MMR gaps matter more than the bot thinks." : "That's less than luck explains: favorites lose too often, so MMR says less about results than the bot thinks.";
  const mins = s => s < 60 ? `${s} sec` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} hours`, top = f.reasons.length ? f.reasons[0][1] : 1;
  return h`<section><h2>Are the teams fair?</h2>${!f.matches ? h`<p class="muted">No rated matches yet.</p>` : h`<p class="muted">Before each match, the bot works out who's favored from everyone's MMR. The favored team should have won <b>${f.expected}%</b> of ${count(f.matches, "match", "matches")} and won <b>${f.won}%</b>. ${verdict}</p>
    <div class="scroll"><table><thead><tr><th>Favored team's chance</th><th class="n">Matches</th><th class="n">Should win</th><th class="n">Did win</th></tr></thead><tbody>${f.groups.map(g => h`<tr><td>${g.from}% to ${g.to}%${g.from === 50 ? h` <span class="muted">close to even</span>` : ""}</td><td class="n">${g.matches}</td><td class="n">${g.expected}%</td><td class="n"><b>${g.won}%</b></td></tr>`)}</tbody></table></div>${f.matches < 100 ? h`<p class="muted small">Rows with only a few matches jump around a lot.</p>` : ""}`}</section>
  <section><h2>Why matches get called off</h2>${f.reasons.length ? f.reasons.map(([name, n]) => h`<div class="why"><span>${name}</span><b class="num">${n}</b><div><i style="width:${(100 * n / top).toFixed(1)}%"></i></div></div>`) : h`<p class="muted">None were.</p>`}</section>
  <section><h2>How long queues take to fill</h2>${f.waits.length ? h`<p class="muted">From the first player joining to the last. Half were faster than this.</p><div class="tiles">${f.waits.map(w => h`<div data-tip="From ${count(w.matches, "match", "matches")}"><span class="cap">${w.queue}</span><b>${mins(w.typical)}</b></div>`)}</div>` : h`<p class="muted">Nothing to show yet. The bot started keeping track of this on December 27, 2026.</p>`}</section>`;
}
function activityPage(d) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const key = x => x.toDateString(), perDay = {}, hours = Array(24).fill(0), start = new Date(today); start.setDate(start.getDate() - d.days + 1);
  const matches = d.matches.filter(([, t]) => t * 1000 >= start);   // whole days only, so every chart counts the same matches
  for (const [, t] of matches) { const w = new Date(t * 1000); perDay[key(w)] = (perDay[key(w)] || 0) + 1; hours[w.getHours()]++; }
  const all = Array.from({ length: d.days }, (_, i) => { const x = new Date(today); x.setDate(x.getDate() - d.days + 1 + i); return x; });
  // Skip the empty days before the first match, but always show at least a week.
  const first = all.findIndex(x => perDay[key(x)]), days = all.slice(Math.max(0, Math.min(first < 0 ? d.days : first, d.days - 7))), step = days.length > 7 ? Math.ceil(days.length / 4) : 1;
  const total = d.matches.length + d.cancelled;
  return h`<h1 class="lined">Activity</h1><p class="muted">The last ${d.days} days. Times are in your timezone. Click a bar to see what's in it.</p>
  <div class="tiles" style="margin-top:18px">${[["Matches", matches.length], ["Players", d.players], ["Called off", total ? `${Math.round(100 * d.cancelled / total)}%` : "–"]].map(([l, v]) => h`<div><span class="cap">${l}</span><b>${v}</b></div>`)}</div>
  <section><h2>Matches per day</h2>${bars(days.map((x, i) => [(days.length - 1 - i) % step === 0 ? x.toLocaleDateString([], { month: "short", day: "numeric" }) : "", perDay[key(x)] || 0, x.toLocaleDateString(), { href: `/matches?from=${iso(x)}&to=${iso(x)}` }]), "Matches per day")}</section>
  <section><h2>When matches finish</h2>${bars(hours.map((n, i) => { const l = new Date(2000, 0, 1, i).toLocaleTimeString([], { hour: "numeric" }); return [i % 6 ? "" : l, n, l, { href: `/matches?from=${iso(start)}&time=x-${i}` }]; }), "Matches by hour of the day")}</section>
  ${fairness(d.fairness)}
  <section><h2>Most active</h2>${d.active.length ? h`<table><tbody>${d.active.map(p => h`<tr><td><a class="who" href="/player/${p.id}">${avatar(p)}<span><b>${p.name}</b>${real(p)}</span></a></td><td class="n">${p.games} matches</td></tr>`)}</tbody></table>` : h`<p class="muted">Nobody has played yet.</p>`}</section>
  ${d.queues.filter(q => q.players.length).map(q => { const mmr = q.players.map(p => p.mmr), lo = Math.floor(Math.min(...mmr) / 50) * 50, n = Math.floor((Math.max(...mmr) - lo) / 50) + 1, size = 50 * Math.ceil(n / 24);
    const [on, low] = (page.range || "").split(":").map(Number), here = on === q.id ? q.players.filter(p => p.mmr >= low && p.mmr < low + size) : [];
    return h`<section><h2>${q.name} MMR spread</h2>${bars(Array.from({ length: Math.ceil(n * 50 / size) }, (_, i) => { const from = lo + i * size; return [from, mmr.filter(m => m >= from && m < from + size).length, `${from} to ${from + size - 1}`, { range: `${q.id}:${from}` }]; }), `${q.name} players by MMR`)}
      ${here.length ? h`<div class="blist" data-slide="range-${q.id}"><h3>${low} to ${low + size - 1} MMR</h3>${here.map(p => h`<a class="mrow" href="/player/${p.id}">${avatar(p)}<b class="grow">${p.name}${real(p, q.team_size)}</b><span class="mm">${p.mmr}</span></a>`)}</div>` : ""}</section>`; })}`;
}

