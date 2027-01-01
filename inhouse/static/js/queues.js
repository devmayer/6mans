// ---------- queues and matches ----------
/* When queues really fill up, by weekday and hour where the viewer is. Fetched now and then, since it hardly changes. */
let fillTimes = null;
async function loadTimes() { if (!fillTimes || Date.now() - fillTimes.got > 600000) fillTimes = { ...await api("/api/times"), got: Date.now(), from: base() }; }
function bestTimes(d) {
  if (!d || d.from !== base()) return "";
  const names = Object.entries(d.queues).filter(([id]) => d.fills.some(f => f[0] === +id)), only = names.some(([id]) => +id === page.times) ? page.times : 0;
  const list = d.fills.filter(f => !only || f[0] === only); if (d.fills.length < 5) return "";
  const heat = Array.from({ length: 7 }, () => Array(24).fill(0)); for (const [, t] of list) { const x = new Date(t * 1000); heat[x.getDay()][x.getHours()]++; }
  const top = Math.max(...heat.flat()), hours = Array.from({ length: 24 }, (_, i) => heat.reduce((a, row) => a + row[i], 0)), days = heat.map(row => row.reduce((a, v) => a + v, 0));
  const now = new Date(), today = now.getDay(), day = page.day === "all" || page.day === "week" ? page.day : page.day == null ? today : +page.day;
  const long = i => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: "long" }), to = (a, b) => `${hourName(a % 24)} to ${hourName(b % 24)}`;
  // The best hour of the next 24. The same hour on other days counts a little, since one weekday alone has few queues.
  const score = (d, hr) => heat[d][hr] + hours[hr] / 7, ahead = Array.from({ length: 24 }, (_, i) => { const x = new Date(now); x.setHours(now.getHours() + i, 0, 0, 0); return [score(x.getDay(), x.getHours()), x, i]; });
  const [, next, off] = ahead.reduce((a, b) => b[0] > a[0] ? b : a), nextDay = next.getDay() === today ? "today" : "tomorrow";
  const row = day === "all" ? hours : heat[day] || hours, most = Math.max(...row), run = i => row[i] + (row[i + 1] || 0) + (row[i + 2] || 0), at = row.reduce((a, _, i) => i < 22 && run(i) > run(a) ? i : a, 0);
  const where = day === "all" ? "any day" : `${long(day)}s`, weeks = d.days / 7, dayTop = Math.max(...days);
  const pick = (k, label, share, tip) => h`<button type="button" data-act="timesday" data-arg="${k}" aria-pressed="${k === day}" data-tip="${tip}"><span>${label}</span>${share == null ? "" : h`<i style="--s:${Math.round(100 * share)}%"></i>`}</button>`;
  return h`<section class="times"><h2>Best times to queue</h2>
    <p class="nextup">${off ? h`Next good time: <b>${nextDay} at ${hourName(next.getHours())}</b> <span class="muted">in about ${count(off, "hour")}</span>` : h`<b>Now is a good time.</b> <span class="muted">This is the busiest hour of the next 24</span>`}</p>
    ${names.length > 1 ? h`<div class="chips">${[[0, "All queues"], ...names].map(([id, name]) => h`<button type="button" class="chip" data-act="times" data-arg="${id}" aria-pressed="${+id === only}">${name}</button>`)}</div>` : ""}
    <div class="daypick" role="group" aria-label="Day">${days.map((v, i) => pick(i, i === today ? "Today" : dayName(i), dayTop ? v / dayTop : 0, `${long(i)}: ${count(v, "queue")} filled`))}${pick("all", "Any day", null, "Every day added together")}${pick("week", "Whole week", null, "Every day and hour at once")}</div>
    ${day === "week" ? h`<div class="heat" role="img" aria-label="How many queues filled by weekday and hour">${heat.map((r, i) => h`<span>${dayName(i)}</span>${r.map((v, j) => h`<i class="${v ? "on" : ""}" ${v ? new Safe(`style="--a:${(0.2 + 0.8 * v / top).toFixed(2)}"`) : ""} data-tip="${dayName(i)} ${hourName(j)}: ${v ? count(v, "queue") + " filled" : "none filled"}"></i>`)}`)}<span></span>${[0, 6, 12, 18].map(i => h`<small>${hourName(i)}</small>`)}</div>`
    : most ? h`<p class="says"><b>${to(at, at + 3)}</b> is best on ${where}. ${count(run(at), "queue")} filled then in the last ${d.days} days${day === "all" ? "" : `, about ${(run(at) / weeks).toFixed(1).replace(/\.0$/, "")} each ${long(day)}`}.</p>
      <div class="hoursbars" role="img" aria-label="Queues filled by hour on ${where}">${row.map((v, i) => h`<div class="${i >= at && i < at + 3 ? "good" : ""}${i === now.getHours() && (day === today || day === "all") ? " now" : ""}" data-tip="${to(i, i + 1)}: ${v ? `${count(v, "queue")} filled` : "none filled"}"><em>${v === most ? v : ""}</em><i style="--s:${Math.round(100 * v / most)}%"></i><small>${i % 3 ? "" : hourName(i)}</small></div>`)}</div>`
    : h`<p class="says">No queues filled on ${where} in the last ${d.days} days.</p>`}
    <p class="muted small">From ${count(list.length, "queue")} that filled in the last ${d.days} days. Times are in your timezone.${day === "week" ? " Brighter means more." : " The brighter bars are the best three hours."}</p></section>`;
}
/* A match being played, above the queues. The whole card opens it. */
function playCard(m) {
  const on = m.phase === "live", picked = m.players.some(p => p.team !== null), names = list => list.map(p => h`<span>${avatar(p)}${p.name}${real(p, m.players.length / 2)}</span>`);
  return h`<article class="play"><div class="row"><h3><a class="over" href="/match/${m.id}">${m.queue} #${m.id}</a></h3>${S.me && m.players.some(p => p.id === S.me.id) ? h`<span class="mvp">You're in this one</span>` : ""}<span class="grow"></span><span class="now">${on ? h`<i class="beat"></i>` : ""}${upFrom(on ? m.live_at : m.created_at)}</span></div>
    <p class="muted small">${PHASE[m.phase]}${m.map ? `, ${m.map}` : ""}</p>
    ${picked ? h`<div class="duo">${[0, 1].map(t => h`<div class="t${t}"><b>${TEAMS[t]}${m.skill[t] ? h` <small>${m.skill[t]}</small>` : ""}</b>${names(m.players.filter(p => p.team === t))}</div>`)}</div>${m.players.some(p => p.team === null) ? h`<div class="pool">${names(m.players.filter(p => p.team === null))}</div>` : ""}` : h`<div class="pool">${names(m.players)}</div>`}</article>`;
}
function home() {
  const mine = S.me && S.me.match;
  return h`<h1>Queues</h1>${S.me && S.me.party.length > 1 ? h`<p class="muted">Your party: ${S.me.party.map(p => p.name).join(", ")}. When one of you joins a queue, everyone does.</p>` : ""}
  ${S.active.length ? h`<section class="inplay"><h2>Matches in play</h2><div class="plays">${[...S.active].sort((a, b) => (mine ? (b.id === mine.id) - (a.id === mine.id) : 0) || b.id - a.id).map(playCard)}</div></section>` : ""}
  ${S.queues.length ? h`<div class="queues" style="margin-top:18px">${S.queues.map(q => {
    const inIt = S.me && q.players.some(p => p.id === S.me.id), n = q.players.length;
    return h`<article class="queue"><div class="head"><div><h2>${q.name}</h2><span class="muted small">${q.config.team_size}v${q.config.team_size}, ${q.config.team_size === 1 ? "" : { balanced: "balanced teams, ", random: "random teams, ", captains: "captains pick teams, ", vote: "captains or random by vote, " }[q.config.team_mode]}season ${q.season}${q.config.locked ? ", locked by staff" : ""}</span>${n ? h`<span class="wait small" data-tip="How long the first player in line has been waiting">Waiting ${upFrom(waited(q))}</span>` : ""}</div>
      <span class="num" style="font-size:1.4rem" data-bump="q${q.id}">${n}/${q.size}</span>
      ${S.demo && S.me && !mine ? btn("Fill with bots", "fill", q.id) : ""}
      ${!S.me ? "" : inIt ? btn("Leave queue", "leave", q.id) : h`<button type="button" class="go" data-act="join" data-arg="${q.id}" ${mine || q.config.locked ? new Safe("disabled") : ""}>Join queue</button>`}</div>
      ${S.me && S.me.ranks[q.id] ? myRank(S.me.id, S.me.ranks[q.id]) : ""}
      <div class="seats">${q.players.map(p => h`<div class="seat" data-move="q${q.id} ${p.id}">${who(p, "", q.config.team_size)}<span class="end">${p.mmr}</span></div>`)}
      ${Array.from({ length: Math.max(0, q.size - n) }, () => h`<div class="seat empty">Open spot</div>`)}</div></article>`;
  })}</div>` : h`<p class="muted">There are no queues yet. ${S.me && S.me.staff ? h`<a href="/admin">Create the first one</a>.` : "Ask a staff member to create one."}</p>`}
  ${bestTimes(fillTimes)}
  ${S.recent.length ? h`<section><h2>Latest results</h2>${S.recent.map(game)}</section>` : ""}`;
}

/* Staff and the Replay Copilot role can open each game in 3D. A new game takes the server a little while to read. */
function labLinks(m) {
  const d = page.lab; if (!d) return "";
  const games = Object.entries(d.games);
  return h`${games.length ? h`<div class="actions">${games.map(([n, id]) => h`<a class="btn chip" href="/lab#/replay/${id}">Watch game ${n} in 3D</a>`)}${games.length > 1 ? h`<a class="btn chip" href="/lab#/groups/${m.id}">Whole series</a>` : ""}</div>` : ""}${d.reading.length ? h`<p class="muted small">Getting game ${d.reading.join(" and ")} ready to watch in 3D. It takes about a minute.</p>` : ""}`;
}
/** The coach app's live page, or how to get the app if this browser has never found it running (Replay Copilot's Live match page looks). */
function liveStats() {
  let has = false; try { has = localStorage.getItem("coach-app") === "1"; } catch { /* storage is off */ }
  return has ? h`<a class="btn" href="http://127.0.0.1:8713/" target="_blank" rel="noopener" data-tip="Opens the Replay Copilot app. Nothing there? Start the app first.">Open live stats</a>` : h`<a class="btn" href="/lab#/live" target="_blank">Get live stats</a>`;
}
function matchPage(m, cards) {
  const me = S.me && m.players.find(p => p.id === S.me.id), decided = m.players.some(p => p.team !== null);
  const seat = p => h`<div class="seat" data-move="${p.id}">${who(p, m.phase !== "done" && m.captains.includes(p.id) ? h`<span class="mvp">👑 Captain</span>` : "", m.players.length / 2)}<span class="end">${m.phase === "ready" ? (p.ready ? "Ready" : "") : h`${m.mvp === p.id ? h`<span class="mvp">MVP</span> ` : ""}${p.mmr} ${p.delta === null ? "" : h`${signed(p.delta, true)} <span class="sig" data-tip="${SIGMA}">σ ${p.sigma ?? "–"}</span>`}`}</span></div>${p.game_stats ? h`<p class="line small muted">${GAME.map(([k, l]) => h`<span title="${l}"><b>${p.game_stats[k]}</b> ${l.toLowerCase()}</span>`)}</p>` : ""}`;
  const side = t => h`<div class="side t${t}"${m.phase === "done" && m.winner === t ? h` data-won="1"` : ""}><h2><span>${TEAMS[t]}${m.winner === t ? ` won${score(m)}` : ""}</span><span class="muted num">${m.skill[t] ?? ""}</span></h2>
    ${m.players.filter(p => p.team === t).sort((a, b) => m.captains.includes(b.id) - m.captains.includes(a.id)).map(seat)}</div>`;
  const vote = (kind, choice, label) => {
    const [a, b] = choice.split("-").map(Number), tint = kind === "cancel" ? "inbad" : kind !== "winner" || choice === "tie" ? "" : (b === undefined ? a : +(b > a)) ? "in1" : "in0";
    const v = m.votes[kind][choice] || [];
    return h`<button type="button" class="vote ${tint}" data-bump="${kind} ${choice}" data-value="${v.length}" data-act="vote" data-arg="${JSON.stringify([m.id, kind, choice])}" aria-pressed="${!!me && v.includes(me.id)}" ${me ? "" : new Safe("disabled")}>${label}<small>${v.length} of ${kind === "map" ? m.players.length : m.needed} votes</small></button>`;
  };
  const free = m.players.filter(p => p.team === null), myPick = me && m.turn === me.id;
  const turn = m.players.find(p => p.id === m.turn);
  const block = {
    ready: () => h`${m.open ? h`<p>Someone dodged. Waiting ${timer(m.deadline)} for ${m.open === 1 ? "a sub" : `${m.open} subs`} to join the queue.</p>` : h`<p>Everyone has ${timer(m.deadline)} to ready up.</p>`}<div class="seats match-seats">${m.players.map(seat)}</div>${me && !me.ready ? h`<div class="actions">${btn("Ready", "ready", m.id, "go")}${btn("Decline", "decline", m.id, "bad")}</div>` : ""}`,
    teamvote: () => h`<p>Vote on this match. ${timer(m.deadline)} left.</p>${m.deciding.includes("team") ? h`<p>How should teams be picked?</p><div class="actions">${vote("team", "captains", "Captains pick")}${vote("team", "random", "Random teams")}</div>` : ""}${m.deciding.includes("mmr") ? h`<p class="muted">MMR is on. To play without it, ${m.needed} of you need to agree.</p><div class="actions">${vote("mmr", "off", "Disable MMR")}</div>` : ""}<div class="seats match-seats">${m.players.map(seat)}</div>`,
    draft: () => h`<p>${myPick ? "Your pick." : `${turn.name} is picking.`} ${timer(m.deadline)} left, then the highest rated player is chosen.</p><div class="seats match-seats">${free.map(p => h`<div class="seat" data-move="${p.id}">${who(p)}<span class="end">${myPick ? btn("Pick", "pick", JSON.stringify([m.id, p.id]), "go") : p.mmr}</span></div>`)}</div>`,
    mapvote: () => h`<p>Vote for the map. ${timer(m.deadline)} left.</p><div class="actions">${m.maps.map(x => vote("map", x, x))}</div>`,
    gather: () => h`<p>Teams are set. Join any voice channel in Discord and you'll be moved to your team's channel. Starts anyway in ${timer(m.deadline)}.</p><p>Still missing: ${m.players.filter(p => !m.here.includes(p.id)).map(p => p.name).join(", ")}</p><div class="actions">${vote("start", "yes", "Start without waiting")}</div>`,
    live: () => m.report_mode === "staff" ? h`<p>Play your match. Staff will record the result.</p>` : h`<p>${m.staff_needed ? `${m.staff_needed === "tie" ? "Votes are tied" : "Nobody voted"}, so an admin has been pinged. A majority vote still settles it.` : m.voting ? h`Who won? Most votes wins. Voting closes in ${timer(m.deadline)}, or once ${m.needed} players agree.` : `Play your ${m.best_of > 1 ? `best of ${m.best_of}` : "match"}, then vote for the team that won.`}</p><div class="actions">${m.results.map(c => vote("winner", c, outcome(c)))}</div>`,
    done: () => me ? h`<p>${m.winner === -1 ? "You tied." : me.team === m.winner ? "You won." : "You lost."} ${m.ranked ? `Your rating went from ${me.mmr} to ` : "MMR was off, so ratings didn't change."}${m.ranked ? h`<b data-count="${me.mmr},${me.after}">${me.after}</b>.` : ""} <a href="/">Back to queues</a></p>
      <div class="actions">${m.rematch ? h`<a class="btn go" href="/match/${m.rematch}">Go to rematch</a>` : m.rematch_open ? h`<button type="button" class="vote" data-act="rematch" data-arg="${m.id}" aria-pressed="${(m.votes.rematch.yes || []).includes(me.id)}">Rematch<small>${(m.votes.rematch.yes || []).length} of ${m.needed} votes, same teams</small></button>` : ""}</div>
      ${m.mvp_open ? h`<p>Who was MVP?</p><div class="actions">${m.players.filter(p => p.id !== me.id).map(p => { const v = m.votes.mvp[p.id] || []; return h`<button type="button" data-act="mvp" data-arg="${JSON.stringify([m.id, p.id])}" aria-pressed="${v.includes(me.id)}">${p.name}${v.length ? ` (${v.length})` : ""}</button>`; })}</div>` : ""}` : "",
    cancelled: () => h`<p>${m.reason}. No ratings changed. <a href="/">Back to queues</a></p>`,
  }[m.phase]();
  const cancelable = ["teamvote", "draft", "mapvote", "gather", "live"].includes(m.phase);
  const live = me && S.me.lab_see && !["done", "cancelled"].includes(m.phase) ? liveStats() : "";
  return h`<div class="row mhead"><h1 data-phase="${m.phase}">${m.queue} #${m.id}</h1>${live}</div><p class="muted">${PHASE[m.phase]}${m.phase === "live" ? h` for ${upFrom(m.live_at)}` : ""}${m.map ? `, ${m.map}` : ""}${m.method && m.team_size > 1 && m.phase !== "draft" ? `, ${LABEL[m.method].toLowerCase()}${m.method === "captains" ? "" : " teams"}` : ""}${m.ranked ? "" : ", MMR off"}${m.finished_at ? `, ${when(m.finished_at)}` : ""}</p>
  ${m.transcript && S.me ? h`<div class="actions"><a class="btn chip" href="/transcript/${m.id}">Read transcript</a></div>` : ""}
  ${m.games.length ? h`<p class="games">Games: ${m.games.map((g, i) => h`${i ? ", " : ""}<span class="c${g.winner}">${TEAMS[g.winner]} ${Math.max(...g.score)}-${Math.min(...g.score)}</span>`)}</p>` : ""}${labLinks(m)}
  ${m.phase === "live" && m.scoreboards ? h`<p class="muted">You can also post a screenshot of the scoreboard in the match's Discord channel after each game.</p>` : ""}
  ${m.replays && S.me && (me || S.me.staff) ? h`<label class="drop"><b>Add replays</b><span class="muted small">${m.phase === "live" ? "Scores each game and saves everyone's stats." : "Fills in everyone's stats. It won't change who won."} Find them in Documents\\My Games\\Rocket League\\TAGame\\Demos.</span><input type="file" accept=".replay" multiple data-replays="${m.id}"></label>` : ""}
  ${block ? h`<div class="${m.phase === "done" ? "after" : ""}">${block}</div>` : ""}${m.card ? h`<section class="report"><h2>Report card</h2><a href="/api/matches/${m.id}/card.png?v=${m.card}" target="_blank"><img class="card" src="/api/matches/${m.id}/card.png?v=${m.card}" alt="Report card for match ${m.id}: each game's score and everyone's points, goals, assists, saves and shots"></a></section>` : ""}${decided ? h`<div class="court">${side(0)}<div class="mid"><span>${m.phase === "done" && m.winner === -1 ? "Tie" : "vs"}</span></div>${side(1)}</div>${m.phase === "done" ? h`<p class="cap swing">${swing(m)}</p>` : ""}` : ""}${playerCards(m, cards)}
  ${me && cancelable ? h`<div class="actions">${vote("cancel", "yes", "Cancel match")}</div>` : ""}
  ${S.me && S.me.staff ? staffTools(m) : ""}`;
}
function staffTools(m) {
  const active = !["done", "cancelled"].includes(m.phase), teams = m.players.every(p => p.team !== null);
  return h`<section class="box"><h3>Staff</h3><div class="actions">
    ${teams ? [["team1", "Blue Team won"], ["team2", "Orange Team won"], ["tie", "Tie"]].map(([k, l]) => btn(l, "result", JSON.stringify([m.id, k]), { team1: "in0", team2: "in1" }[k] || "")) : ""}
    ${m.phase !== "cancelled" ? btn(active ? "Cancel match" : "Void match", "result", JSON.stringify([m.id, "cancel"]), "inbad") : ""}</div>
    ${m.phase === "done" ? h`<p class="muted small">You'll see what changes before anything is saved. Later matches this season are recalculated.</p>
    <form data-form="replace" data-arg="${m.id}" class="plain"><div class="fields"><label>Listed player<select name="out">${m.players.map(p => h`<option value="${p.id}">${p.name}</option>`)}</select></label>
      <label>Who really played (Discord user ID)<input name="new" inputmode="numeric" required></label></div><div class="actions"><button>Replace player</button></div></form>` : ""}
    ${active ? h`<form data-form="sub" data-arg="${m.id}" style="padding:0;border:0"><div class="fields"><label>Take out<select name="out">${m.players.map(p => h`<option value="${p.id}">${p.name}</option>`)}</select></label>
      <label>Bring in (Discord user ID)<input name="new" inputmode="numeric" required></label></div><div class="actions"><button>Swap player</button></div></form>` : ""}</section>`;
}

