// ---------- the bot's log ----------
const exact = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" });
function logPage(d) {
  const f = page.log, hour = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric" }), low = d.hours.filter(x => x[1] !== null);
  const tile = (l, v) => h`<div><span class="cap">${l}</span><b>${v}</b></div>`, up = Math.max(0, now() - d.started);
  return h`<h1 class="lined">Log</h1><p class="muted">What the bot and website did, newest first. Times are in your timezone.</p>
  <div class="tiles" style="margin-top:18px">${tile("Running for", up >= 86400 ? `${Math.floor(up / 86400)}d ${Math.floor(up % 86400 / 3600)}h` : `${Math.floor(up / 3600)}h ${Math.floor(up % 3600 / 60)}m`)}${tile("Crashes, 7 days", d.crashes)}${tile("Free memory", d.free === null ? "–" : `${d.free} MB`)}${tile("Longest pause, 24h", `${Math.max(0, ...d.hours.map(x => x[2]))}s`)}</div>
  ${low.length > 1 ? h`<section><h2>Lowest free memory each hour (MB)</h2>${bars(low.map((x, i) => [i % 6 ? "" : hour(x[0]), x[1], hour(x[0])]), "Lowest free memory in MB for each of the last 24 hours")}</section>` : ""}
  <section><h2>Events</h2><form data-form="log" class="tools"><label>Search<input name="find" value="${f.find || ""}" placeholder="A name, match number or word"></label>
    <div class="chips"><button class="chip">Search</button><button type="button" class="chip" data-act="problems" aria-pressed="${!!f.problems}">Problems only</button>${btn(f.before ? "Newest" : "Refresh", "newest", "", "chip")}</div></form>
  ${d.events.length ? h`<ol class="log">${d.events.map(x => h`<li class="${x.level.toLowerCase()}"><time>${exact(x.t)}</time><div>${x.level === "INFO" ? "" : h`<b>${x.mark === "crash" ? "Crash" : x.level === "WARNING" ? "Warning" : "Error"}</b> `}${x.text.replace(/<t:(\d+)>/g, (_, t) => exact(+t))}${x.more ? h`<details><summary>Details</summary><pre>${x.more}</pre></details>` : ""}</div></li>`)}</ol>` : h`<p class="muted">Nothing matches.</p>`}
  ${d.more ? h`<div class="actions">${btn("Older", "older", d.events[d.events.length - 1].t)}</div>` : ""}</section>`;
}

