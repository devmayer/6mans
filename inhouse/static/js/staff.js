// ---------- admin ----------
const NUMBERS = [["team_size", "Players per team"], ["ready_seconds", "Ready-up time (seconds, 0 to skip)"], ["vote_seconds", "Time per vote or pick (seconds)"], ["gather_seconds", "Wait for everyone to join voice (seconds)"], ["dodge_limit", "Dodges in a week before a ban"], ["dodge_ban_seconds", "Dodge ban length (seconds, 0 for none)"],
  ["queue_reset_seconds", "Ask if players still want to queue after (seconds)"], ["match_timeout_seconds", "Ping admins if nobody votes after (seconds)"], ["start_mmr", "Starting MMR"], ["mmr_change", "MMR for a settled player's even win"], ["placements", "Placement matches"], ["top_weight", "Extra weight on a team's best player (%)"], ["mmr_floor", "Lowest possible MMR"],
  ["mmr_variance", "MMR variance (0 for automatic)"], ["scoreboard_votes", "Votes to accept a scoreboard (0 for most of the match)"]];
const NEW = { team_size: 3, ready_seconds: 300, vote_seconds: 45, best_of: 3, gather_seconds: 600, dodge_limit: 3, dodge_ban_seconds: 3600, queue_reset_seconds: 3600, match_timeout_seconds: 3600, start_mmr: "", mmr_change: 9, placements: 10, top_weight: 25, mmr_floor: 0, mmr_variance: 0, scoreboard_votes: 0, mmr_static: false, scoreboards: false, replays: true, streaks: true, scoreboard_hint: "", required_roles: [], team_mode: "vote", mmr_mode: "vote", map_mode: "none", maps: [], report_mode: "players", allow_tie: false, temp_channels: true, results_channel_id: "", lobby_channel_id: "", return_channel_id: "" };
const options = (list, value) => list.map(([v, l]) => h`<option value="${v}" ${String(v) === String(value) ? new Safe("selected") : ""}>${l}</option>`);
function queueForm(d, q) {
  const c = q ? q.config : NEW, chans = [["", "None"], ...d.channels.map(x => [x.id, "#" + x.name])];
  return h`<form data-form="queue" data-arg="${q ? q.id : ""}"><div class="fields">
    <label class="wide">Name<input name="name" required maxlength="50" value="${q ? q.name : ""}"></label>
    <label>Teams<select name="team_mode">${options(Object.entries(LABEL), c.team_mode)}</select></label>
    <label>MMR<select name="mmr_mode">${options([["vote", "On, players can disable it"], ["on", "Always on"], ["off", "Always off"]], c.mmr_mode)}</select></label>
    <label>Map<select name="map_mode">${options([["none", "No map"], ["random", "Random"], ["vote", "Players vote"]], c.map_mode)}</select></label>
    <label>Results reported by<select name="report_mode">${options([["players", "Players"], ["staff", "Staff only"]], c.report_mode)}</select></label>
    <label>Series<select name="best_of">${options([[1, "Single game"], [3, "Best of 3"], [5, "Best of 5"], [7, "Best of 7"]], c.best_of)}</select></label>
    <label>Lobby voice channel (not used in 1v1)<select name="lobby_channel_id">${options([["", "None, start right away"], ...d.voice_channels.map(x => [x.id, x.name])], c.lobby_channel_id)}</select></label>
    <label>After a match, if a player's old room is gone<select name="return_channel_id">${options([["", "Same as lobby"], ...d.voice_channels.map(x => [x.id, x.name])], c.return_channel_id)}</select></label>
    <label>Join panel channel<select name="channel_id">${options(chans, q ? q.channel_id : "")}</select></label>
    <label>Results channel<select name="results_channel_id">${options([["", "Same as join panel"], ...chans.slice(1)], c.results_channel_id)}</select></label>
    ${NUMBERS.map(([k, l]) => h`<label>${l}<input type="number" name="${k}" value="${c[k]}" ${k === "start_mmr" && !q ? new Safe('placeholder="1000, or 600 in 1v1"') : new Safe("required")}></label>`)}
    <label class="wide">Maps, one per line<textarea name="maps" rows="4">${c.maps.join("\n")}</textarea></label>
    <label class="wide">Notes to help the bot read your scoreboards (optional)<textarea name="scoreboard_hint" rows="2" maxlength="1500">${c.scoreboard_hint}</textarea></label>
    ${d.roles.length ? h`<fieldset class="wide"><legend>Roles that can join (none means anyone)</legend><div class="checks">${d.roles.map(r => h`<label class="check"><input type="checkbox" name="required_roles" value="${r.id}" ${c.required_roles.includes(r.id) ? new Safe("checked") : ""}>${r.name}</label>`)}</div></fieldset>` : ""}
    <label class="check"><input type="checkbox" name="mmr_static" ${c.mmr_static ? new Safe("checked") : ""}>Every win and loss moves the same MMR</label>
    <label class="check"><input type="checkbox" name="scoreboards" ${c.scoreboards ? new Safe("checked") : ""} ${d.scoreboards_ready || c.scoreboards ? "" : new Safe("disabled")}>Score games from screenshots${d.scoreboards_ready ? "" : " (needs a Claude API key)"}</label>
    <label class="check"><input type="checkbox" name="replays" ${c.replays ? new Safe("checked") : ""}>Let players add replays</label>
    <label class="check"><input type="checkbox" name="streaks" ${c.streaks ? new Safe("checked") : ""}>Post win streaks with the results</label>
    <label class="check"><input type="checkbox" name="allow_tie" ${c.allow_tie ? new Safe("checked") : ""}>Allow ties (single games only)</label>
    <label class="check"><input type="checkbox" name="temp_channels" ${c.temp_channels ? new Safe("checked") : ""}>Make channels for each match</label></div>
    <div class="actions"><button class="go">${q ? "Save queue" : "Create queue"}</button>${q ? [c.locked ? btn("Unlock queue", "unlock", q.id) : btn("Lock queue", "lock", q.id), btn("Empty queue", "clear", q.id), btn("Start new season", "season", q.id), btn("Delete queue", "delqueue", q.id, "bad")] : ""}</div></form>`;
}
const rankRow = (d, r) => h`<tr><td><input name="name" aria-label="Rank name" value="${r.name}"></td><td><input name="min_mmr" type="number" aria-label="Minimum MMR" value="${r.min_mmr}"></td><td><input name="min_duel" type="number" aria-label="Minimum MMR in 1v1" value="${r.min_duel}"></td><td><input name="color" type="color" aria-label="Colour" value="${r.color}"></td><td><select name="role_id" aria-label="Discord role">${options([["", "None"], ...d.roles.map(x => [x.id, x.name])], r.role_id)}</select></td><td>${btn("Remove", "rmrank", "", "quiet")}</td></tr>`;
function adminPage(d) {
  const people = h`<datalist id="people">${d.users.map(u => h`<option value="${u.id}">${u.name}</option>`)}</datalist>`;
  const person = h`<label>Player (Discord user ID)<input name="user_id" list="people" inputmode="numeric" required></label>`;
  return h`<div class="row"><h1 class="grow">Staff</h1>${S.server.home ? h`<a class="btn" href="/log">Log</a>` : ""}<a class="btn" href="/activity">Activity</a></div>${people}
  <section><h2>Queues</h2>${d.queues.map(q => h`<details><summary>${q.name}</summary>${queueForm(d, q)}</details>`)}<details ${d.queues.length ? "" : new Safe("open")}><summary>New queue</summary>${queueForm(d, null)}</details></section>
  ${S.server.home ? h`<section><h2>Announcement</h2><form data-form="news"><p class="muted">A slim line under the menu on every 6mans page. Empty it to take it down.</p><div class="fields"><label>What it says<input name="text" maxlength="90" value="${(d.news || {}).text || ""}"></label><label>Page it opens (optional)<input name="link" maxlength="200" placeholder="/lab" pattern="/.*" value="${(d.news || {}).link || ""}"></label></div><div class="actions"><button class="go">Save</button></div></form></section>` : ""}
  <section><h2>Players</h2><form data-form="mmr"><h3>Set a rating</h3><div class="fields" style="margin-top:12px">${person}<label>Queue<select name="queue">${options(d.queues.map(q => [q.id, q.name]))}</select></label><label>MMR<input name="mmr" type="number" required></label></div><div class="actions"><button>Set rating</button></div></form>
  <form data-form="ban"><h3>Ban from queueing</h3><div class="fields" style="margin-top:12px">${person}<label>Minutes<input name="minutes" type="number" min="1" value="60" required></label><label>Reason<input name="reason" maxlength="200"></label></div><div class="actions"><button>Ban player</button></div>
  ${d.bans.map(b => h`<div class="row" style="margin-top:12px"><span class="grow">${b.name} until ${when(b.banned_until)}: ${b.ban_reason}</span>${btn("Lift ban", "unban", b.id)}</div>`)}</form></section>
  <section><h2>Shared stats</h2><p class="muted">Queues that use the same stats share one leaderboard. <a href="/docs/stats-linking">How it works</a></p>
  <div class="scroll"><table><thead><tr><th>Stats</th><th class="n">Players</th><th>Used by</th></tr></thead><tbody>${d.ladders.map(l => h`<tr><td>${l.name}</td><td class="n">${l.players}</td><td>${l.queues.join(", ") || h`<span class="muted">Not in use</span>`}</td></tr>`)}</tbody></table></div>
  ${d.serverwide ? h`<div class="box"><p>Server-wide stats are on, so every queue shares one leaderboard.</p>${btn("Turn off", "serverwide", "")}</div>` : h`<form data-form="link"><h3>Link a queue</h3><div class="fields" style="margin-top:12px"><label>Queue<select name="queue">${options(d.queues.map(q => [q.id, q.name]))}</select></label><label>Stats to use (empty for its own)<input name="name" list="pools" maxlength="50"></label></div><div class="actions"><button>Link</button></div></form>`}
  <datalist id="pools">${d.ladders.map(l => h`<option value="${l.name}"></option>`)}</datalist>
  ${d.ladders.length > 1 ? h`<form data-form="transfer"><h3>Copy, move or merge</h3><div class="fields" style="margin-top:12px"><label>Do<select name="how">${options([["merge", "Merge: add to it"], ["copy", "Copy over it"], ["move", "Move over it"]])}</select></label><label>From<select name="source">${options(d.ladders.map(l => [l.id, l.name]))}</select></label><label>To<select name="target">${options(d.ladders.map(l => [l.id, l.name]), d.ladders[1].id)}</select></label>
    <label>When merging, MMR is the<select name="blend">${options([["average", "Average"], ["highest", "Highest"], ["lowest", "Lowest"], ["sum", "Sum"], ["keep", "Target's own"]])}</select></label></div><div class="actions"><button>Preview</button></div></form>` : ""}</section>
  ${d.lab ? h`<section><h2>Replay Copilot</h2><form data-form="lab"><p class="muted">Watch games in 3D, and see stats and insights from them. It's an optional beta: until someone presses Join, they only see example games. Pick who gets that offer besides staff.</p><div class="fields"><label>Offer it to<select name="role">${options([["", "Staff only"], ["everyone", "Everyone in the server"], ...d.roles.map(r => [r.id, r.name])], d.lab.role)}</select></label></div><div class="actions"><button>Save</button></div></form>
  <div class="box"><h3>Rocket League ranks</h3><p class="muted">Shows players' own Rocket League ranks next to their ranks here. They come from the PC that runs Replay Copilot, so press this on that PC.${d.lab.ranks ? ` A PC is connected, and ${d.lab.ranked} player${d.lab.ranked === 1 ? " has a rank" : "s have ranks"}.` : ""}</p><div class="actions">${btn(d.lab.ranks ? "Connect again" : "Connect Replay Copilot", "realon")}${d.lab.ranks ? btn("Turn off and delete ranks", "realoff") : ""}</div></div></section>` : ""}
  <section><h2>Ranks</h2><details><summary>${d.ranks.length} ranks</summary><form data-form="ranks"><div class="scroll"><table style="min-width:640px"><thead><tr><th>Name</th><th>From MMR</th><th>From MMR in 1v1</th><th>Colour</th><th>Discord role</th><th></th></tr></thead><tbody>${d.ranks.map(r => rankRow(d, r))}</tbody></table></div><div class="actions"><button class="go">Save ranks</button>${btn("Add rank", "addrank")}</div></form></details></section>
  <section><h2>Staff log</h2>${d.audit.length ? h`<table><tbody>${d.audit.map(a => h`<tr><td class="muted small">${when(a.at)}</td><td>${a.actor} ${a.action}</td></tr>`)}</tbody></table>` : h`<p class="muted">Nothing yet.</p>`}</section>`;
}
function writtenPage({ text, menu }, name) {
  const inline = t => new Safe(put(md(t)).replace(/\[([^\]]+)\]\((\/[^)\s]*|https:\/\/[^)\s]+)\)/g, '<a href="$2">$1</a>'));
  const blocks = text.trim().split(/\r?\n\s*\r?\n/).map(b => b.split(/\r?\n/)).map(rows => {
    const [first] = rows, items = (mark) => rows.map(r => h`<li>${inline(r.replace(mark, ""))}</li>`);
    if (first.startsWith("# ")) return h`<h1>${first.slice(2)}</h1>`;
    if (first.startsWith("### ")) return h`<h3>${first.slice(4)}</h3>`;
    const pic = /^!\[([^\]]*)\]\((\/static\/[\w\/.-]+) (\d+)x(\d+)\)$/.exec(first);   // ![what it shows](/static/guide/a.webp 900x600)
    if (pic) return h`<button type="button" class="docpic" data-act="zoom" data-arg="${pic[2]}" aria-label="Make this picture bigger: ${pic[1]}"><img src="${pic[2]}" alt="${pic[1]}" width="${pic[3]}" height="${pic[4]}" loading="lazy"></button>`;
    if (first.startsWith("> ")) return h`<p class="tip">${inline(rows.map(r => r.replace(/^> ?/, "")).join(" "))}</p>`;
    if (first.startsWith("? ")) {   // a link can open one question: /docs/faq#is-it-free
      const id = first.slice(2).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""), here = location.hash === `#${id}`;
      if (here) setTimeout(() => $(`#${id}`)?.scrollIntoView({ block: "center" }), 60);
      return h`<details class="faq" id="${id}" ${here ? new Safe("open") : ""}><summary>${first.slice(2)}</summary><p>${inline(rows.slice(1).join(" "))}</p></details>`;
    }
    if (first.startsWith("## ")) {   // and one part: /docs/faq#about-replay-copilot
      const id = `about-${first.slice(3).toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
      if (location.hash === `#${id}`) setTimeout(() => $(`#${id}`)?.scrollIntoView(), 60);
      return h`<h2 id="${id}">${first.slice(3)}</h2>`;
    }
    if (/^\d+\. /.test(first)) return h`<ol>${items(/^\d+\. /)}</ol>`;
    if (first.startsWith("- ")) return h`<ul>${items(/^- /)}</ul>`;
    if (first.startsWith("|")) { const [top, , ...body] = rows.map(r => r.split("|").slice(1, -1).map(c => inline(c.trim()))); return h`<div class="scroll"><table><thead><tr>${top.map(c => h`<th>${c}</th>`)}</tr></thead><tbody>${body.map(r => h`<tr>${r.map(c => h`<td>${c}</td>`)}</tr>`)}</tbody></table></div>`; }
    return h`<p>${inline(rows.join(" "))}</p>`;
  });
  const flat = menu.flatMap(g => g.pages), i = flat.findIndex(x => x.id === name), to = x => x.id === "guide" || x.id === "changelog" ? `/${x.id}` : `/docs/${x.id}`;
  return h`<div class="docs"><label class="tocpick">Docs page<select id="docpick">${menu.map(g => h`<optgroup label="${g.name}">${options(g.pages.map(x => [to(x), x.title]), to({ id: name }))}</optgroup>`)}</select></label><nav class="toc" aria-label="Docs">${menu.map(g => h`<div><span class="cap">${g.name}</span>${g.pages.map(x => h`<a href="${to(x)}" ${x.id === name ? new Safe('aria-current="page"') : ""}>${x.title}</a>`)}</div>`)}</nav>
    <div><article class="doc">${blocks}</article><div class="row pager">${i > 0 ? h`<a class="btn" href="${to(flat[i - 1])}">← ${flat[i - 1].title}</a>` : ""}<span class="grow"></span>${flat[i + 1] ? h`<a class="btn" href="${to(flat[i + 1])}">${flat[i + 1].title} →</a>` : ""}</div></div></div>`;
}
function calculatorPage(queues, f, r) {
  return h`<h1 class="lined">MMR calculator</h1><p class="muted">What a match would be worth for settled players. New players move further.</p>
  <form data-form="calc"><div class="fields"><label>Queue<select name="queue">${options(queues.map(q => [q.id, q.name]), f.queue)}</select></label><label>Blue Team's MMRs<input name="blue" value="${f.blue}" required></label><label>Orange Team's MMRs<input name="orange" value="${f.orange}" required></label></div><div class="actions"><button class="go">Work it out</button></div></form>
  ${r ? h`<div class="mcards" style="margin-top:18px">${r.outcomes.map(([name, sides], w) => h`<article class="mcard"><h2 class="c${w}">${name}</h2><div class="sides">${sides.map((side, t) => h`${t ? h`<span class="versus">vs</span>` : ""}<div><span class="tag c${t}">${TEAMS[t]}</span>${side.map(([was, d]) => h`<div class="slot"><span>${was}</span>${signed(d)}</div>`)}</div>`)}</div></article>`)}</div>` : ""}
  <p><a href="/docs/mmr">How MMR works</a></p>`;
}
const failed = () => new URLSearchParams(location.search).get("signin") === "failed" ? "Discord sign-in didn't finish. Try again." : "";
const stranger = () => S.signed_in && !S.me;   // signed in, but not in this server
function welcome(board) {
  return h`${failed() ? h`<p class="notice" role="alert">${failed()}</p>` : ""}
  ${S.demo ? h`<div class="welcome">${signIn()}</div>` : stranger() ? h`<div class="row welcome"><div class="grow"><b>You're not in this server.</b> <span class="muted">You can look at its leaderboards. To play, join it on Discord at the top.</span></div></div>` : ""}
  ${board ? leaderboardPage(board) : h`<h1>Leaderboard</h1><p class="muted">There are no queues yet.</p>`}`;
}
/* The front page for people who aren't signed in: 6mans or Replay Copilot. Picking either one opens what both are.
   While Replay Copilot is staff only they get the leaderboard instead. */
const choosing = () => S.locked && S.lab_out && !stranger();
function choosePage() {
  const side = (id, picture, name, line) => h`<input type="radio" name="side" id="to-${id}" value="${id}" aria-controls="about"><label for="to-${id}"><img src="${picture}" alt="" width="84" height="84"><b>${name}</b><span>${line}</span></label>`;
  const lab = S.demo ? h`<a class="btn" href="/lab">Open Replay Copilot</a>` : h`<a class="btn discord" href="/auth/login?lab=1">${discordLogo}Sign in to Replay Copilot</a>`;
  return h`${failed() ? h`<p class="notice" role="alert">${failed()}</p>` : ""}
  <section class="choose"><h1>What are you here for?</h1>
    ${side("six", $("link[type='image/png']").href, "6mans", "Play private matches")}${side("lab", "/static/lab.svg", "Replay Copilot", "Learn from your replays")}
    <div id="about" role="region" aria-label="What each one is"><div><div class="both">
      <article class="pick-six"><h2>6mans</h2><p>Join a queue, get fair teams and play a best of 3 with people from our Discord. Winning raises your MMR and your rank.</p><div class="actions">${S.demo ? S.demo_users.slice(0, 2).map(u => btn(`Play as ${u.name}`, "demologin", u.id, u.id === "1" ? "go" : "")) : discordButton()}<a class="btn" href="/matches">Matches</a></div></article>
      <article class="pick-lab"><h2>Replay Copilot <small>beta</small></h2><p>Watch your games in 3D and see what to work on. Add replays yourself, or let the optional Windows app send them and show live stats.</p><div class="actions">${lab}<a class="btn" href="/lab#/live">Live match</a><a class="btn" href="/docs/faq#about-replay-copilot">How it works</a></div></article></div>
      <p class="more">${S.demo ? "" : h`Both are free and need you to be in our Discord. `}Questions? <a href="/docs/faq">Read the FAQ</a>.</p></div></div>${inviteCard("big")}</section>`;
}
function signIn() {
  if (stranger()) return h`<h1>You're not in this server</h1><p class="muted">Only its members can see this. Join it on Discord first, then reload this page.</p>${inviteCard("big")}`;
  const id = !S.demo && wanted();
  return h`<h1>${id ? `Sign in to see match #${id}` : "Sign in to play"}</h1><p class="muted">${failed() || (id ? "See who played and how it went. You'll come straight back to this match." : "Queue up, vote and check your rating from the browser.")}</p>
  ${S.demo ? h`<p>This is a demo with made-up players. Pick one to play as; the first is also staff.</p><div class="actions">${S.demo_users.map(u => btn(`Play as ${u.name}`, "demologin", u.id, u.id === "1" ? "go" : ""))}</div>` : h`<div class="actions">${discordButton()}</div><p class="muted small">You need to be in our Discord to play and to see who played.</p>${inviteCard("big")}`}`;
}

