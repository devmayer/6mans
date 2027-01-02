// ---------- actions ----------
const post = (path, body) => api(path, "POST", body);
const sure = (text, fn) => confirm(text) ? fn() : null;
const ACTS = {
  join: q => post(`/api/queues/${q}/join`), leave: q => post(`/api/queues/${q}/leave`), stay: q => post(`/api/queues/${q}/stay`),
  ready: m => post(`/api/matches/${m}/ready`), decline: m => post(`/api/matches/${m}/decline`),
  vote: a => { const [m, kind, choice] = JSON.parse(a); return post(`/api/matches/${m}/vote`, { kind, choice }); },
  pick: a => { const [m, user_id] = JSON.parse(a); return post(`/api/matches/${m}/pick`, { user_id }); },
  rematch: m => post(`/api/matches/${m}/rematch`),
  mvp: a => { const [m, user_id] = JSON.parse(a); return post(`/api/matches/${m}/mvp`, { user_id }); },
  result: async a => {
    const [m, result] = JSON.parse(a), path = `/api/admin/matches/${m}/result`, name = { team1: "Blue Team won", team2: "Orange Team won", tie: "Tie", cancel: "Cancelled" }[result];
    if (!await ask(`Match #${m}: ${name}?`, previewTable(await post(path, { result, preview: true })))) return null;
    return post(path, { result });
  },
  serverwide: () => sure("Turn off server-wide stats? Every queue goes back to the stats it used before.", () => post("/api/admin/serverwide", {})),
  fill: q => post(`/api/demo/fill/${q}`),
  demologin: async user_id => { await post("/api/demo/login", { user_id }); location.href = here("/"); },
  read: () => { try { localStorage.setItem("news", S.news.text); } catch { /* it comes back next time */ } S.news = null; chrome(); },
  hush: ids => { try { localStorage.setItem("hushed", JSON.stringify([...hushed(), ...JSON.parse(ids)].slice(-50))); } catch { /* it comes back next time */ } chrome(); },
  realon: async () => { const { key } = await post("/api/admin/lab/ranks", { on: true }); window.open(`http://localhost:8712/#ranks=${key}`, "_blank", "noopener"); refresh(true); },
  realoff: async () => { await post("/api/admin/lab/ranks", { on: false }); toast("Ranks turned off"); refresh(true); },
  logout: async () => { await post("/auth/logout"); location.href = here("/"); },
  notify: () => Notification.requestPermission(),
  lock: q => post(`/api/admin/queues/${q}/lock`), unlock: q => post(`/api/admin/queues/${q}/unlock`),
  clear: q => sure("Remove everyone from this queue?", () => post(`/api/admin/queues/${q}/clear`)),
  season: q => sure("Start a new season? Everyone keeps their MMR, but wins and losses start over. This season's final results get posted in Discord.", () => post(`/api/admin/queues/${q}/season`)),
  delqueue: q => sure("Delete this queue and its leaderboard? Match history stays.", () => api(`/api/admin/queues/${q}`, "DELETE")),
  unban: u => api(`/api/admin/bans/${u}`, "DELETE"),
};
const DONE = { join: "You're in the queue", leave: "You left the queue", stay: "You kept your spot", result: "Result saved", lock: "Queue locked", unlock: "Queue open", clear: "Queue emptied", season: "New season started", delqueue: "Queue deleted", unban: "Ban lifted" };
document.addEventListener("click", async e => {
  const a = e.target.closest("a[href^='/']");
  if (a && !a.hasAttribute("download") && !/^\/(auth\/|lab(#|$))/.test(a.getAttribute("href")) && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) { e.preventDefault(); go(a.getAttribute("href")); return; }
  const b = e.target.closest("[data-act]"); if (!b) return;
  const { act, arg } = b.dataset;
  if (VIEW[act]) {
    const here = page;
    try { await VIEW[act](arg); } catch (err) { toast(err.message); }
    if (page !== here) return;                    // they moved on while it loaded
    await redraw();
    if (page !== here) return;
    const again = [...document.querySelectorAll(`button[data-act="${act}"]`)].find(x => x.dataset.arg === arg);
    if (again) again.focus({ preventScroll: true });
    return;
  }
  if (act === "rmrank") return b.closest("tr").remove();
  if (act === "addrank") return b.closest("form").querySelector("tbody").insertAdjacentHTML("beforeend", put(rankRow(page.admin, { name: "", min_mmr: 0, min_duel: 0, color: "#ffd166", role_id: "" })));
  b.disabled = true;
  try { if (await ACTS[act](arg) !== null) { if (DONE[act]) toast(DONE[act]); await refresh(place() === "/admin"); } }
  catch (err) { toast(err.message); }
  b.disabled = false;
});
document.addEventListener("submit", async e => {
  e.preventDefault();
  const f = e.target, d = Object.fromEntries(new FormData(f)), arg = f.dataset.arg;
  if (f.method === "dialog") return $("#ask").close(e.submitter ? e.submitter.value : "no");
  if (f.dataset.form === "calc") { const old = page.calc; page.calc = d; try { await api(`/api/queues/${d.queue}/calculate?${new URLSearchParams({ blue: d.blue, orange: d.orange })}`); } catch (err) { page.calc = old; return toast(err.message); } return render(); }
  if (f.dataset.form === "log") { page.log = { ...page.log, find: d.find.trim(), before: 0 }; return render(); }
  try {
    if (f.dataset.form === "support") return await sendSupport(f, d);
    if (f.dataset.form === "queue") {
      const config = { team_mode: d.team_mode, mmr_mode: d.mmr_mode, map_mode: d.map_mode, report_mode: d.report_mode, results_channel_id: d.results_channel_id, lobby_channel_id: d.lobby_channel_id, return_channel_id: d.return_channel_id, best_of: +d.best_of, maps: d.maps.split("\n"), mmr_static: "mmr_static" in d, scoreboards: "scoreboards" in d, replays: "replays" in d, streaks: "streaks" in d, scoreboard_hint: d.scoreboard_hint, required_roles: new FormData(f).getAll("required_roles"), allow_tie: "allow_tie" in d, temp_channels: "temp_channels" in d };
      for (const [k] of NUMBERS) config[k] = +d[k];
      if (!d.start_mmr) delete config.start_mmr;   // the bot picks one that suits the team size
      await api(`/api/admin/queues${arg ? "/" + arg : ""}`, arg ? "PUT" : "POST", { name: d.name, channel_id: d.channel_id, config });
      toast(arg ? "Queue saved" : "Queue created");
    } else if (f.dataset.form === "mmr") { await post(`/api/admin/queues/${d.queue}/mmr`, { user_id: d.user_id, mmr: +d.mmr }); toast("Rating set"); }
    else if (f.dataset.form === "replace") {
      const path = `/api/admin/matches/${arg}/replace`, body = { out: d.out, new: d.new };
      if (!await ask(`Replace a player in match #${arg}?`, previewTable(await post(path, { ...body, preview: true })))) return;
      await post(path, body); toast("Player replaced"); document.activeElement.blur();
    } else if (f.dataset.form === "stats") {
      const path = `/api/admin/queues/${arg}/stats`, body = { users: [...page.picked], stat: d.stat, action: d.action, value: +d.value || 0 };
      if (d.value === "" && d.action !== "reset") throw new Error("Give an amount.");
      const { plan } = await post(path, { ...body, preview: true });
      if (!plan.length) throw new Error("That wouldn't change anything.");
      if (!await ask(`Change ${plan.length} player${plan.length === 1 ? "" : "s"}?`, planTable(plan))) return;
      saved(await post(path, { ...body, users: plan.map(x => x.id), seen: Object.fromEntries(plan.map(x => [x.id, x.before])) })); document.activeElement.blur();
    } else if (f.dataset.form === "news") { await post("/api/admin/news", { text: d.text, link: d.link.trim() }); toast(d.text.trim() ? "Announcement is up" : "Announcement taken down");
    } else if (f.dataset.form === "lab") { await post("/api/admin/lab", { name: d.role }); toast("Saved");
    } else if (f.dataset.form === "link") {
      if (!await ask("Change which stats this queue uses?", h`<p>Its current stats are kept, and you can switch back. Nothing is combined.</p>`)) return;
      await post(`/api/admin/queues/${d.queue}/link`, { name: d.name }); toast("Stats linked");
    } else if (f.dataset.form === "transfer") {
      const body = { source: +d.source, target: +d.target, how: d.how, blend: d.blend }, { plan } = await post("/api/admin/transfer", { ...body, preview: true });
      if (!await ask(`${d.how[0].toUpperCase() + d.how.slice(1)} these stats?`, h`${planTable(plan)}<p>This can't be undone.${d.how === "move" ? " The stats you're moving from end up empty." : ""}</p>`)) return;
      await post("/api/admin/transfer", body); toast("Done");
    }
    else if (f.dataset.form === "ban") { await post("/api/admin/bans", { user_id: d.user_id, minutes: +d.minutes, reason: d.reason }); toast("Player banned"); }
    else if (f.dataset.form === "sub") { await post(`/api/admin/matches/${arg}/sub`, { out: d.out, new: d.new }); toast("Player swapped"); document.activeElement.blur(); }
    else if (f.dataset.form === "ranks") {
      const ranks = [...f.querySelectorAll("tbody tr")].map(tr => Object.fromEntries([...tr.querySelectorAll("[name]")].map(i => [i.name, i.value])));
      await api("/api/admin/ranks", "PUT", { ranks }); toast("Ranks saved");
    }
    await refresh(place() === "/admin");
  } catch (err) { toast(err.message); }
});
document.addEventListener("change", e => { if (e.target.id === "docpick") { const to = e.target.value; e.target.blur(); go(to); } });
document.addEventListener("input", e => { const f = e.target.closest('[data-form="stats"]'); if (f && e.target.name) page.edit = Object.fromEntries(new FormData(f)); });
document.addEventListener("change", async e => {
  if (e.target.id !== "sheet" || !e.target.files[0]) return;
  try {
    const path = `/api/admin/queues/${page.board.queue.id}/sheet`, text = await e.target.files[0].text(), { plan, skipped } = await post(path, { text, preview: true });
    const left = skipped.length ? h`<p class="muted">Skipped, since they've changed since the download: ${skipped.join(", ")}.</p>` : "";
    if (!plan.length) throw new Error(skipped.length ? "Everyone you edited has changed since the download. Download it again." : "Nothing in that file is different.");
    if (await ask(`Change ${plan.length} player${plan.length === 1 ? "" : "s"}?`, h`${planTable(plan)}${left}`)) { saved(await post(path, { text })); }
  } catch (err) { toast(err.message); }
  await refresh(true);
});
document.addEventListener("change", async e => {
  const mid = e.target.dataset.replays, files = [...(e.target.files || [])].sort((a, b) => a.lastModified - b.lastModified);
  if (!mid || !files.length) return;
  const input = e.target, wrong = []; let added = 0, again = 0;
  input.disabled = true; toast(files.length > 1 ? `Reading ${files.length} replays…` : "Reading the replay…");
  for (const file of files) {
    try {
      const res = await fetch(here(`/api/matches/${mid}/replays`), { method: "POST", headers: { "x-portal": "1" }, body: file });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "I couldn't read that one.");
      if (data.again) again++; else added++;
    } catch (err) { wrong.push(files.length > 1 ? `${file.name}: ${err.message}` : err.message); }
  }
  input.disabled = false; input.value = ""; input.blur();
  toast([added ? `Added ${added} game${added === 1 ? "" : "s"}.` : "", again ? `${again === 1 ? "That game" : `${again} games`} already counted, so the result stays the same. Replay Copilot is getting the 3D view ready.` : "", ...wrong].filter(Boolean).join(" "));
  render();
});
// Match history filters apply as soon as one changes. A date that's still being typed waits: 2026 starts out as the year 2.
document.addEventListener("change", async e => {
  const f = e.target.closest('[data-form="history"]'); if (!f) return;
  const { name, type, value } = e.target, keyboard = e.target.matches(":focus-visible");
  if (type === "date" && (e.target.validity.badInput || (value && value < "2000"))) return;
  const q = new URLSearchParams([...new FormData(f)].filter(([, v]) => v)).toString();
  history.pushState({}, "", here(`/matches${q ? "?" + q : ""}`)); page = {};
  e.target.blur();                                // so live updates carry on
  await render();
  const again = keyboard && $(`[data-form="history"] [name="${name}"]`);
  if (again) again.focus({ preventScroll: true });
});
document.addEventListener("change", e => { if (e.target.id === "season") { page.season = +e.target.value; e.target.blur(); render(); } });
$("#found").addEventListener("cancel", e => e.preventDefault());
addEventListener("popstate", arrived);
// The clock of a match rolls. The small waiting times just change, or the whole page would be moving.
const tickTo = (el, text) => { if (el.matches(".vs *, #bar *, .mhead + p *, #found *")) roll(el, text); else if (el.textContent !== text) el.textContent = text; };
setInterval(() => { document.querySelectorAll("[data-until]").forEach(el => tickTo(el, left(+el.dataset.until))); document.querySelectorAll("[data-since]").forEach(el => tickTo(el, since(+el.dataset.since))); if (S) title(); }, 500);
refresh(true).then(settle).catch(lost);
adorn();
