"use strict";
/* Pages are plain functions that return HTML. Everything put into a template
   with h`` is escaped unless it was itself made by h``. */
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const esc = v => String(v).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const put = v => v instanceof Safe ? v.s : Array.isArray(v) ? v.map(put).join("") : v === null || v === undefined || v === false ? "" : esc(v);
const h = (parts, ...vals) => new Safe(parts.reduce((out, p, i) => out + put(vals[i - 1]) + p));
const $ = s => document.querySelector(s);

$("#fonts").rel = "stylesheet";                    // loaded this way, the fonts never hold up the page

let S = null, skew = 0, page = {}, stream = null, seenPhase = null;
const now = () => Date.now() / 1000 + skew;
const LABEL = { balanced: "Balanced", random: "Random", captains: "Captains pick", vote: "Players vote" };
const TEAMS = ["Blue Team", "Orange Team"];
const PHASE = { ready: "Waiting for ready-up", teamvote: "Voting on match options", draft: "Captains are picking", mapvote: "Voting on the map", gather: "Gathering in voice", live: "In play", done: "Finished", cancelled: "Cancelled" };

// Each Discord server has its own pages under /s/ID. The first one's are at the top, as they were before there were others.
const base = () => (location.pathname.match(/^\/s\/\d+(?=\/|$)/) || [""])[0];
const place = () => location.pathname.slice(base().length) || "/";
/* An address on the server being looked at. The few pages that aren't about one server stay as they are. */
const here = path => !base() || /^\/(s|auth|static)(\/|\?|$)/.test(path) || /^\/api\/s\//.test(path) ? path : path.startsWith("/api/") ? `/api${base()}${path.slice(4)}` : base() + (path === "/" ? "" : path);
const wanted = () => (place().match(/^\/match\/(\d+)$/) || [])[1];   // the match this page is about
const login = () => { const q = new URLSearchParams({ ...base() && { server: base().slice(3) }, ...wanted() && { match: wanted() } }); return `/auth/login${q.size ? `?${q}` : ""}`; };
/* A sign-in button in Discord's own color, with its logo. */
const discordLogo = h`<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189z"/></svg>`;
const discordButton = (label = "Sign in with Discord") => h`<a class="btn discord" href="${login()}">${discordLogo}${label}</a>`;
/* For people who aren't in the Discord server yet. */
const INVITE = "https://discord.gg/uTEURSVzKZ";
/* The Discord server as a card: big, small, or a slim one (chip) at the right of the top bar. drawing.js asks for what's in it. */
let club = { name: "our Discord", icon: "", about: "", members: 0, online: 0 };
const inviteCard = (size = "small") => !S.server.home ? "" : h`<a class="invite ${size}" href="${INVITE}" target="_blank" rel="noopener">
  ${club.icon ? h`<img src="${club.icon}" alt="" width="64" height="64">` : h`<i class="mark">${discordLogo}</i>`}<span class="says"><b>${club.name}</b>${club.members ? h`<small><span><i class="on"></i>${club.online} online</span><span><i></i>${club.members} members</span></small>` : ""}${size.includes("big") && club.about ? h`<q>${club.about}</q>` : ""}</span>
  <em>${discordLogo}${S.me ? "Open" : "Join"}${size.includes("big") ? " Discord" : ""}</em></a>`;

async function api(path, method = "GET", body) {
  const to = here(path), ask = () => fetch(to, { method, headers: { "x-portal": "1", ...(body ? { "content-type": "application/json" } : {}) }, body: body && JSON.stringify(body) });
  let res = await ask().catch(e => { if (method !== "GET") throw e; });
  // The site and bot take a few seconds to restart, so keep asking for a bit.
  for (let n = 0; method === "GET" && n < 10 && (!res || res.status === 502 || res.status === 503); n++) { await new Promise(done => setTimeout(done, 1500)); res = await ask().catch(() => null); }
  if (!res) throw new Error("Can't reach the site. Check your connection, then reload.");
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.error === "string" ? data.error : "That didn't work. Check the form and try again.");
  return data;
}
function toast(text) {
  const t = $("#toast"); t.textContent = text; t.className = "on";
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = "", 4500);
}

