// The page of Replay Copilot, the small app that runs next to the game.
import { $, esc, get, send } from './util.js';
import { liveScreen } from './now.js';
import { replayCard, places } from './sends.js';
import { pickerCard } from './picker.js';
import { welcome } from './welcome.js';
import { listen } from './qnote.js';
import { icon, mark, adorn } from './icons.js';

let state = '', restart = false, version = '';
mark({ '#opts': 'sliders', '#home': 'out', '#quit': 'power', '#help': 'help' }); adorn();
/** The app has its own window. A browser tab only opens that window, or answers "Connect" from 6mans.com. */
const own = location.search === '?window', linking = location.hash.startsWith('#connect=');
if (own) { liveScreen($('#app'), { games: [], me: null, voice: true }); mark({ '#again': 'play', '#stopdemo': 'stop', '#l-open': 'sliders', '#big': 'full' }); }
else {
  const note = t => { $('#app').innerHTML = `<div class="card empty"><h2>${t}</h2><p>You can close this tab.</p><a class="btn" href="/?window">Show it here instead</a></div>`; };
  if (linking) note('The rest of Replay Copilot is in its own window');
  else send('window', {}).then(r => r.window === 'none' ? location.replace('/?window') : note(r.window === 'open' ? 'Replay Copilot is already open in its own window' : 'Replay Copilot opened in its own window'), () => location.replace('/?window'));
}
const sends = own || linking ? replayCard($('#replays')) : null; let epic = null;
if (own) { listen(); epic = pickerCard($('#picker'), $('#missed')); welcome($('#welcome')); }
async function look() {
  try {
    const s = await (await get(own ? '/api/status?window' : '/api/status')).json(), a = s.api, bad = s.setup !== 'on'; if (s.on) restart = false;
    const again = restart && a.state !== 'error', now = `${s.on}${s.setup}${again}${a.state}${a.fix}`;
    $('#light').textContent = `Stats API: ${again ? 'Restart Rocket League' : a.say}`; $('#light').className = `light ${a.state === 'ok' ? 'ok' : a.state === 'error' ? 'err' : a.state === 'off' || again ? 'warn' : ''}`;
    version = s.version; $('#help').href = `https://6mans.com/support?app=${s.version}`;
    $('#opts span').textContent = s.errors ? `Settings (${s.errors} new in the log)` : 'Settings';
    if (now !== state) { state = now; $('#setup').innerHTML = s.on || !bad && !restart && a.state !== 'error' ? '' : a.state === 'error' ? `<div class="card setup bad"><h3>The Stats API isn't working</h3><p>${esc(a.fix)}</p></div>` : s.setup === 'missing' ? `<div class="card setup"><h3>Rocket League hasn't run on this PC yet</h3><p>Start it once, then come back here.</p></div>`
      : restart ? `<div class="card setup"><h3>Now restart Rocket League</h3><p>The game reads this setting when it starts. If it's open, close it and open it again.</p></div>`
      : `<div class="card setup"><h3>Turn on Rocket League's Stats API</h3><p>This app gets your match data from it. This sets PacketSendRate to 30 in Rocket League's settings file. Nothing else changes, and a copy of the old file is kept.</p><details><summary>Do it by hand</summary><p>Open <code>${esc(s.file)}</code>, set <code>PacketSendRate=30</code>, save it, and restart the game.</p></details><button class="main" id="turnon">Turn it on</button><span class="bad" id="wrong" role="alert"></span></div>`;
      if ($('#turnon')) $('#turnon').onclick = async () => { try { await send('setup', {}); restart = true; look(); } catch (e) { $('#wrong').textContent = e instanceof TypeError ? "The app isn't running any more. Open it again, then press this." : e.message; } }; }
  } catch { $('#light').textContent = 'The app was closed'; $('#light').className = 'light warn'; }
}
// During a match the live screen gets the whole window. The cards above it come back when the match ends.
new MutationObserver(() => { document.body.classList.toggle('fit', !!$('.lv.playing #l-score')); document.body.classList.toggle('wide', !!$('.lv:not(.idle) #l-score')); }).observe($('#app'), { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
if (own) { look(); setInterval(look, 2000); } else document.querySelector('header .light').hidden = $('#quit').hidden = true;
/** One panel for everything you can change: where replays go, how the app behaves, and what it has been doing. */
const opts = $('#options'), OPTS = [['alerts', 'Tell me when replays are sent'], ['startup', 'Start with Windows'], ['keep', 'Keep running when I close the window']];
async function showOpts() {
  if (!version) version = (await (await get('/api/status')).json()).version;
  opts.innerHTML = `<div class="card"><div class="dh"><h2>${icon('sliders')}Settings <small class="ver">version ${esc(version)}</small></h2><button data-x>${icon('close')}Close</button></div><h3>Where your replays go</h3><div id="places"></div><h3>The app</h3><div id="ticks"></div><div class="row"><button data-setup>${icon('wand')}Run setup again</button><button data-folder>${icon('folder')}Open the app's folder</button></div><div id="log"></div></div>`; opts.hidden = false;
  const on = (k, f) => { opts.querySelector(k).onclick = () => Promise.resolve(f()).catch(() => {}); };
  on('[data-x]', shut); on('[data-folder]', () => send('folder', {})); on('[data-setup]', () => { shut(); if (!document.body.dataset.step) welcome($('#welcome'), true); });
  await Promise.all([places($('#places'), k => { shut(); k === 'ball' ? sends.ball() : epic.connect(); if (k === 'ball') $('#replays').scrollIntoView({ block: 'center' }); }), ticks(), showLog()]);
}
async function ticks() {
  const d = await (await get('/api/options')).json(), box = $('#ticks');
  box.innerHTML = `${OPTS.map(([k, t]) => `<label class="row"><input type="checkbox" data-opt="${k}"${d[k] ? ' checked' : ''}> ${t}</label>`).join('')}<span class="bad" role="alert"></span>`;
  box.querySelectorAll('[data-opt]').forEach(b => b.onchange = async () => { const say = box.querySelector('[role=alert]'); say.textContent = ''; b.disabled = true; try { const now = await send('options', { name: b.dataset.opt, on: b.checked }); b.checked = now[b.dataset.opt]; } catch (x) { b.checked = !b.checked; say.textContent = x.message; } b.disabled = false; });
}
/** What was connected, sent or went wrong, and when. Keys and sign-ins are never in it. */
async function showLog() {
  const d = await (await get('/api/log')).json(), box = $('#log');
  box.innerHTML = `<div class="dh"><h3>Log</h3>${d.lines.length ? '<span class="row"><button data-copy>Copy</button><button data-clear>Clear</button></span>' : ''}</div>${d.lines.length ? `<div class="scroll loglist"><table data-fixed><tbody>${d.lines.map(([t, k, x]) => `<tr><td class="muted">${esc(t)}</td><td><b>${esc(k)}</b></td><td>${esc(x)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Nothing yet.</p>'}<p class="muted" role="status">Replay Copilot ${esc(d.version)}. Your keys and sign-ins are never in the log.</p>`;
  if (d.lines.length) { box.querySelector('[data-clear]').onclick = async () => { await send('log/clear', {}); await showLog(); }; box.querySelector('[data-copy]').onclick = async () => { await navigator.clipboard.writeText(d.lines.map(x => x.join(' | ')).join('\n')); box.querySelector('[role=status]').textContent = 'Copied. Press Help to send it to mayor.'; }; }
}
if (own) $('#opts').onclick = () => { if (opts.hidden) showOpts().then(() => opts.querySelector('[data-x]').focus()).catch(() => {}); else shut(); }; else $('#opts').hidden = true;
/** The panel slides in over the page. Close, Escape or a click beside it puts it away. */
function shut() { if (opts.hidden) return; if (opts.contains(document.activeElement)) $('#opts').focus(); opts.hidden = true; }
addEventListener('keydown', e => { if (e.key === 'Escape') shut(); });
addEventListener('pointerdown', e => { if (!e.target.closest('.sidebox, header')) shut(); });
if (own) addEventListener('pagehide', () => { fetch('/api/closing', { method: 'POST', headers: { 'X-App': '1' }, body: '', keepalive: true }).catch(() => {}); });
const oops = t => fetch('/api/oops', { method: 'POST', headers: { 'X-App': '1' }, body: String(t).slice(0, 500) }).catch(() => {});
addEventListener('error', e => { if (e.message) oops(`${e.message} (${(e.filename || '').split('/').pop()}, line ${e.lineno})`); });
addEventListener('unhandledrejection', e => { if (!(e.reason instanceof TypeError && /fetch/i.test(e.reason.message))) oops(e.reason?.message || e.reason); });
$('#quit').onclick = async () => { await send('quit', {}).catch(() => {}); document.body.innerHTML = '<main><div class="card empty"><h2>Replay Copilot is closed</h2><p>You can close this window. Open the app again before your next session.</p></div></main>'; };
