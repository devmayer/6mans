// ---------- pieces ----------
const hue = id => [...String(id)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 7);
const avatar = p => p.avatar ? h`<img class="av" src="${p.avatar}" alt="" loading="lazy">`
  : h`<span class="av" style="background:hsl(${hue(p.id) * 47 % 360} 60% 72%)" aria-hidden="true">${p.name[0]}</span>`;
const serverIcon = s => s.icon ? h`<img class="av" src="${s.icon}" alt="" loading="lazy">` : h`<span class="av" style="background:hsl(${hue(s.id) * 47 % 360} 60% 72%)" aria-hidden="true">${[...s.name][0] || "?"}</span>`;
const rank = p => p.rank ? h`<span class="rank">${p.rank.icon ? h`<img src="/static/ranks/${p.rank.icon}.png" alt="Rank ${p.rank.name}" title="Rank ${p.rank.name}">` : h`<i style="background:${p.rank.color}"></i>${p.rank.name}`}</span>`
  : h`<span class="rank">Placing ${p.placement[0]}/${p.placement[1]}</span>`;
/* Someone's own rank in Rocket League, next to their rank here. size is players a side: a 2v2 queue shows their 2v2 rank. */
const TIERS = ["Bronze", "Silver", "Gold", "Platinum", "Diamond", "Champion", "Grand Champion"];
const tier = t => !t ? "Unranked" : t > 21 ? "Supersonic Legend" : `${TIERS[Math.floor((t - 1) / 3)]} ${["I", "II", "III"][(t - 1) % 3]}`;
const tierShort = t => !t ? "None" : t > 21 ? "SSL" : ["B", "S", "G", "P", "D", "C", "GC"][Math.floor((t - 1) / 3)] + ((t - 1) % 3 + 1);
const realTip = (k, [t, d, mmr, at]) => `Rocket League ${k}v${k} rank: ${tier(t)}${t && t < 22 ? ` Div ${d + 1}` : ""}, ${mmr} MMR. Last seen ${new Date(at * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}, so it may have changed.`;
const real = (p, size) => {
  const all = S.real && S.real[p.id], keys = all ? Object.keys(all) : []; if (!keys.length) return "";
  const k = all[size] ? `${size}` : keys.sort((a, b) => all[b][0] - all[a][0] || all[b][2] - all[a][2])[0], [t] = all[k];
  return h`<span class="real" data-tip="${realTip(k, all[k])}"><img src="/static/tiers/${t}.png" alt="Rocket League rank ${tier(t)}" loading="lazy">${tierShort(t)}${k === `${size}` ? "" : h` <small>${k}v${k}</small>`}</span>`;
};
const realAll = p => { const all = S.real && S.real[p.id], keys = all ? Object.keys(all).sort() : []; return !keys.length ? "" : h`<section class="rkbox"><div class="rkhead"><h3>Rocket League ranks</h3><span>Last seen ${new Date(1000 * Math.max(...keys.map(k => all[k][3]))).toLocaleDateString([], { month: "short", day: "numeric" })}, may have changed</span></div>
  <div class="rkcards">${keys.map(k => { const [t, d, mmr, , up] = all[k]; return h`<div class="rkcard" data-tip="${realTip(k, all[k])}"><img src="/static/tiers/${t}.png" alt=""><div><small>${k}v${k}</small><b>${tier(t)}</b><span>${t && t < 22 ? `Div ${d + 1}, ` : ""}${mmr} MMR</span>${up ? h`<span class="upnext">About ${up[1]} win${up[1] === 1 ? "" : "s"} to ${tier(up[0])}</span>` : ""}</div></div>`; })}</div></section>`; };
/* Every rank along one line, filled up to where someone is, and how far they have left. */
const rankBar = c => !c ? "" : h`<div class="rankbar" role="img" aria-label="${c.next ? `${c.left} MMR to rank ${c.next}, about ${c.wins} win${c.wins === 1 ? "" : "s"}` : `Top rank, ${c.over} MMR above where it starts`}"><div class="row"><span class="cap grow">Rank progress</span><b>${c.next ? h`${c.left} MMR to ${c.next}, about ${c.wins} win${c.wins === 1 ? "" : "s"}` : `Top rank, ${c.over} MMR above where ${c.ranks.at(-1).name} starts`}</b></div>
  <div class="track" style="--at:${(100 * c.at).toFixed(2)}%;--tone:${c.ranks[c.level].color}"><i class="fill"></i><i class="here" data-tip="You're here: ${c.mmr} MMR"></i>${c.ranks.map((r, i) => h`<span class="${i > c.level ? "ahead" : ""}" style="left:${(100 * i / (c.ranks.length - 1)).toFixed(2)}%" data-tip="${r.name}${i ? ` starts at ${r.from} MMR` : ""}">${r.icon ? h`<img src="/static/ranks/${r.icon}.png" alt="">` : h`<em style="background:${r.color}"></em>`}<small>${i ? r.from : ""}</small></span>`)}</div></div>`;
/* The same in one line, for the viewer's own spot on a queue: just the rank they're in and the next one. */
const myRank = (id, r) => { const c = r.climb, part = c && c.next ? c.at * (c.ranks.length - 1) - c.level : 1;
  return h`<a class="myrank" href="/player/${id}">${c && c.ranks[c.level].icon ? h`<img src="/static/ranks/${c.ranks[c.level].icon}.png" alt="Rank ${c.ranks[c.level].name}">` : h`<span></span>`}<span>You: <b class="num">${r.mmr}</b> MMR</span><span class="muted small">${r.placement ? `${r.placement[0]} of ${r.placement[1]} placement matches` : c ? c.next ? `about ${c.wins} win${c.wins === 1 ? "" : "s"} to ${c.next}` : "Top rank" : ""}</span>${c ? h`<span class="bar" style="--at:${(100 * part).toFixed(1)}%;--tone:${c.ranks[c.level].color}"><i></i></span>` : ""}</a>`; };
const who = (p, badge = "", size = 0) => { const inside = h`${avatar(p)}<span>${badge ? h`<span class="named"><b>${p.name}</b>${badge}</span>` : h`<b>${p.name}</b>`}<span class="ranks2">${rank(p)}${real(p, size)}</span></span>`; return S.locked ? h`<span class="who">${inside}</span>` : h`<a class="who" href="/player/${p.id}">${inside}</a>`; };
const signed = (d, count) => h`<span class="${d < 0 ? "down" : "up"}"${count ? h` data-count="0,${d}" data-signed="1"` : ""}>${d >= 0 ? "+" : "−"}${Math.abs(d)}</span>`;
const when = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const btn = (label, act, arg = "", cls = "") => h`<button type="button" class="${cls}" data-act="${act}" data-arg="${arg}">${label}</button>`;
const timer = t => h`<span class="num" data-until="${t}">${left(t)}</span>`;
// Counts up from a moment, like how long a match has been going.
const since = t => { const s = Math.max(0, Math.floor(now() - t)); return s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const upFrom = t => h`<span class="num" data-since="${t}">${since(t)}</span>`;
const waited = q => Math.min(...q.players.map(p => p.joined_at));
const left = t => { const s = Math.max(0, Math.round(t - now())); return s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const outcome = c => c === "tie" ? "Tie" : c.includes("-") ? (([a, b]) => `${TEAMS[a > b ? 0 : 1]} won ${Math.max(a, b)}-${Math.min(a, b)}`)(c.split("-").map(Number)) : `${TEAMS[+c]} won`;
const score = m => m.score ? ` ${Math.max(...m.score)}-${Math.min(...m.score)}` : "";
const record = p => `${p.wins}-${p.losses}${p.ties ? "-" + p.ties : ""}`;

function game(m) {
  const side = t => {
    const names = m.players.filter(p => p.team === t).map((p, i) => h`${i ? ", " : ""}${p.name}${real(p, m.players.length / 2)}`);
    return h`<div class="${m.winner === t ? "w" : m.winner === -1 ? "" : "l"}"><span class="dot t${t}"></span>${names}${m.winner === t ? ` won${score(m)}` : ""}</div>`;
  };
  return h`<a class="game" href="/matches#m${m.id}"><div>${m.queue} #${m.id}<br><span class="muted small">${when(m.finished_at)}${m.winner === -1 ? " · tie" : ""}${m.ranked ? "" : " · MMR off"}</span></div>${side(0)}${side(1)}</a>`;
}

// Discord drops a picture once someone changes theirs. Show their initial until the bot has the new one.
document.addEventListener("error", e => {
  if (!e.target.matches || !e.target.matches("img.av") || e.target.closest(".rq")) return;   // React swaps its own
  const s = document.createElement("span"); s.className = "av"; s.style.background = "#5b6478"; s.setAttribute("aria-hidden", "true");
  s.textContent = (e.target.closest(".who,.row,.msg")?.querySelector("b,h2")?.textContent || "?")[0]; e.target.replaceWith(s);
}, true);
/* Ask before a change that touches several people. Resolves to true or false. */
function ask(title, body, yes = "Save") {
  const d = $("#ask");
  d.innerHTML = put(h`<h2 id="ask-title">${title}</h2>${body}<form method="dialog" class="plain"><div class="actions"><button value="yes" class="go">${yes}</button><button value="no">Cancel</button></div></form>`);
  d.returnValue = "no"; d.showModal();
  return new Promise(done => d.addEventListener("close", () => done(d.returnValue === "yes"), { once: true }));
}
const arrow = (a, b) => a === b ? h`<td class="n muted">${a}</td>` : h`<td class="n">${a} → <b>${b}</b></td>`;
const rec = r => (r[2] ? r : r.slice(0, 2)).join("-");
const previewTable = p => p.players.length ? h`<div class="scroll changes"><table><thead><tr><th>Player</th><th class="n">MMR</th><th class="n">Record</th></tr></thead><tbody>${p.players.map(x => h`<tr><td>${x.name}</td>${arrow(...x.mmr)}${arrow(rec(x.record[0]), rec(x.record[1]))}</tr>`)}</tbody></table></div>
  <p class="muted small">Matches recalculated: ${p.matches}.</p>` : h`<p class="muted">Nobody's MMR or record changes.</p>`;
const EDITABLE = { mmr: "MMR", peak: "Peak MMR", wins: "Wins", losses: "Losses", ties: "Ties", games: "Games", streak: "Streak", best_streak: "Best win streak", mvps: "MVPs" };
const planTable = plan => h`<div class="scroll changes"><table><thead><tr><th>Player</th><th>Changes</th></tr></thead><tbody>${plan.map(x => h`<tr><td>${x.name}</td><td>${Object.keys(EDITABLE).filter(k => x.before[k] !== x.after[k]).map((k, i) => h`${i ? ", " : ""}${EDITABLE[k]} ${x.before[k]} → <b>${x.after[k]}</b>`)}</td></tr>`)}</tbody></table></div>`;
const saved = r => toast(r.skipped && r.skipped.length ? `Saved, except players whose stats changed meanwhile: ${r.skipped.join(", ")}` : "Saved");

