// ---------- leaderboards ----------
// Leaderboard columns: heading, sort value, and what the cell shows if that differs.
const pct = p => p.games ? 100 * p.wins / p.games : 0;
const plus = n => `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n)}`;
const winRate = p => h`<span class="wr" style="--h:${Math.min(120, pct(p) * 1.8).toFixed(0)}">${pct(p).toFixed(1)}%</span>`;
const STATS = {
  day: ["Past 24h", p => p.day.change, spark], mmr: ["MMR", p => p.mmr], sigma: ["Sigma", p => p.sigma], wl: ["W/L", p => p.wins - p.losses, p => `${p.wins} - ${p.losses}`],
  wins: ["Wins", p => p.wins], losses: ["Losses", p => p.losses], games: ["Games", p => p.games], streak: ["Streak", p => p.streak],
  peak: ["Peak MMR", p => p.peak], best: ["Best win streak", p => p.best_streak], rate: ["Win rate", pct, winRate],
};
const GAME = [["score", "Points"], ["goals", "Goals"], ["assists", "Assists"], ["saves", "Saves"], ["shots", "Shots"]];
// The columns this person picked. "stats" is from before sigma was one, so it's added to those.
function shownStats() {
  try {
    const now = JSON.parse(localStorage.getItem("columns")), old = JSON.parse(localStorage.getItem("stats"));
    const picked = Array.isArray(now) ? now : Array.isArray(old) ? [...old, "sigma"] : null;
    if (picked) return Object.keys(STATS).filter(k => picked.includes(k));
  } catch { }
  return ["day", "mmr", "sigma", "wl", "rate"];
}
function spark(p) {
  // One evenly spaced step per match, so a busy evening stays readable. The picture stretches; strokes and dots don't.
  const W = 240, H = 44, d = p.day, n = d.points.length, tone = d.change > 0 ? "up" : d.change < 0 ? "down" : "flat";
  const box = inside => h`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${inside}</svg>`;
  if (!n) return h`<span class="spark flat" title="No rated matches in the past 24 hours">${box(h`<line class="base" x1="4" x2="${W - 4}" y1="${H / 2}" y2="${H / 2}"/>`)}<b>–</b></span>`;
  const all = [d.start, ...d.points.map(x => x[1])], lo = Math.min(...all), hi = Math.max(...all), span = Math.max(20, hi - lo), mid = (hi + lo) / 2;
  const y = v => +(H / 2 - (v - mid) / span * (H - 12)).toFixed(1), x = i => +(4 + i / n * (W - 8)).toFixed(1), gap = (W - 8) / n;
  const line = "M" + all.map((v, i) => `${x(i)} ${y(v)}`).join("L"), delta = q => q[2], won = d.points.filter(q => delta(q) > 0).length, lost = d.points.filter(q => delta(q) < 0).length;
  return h`<span class="spark ${tone}" role="img" aria-label="${d.start} to ${all.at(-1)} over ${n} match${n === 1 ? "" : "es"} in the past 24 hours">${box(h`<path class="fill" d="${line}V${H}H4Z"/><line class="base" x1="4" x2="${W - 4}" y1="${y(d.start)}" y2="${y(d.start)}"/><path d="${line}"/>
    ${d.points.map((q, i) => h`${n > 30 ? "" : h`<path class="pt ${delta(q) > 0 ? "up" : delta(q) < 0 ? "down" : ""}" d="M${x(i + 1)} ${y(q[1])}h.01"/>`}<rect class="hit" x="${x(i + 1) - gap / 2}" width="${gap}" y="0" height="${H}" data-tip="${plus(delta(q))} to ${q[1]} MMR, ${when(q[0])}"/>`)}`)}<b>${plus(d.change)}<small>${won}<span class="up">W</span> ${lost}<span class="down">L</span></small></b></span>`;
}
function sorted(d) {
  const { key, down } = page.sort || {};
  return key ? [...d.players].sort((a, b) => (STATS[key][1](a) - STATS[key][1](b)) * (down ? -1 : 1) || a.position - b.position) : d.players;
}
const PER_PAGE = 25;
function pager(at, pages, total) {
  if (pages < 2) return "";
  const near = Array.from({ length: pages }, (_, i) => i).filter(i => i === 0 || i === pages - 1 || Math.abs(i - at) < 2);
  return h`<div class="leaves" role="navigation" aria-label="Leaderboard pages"><span class="muted small">${at * PER_PAGE + 1} to ${Math.min(total, (at + 1) * PER_PAGE)} of ${total} players</span>
    <div class="chips"><button type="button" class="chip" data-act="leaf" data-arg="${at - 1}" ${at ? "" : new Safe("disabled")}>Previous</button>
    ${near.map((i, k) => h`${k && i - near[k - 1] > 1 ? h`<span class="muted">…</span>` : ""}<button type="button" class="chip" data-act="leaf" data-arg="${i}" aria-label="Page ${i + 1}" ${i === at ? new Safe('aria-current="page"') : ""}>${i + 1}</button>`)}
    <button type="button" class="chip" data-act="leaf" data-arg="${at + 1}" ${at < pages - 1 ? "" : new Safe("disabled")}>Next</button></div></div>`;
}
function podium(w) {
  // Awards name people without their rank, which belongs to one queue
  const name = p => { const inside = h`${avatar(p)}<b>${p.name}</b>${real(p)}`; return S.locked ? h`<span class="who">${inside}</span>` : h`<a class="who" href="/player/${p.id}">${inside}</a>`; };
  const award = (title, people, text) => people && people.length ? h`<div class="award"><span class="cap">${title}</span>${people.map(name)}<b>${text}</b></div>` : "";
  return h`<section class="wrapup"><h2>Season ${w.season} final results</h2>
    ${w.top.length ? h`<div class="podium">${w.top.map((p, i) => h`<div class="step s${i + 1}"><span class="place p${i + 1}">#${i + 1}</span>${who(p)}<b>${p.mmr} MMR</b><span class="muted small">${p.wins}-${p.losses}</span></div>`)}</div>` : ""}
    <div class="awards">${w.gained ? award("Most improved", w.gained[1], `+${w.gained[0]} MMR`) : ""}${w.duo ? award("Best duo", w.duo.players, `Won ${w.duo.wins} of ${w.duo.games} together`) : ""}${w.streak ? award("Longest win streak", w.streak[1], `${w.streak[0]} in a row`) : ""}</div></section>`;
}
function champions(d) {
  return d.champions && d.champions.length && d.season === d.queue.season ? h`<p class="champs"><span class="cap">Past winners</span>${d.champions.map(c => h`<button type="button" class="chip" data-act="oldseason" data-arg="${c.season}">Season ${c.season}: ${c.name}</button>`)}</p>` : "";
}
function leaderboardPage(d) {
  const pages = Math.ceil(d.players.length / PER_PAGE), at = Math.max(0, Math.min(page.leaf || 0, pages - 1)), shown = sorted(d).slice(at * PER_PAGE, (at + 1) * PER_PAGE);
  const keys = Object.keys(STATS), on = shownStats(), manage = page.manage && d.season === d.queue.season, sort = page.sort || { key: "mmr", down: true };
  const tips = { sigma: SIGMA, streak: STREAK }, about = k => tips[k] ? h` data-tip="${tips[k]}"` : "";
  const head = k => h`<th class="n" aria-sort="${sort.key === k ? (sort.down ? "descending" : "ascending") : "none"}"><button type="button" data-act="sort" data-arg="${k}"${about(k)}>${STATS[k][0]}${sort.key === k ? (sort.down ? " ↓" : " ↑") : ""}</button></th>`;
  const row = p => { const open = !manage && page.open === p.id, picked = manage && page.picked.has(p.id); return h`<tr class="line ${picked ? "picked" : ""} ${S.me && p.id === S.me.id ? "me" : ""}" data-row="${p.id}" data-act="open" data-arg="${p.id}"><td><span class="place p${p.position}">#${p.position}</span></td><td>${who(p, "", d.queue.config ? d.queue.config.team_size : d.queue.team_size)}</td>${on.map(k => h`<td class="n"${k === "day" && p.day.points.length ? h` data-act="day" data-arg="${p.id}"` : ""}>${(STATS[k][2] || STATS[k][1])(p)}</td>`)}<td class="n">${manage ? h`<input type="checkbox" data-act="open" data-arg="${p.id}" aria-label="Select ${p.name}" ${picked ? new Safe("checked") : ""}>` : h`<button type="button" class="more" data-act="open" data-arg="${p.id}" aria-expanded="${open}" aria-label="Details for ${p.name}">${open ? "▴" : "▾"}</button>`}</td></tr>
    ${open ? h`<tr class="detail"><td colspan="${on.length + 3}"><div data-slide="open-${p.id}">${details(d, p)}</div></td></tr>` : ""}`; };
  return h`<h1 class="lined">${d.queue.name} leaderboard</h1>
  <div class="tabs">${(S.queues || S.boards).map(q => h`<a class="btn" href="/leaderboard/${q.id}" ${q.id === d.queue.id ? new Safe('aria-current="page"') : ""}>${q.name}</a>`)}</div>
  <div class="tools"><details class="choose-stats grow"${page.choosing ? new Safe(" open") : ""}><summary>Choose stats <span class="muted">${on.length} of ${keys.length} shown</span></summary><div class="chips">${keys.map(k => h`<button type="button" class="chip" data-act="stat" data-arg="${k}"${about(k)} aria-pressed="${on.includes(k)}">${STATS[k][0]}</button>`)}</div></details>
    ${d.queue.season > 1 ? h`<label><span class="cap">Season</span><select id="season">${Array.from({ length: d.queue.season }, (_, i) => d.queue.season - i).map(n => h`<option ${n === d.season ? new Safe("selected") : ""}>${n}</option>`)}</select></label>` : ""}
    <div class="chips">${S.me ? h`<button type="button" class="chip" data-act="csv">Download CSV</button>` : ""}${S.me && S.me.staff && d.season === d.queue.season ? h`<button type="button" class="chip" data-act="manage" aria-pressed="${!!manage}">Edit stats</button>` : ""}</div></div>
  ${manage ? manageBox(d) : ""}
  ${d.wrap ? podium(d.wrap) : champions(d)}
  ${d.players.length ? h`<div class="scroll board"><table><thead><tr><th>Rank</th><th>Player</th>${on.map(head)}<th></th></tr></thead><tbody>${shown.map(row)}</tbody></table></div>${pager(at, pages, d.players.length)}
  ${d.queue.placements ? h`<p class="muted small">Players still in placements are listed last.</p>` : ""}` : h`<p class="muted">Nobody has finished a match this season.</p>`}`;
}
function manageBox(d) {
  const f = page.edit || (page.edit = { stat: "mmr", action: "add", value: "" }), n = page.picked.size;
  return h`<form data-form="stats" data-arg="${d.queue.id}"><h3>Edit stats</h3><p class="muted small">Pick players in the table, or none to change everyone. You'll see the changes before they're saved.</p>
    <div class="fields"><label>Stat<select name="stat">${options(Object.entries(EDITABLE), f.stat)}</select></label>
    <label>Change<select name="action">${options([["set", "Set to"], ["add", "Add"], ["subtract", "Subtract"], ["multiply", "Multiply by"], ["reset", "Reset"]], f.action)}</select></label>
    <label>Amount<input name="value" type="number" step="any" value="${f.value}"></label></div>
    <div class="actions"><button class="go">Preview for ${n ? `${n} player${n === 1 ? "" : "s"}` : "everyone"}</button><a class="btn" href="/api/admin/queues/${d.queue.id}/sheet" download>Download to edit</a><label class="btn">Import CSV<input type="file" id="sheet" accept=".csv,text/csv" class="unseen"></label></div></form>`;
}
function details(d, p) {
  const mine = page.detail && page.detail.id === p.id ? page.detail.queues.find(q => q.id === d.queue.id) : null, ready = mine && d.season === d.queue.season && !S.locked;
  const tile = (name, value, key, tip) => numberTile("tiles", name, value, { key: ready && value ? key : "", tip });
  return h`${S.locked ? h`<p class="muted"><a href="${login()}">Sign in</a> to see graphs and match history.</p>` : h`<div class="row"><span class="grow"></span><a class="btn chip" href="/player/${p.id}">View detailed stats</a></div>`}
  ${S.locked ? "" : d.season !== d.queue.season ? h`<p class="muted">Graphs are only shown for the current season.</p>` : !page.detail || page.detail.id !== p.id ? h`<p class="muted">Loading…</p>` : h`${rankBar(ready && mine.climb)}${perfBox(mine ? mine.graph : [])}`}
  ${ready && page.day && p.day.points.length ? listBox(mine, "day", p.id) : ""}
  <div class="tiles">${tile("Rank", p.position)}${tile("MMR", p.mmr)}${ready && p.day.points.length ? h`<button type="button" data-act="day" data-arg="${p.id}" aria-expanded="${!!page.day}"><span class="cap">Past 24h</span><b>${plus(p.day.change)}</b></button>` : tile("Past 24h", plus(p.day.change))}${tile("Win rate", winRate(p))}${tile("W/L", `${p.wins} - ${p.losses}`)}${tile("Peak MMR", p.peak, "peak")}${tile(sigma("Sigma"), p.sigma)}${tile("Wins", p.wins, "wins")}${tile("Losses", p.losses, "losses")}${tile("Streak", p.streak, "streak", STREAK)}${tile("Best win streak", p.best_streak, "best")}${tile("Games", p.games, "games")}</div>${ready ? h`${listBox(mine, "tiles")}<p class="muted small">Click a number to see the matches behind it.</p>` : ""}`;
}
function perfBox(g, name = "MMR") {
  return h`<div class="perf"><div class="row"><h3 class="grow">${name}</h3>${g.length ? h`<div class="chips">${[["game", "Per game"], ["date", "By date"]].map(([k, l]) => h`<button type="button" class="chip" data-act="axis" data-arg="${k}" aria-pressed="${(page.axis || "game") === k}">${l}</button>`)}</div>` : ""}</div>
  ${g.length ? h`${perfChart(g)}${page.point ? pointBox(page.point) : h`<p class="muted small">Click a point to see that match.</p>`}` : h`<p class="muted">No rated matches with this bot yet.</p>`}</div>`;
}
/* The match behind the point someone clicked: everyone in it, and what it did to their MMR. */
function pointBox({ id, match: m }) {
  if (!m) return h`<div class="point" data-slide="point"><p class="muted">Loading match #${id}…</p></div>`;
  const stats = m.players.some(p => p.game_stats), games = m.players.find(p => p.game_stats)?.game_stats.games;
  const row = p => h`<tr><td><a class="c${p.team}" href="/player/${p.id}"><b>${p.name}</b></a>${real(p, m.players.length / 2)}${m.mvp === p.id ? h` <span class="mvp">MVP</span>` : ""}</td><td class="n">${p.delta === null ? "–" : signed(p.delta)}</td><td class="n">${p.mmr}${p.after === null ? "" : ` → ${p.after}`}</td><td class="n">${p.sigma ?? "–"}</td>${stats ? GAME.map(([k]) => h`<td class="n">${p.game_stats ? p.game_stats[k] : "–"}</td>`) : ""}</tr>`;
  return h`<div class="point" data-slide="point"><div class="row"><div class="grow"><h3 class="${m.winner === -1 ? "" : `c${m.winner}`}">${m.winner === -1 ? "Tie" : `${TEAMS[m.winner]} won${score(m)}`}</h3><span class="muted small">${m.queue} #${m.id}${m.map ? ` · ${m.map}` : ""} · ${when(m.finished_at)}</span></div>
    <div class="chips"><a class="btn chip" href="/match/${m.id}">Full match page</a><button type="button" class="chip" data-act="point" data-arg="${m.id}">Close</button></div></div>
    <div class="scroll"><table><thead><tr><th>Player</th><th class="n">MMR change</th><th class="n">MMR</th><th class="n">${sigma("Sigma")}</th>${stats ? GAME.map(([, l]) => h`<th class="n">${l}</th>`) : ""}</tr></thead>
    <tbody>${[...m.players].sort((a, b) => (b.team === m.winner) - (a.team === m.winner) || a.team - b.team).map(row)}</tbody></table></div>
    ${stats ? games > 1 ? h`<p class="muted small">Points to shots are totals for ${games} games.</p>` : "" : h`<p class="muted small">No goals or saves for this match, because nobody added its replays.</p>`}</div>`;
}
const SIZES = { "Ranked Duel": "1v1", "Ranked Doubles": "2v2", "Ranked Standard": "3v3" }, sized = l => SIZES[l] || l.replace("Ranked ", "");
/* A player's ranked MMR, one playlist at a time. Clicking a point opens that game. */
function rankedBox(p, share) {
  const all = page.moves || [], lists = [...new Set(all.map(x => x[1]))].map(l => [l, all.filter(x => x[1] === l)]).sort((a, b) => b[1].length - a[1].length), on = (lists.find(l => l[0] === page.rk) || lists[0] || [])[0];
  if (!on) return share > 1 ? h`<div class="perf"><h3>Ranked MMR</h3><p class="muted">No ranked matches with a known MMR yet. Each one the app sends, with ranks turned on, becomes a point here.</p></div>` : "";
  const g = lists.find(l => l[0] === on)[1].map(([at, , before, after, guid], i, list) => ({ id: guid, finished_at: at, after: after[2], delta: before ? after[2] - before[2] : i ? after[2] - list[i - 1][3][2] : 0 }));
  return h`<div class="perf"><div class="row"><h3 class="grow">Ranked ${sized(on)} MMR</h3>${lists.length > 1 ? h`<div class="chips">${lists.map(([l]) => h`<button type="button" class="chip" data-act="rk" data-arg="${l}" aria-pressed="${l === on}">${sized(l)}</button>`)}</div>` : ""}</div>
    ${perfChart(g, true)}<p class="muted small">Click a point to open that game.</p></div>`;
}
function perfChart(g, ranked) {
  const byDate = page.axis === "date", ys = [g[0].after - g[0].delta, ...g.map(m => m.after)], hi = Math.max(...ys), n = g.length, short = s => new Date(s * 1000).toLocaleDateString([], { month: "short", day: "numeric" });
  const spots = [...new Set([0, 1, 2, 3, 4].map(k => Math.round(k * n / 4)))], first = g[0].finished_at, x = byDate ? [first - 1, ...g.map(m => m.finished_at)] : null;
  const ticks = byDate ? [...new Map(spots.map(i => [short(x[i]), i]))].map(([t, i]) => [i, t]) : spots.filter(i => i).map(i => [i, `${i}`]);
  return chart(ranked ? "ranked" : "mmr", "lines", { height: 260, area: true, x, xticks: ticks, marks: [[hi, `Peak ${hi}`, "#f0a500"]], on: page.point && !ranked ? g.findIndex(m => m.id === page.point.id) + 1 : null, name: `MMR from ${ys[0]} to ${ys.at(-1)} over ${count(n, "match", "matches")}`,
    series: [{ name: "MMR", color: "#4db2ff", values: ys }], dots: ["", ...g.map(m => m.delta > 0 ? "var(--good)" : m.delta < 0 ? "var(--two)" : "#4db2ff")],
    says: ["Before these matches", ...g.map(m => `${ranked ? "" : `Match #${m.id}: `}${plus(m.delta)}\n${when(m.finished_at)}\nClick to ${ranked ? "open it" : "see it below"}`)], act: ranked ? "game" : "point", args: [null, ...g.map(m => `${m.id}`)] });
}
function downloadCsv(d) {
  // A leading quote stops spreadsheets running a name that starts like a formula.
  const cell = v => `"${String(v).replace(/^(?=[=+\-@\t\r])/, "'").replace(/"/g, '""')}"`;
  const rows = [["Rank", "Player Name", "MMR", "Wins", "Losses", "Total Games", "Win Rate", "Streak", "Peak MMR", "Peak Streak", "24h Change", "Player ID"].join(),
    ...d.players.map(p => [p.position, cell(p.name), p.mmr, p.wins, p.losses, p.games, `${pct(p).toFixed(1)}%`, p.streak, p.peak, p.best_streak, p.day.change, `"=""${p.id}"""`].join())];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + rows.join("\r\n")], { type: "text/csv" }));
  a.download = `${d.queue.name.replace(/[^\w-]+/g, "_")}_leaderboard.csv`; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
// Clicks that only change how the leaderboard is shown.
const VIEW = {
  oldseason: n => { page.season = +n; page.leaf = 0; return render(); },
  problems: () => { page.log = { ...page.log, problems: !page.log.problems, before: 0 }; return render(); },
  older: t => { page.log.before = t; return render(true); }, newest: () => { page.log.before = 0; return render(); },
  sort: k => { const s = page.sort || { key: "mmr", down: true }; page.sort = { key: k, down: s.key === k ? !s.down : true }; page.leaf = 0; },
  leaf: n => { page.leaf = +n; page.open = null; setTimeout(() => { const top = $(".board"); if (top && top.getBoundingClientRect().top < 0) top.scrollIntoView(); }); },
  stat: k => { page.choosing = true; const s = shownStats(); localStorage.setItem("columns", JSON.stringify(s.includes(k) ? s.filter(x => x !== k) : [...s, k])); },
  manage: () => { page.manage = !page.manage; page.picked = page.picked || new Set(); },
  managing: id => { const q = page.player.queues.find(x => x.id === page.pq) || page.player.queues[0]; go(`/leaderboard/${q.id}`); page.manage = true; page.picked = new Set([id]); },
  open: async id => {
    if (page.manage) { page.picked.has(id) ? page.picked.delete(id) : page.picked.add(id); return; }
    page.open = page.open === id ? null : id; page.point = page.list = null; page.day = true; page.all = false;
    if (!page.open || S.locked || (page.detail && page.detail.id === id)) return;
    await redraw();
    page.detail = await api(`/api/players/${encodeURIComponent(id)}`);
  },
  axis: k => { page.axis = k; }, rk: l => { page.rk = l; }, game: id => { location.href = `/lab#/replay/${encodeURIComponent(id)}/results`; },
  point: async id => {
    if (page.point && page.point.id === +id) { page.point = null; return; }
    const here = page, point = here.point = { id: +id };
    await redraw();
    try { point.match = await api(`/api/matches/${id}`); } catch (err) { if (here.point === point) here.point = null; throw err; }
  },
  // The matches behind a number, right under it.
  list: async arg => {
    page.all = false;
    if (page.list === arg) { page.list = null; return; }
    const here = page; here.list = arg;
    if (page.player && /:(mvps|met|stat|beat|lost|faced|team)/.test(arg)) {
      await redraw();
      try { const got = await extras(); here.extra = got; } catch (err) { if (here.list === arg) here.list = null; throw err; }
    }
    setTimeout(() => { const box = $(`[data-slide="list-${arg.split(":")[0]}"]`); if (page === here && box) box.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" }); }, 380);
  },
  listall: () => { page.all = true; },
  day: async id => {
    if (page.manage || S.locked || page.board.season !== page.board.queue.season) return VIEW.open(id);
    if (page.open !== id) return VIEW.open(id);   // opening a player shows it
    page.day = !page.day;
  },
  range: arg => { page.range = page.range === arg ? null : arg; },
  csv: () => S.me && downloadCsv(page.board),
  matchday: d => {
    page.mday = d === "all" ? d : +d;
    const f = new URLSearchParams(location.search); if (f.has("time")) { f.delete("time"); go(`/matches${`${f}` ? `?${f}` : ""}`); }
  },
  zoom: src => {   // a docs picture, over the page. A click anywhere or Esc closes it
    const box = document.createElement("dialog"), img = new Image(), shut = document.createElement("button");
    img.src = src; img.alt = [...document.querySelectorAll(".docpic img")].find(i => i.getAttribute("src") === src)?.alt || ""; shut.type = "button"; shut.textContent = "Close"; shut.className = "go";
    box.className = "zoomed"; box.setAttribute("aria-label", "Bigger picture"); box.append(img, shut); box.onclick = () => box.close(); box.onclose = () => setTimeout(() => box.remove(), 200);
    document.body.append(box); box.showModal();
  },
  pq: id => { page.pq = +id; page.point = page.list = null; }, mq: id => { page.mq = +id; },
  mopen: id => { page.mopen = page.mopen === +id ? null : +id; },
  msort: k => { const s = page.msort || { key: "all", down: true }; page.msort = { key: k, down: s.key === k ? !s.down : true }; },
};
const boardHtml = () => page.player ? playerPage(page.player, page.vs) : page.board ? S.locked ? welcome(page.board) : leaderboardPage(page.board) : page.activity ? activityPage(page.activity) : page.open_history ? historyPage(null, [], 0, page.open_history) : page.past ? historyPage(...page.past) : null;
const drawBoard = () => { const html = boardHtml(); if (html) draw($("#view"), html); };
/* Draw again after a click, once anything that's going away has slid shut. */
/* Graphs fit their room: draw again when the window or the menu changes size. */
let roomWas = 0;
new ResizeObserver(() => { const w = $("#view").clientWidth; if (w === roomWas) return; roomWas = w; clearTimeout(drawBoard.wait); if ($("#view svg.big")) drawBoard.wait = setTimeout(drawBoard, 120); }).observe($("#view"));
async function redraw() { const here = page, html = boardHtml(); if (html) await closing($("#view"), html); if (page === here) drawBoard(); }

