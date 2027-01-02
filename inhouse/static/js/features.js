// ---------- features page ----------
// Each feature: icon (24x24 lines), name, what it does.
const FEATURES = [
  ["Getting a match", [
    ["M4 6h16M4 12h10M4 18h6M18 15v6M15 18h6", "Live queues", "Press Join Queue or type /join. When the last spot fills, everyone gets pinged to ready up."],
    ["M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM16 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2 20c0-4 3-6 6-6s6 2 6 6M15 14c4 0 7 2 7 6", "Parties", "Queue with friends and land on the same team whenever it fits. Up to 4 of you."],
    ["M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 21h4M12 3v2", "Ping for Players", "One short? Press the button on the queue message to call for more. Pick up a ping role to hear about it."],
    ["M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 21h4M19 3l2 2M5 3L3 5", "Almost Full Alert", "Ask for one DM when a queue is nearly full. It goes out once, then turns itself off."],
    ["M4 5h16v15H4zM4 9h16M8 3v4M16 3v4M8 13h3M13 13h3M8 16h3", "Best times to queue", "See the next good time to queue, then look at any day hour by hour, in your own timezone."],
    ["M4 9h13l-3-3M20 15H7l3 3", "Subs and second chances", "If someone dodges, the bot finds a sub. Dodged by accident? You have up to 5 minutes to take your spot back."]]],
  ["Playing it", [
    ["M3 8h7l4 8h7M3 16h7l1.5-3M12.5 11L14 8h7M18 5l3 3-3 3M18 13l3 3-3 3", "Your call on teams", "Vote for captains or random teams each match. Captains are chosen at random and take turns picking."],
    ["M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3M8 21h8", "Voice, handled", "You're moved into your team's channel, then back to the room you came from. 2Mans (1v1) skips voice."],
    ["M3 6h18v12H3zM3 7l9 7 9-7", "Lobby by DM", "The lobby name and password go to every player's DMs, along with who makes the lobby."],
    ["M4 12l5 5L20 6", "Results by vote", "Vote for the winner and you're done. Ties go to staff, so nobody argues it out in chat."]]],
  ["Afterwards", [
    ["M12 3v11M8 10l4 4 4-4M4 16v4h16v-4", "Replays", "Drop in your replays and the bot reads the points, goals, assists, saves and shots. One player doing it is enough."],
    ["M5 3h14v18H5zM9 8h6M9 12h6M9 16h3", "Report cards", "One picture for the whole series: every score, everyone's stats and the MVP, posted in Discord."],
    ["M12 3c1 4 6 6 6 11a6 6 0 0 1-12 0c0-2 1-4 2-5 1 2 2 2 2 2 0-3 1-6 2-8z", "Win streaks", "Win 3 in a row and the results channel hears about it. So does whoever finally ends it."],
    ["M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5", "Rematch and MVP", "Vote to play again with the same teams, or press Run It Back to rejoin the queue. Vote for who carried, too."],
    ["M4 4h16v16H4zM8 16v-3M12 16V8M16 16v-6", "My Stats", "One button in Discord draws a card with your rank, your last 5 matches and how far the next rank is. Only you see it."],
    ["M4 19V5h16v14zM8 9h8M8 13h5M17 16l1 1 2-3", "Weekly recap", "Every Sunday: who gained the most MMR, the longest win streak, the biggest upset and the best duo."],
    ["M8 4h8v6a4 4 0 0 1-8 0zM8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 14v4M8 20h8", "Season results", "When a season ends: the top 3, most improved, best duo and longest win streak. Every past season stays on the leaderboard."],
    ["M5 20v-6M12 20V9M19 20V4", "MMR that settles", "New players move fast, regulars move slower, and no match is worth more than 30. Every queue has its own."],
    ["M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3M12 14v4M8 20h8", "Leaderboards", "Every player, sorted by any stat, with who climbed in the past 24 hours. Open to anyone."],
    ["M4 19h16M5 15l4-5 4 3 6-8", "Player pages", "Your MMR graph, rank progress, streaks, best teammate and closest rival. Click a number to see the matches behind it."],
    ["M4 5h16v11H9l-5 4zM8 9h8M8 12h5", "Transcripts", "Every match channel is saved, so the trash talk is on record."]]],
  ["For staff", [
    ["M4 12a8 8 0 1 0 3-6.2M4 4v5h5M12 8v4l3 2", "Mistakes, undone", "Fix a result or swap in who really played. Every later match is worked out again."],
    ["M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4", "Automatic roles", "Roles for ranks, the top of the leaderboard, and players in a queue or match."],
    ["M9 15l6-6M10 6l2-2a4 4 0 0 1 6 6l-2 2M14 18l-2 2a4 4 0 0 1-6-6l2-2", "Shared leaderboards", "Give each queue its own, link a few together, or run the whole server on one."],
    ["M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4", "Queues your way", "Set the team size, series length, maps, seasons, placements and who can join, for each queue."]]],
];
const REEL = [["Whiff", 1, -12], ["Backboard", 0, 14], ["Dribbles", 0, 11], ["Demo Dan", 1, -13], ["Boostless", 1, -11], ["Flipreset", 0, 12]];
const REEL_STEPS = ["Queue", "Ready", "Teams", "Play", "Result"];
const LADDER = [["d", "D", "Under 900"], ["c", "C", "900"], ["b", "B", "970"], ["a", "A", "1025"], ["s", "S", "1050"], ["splus", "S+", "1100"]];

const HOOD = [
  ["Light on its feet", "The website is plain JavaScript and CSS. Graphs are drawn by Recharts, which only loads on pages that have one."],
  ["Live without refreshing", "Your browser keeps one line open to the server. When someone joins or votes, the page redraws only if something changed."],
  ["Reads replay files itself", "The bot opens Rocket League's own replay format to get the score and stats. No other service is involved."],
  ["MMR that can rewind", "Fix an old result and every match after it is scored again, in order, for everyone who played."],
  ["One small program", "The Discord bot, the website and the database all run together on a server with 512 MB of memory."],
  ["Picks up where it left off", "Updates take a few seconds and wait until nobody is playing. Queues and matches carry on after a restart."],
];
const lab = () => h`<div class="lab" data-in><div>${[["blue", "Blue Team's MMR", 0, 700, 1300, 10, 1000], ["orange", "Orange Team's MMR", 1, 700, 1300, 10, 1000], ["games", "Matches everyone has played", 2, 0, 50, 1, 10]].map(([k, label, t, min, max, step, at]) => h`<label class="c${t}"><span>${label}<output id="lab-${k}-n">${at}</output></span><input type="range" id="lab-${k}" min="${min}" max="${max}" step="${step}" value="${at}"></label>`)}</div>
  <div class="outs">${[0, 1].map(w => h`<div><span class="cap">If ${TEAMS[w]} wins</span>${[0, 1].map(t => h`<p><span class="c${t}">${TEAMS[t]}</span><b id="lab-${w}${t}" class="num">–</b></p>`)}</div>`)}</div></div>`;

/* The page as it looks when everything has played: what people who turned motion off see. */
function featuresPage(facts) {
  const head = (title, text) => h`<div class="fhead" data-in><h2>${title}</h2>${text ? h`<p class="muted">${text}</p>` : ""}</div>`;
  let n = 0;
  return h`<div class="features">
  <div class="fhero"><div><p class="eyebrow">Features</p><h1>A 6mans bot, <em>made for this server.</em></h1><p class="muted">Queues, drafts, voice channels, MMR, replays and this website, all in one small program that runs our Discord. This is what it does and how.</p></div>
    <div class="reel" data-stage="done"><div class="rtop"><span class="cap">Example match</span><button type="button" class="chip" id="reelpause" hidden>Pause</button></div>
      <div role="img" aria-label="Example: six players fill a queue, ready up, split into two teams and play. Blue Team wins 2-1 and gains MMR."><div class="rhead" aria-hidden="true"><b class="rtitle c0">Blue Team wins</b><span class="rnum">2-1</span></div>
      <div class="rseats" aria-hidden="true">${REEL.map(([name, t, d], i) => h`<div class="rseat in ok t${t}" style="order:${reelSpot(i)}"><span class="av" style="background:hsl(${i * 61} 60% 72%)">${name[0]}</span><b>${name}</b><i></i>${signed(d)}</div>`)}</div>
      <ol class="rail" aria-hidden="true">${REEL_STEPS.map(x => h`<li class="on">${x}</li>`)}</ol></div></div></div>
  ${factStrip(facts)}
  <section>${head("The parts we like most", "Examples, drawn by the page itself. The last one is made from this server's real matches.")}<div class="shows">
    ${show("Every point is a match", "Click one to see who played, what everyone's MMR did, and the stats if replays were added.", climb())}
    ${show("A report card for the series", "The bot reads the replay files and works out who had more of everything.", h`<div class="duel">${[["Points", 2140, 1865], ["Goals", 7, 5], ["Assists", 4, 3], ["Saves", 9, 12], ["Shots", 18, 15]].map(([name, a, b], i) => h`<div style="--i:${i}"><b class="c0">${a.toLocaleString()}</b><span>${name}</span><b class="c1">${b.toLocaleString()}</b><u><i class="t0" style="flex:${a}"></i><i class="t1" style="flex:${b}"></i></u></div>`)}</div>`, "Example numbers")}
    ${show("Six ranks", "Everyone starts at 1000 MMR, which is a B. 2Mans (1v1) has its own cutoffs.", h`<div class="ladder">${LADDER.map(([file, name, from], i) => h`<div style="--i:${i}"><img src="/static/ranks/${file}.png" alt="Rank ${name}" width="44" height="44"><i></i><span>${from}</span></div>`)}</div>`, h`<a href="/docs/ranks-and-roles">How ranks work</a>`)}
    ${show("When everyone plays", "Real matches from this server, by day and hour, in your timezone.", nights(facts), h`<a href="/matches">Open match history</a>`)}</div></section>
  <section>${head("Everything it does", "Most of this runs by itself, and staff can change nearly all of it for each queue.")}
    ${FEATURES.map(([group, list]) => h`<h3 class="fgroup" data-in>${group}</h3><div class="fgrid${list.length % 4 ? list.length % 3 ? " odd" : " thirds" : ""}">${list.map(([d, name, text]) => h`<article class="fcard slides" data-in style="--i:${n++ % 4}"><div class="front"><svg viewBox="0 0 24 24" aria-hidden="true"><path pathLength="1" d="${d}"/></svg><h3>${name}</h3></div><p>${text}</p></article>`)}</div>`)}</section>
  <section>${head("Play with the real MMR math", "Drag the sliders. It's the same code that scores your matches. New players move further, but never more than 30 in one match.")}${lab()}</section>
  <section>${head("How it's made", "Load time and frames per second are measured on your device, so everyone gets different ones.")}<div class="hood"><div class="fgrid two2">${HOOD.map(([name, text], i) => h`<article class="fcard" data-in style="--i:${i % 2}"><h3>${name}</h3><p>${text}</p></article>`)}</div>
    <dl class="gauges" data-in><div><dt>Page ready for you in</dt><dd id="g-load">–</dd></div><div><dt>All the site's code</dt><dd id="g-size">–</dd></div><div><dt>${hint("Browser frames per second", "With more than one monitor, this can follow\nyour fastest one, even if this window is\non a slower one.")}</dt><dd id="g-fps">–</dd><canvas id="g-line" width="480" height="96" aria-hidden="true"></canvas></div></dl></div></section></div>`;
}
const show = (name, text, picture, foot = "Example") => h`<article class="show" data-in><h3>${name}</h3><p class="muted">${text}</p><div class="pic">${picture}</div><p class="muted small">${foot}</p></article>`;
// Blue takes the left column and Orange the right, once teams are set.
const reelSpot = i => REEL.slice(0, i).filter(x => x[1] === REEL[i][1]).length * 2 + REEL[i][1];
/* Real numbers from this server's match history. Left out if there's nothing to count yet. */
function factStrip(d) {
  if (!d || !d.matches.length) return "";
  const hours = Array(24).fill(0); for (const m of d.matches) hours[new Date(m.at * 1000).getHours()]++;
  const top = hours.indexOf(Math.max(...hours)), last = d.matches.filter(m => m.at > now() - 7 * 86400).length;
  const cell = (n, label, after = "") => h`<div><b data-tally="${n}">${n.toLocaleString()}</b>${after ? h`<b>${after}</b>` : ""}<span>${label}</span></div>`;
  return h`<div class="facts" data-in>${cell(d.matches.length, "matches played", d.more ? "+" : "")}${cell(d.players, "players")}${cell(last, "matches in the past week")}<div><b>${new Date(2024, 0, 1, top).toLocaleTimeString([], { hour: "numeric" })}</b><span>busiest hour, your time</span></div></div>`;
}
function climb() {
  const mmr = [1000, 1022, 1009, 1031, 1048, 1036, 1052, 1069, 1058, 1077, 1096, 1112], x = i => 14 + i * 372 / 11, y = v => 150 - (v - 990) * 1.05;
  const line = mmr.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  return h`<div class="climb"><svg viewBox="0 0 400 165" role="img" aria-label="Example MMR graph climbing from 1000 to 1112"><path class="area" d="${line}L386 165L14 165Z"/><path class="line" pathLength="1" d="${line}"/>
    ${mmr.slice(1).map((v, i) => h`<circle class="${v > mmr[i] ? "up" : "down"}" cx="${x(i + 1).toFixed(1)}" cy="${y(v).toFixed(1)}" r="4.5" style="--i:${i}"/>`)}</svg><div class="pin"><b>Blue Team won 2-1</b><span class="num">1077 → 1096</span> <b class="up">+19</b></div></div>`;
}
function nights(d) {
  const grid = Array.from({ length: 7 }, () => Array(24).fill(0)); for (const m of d ? d.matches : []) { const t = new Date(m.at * 1000); grid[t.getDay()][t.getHours()]++; }
  const most = Math.max(1, ...grid.flat());
  return h`<div class="nights" role="img" aria-label="Matches by day and hour">${grid.map((row, i) => h`<span>${["S", "M", "T", "W", "T", "F", "S"][i]}</span>${row.map((n, j) => h`<i style="--i:${i + j}${n ? `;background:rgb(77 178 255 / ${(.3 + .7 * n / most).toFixed(2)})` : ""}"></i>`)}`)}<span></span>${["12 AM", "6 AM", "12 PM", "6 PM"].map(t => h`<small>${t}</small>`)}</div>`;
}

/* Brings the page to life. Things below the screen wait until they're scrolled to, and the example match plays only
   while it's on screen. With reduced motion only the sliders and gauges run. */
let reelPage = null;
function showtime(el) {
  const root = $(".features", el); if (!root || root.dataset.on) return;
  root.dataset.on = "1";
  tinker(root);
  if (calm.matches) return;
  if (reelPage !== page && !document.hidden) {
    root.classList.add("anim");
    const eye = new IntersectionObserver(seen => { for (const x of seen) if (x.isIntersecting) { eye.unobserve(x.target); x.target.classList.add("seen"); x.target.querySelectorAll("[data-tally]").forEach(tally); } }, { rootMargin: "0px 0px -8% 0px" });
    root.querySelectorAll("[data-in]").forEach(x => eye.observe(x));
  }
  reelPage = page;
  root.addEventListener("pointermove", e => { const c = e.target.closest?.(".fcard,.show"); if (!c) return; const r = c.getBoundingClientRect(); c.style.setProperty("--x", `${e.clientX - r.left}px`); c.style.setProperty("--y", `${e.clientY - r.top}px`); }, { passive: true });
  playReel($(".reel", root));
}
function tally(x) {
  const to = +x.dataset.tally, from = performance.now();
  const step = t => { const k = Math.min(1, Math.max(0, t - from) / 900); x.textContent = Math.round(to * (1 - (1 - k) ** 3)).toLocaleString(); if (k < 1 && x.isConnected) requestAnimationFrame(step); };
  x.textContent = "0"; requestAnimationFrame(step); setTimeout(() => x.textContent = to.toLocaleString(), 1100);
}
async function playReel(box) {
  const seats = [...box.querySelectorAll(".rseat")], title = $(".rtitle", box), num = $(".rnum", box), rail = [...box.querySelectorAll(".rail li")], pause = $("#reelpause", box);
  let paused = false, near = true;
  new IntersectionObserver(([x]) => near = x.isIntersecting).observe(box);
  pause.hidden = false; pause.onclick = () => { paused = !paused; pause.textContent = paused ? "Play" : "Pause"; };
  // Waits its turn, and longer while paused or out of sight. False once the page is gone.
  const beat = async ms => { do await new Promise(r => setTimeout(r, ms)); while (box.isConnected && (paused || !near || document.hidden) && (ms = 250)); return box.isConnected; };
  const say = (stage, step, text, count, tone = "") => { box.dataset.stage = stage; title.textContent = text; title.className = `rtitle ${tone}`; if (num.textContent !== count) { num.textContent = count; num.animate([{ transform: "scale(1.25)" }, { transform: "none" }], { duration: 260, easing: EASE }); } rail.forEach((x, i) => x.classList.toggle("on", i <= step)); };
  const seat = spots => { const was = seats.map(x => x.getBoundingClientRect()); seats.forEach((x, i) => x.style.order = spots(i)); seats.map(x => x.getBoundingClientRect()).forEach((r, i) => { const dx = was[i].left - r.left, dy = was[i].top - r.top; if (dx || dy) seats[i].animate([{ transform: `translate(${dx}px,${dy}px)` }, { transform: "none" }], { duration: 620, delay: i * 40, easing: "cubic-bezier(.3,1.2,.4,1)", fill: "backwards" }); }); };
  for (;;) {
    seats.forEach((x, i) => { x.classList.remove("in", "ok"); x.style.order = i; });
    say("queue", 0, "Waiting for players", "0/6"); if (!await beat(700)) return;
    for (const [i, x] of seats.entries()) { x.classList.add("in"); say("queue", 0, "Waiting for players", `${i + 1}/6`); if (!await beat(i === 4 ? 700 : 380)) return; }
    say("ready", 1, "Match found. Ready up!", "0/6"); if (!await beat(600)) return;
    for (const [n, i] of [2, 0, 5, 1, 4, 3].entries()) { seats[i].classList.add("ok"); say("ready", 1, "Match found. Ready up!", `${n + 1}/6`); if (!await beat(n === 4 ? 620 : 240)) return; }
    say("teams", 2, "Teams are set", "vs"); seat(reelSpot); if (!await beat(1700)) return;
    for (const score of ["0-0", "1-0", "1-1", "2-1"]) { say("play", 3, "In play", score); if (!await beat(900)) return; }
    say("done", 4, "Blue Team wins", "2-1", "c0"); if (!await beat(4600)) return;
  }
}
/* The sliders and gauges. Sliders ask the server one question at a time, and always finish on the latest one. */
function tinker(root) {
  const q = (S.queues || S.boards || []).find(x => !x.config || x.config.team_size > 1) || (S.queues || S.boards || [])[0], at = k => +$(`#lab-${k}`, root).value;
  let busy = false, again = false;
  const ask = async () => {
    for (const k of ["blue", "orange", "games"]) $(`#lab-${k}-n`, root).textContent = at(k);
    if (busy || !q) { again = true; return; }
    busy = true; again = false;
    try {
      const three = k => Array(3).fill(at(k)).join(), r = await api(`/api/queues/${q.id}/calculate?${new URLSearchParams({ blue: three("blue"), orange: three("orange"), games: at("games") })}`);
      r.outcomes.forEach(([, sides], w) => sides.forEach((side, t) => { const x = $(`#lab-${w}${t}`, root), d = side[0][1]; x.textContent = d ? `${d < 0 ? "−" : "+"}${Math.abs(d)}` : "0"; x.className = `num ${d ? d < 0 ? "down" : "up" : "muted"}`; }));
    } catch { /* the last answer stays */ }
    busy = false; if (again && root.isConnected) setTimeout(ask, 60);
  };
  root.querySelectorAll(".lab input").forEach(x => x.addEventListener("input", ask)); if (q) ask();
  const load = performance.getEntriesByType("navigation")[0], files = performance.getEntriesByType("resource").filter(x => /app\.js|style\.css/.test(x.name)), size = files.reduce((n, x) => n + x.decodedBodySize, 0);
  if (load) $("#g-load", root).textContent = `${Math.round(load.domContentLoadedEventEnd).toLocaleString()} ms`;
  if (size) $("#g-size", root).textContent = `${Math.round(size / 1024)} KB`;
  // Counts frames only while the gauge is on screen. A new point every quarter second, and the line glides between them.
  const canvas = $("#g-line", root), pen = canvas.getContext("2d"), STEP = 10, EVERY = 250, rates = []; let on = false, frames = 0, from = 0, top = 0, wide = 0, high = 0, beat = false, fill;
  const fit = () => {
    const dots = devicePixelRatio || 1; wide = canvas.clientWidth; high = canvas.clientHeight;
    canvas.width = Math.round(wide * dots); canvas.height = Math.round(high * dots); pen.scale(dots, dots);
    fill = pen.createLinearGradient(0, 0, 0, high); fill.addColorStop(0, "#39d98a40"); fill.addColorStop(1, "#39d98a00");
    pen.strokeStyle = "#39d98a"; pen.lineWidth = 2; pen.lineJoin = "round";
  };
  const trace = part => {   // part is how far along the newest point is, from off the right edge to on it
    pen.clearRect(0, 0, wide, high); if (rates.length < 2) return;
    const x = i => wide + STEP - (rates.length - 1 - i + part) * STEP, y = r => high - 2 - r / top * (high - 6);
    pen.beginPath(); rates.forEach((r, i) => pen.lineTo(x(i), y(r))); pen.stroke();
    pen.lineTo(x(rates.length - 1), high); pen.lineTo(x(0), high); pen.fillStyle = fill; pen.fill();
  };
  const tick = t => {
    if (!on || !root.isConnected) return;
    frames++;
    if (t - from >= EVERY) {
      if (from) {
        rates.push(frames * 1000 / (t - from)); if (rates.length > wide / STEP + 3) rates.shift();
        if (beat = !beat) { const last = rates.slice(-4); $("#g-fps", root).textContent = Math.round(last.reduce((x, r) => x + r, 0) / last.length); }
      }
      frames = 0; from = t;
    }
    const goal = Math.max(60, ...rates) * 1.15; top = top ? top + (goal - top) * .08 : goal;   // the scale eases too, instead of jumping
    trace(calm.matches ? 1 : Math.min(1, (t - from) / EVERY));
    requestAnimationFrame(tick);
  };
  new ResizeObserver(fit).observe(canvas);
  new IntersectionObserver(([x]) => { const was = on; on = x.isIntersecting; if (on && !was) { frames = 0; from = 0; requestAnimationFrame(tick); } }).observe($(".gauges", root));
}
