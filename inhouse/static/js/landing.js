// ---------- front page for people who aren't signed in ----------
/* Drawn once, so the film and what someone is trying out stay as they are. Everything that changes has a spot of its own, filled by landingLive(). */
const filmFile = name => $("meta[name='charts']").content.replace("charts.js", name);
const SIX = [["Whiff", 1120], ["Backboard", 1060], ["Dribbles", 1015], ["Demo Dan", 985], ["Boostless", 930], ["Flipreset", 870]];
const HALVES = (() => { const out = []; for (let a = 1; a < 6; a++) for (let b = a + 1; b < 6; b++) out.push([0, a, b]); return out; })();   // the ten ways to split six players
const FROM = [["d", "D", 0], ["c", "C", 900], ["b", "B", 970], ["a", "A", 1025], ["s", "S", 1050], ["splus", "S+", 1100]];
const teamSkill = list => .75 * list.reduce((a, v) => a + v, 0) / list.length + .25 * Math.max(...list);   // the same sum as rating.py: the average, pulled towards the best player
let front = null;

function landingPage() {
  const into = S.demo ? btn("Play as You", "demologin", "1", "go") : discordButton();
  return h`<div class="lp">
  <section class="lp-top"><picture><source media="(max-width: 720px)" srcset="${filmFile("kickoff-tall.webp")}"><img src="${filmFile("kickoff.webp")}" alt="A blue car and an orange car about to meet at the ball" width="2560" height="1440" fetchpriority="high"></picture>
    <div class="lp-say">${failed() ? h`<p class="notice" role="alert">${failed()}</p>` : ""}<h1>Six players. Two fair teams.</h1><p>Ranked Rocket League matches with people from our Discord, in 3v3, 2v2 and 1v1.</p><div class="actions">${into}<a class="btn" href="/leaderboard">See the leaderboard</a></div><div id="lp-now"></div></div></section>
  <section class="lp-split"><div class="lp-words"><h2>There are ten ways to split six players</h2><p class="muted">In a balanced queue the bot tries all ten and takes the closest. Move a player's MMR and watch the teams change.</p></div>
    <div class="lp-six" id="lp-six"></div><div class="lp-ten" id="lp-ten"></div></section>
  <section class="lp-ranks" id="lp-ranks"></section>
  <section class="lp-when" id="lp-when"></section>
  ${S.lab_out ? h`<section class="lp-lab"><img src="/static/lab.svg" alt="" width="72" height="72"><div><h2>Replay Copilot <small>beta</small></h2><p class="muted">Watch your games in 3D and see what to work on.</p></div><a class="btn" href="/lab">Take a look</a></section>` : ""}
  <section class="lp-end"><h2>Your spot is open</h2><p>${S.demo ? "This is a demo with made-up players." : "Join the Discord, then sign in here with the same account."}</p><div class="actions">${into}<a class="btn" href="/features">Everything the bot does</a></div><div id="lp-club"></div></section></div>`;
}

/* ---- try it: six players, ten splits ---- */
function splits() {
  return HALVES.map(a => { const b = [0, 1, 2, 3, 4, 5].filter(i => !a.includes(i)), skill = [a, b].map(t => teamSkill(t.map(i => front.mmr[i]))); return { teams: [a, b], skill, gap: Math.abs(skill[0] - skill[1]) }; });
}
function drawSix() {
  const all = splits(), best = all.reduce((a, x, i) => x.gap < all[a].gap ? i : a, 0), on = front.look ?? best, { teams, skill } = all[on], most = Math.max(...all.map(x => x.gap), 1);
  SIX.forEach((_, i) => { const t = teams[0].includes(i) ? 0 : 1, row = $(`#lp-p${i}`); row.className = `lp-p t${t}`; row.style.order = teams[t].indexOf(i) * 2 + t; row.querySelector("output").textContent = front.mmr[i]; });
  [0, 1].forEach(t => { $(`#lp-t${t}`).textContent = Math.round(skill[t]); });
  const gap = Math.round(all[on].gap); $("#lp-six .says").textContent = on === best ? `The bot's pick: ${gap ? `only ${gap} MMR apart` : "exactly even"}.` : `${gap} MMR apart. The bot's pick is ${Math.round(all[best].gap)}.`;
  all.forEach((x, i) => { const b = $(`#lp-s${i}`); b.setAttribute("aria-pressed", i === on); b.classList.toggle("best", i === best); b.style.setProperty("--w", `${Math.max(1.5, 100 * x.gap / most)}%`); b.querySelector("b").textContent = Math.round(x.gap); b.setAttribute("aria-label", `${x.teams.map(t => t.map(n => SIX[n][0]).join(", ")).join(" against ")}: ${Math.round(x.gap)} MMR apart${i === best ? ", the bot's pick" : ""}`); });
}
function glideSix(change) {
  const rows = [...document.querySelectorAll(".lp-p")], was = rows.map(r => r.getBoundingClientRect()); change(); drawSix(); if (still()) return;
  rows.forEach((r, i) => { const at = r.getBoundingClientRect(), dx = was[i].left - at.left, dy = was[i].top - at.top; if (Math.abs(dx) + Math.abs(dy) > 1) r.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }], { duration: 380, easing: "cubic-bezier(.2, .8, .2, 1)" }); });
}

/* ---- everyone on the ladder, by rank ---- */
function rankSplit() {
  const list = front.board.players.filter(p => p.rank), at = front.rank, max = Math.max(1, ...FROM.map(([, name]) => list.filter(p => p.rank.name === name).length)), shown = at ? list.filter(p => p.rank.name === at) : list;
  return h`<div class="lp-words"><h2>Everyone starts at B. Where do you end up?</h2><p class="muted">${count(list.length, "ranked player")} in ${front.board.queue.name} this season. Pick a rank to see who holds it.</p></div>
    <div class="lp-ladder" role="group" aria-label="Ranks">${FROM.map(([file, name, from]) => { const n = list.filter(p => p.rank.name === name).length; return h`<button type="button" data-rank="${name}" aria-pressed="${at === name}" ${n ? "" : new Safe("disabled")} aria-label="Rank ${name}: ${count(n, "player")}"><span class="lp-bar"><b>${n}</b><i style="--h:${Math.round(100 * n / max)}%"></i></span><img src="/static/ranks/${file}.png" alt="" width="56" height="56"><small>${from ? `${from}+` : "Under 900"}</small></button>`; })}</div>
    <div class="lp-who"><h3>${at ? `Rank ${at}` : "Top of the ladder"}</h3><ol>${shown.slice(0, 6).map(p => h`<li><em>${p.position}</em>${avatar(p)}<b>${p.name}</b><span>${p.wins} won, ${p.losses} lost</span><strong class="num">${Math.round(p.mmr)}</strong></li>`)}</ol><p class="muted small">${shown.length > 6 ? `And ${shown.length - 6} more. ` : ""}<a href="/leaderboard/${front.board.queue.id}">See the whole leaderboard</a></p></div>`;
}

/* ---- when matches are played ---- */
function whenPlayed() {
  const d = front.facts, hours = Array(24).fill(0), by = Array(7).fill(0); for (const m of d.matches) { const t = new Date(m.at * 1000); by[t.getDay()]++; if (front.day == null || t.getDay() === front.day) hours[t.getHours()]++; }
  const run = i => hours[i] + (hours[i + 1] || 0) + (hours[i + 2] || 0), at = hours.reduce((a, _, i) => i < 22 && run(i) > run(a) ? i : a, 0), long = i => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: "long" }), to = (a, b) => `${hourName(a % 24)} to ${hourName(b % 24)}`, top = Math.max(1, ...by), now = new Date();
  return h`<div class="lp-words"><h2>${run(at) ? `Come by between ${hourName(at)} and ${hourName((at + 3) % 24)}`.replace(/ (?=[AP]M)/g, "\u00a0") : "When to come by"}</h2><p class="muted">${run(at) ? `The busiest three hours${front.day == null ? "" : ` on ${long(front.day)}s`}, in your timezone.` : `No matches on ${long(front.day)}s yet.`} Counted from ${d.more ? "the last " : ""}${count(d.matches.length, "match", "matches")} by ${count(d.players, "player")}.</p></div>
    <div class="lp-hours"><div class="daypick" role="group" aria-label="Day"><button type="button" data-day="" aria-pressed="${front.day == null}"><span>Any day</span></button>${by.map((v, i) => h`<button type="button" data-day="${i}" aria-pressed="${front.day === i}" data-tip="${long(i)}: ${count(v, "match", "matches")}"><span>${dayName(i)}</span><i style="--s:${Math.round(100 * v / top)}%"></i></button>`)}</div>
    ${chart("lp-hours", "hours", { color: "#4db2ff", name: "Matches by hour", bars: hours.map((v, i) => ({ value: v, label: i % 3 ? "" : hourName(i), strong: v > 0 && i >= at && i < at + 3, now: i === now.getHours(), tip: `${to(i, i + 1)}\n${v ? count(v, "match", "matches") : "No matches"}` })) })}</div>`;
}

function landingLive() {
  const n = S.playing ? S.playing.length : 0;
  draw($("#lp-now"), h`${n ? h`<a href="/match/${S.playing[0].id}"><i class="beat"></i>${count(n, "match", "matches")} being played right now</a>` : ""}${club.online ? h`<span><i class="on"></i>${club.online} of ${club.members} members online</span>` : ""}`);
  draw($("#lp-club"), S.server.home ? inviteCard("big") : "");
  if (front.board) draw($("#lp-ranks"), front.board.players.some(p => p.rank) ? rankSplit() : "");
  if (front.facts) draw($("#lp-when"), front.facts.matches.length > 4 ? whenPlayed() : "");
}
function showLanding(view) {
  if ($(".lp", view)) return landingLive();
  front = { mmr: SIX.map(x => x[1]), look: null, rank: null, day: null, board: null, facts: null }; draw(view, landingPage());
  draw($("#lp-six"), h`<div class="lp-heads">${[0, 1].map(t => h`<h3 class="c${t}">${TEAMS[t]}<small>team skill <b class="num" id="lp-t${t}"></b></small></h3>`)}</div><div class="lp-rows">${SIX.map(([name, v], i) => h`<label class="lp-p" id="lp-p${i}"><span class="av" style="background:hsl(${i * 61} 60% 72%)">${name[0]}</span><b>${name}</b><output class="num">${v}</output><input type="range" min="800" max="1300" step="5" value="${v}" data-p="${i}" aria-label="${name}'s MMR"></label>`)}</div><p class="says" role="status"></p><p class="muted small">Made-up players, the bot's real sum: each team's average, pulled a little towards its best player.</p>`);
  draw($("#lp-ten"), h`<h3>MMR between the teams</h3><div role="group" aria-label="The ten splits">${HALVES.map((_, i) => h`<button type="button" id="lp-s${i}" data-split="${i}"><i></i><b class="num"></b></button>`)}</div><button type="button" class="lp-new" id="lp-new">Six new players</button>`);
  drawSix();
  const root = $(".lp", view);
  root.addEventListener("input", e => { const i = e.target.dataset.p; if (i != null) glideSix(() => { front.mmr[i] = +e.target.value; front.look = null; }); });
  root.addEventListener("click", e => {
    const at = e.target.closest("[data-split], [data-rank], [data-day], #lp-new"); if (!at) return; const d = at.dataset;
    if (d.split != null) glideSix(() => { front.look = +d.split; });
    else if (d.rank) { front.rank = front.rank === d.rank ? null : d.rank; landingLive(); $(`[data-rank="${d.rank}"]`).focus(); }
    else if (d.day != null) { front.day = d.day === "" ? null : +d.day; landingLive(); $(`.lp [data-day="${d.day}"]`).focus(); }
    else glideSix(() => { front.look = null; front.mmr = SIX.map(() => 850 + Math.round(70 * Math.random()) * 5); document.querySelectorAll(".lp-p input").forEach((x, i) => { x.value = front.mmr[i]; }); });
  });
  root.addEventListener("pointerover", e => { const b = e.target.closest("[data-split]"); if (b && matchMedia("(hover: hover)").matches && front.look !== +b.dataset.split) glideSix(() => { front.look = +b.dataset.split; }); });
  $("#lp-ten").addEventListener("pointerleave", () => { if (front.look != null && matchMedia("(hover: hover)").matches) glideSix(() => { front.look = null; }); });
  // The run-up to the picture, once. Left out on phones, for people who want less motion, and on slow or metered connections.
  const net = navigator.connection || {};
  if (!still() && innerWidth > 720 && !net.saveData && !/2g|3g/.test(net.effectiveType || "")) {
    const film = document.createElement("video"); film.muted = film.playsInline = true; film.preload = "auto"; film.setAttribute("aria-hidden", "true"); film.src = filmFile("kickoff.webm");
    film.oncanplaythrough = () => { film.oncanplaythrough = null; if (!film.isConnected && $(".lp") === root && scrollY < innerHeight / 2) { $(".lp-top picture").after(film); film.play().catch(() => film.remove()); } };
    film.onended = () => { const gone = film.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300 }); gone.onfinish = () => film.remove(); }; film.load();
  }
  landingLive(); const mine = front, q = S.boards[0];
  api("/api/matches/graph").then(d => { mine.facts = d; if (front === mine && $(".lp")) landingLive(); }).catch(() => {});
  if (q) api(`/api/queues/${encodeURIComponent(q.id)}/leaderboard`).then(d => { mine.board = d; if (front === mine && $(".lp")) landingLive(); }).catch(() => {});
}
