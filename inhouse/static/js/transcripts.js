// ---------- transcripts ----------
// Discord's formatting. The text is escaped first, so only the tags added here are real.
function md(text) {
  const times = String(text).replace(/<t:(\d+)(?::\w)?>/g, (_, t) => when(+t)).replace(/<a?:(\w+):(\d+)>/g, "\u0001$1:$2\u0001");
  return new Safe(esc(times).replace(/\\([*_`~|\\])/g, (_, c) => `&#${c.charCodeAt(0)};`)
    .replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/__(.+?)__/g, "<u>$1</u>")
    .replace(/\*([^*\n]+)\*/g, "<em>$1</em>").replace(/(^|\s)(@[^\s<,.]+)/g, '$1<span class="at">$2</span>')
    .replace(/\u0001(\w+):(\d+)\u0001/g, (_, name, id) => `<img class="emo" src="https://cdn.discordapp.com/emojis/${id}.png?size=48" alt="${name.replace(/^ui_|^rank_|_[0-9a-f]{8}$/g, "")}" loading="lazy">`));
}
function transcriptPage({ match: m, messages }) {
  const line = (x, i) => {
    const prev = messages[i - 1], same = prev && prev.id === x.id && prev.name === x.name && x.at - prev.at < 420;
    return h`<div class="msg ${same ? "same" : ""}">${same ? h`<span></span>` : avatar(x)}<div>${same ? "" : h`<div><b>${x.name}</b>${x.bot ? h` <span class="app">App</span>` : ""} <span class="muted small">${when(x.at)}</span></div>`}
      ${x.text ? h`<p>${md(x.text)}${x.edited && !x.bot ? h` <span class="muted small">(edited)</span>` : ""}</p>` : x.hidden ? h`<p class="muted small">Discord hid this message's text from the bot.</p>` : ""}
      ${x.embeds.map(e => h`<div class="embed" style="border-color:${e.color === null ? "#555" : "#" + e.color.toString(16).padStart(6, "0")}">${e.title ? h`<b>${md(e.title)}</b>` : ""}${e.text ? h`<p>${md(e.text)}</p>` : ""}
        ${e.fields.length ? h`<div class="efields">${e.fields.map(([n, v, inline]) => h`<div class="${inline ? "" : "wide"}"><b>${md(n)}</b><p>${md(v)}</p></div>`)}</div>` : ""}${e.footer ? h`<span class="muted small">${e.footer}</span>` : ""}</div>`)}
      ${x.files.map(f => f.image ? h`<img class="shot" src="/api/matches/${m.id}/images/${f.id}" alt="${f.name}" loading="lazy">` : h`<p class="muted small">File: ${f.name}</p>`)}</div></div>`;
  };
  return h`<h1 class="lined">${m.queue} #${m.id} transcript</h1><div class="actions"><a class="btn chip" href="/match/${m.id}">Match page</a><a class="btn chip" href="/matches">Match history</a></div>
  ${m.finished_at && m.phase === "done" ? h`<div style="margin-top:16px">${matchCard(m)}</div>` : h`<p class="muted">${PHASE[m.phase]}${m.reason ? `: ${m.reason}` : ""}</p>`}
  <section class="chat"><h3># match-${m.id}</h3>${messages.length ? messages.map(line) : h`<p class="muted" style="padding:0 18px">Nothing was said in this channel.</p>`}</section>`;
}

