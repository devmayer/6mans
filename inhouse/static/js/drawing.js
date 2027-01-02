// ---------- drawing ----------
// Hovering, tapping or tabbing to anything with data-tip explains it: points on a graph, or what sigma is.
function explain(e) {
  const tip = $("#tip"), at = e.target.closest?.("[data-tip]"); tip.classList.toggle("on", !!at); if (!at) return;
  tip.textContent = at.dataset.tip; const r = at.getBoundingClientRect(), w = tip.offsetWidth / 2 + 8, tall = tip.offsetHeight;
  tip.style.left = `${Math.max(w, Math.min(innerWidth - w, r.left + r.width / 2))}px`;
  tip.style.top = `${r.top < tall + 12 ? r.bottom + tall + 8 : r.top - 8}px`;   // below if there's no room above
}
addEventListener("pointerover", explain);
addEventListener("focusin", e => { if (e.target.matches(":focus-visible")) explain(e); });
addEventListener("focusout", () => $("#tip").classList.remove("on"));
addEventListener("keydown", e => { if (e.key === "Escape") $("#tip").classList.remove("on"); });
addEventListener("scroll", () => $("#tip").classList.remove("on"), { passive: true, capture: true });
/* A graph's place on the page, with what to draw in it. draw() fills it in, and keeps the graph that was there, so new numbers move into place. */
const chart = (key, kind, spec) => h`<div data-chart="${JSON.stringify({ key, kind, ...spec })}"></div>`;
const charted = el => new Map([...el.querySelectorAll("[data-chart]")].map(x => [JSON.parse(x.dataset.chart).key, x]));
function plotAll(el, old) {
  for (const [key, spot] of charted(el)) {
    const box = old.get(key) || spot; if (box !== spot) { box.dataset.chart = spot.dataset.chart; spot.replaceWith(box); }
    const { kind, says, act, args, ...spec } = JSON.parse(spot.dataset.chart);
    plot(box, kind, { ...spec, ...(says ? { labels: i => says[i] } : {}), ...(act ? { pick: (i, typed) => {   // the click carries on to the page, which does what data-act says
      if (args[i] == null) { delete box.dataset.act; return; }
      box.dataset.act = act; box.dataset.arg = args[i]; if (typed) box.click();
    } } : {}) });
  }
}
let drawn = null;   // the page the last drawing was for
/* The Queues page is made with React: charts/queues.jsx. Everything else here is drawn by draw(). */
let reactPage = null;
const seenQueues = () => { try { return localStorage.getItem("queues") === "1"; } catch { return false; } };
const reactFile = () => import($("meta[name='charts']").content.replace("charts.js", "queues.js"));
if (place() === "/" && seenQueues()) reactFile().catch(() => {});   // fetched along with the data, for those who get to see the queues
async function showReact(el, turn) {
  const { open } = await reactFile(); if (turn !== turnNo) return;
  const tools = { S, times: fillTimes && fillTimes.from === base() ? fillTimes : null };
  if (reactPage) Object.assign(reactPage.tools, tools);
  else {
    Object.assign(tools, { hue, tier, tierShort, realTip, since, when, score, count, hourName, dayName, TEAMS, PHASE, here, api, icon: sideIcon, signIn: () => put(signIn()),
      act: async (act, arg) => { try { await ACTS[act](arg); if (DONE[act]) toast(DONE[act]); await refresh(); } catch (err) { toast(err.message); } } });
    el.html = null; drawn = page; reactPage = Object.assign(open(el, tools), { tools });
    if (!still()) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "ease-out" });
  }
  reactPage.show(); try { localStorage.setItem("queues", "1"); } catch { /* it loads a little later next time */ }
}
function draw(el, html) {
  const view = el.id === "view", fresh = view && drawn !== page, first = fresh && !drawn, text = put(html);
  if (el.html === text && !fresh) return;         // nothing changed, so leave it alone
  const move = !still(), was = move && snapshot(el), board = !fresh && $(".board", el), at = board && [board.scrollLeft, board.scrollTop];
  const on = document.activeElement, key = on && el.contains(on) && on.dataset.act ? [on.dataset.act, on.dataset.arg] : null;
  const graphs = fresh ? new Map() : charted(el);
  el.html = text;
  if (view && reactPage) { reactPage.close(); reactPage = null; }
  if (view) { drawn = page; el.classList.toggle("fresh", fresh && place() !== "/log"); }
  el.innerHTML = text.replace(/(href|src)="(\/[^"]*)"/g, (_, k, to) => `${k}="${here(to)}"`);   // text is escaped, so only our own links look like this
  plotAll(el, graphs);
  if (at && $(".board", el)) [$(".board", el).scrollLeft, $(".board", el).scrollTop] = at;
  if (move) animateFrom(was, el, fresh);
  if (move && fresh && !first) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "ease-out" });
  if (key) [...el.querySelectorAll("[data-act]")].find(b => b.dataset.act === key[0] && b.dataset.arg === key[1])?.focus();
}
const FOOT = [["/docs/faq", "FAQ"], ["/docs/commands", "Commands"], ["/features", "Features"], ["https://github.com/devmayer/replay-copilot/blob/main/CHANGELOG.md", "Changelog"], ["/docs/privacy", "Privacy"]];
const hushed = () => { try { return JSON.parse(localStorage.getItem("hushed")) || []; } catch { return []; } };
/* A slim announcement hanging from the menu. Closing it hides that one; the next one shows again. */
const unread = () => { try { return S.news && S.news.text && localStorage.getItem("news") !== S.news.text; } catch { return true; } };
const ribbon = () => !unread() ? "" : h`<div class="news" role="note" aria-label="Announcement">${S.news.link ? h`<a href="${S.news.link}">${S.news.text}<i aria-hidden="true">→</i></a>` : h`<span>${S.news.text}</span>`}<button type="button" data-act="read" aria-label="Close this announcement">✕</button></div>`;
function chrome() {
  draw($("#foot"), h`<nav aria-label="Footer">${FOOT.map(([to, label]) => to[0] === "/" ? h`<a href="${to}">${label}</a>` : h`<a href="${to}" target="_blank" rel="noopener">${label}</a>`)}</nav>${S.me ? inviteCard("small") : ""}<a class="sig" href="https://github.com/devmayer" target="_blank" rel="noopener">made by mayor</a>`);
  const at = place(), me = S.me, lab = me && me.lab_see && !S.locked;
  const on = at.startsWith("/match") ? "/matches" : at.startsWith("/leaderboard") || S.locked && at === "/" && !choosing() ? "/leaderboard" : at === "/changelog" || at.startsWith("/docs") ? "/guide" : /^\/(admin|log|activity|transcript|calculator)/.test(at) ? "/admin" : me && at === `/player/${me.id}` ? at : at.startsWith("/player") ? "/leaderboard" : at;
  const quiet = "Notification" in window && Notification.permission === "default" ? h`<button type="button" class="quiet" data-act="notify" data-plain aria-label="Notify me when a match is ready" title="Notify me when a match is ready">${new Safe(sideIcon("bell"))}</button>` : "";
  sideMenu({ name: S.server.home ? S.app : S.server.name, picture: S.server.home || !S.server.icon ? $("link[type='image/png']").href : S.server.icon, home: "/", half: "six", at: on, copilot: lab ? "/lab" : null, flask: "/static/lab.svg", beta: true,
    six: [...(S.locked ? [] : [["/", "Queues", "swap"]]), ["/leaderboard", "Leaderboard", "trophy"], ["/matches", "Matches", "log"]],
    help: [...(me ? [] : [["/features", "Features", "wand"]]), ["/guide", "Docs", "help"], ["/support", "Contact support", "chat"], ...(me && me.staff ? [["/admin", "Staff", "sliders"]] : [])],
    foot: me ? sideYou(put(avatar(me)), me.name, `/player/${me.id}`, put(quiet)) : put(h`${inviteCard("small")}${S.signed_in ? btn("Sign out", "logout", "", "quiet") : S.demo ? "" : discordButton("Sign in")}`) });
  document.body.classList.toggle("front", at === "/" && choosing());
  document.body.classList.toggle("fluid", at.startsWith("/leaderboard") || !!S.locked && at === "/" && !choosing());   // the leaderboard uses the whole screen
  const bar = $("#bar"), m = me && me.match, waiting = me && S.queues ? S.queues.filter(q => q.players.some(p => p.id === me.id)) : [];
  const strip = (...inside) => h`<div class="strip"><div>${inside}</div></div>`, clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const playing = x => h`<span class="clockup" tabindex="0" data-tip="${x.phase === "live" ? `Roughly how long this match has been in play. It started at ${clock(x.live_at)}.` : `Time since the queue popped, at ${clock(x.created_at)}. It starts over once play begins.`}">${upFrom(x.phase === "live" ? x.live_at : x.created_at)}</span>`;
  // Everyone sees when a match is on. People who aren't in it can close the banner, and it stays closed for that match.
  const shown = at === "/" && (!S.locked || choosing()), others = m || shown ? [] : (S.playing || S.active || []).filter(x => !hushed().includes(x.id)).sort((a, b) => b.id - a.id), top = m && shown && m.phase === "live" ? null : m || others[0];   // the Queues page already shows matches in play
  const text = [top ? strip(h`<i class="beat"></i><span class="grow">${PHASE[top.phase]}: ${top.queue} #${top.id}${others.length > 1 ? S.locked ? h` <span class="muted">and ${others.length - 1} more</span>` : h` <a class="more" href="/">and ${others.length - 1} more</a>` : ""}</span>`, playing(top), h`<a class="btn over${m ? " go" : ""}" href="/match/${top.id}">Open match</a>`,
    m ? "" : h`<button type="button" class="quiet shut" data-act="hush" data-arg="${JSON.stringify(others.map(x => x.id))}" aria-label="Close this banner">✕</button>`) : "",
  ...m ? [] : waiting.filter(q => q.check && q.check.waiting.includes(me.id)).map(q => strip(h`<span class="grow">Still want to play ${q.name}? You'll be taken out of the queue in ${timer(q.check.until)}.</span>`, btn("Keep my spot", "stay", q.id, "go"))),
  m ? "" : waiting.length ? strip(h`<span class="grow">In queue for ${waiting.map(q => q.name).join(", ")}</span>`, (t => h`<span class="clockup" tabindex="0" data-tip="How long you've been waiting. You joined at ${clock(t)}.">${upFrom(t)}</span>`)(Math.min(...waiting.map(q => q.players.find(p => p.id === me.id).joined_at))))
    : me && me.banned_until > now() ? strip(h`<span>You can't queue for ${timer(me.banned_until)}. ${me.ban_reason}.</span>`) : ""].filter(Boolean);
  const looks = !text.length ? unread() ? "on" : "" : top ? "on hot" : "on"; if (bar.className !== looks) bar.className = looks;
  draw(bar, h`${ribbon()}${text}`);
  const dlg = $("#found"), mine = m && m.phase === "ready" && m.players.find(p => p.id === me.id);
  if (mine) {
    draw(dlg, h`<h2 id="found-title">Match found: ${m.queue}</h2><div class="clock" data-until="${m.deadline}">${left(m.deadline)}</div><div class="pips" role="img" aria-label="${m.players.filter(p => p.ready).length} of ${m.players.length} ready">${m.players.map(p => h`<i class="${p.ready ? "on" : ""}" data-bump="${p.id}" data-value="${p.ready}"></i>`)}</div>
      ${mine.ready ? h`<p class="muted">You're ready. Waiting for the others.</p>` : h`<div class="row" style="justify-content:center">${btn("Ready", "ready", m.id, "go")}${btn("Decline", "decline", m.id, "bad")}</div>`}`);
    if (!dlg.open) dlg.showModal();
  } else if (dlg.open) dlg.close();
  announce(me, m);
}
function announce(me, m) {
  const key = m ? `${m.id}:${m.phase}:${m.turn === me.id}` : "";
  if (seenPhase !== null && key !== seenPhase && m && document.hidden) {
    const text = m.phase === "ready" ? "Match found. Ready up!" : m.turn === me.id ? "It's your pick." : m.phase === "gather" ? "Teams are set. Join any voice channel." : m.phase === "live" ? "Game on." : /vote/.test(m.phase) ? "A vote is open." : "";
    if (text && "Notification" in window && Notification.permission === "granted") new Notification(S.app, { body: text, tag: "match" });
  }
  // Jump to the match once ready-up is over, but only at that moment.
  const [oldId, oldPhase] = (seenPhase || "").split(":");
  const started = seenPhase !== null && m && m.phase !== "ready" && (oldId !== String(m.id) || oldPhase === "ready");
  seenPhase = key;                                // set first: go() comes back through here
  if (started) go(`/match/${m.id}`);
}
function title() {
  const m = S.me && S.me.match;
  document.title = m && m.phase === "ready" && Math.floor(Date.now() / 1000) % 2 ? "Match found!" : S.server.home ? S.app : `${S.server.name} · ${S.app}`;
}

fetch("/api/invite").then(r => r.ok ? r.json() : club).then(d => { club = d; if (!S) return; chrome(); if ($(".lp")) landingLive(); else if ($("#view .invite")) render(); }).catch(() => {});   // the plain card still links there
let turnNo = 0;
async function render(moved) {
  const turn = ++turnNo, view = $("#view"), [, name = "", arg = ""] = place().split("/");
  try {
    let html;
    if (name === "features") { page.facts ??= await api("/api/matches/graph").catch(() => ({ matches: [] })); html = featuresPage(page.facts); }
    else if (name === "guide" || name === "changelog") html = writtenPage(await api(`/api/pages/${name}`), name);
    else if (name === "docs") html = writtenPage(await api(`/api/pages/${encodeURIComponent(arg || "guide")}`), arg || "guide");
    else if (name === "support") html = supportPage();
    else if (name === "calculator") { const qs = S.queues || S.boards, f = page.calc || (page.calc = { queue: qs[0] && qs[0].id, blue: "1000, 1000, 1000", orange: "1000, 1000, 1000" }); html = calculatorPage(qs, f, f.queue ? await api(`/api/queues/${f.queue}/calculate?${new URLSearchParams({ blue: f.blue, orange: f.orange })}`) : null); }
    else if (!name && choosing()) { showLanding(view); html = null; }
    else if (S.locked && (!name || name === "leaderboard")) {
      const q = arg || (S.boards[0] && S.boards[0].id);
      page.board = q ? await api(`/api/queues/${encodeURIComponent(q)}/leaderboard?season=${page.season || 0}`) : null;
      html = welcome(page.board);
    } else if (S.locked && name === "matches") { page.open_history = await api(graphQuery()); html = historyPage(null, [], 0, page.open_history); }
    else if (S.locked) html = signIn();
    else if (!name) { await loadTimes().catch(() => {}); if (turn === turnNo) await showReact(view, turn); html = null; }
    else if (name === "match") { const m = S.active.find(m => m.id === +arg) || await api(`/api/matches/${encodeURIComponent(arg)}`); page.lab = S.me && S.me.lab && m.games.length ? await api(`/api/lab/match/${m.id}`).catch(() => null) : null; html = matchPage(m, await cardsFor(m)); }
    else if (name === "leaderboard") {
      const q = arg || (S.queues[0] && S.queues[0].id);
      if (q) page.board = await api(`/api/queues/${encodeURIComponent(q)}/leaderboard?season=${page.season || 0}`);
      if (page.open) page.detail = await api(`/api/players/${encodeURIComponent(page.open)}`);
      html = q ? leaderboardPage(page.board) : h`<h1>Leaderboard</h1><p class="muted">There are no queues yet.</p>`;
    } else if (name === "player") { page.player = await api(`/api/players/${encodeURIComponent(arg)}`); [page.labs, page.moves] = S.me && S.me.lab ? await Promise.all([labBoard(), api(`/api/lab/mmr/${encodeURIComponent(arg)}`).then(d => d.games, () => [])]) : [null, []]; if (page.extra) page.extra = await extras(); page.vs = S.me && S.me.id !== arg ? await api(`/api/compare/${S.me.id}/${encodeURIComponent(arg)}`) : null; html = playerPage(page.player, page.vs); }
    else if (name === "matches") { const [found, people, graph] = await Promise.all([picky() ? null : api(historyQuery("/api/matches", { page: +arg || 0 })), api("/api/players"), +arg && !picky() ? null : api(graphQuery())]); page.past = [found || await slotMatches(graph, +arg || 0), people.players, +arg || 0, +arg ? null : graph]; html = historyPage(...page.past); }
    else if (name === "transcript") html = transcriptPage(await api(`/api/matches/${encodeURIComponent(arg)}/transcript`));
    else if (name === "log") { const f = page.log || (page.log = {}); html = logPage(await api(`/api/admin/log?${new URLSearchParams({ problems: !!f.problems, find: f.find || "", before: f.before || 0 })}`)); }
    else if (name === "activity") { page.activity = await api("/api/admin/activity"); html = activityPage(page.activity); }
    else if (name === "admin") { page.admin = await api("/api/admin"); html = adminPage(page.admin); }
    else html = h`<h1>Page not found</h1><p><a href="/">Back to queues</a></p>`;
    if (turn !== turnNo) return;
    if (html !== null) draw(view, html);
    if (name === "features") showtime(view);
    if (name === "support") askPerson();
  } catch (e) { if (turn === turnNo) draw(view, h`<h1>Couldn't open that</h1><p class="muted">${e.message}</p><p><a href="/">Back to queues</a></p>`); }
  if (moved) {
    scrollTo(0, 0); view.focus({ preventScroll: true });
    if (location.hash === "#list" && turn === turnNo) $("#list")?.scrollIntoView();
    if (picked() && turn === turnNo) {
      const card = $(`#m${picked()}`);
      if (card) card.scrollIntoView({ block: "center" });
      else if ($(".mcards", view)) { history.replaceState({}, "", here(`/match/${picked()}`)); return arrived(); }  // it's on an older page by now
    }
  }
}
async function refresh(moved) {
  const from = base(), got = await api("/api/state");
  if (base() !== from) return;                    // they've gone to another server meanwhile
  S = got; loaded = loaded || S.version; newest = S.version; skew = S.now - Date.now() / 1000;
  const before = location.pathname; chrome();
  if (location.pathname !== before) return;       // chrome() moved us to the match page
  // Don't wipe a form someone is filling in; those pages reload after each save.
  if ($("#ask").open) return listen();
  const typing = $("#view").contains(document.activeElement) && document.activeElement.matches("input:not([type=checkbox]),select,textarea");
  const still = /^\/(admin|log|guide|changelog|support|docs(\/.*)?)$/.test(place());  // docs have nothing live, and a redraw would close the FAQ
  if (moved || !(still || typing)) await render(moved);
  listen();
}
function go(path) { if (path === "/support") cameFrom = place(); history.pushState({}, "", here(path)); arrived(); }
let newest = "", touched = false, active = 0;   // the version the server has now, whether anything on this page was filled in, and when someone last did something
let shown = base(), loaded = "";   // loaded is the version of the website this tab is running
/* The address changed. Another server means starting over with its data. */
function arrived() {
  if (loaded && S.version !== loaded) return location.reload();   // the website was updated since this tab opened
  page = {}; touched = false;
  if (base() === shown) { chrome(); return render(true); }
  shown = base(); seenPhase = null;
  if (stream) { stream.close(); stream = null; }
  refresh(true).catch(lost);
}
// Signed-out pages aren't live, so ask now and then whether a match is on.
setInterval(async () => {
  if (!S || !S.locked || document.hidden) return;
  const from = S, got = await api("/api/state").catch(() => null);
  if (got) newest = got.version;
  if (got && got.locked && S === from) { S.playing = got.playing; chrome(); }
}, 20000);
/* After an update, a tab nobody is using reloads itself. Never during a match, with a popup open, or once
   something on the page was typed, picked or added. Those tabs get the update when they go to another page. */
for (const what of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"]) addEventListener(what, () => { active = Date.now(); }, { passive: true, capture: true });
for (const what of ["input", "change"]) addEventListener(what, e => { if ($("#view").contains(e.target)) touched = true; }, true);
const quiet = () => !touched && !$("#ask").open && !(S.me && S.me.match) && !document.activeElement?.matches("input,select,textarea") && (document.hidden || Date.now() - active > 30000);
async function catchUp() {
  if (!S || !loaded || newest === loaded || !quiet()) return;
  const got = await api("/api/state").catch(() => null);   // is the site back up, and has a match started since?
  if (!got || got.version === loaded || got.me && got.me.match || !quiet()) return;
  try { sessionStorage.setItem("stay", JSON.stringify([location.href, scrollY])); } catch { /* it just starts at the top */ }
  location.reload();
}
setInterval(catchUp, 10000);
/* Back to where they were reading before the page reloaded itself. */
function settle() {
  try { const [at, y] = JSON.parse(sessionStorage.getItem("stay")) || []; sessionStorage.removeItem("stay"); if (at === location.href) scrollTo(0, y); } catch { /* nothing was kept */ }
}
const lost = e => draw($("#view"), h`<h1>Can't open that</h1><p class="muted">${e.message || "Check your connection, then reload."}</p><p><a href="/">Go to the home page</a></p>`);
function listen() {
  if (stream || S.locked) return;
  const live = stream = new EventSource(here("/api/events"));
  live.onmessage = () => refresh().catch(() => {});
  // Browsers give up for good if the site answers with an error, like while it restarts. Start over instead.
  live.onerror = () => { if (live.readyState === 2 && stream === live) { stream = null; setTimeout(() => refresh().catch(listen), 3000); } };
}

// Close the line when leaving the page. Browsers keep left pages ready for the Back button, and allow only six lines at once.
addEventListener("pagehide", () => { if (stream) { stream.close(); stream = null; } });
addEventListener("pageshow", e => { if (e.persisted) refresh().then(listen, listen); });
