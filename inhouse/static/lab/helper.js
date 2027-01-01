// The page of Replay Copilot, the small app that runs next to the game.
import { $, esc, get, send } from './util.js';
import { liveScreen } from './now.js';
import { replayCard } from './sends.js';
import { pickerCard } from './picker.js';
import { welcome } from './welcome.js';
import { listen } from './qnote.js';
import { icon, mark, adorn } from './icons.js';

let state = '', restart = false;
mark({ '#logs': 'log', '#opts': 'sliders', '#home': 'out', '#setup-again': 'wand', '#quit': 'power', '#help': 'help' }); adorn();
/** The app has its own window. A browser tab only opens that window, or answers "Connect" from 6mans.com. */
const own = location.search === '?window', linking = location.hash.startsWith('#connect=');
if (own) { liveScreen($('#app'), { games: [], me: null, voice: true }); mark({ '#again': 'play', '#stopdemo': 'stop', '#l-open': 'sliders', '#big': 'full' }); }
else {
  const note = t => { $('#app').innerHTML = `<div class="card empty"><h2>${t}</h2><p>You can close this tab.</p><a class="btn" href="/?window">Show it here instead</a></div>`; };
  if (linking) note('The rest of Replay Copilot is in its own window');
  else send('window', {}).then(r => r.window === 'none' ? location.replace('/?window') : note(r.window === 'open' ? 'Replay Copilot is already open in its own window' : 'Replay Copilot opened in its own window'), () => location.replace('/?window'));
}
if (own || linking) replayCard($('#replays'));
if (own) { listen(); pickerCard($('#picker'), $('#missed')); welcome($('#welcome')); $('#setup-again').onclick = () => { if (!document.body.dataset.step) welcome($('#welcome'), true); }; }
async function look() {
  try {
    const s = await (await get(own ? '/api/status?window' : '/api/status')).json(), a = s.api, bad = s.setup !== 'on'; if (s.on) restart = false;
    const again = restart && a.state !== 'error', now = `${s.on}${s.setup}${again}${a.state}${a.fix}`;
    $('#light').textContent = `Stats API: ${again ? 'Restart Rocket League' : a.say}`; $('#light').className = `light ${a.state === 'ok' ? 'ok' : a.state === 'error' ? 'err' : a.state === 'off' || again ? 'warn' : ''}`;
    $('#help').href = `https://6mans.com/support?app=${s.version}`;
    $('#logs span').textContent = s.errors ? `Log (${s.errors})` : 'Log';
    if (now !== state) { state = now; $('#setup').innerHTML = s.on || !bad && !restart && a.state !== 'error' ? '' : a.state === 'error' ? `<div class="card setup bad"><h3>The Stats API isn't working</h3><p>${esc(a.fix)}</p></div>` : s.setup === 'missing' ? `<div class="card setup"><h3>Rocket League hasn't run on this PC yet</h3><p>Start it once, then come back here.</p></div>`
      : restart ? `<div class="card setup"><h3>Now restart Rocket League</h3><p>The game reads this setting when it starts. If it's open, close it and open it again.</p></div>`
      : `<div class="card setup"><h3>Turn on Rocket League's Stats API</h3><p>This app gets your match data from it. This sets PacketSendRate to 30 in Rocket League's settings file. Nothing else changes, and a copy of the old file is kept.</p><details><summary>Do it by hand</summary><p>Open <code>${esc(s.file)}</code>, set <code>PacketSendRate=30</code>, save it, and restart the game.</p></details><button class="main" id="turnon">Turn it on</button><span class="bad" id="wrong" role="alert"></span></div>`;
      if ($('#turnon')) $('#turnon').onclick = async () => { try { await send('setup', {}); restart = true; look(); } catch (e) { $('#wrong').textContent = e instanceof TypeError ? "The app isn't running any more. Open it again, then press this." : e.message; } }; }
  } catch { $('#light').textContent = 'The app was closed'; $('#light').className = 'light warn'; }
}
// During a match the live screen gets the whole window. The cards above it come back when the match ends.
new MutationObserver(() => { document.body.classList.toggle('fit', !!$('.lv.playing #l-score')); document.body.classList.toggle('wide', !!$('.lv:not(.idle) #l-score')); }).observe($('#app'), { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
if (own) { look(); setInterval(look, 2000); } else document.querySelector('header .light').hidden = $('#quit').hidden = $('#setup-again').hidden = true;
/** The log: what was connected, sent or went wrong, and when. Keys and sign-ins are never in it. */
const logs = $('#log');
async function showLog() {
  const d = await (await get('/api/log')).json(); shut(opts); logs.hidden = false;
  logs.innerHTML = `<div class="card"><div class="dh"><h2>${icon('log')}Log</h2><button data-x>${icon('close')}Close</button></div>${d.lines.length ? `<div class="scroll loglist"><table data-fixed><tbody>${d.lines.map(([t, k, x]) => `<tr><td class="muted">${esc(t)}</td><td><b>${esc(k)}</b></td><td>${esc(x)}</td></tr>`).join('')}</tbody></table></div>` : '<p>Nothing yet.</p>'}
    <div class="row"><button data-folder>${icon('folder')}Open the app's folder</button>${d.lines.length ? '<button data-copy>Copy it</button><button data-clear>Clear it</button>' : ''}<span class="muted" role="status"></span></div><p class="muted">Replay Copilot ${esc(d.version)}. Settings, logs and recorded matches are all in that folder. Your keys and sign-ins are never written in the log.</p></div>`;
  const say = t => { logs.querySelector('[role=status]').textContent = t; }, on = (k, f) => { const b = logs.querySelector(k); if (b) b.onclick = () => Promise.resolve(f()).catch(e => say(e.message)); };
  on('[data-x]', () => shut(logs)); on('[data-folder]', () => send('folder', {})); on('[data-clear]', async () => { await send('log/clear', {}); await showLog(); });
  on('[data-copy]', async () => { await navigator.clipboard.writeText(d.lines.map(x => x.join(' | ')).join('\n')); say('Copied. Press Help to send it to mayor.'); });
}
if (own) $('#logs').onclick = () => { if (logs.hidden) showLog().then(() => logs.querySelector('[data-x]').focus()).catch(() => {}); else shut(logs); }; else $('#logs').hidden = true;
/** Notifications, what closing the window does, and whether Windows starts the app. The last two are off until they're ticked. */
const opts = $('#options'), OPTS = [['alerts', 'Tell me when replays are sent', "A Windows notification when uploads finish, or when one didn't work. A batch gives one notification. Click it to open the app."], ['startup', 'Start with Windows', 'The app starts by the clock when you sign in to your PC, without opening its window.'], ['keep', 'Keep running when I close the window', "The X only hides the window, and your replays are still sent. Without this, the X closes the app. Replays you save while it's closed are sent when you open it again, but it can't tell if those were ranked."]];
async function showOpts() {
  const d = await (await get('/api/options')).json(); shut(logs); opts.hidden = false;
  opts.innerHTML = `<div class="card"><div class="dh"><h2>${icon('sliders')}Options</h2><button data-x>${icon('close')}Close</button></div>${OPTS.map(([k, t, x]) => `<label class="row"><input type="checkbox" data-opt="${k}"${d[k] ? ' checked' : ''}> <b>${t}</b></label><p class="muted">${x}</p>`).join('')}<span class="bad" role="alert"></span></div>`;
  opts.querySelector('[data-x]').onclick = () => shut(opts);
  opts.querySelectorAll('[data-opt]').forEach(b => b.onchange = async () => { const say = opts.querySelector('[role=alert]'); say.textContent = ''; b.disabled = true; try { const now = await send('options', { name: b.dataset.opt, on: b.checked }); b.checked = now[b.dataset.opt]; } catch (x) { b.checked = !b.checked; say.textContent = x.message; } b.disabled = false; });
}
if (own) $('#opts').onclick = () => { if (opts.hidden) showOpts().then(() => opts.querySelector('[data-x]').focus()).catch(() => {}); else shut(opts); }; else $('#opts').hidden = true;
/** The Log and Options slide in over the page. Close, Escape or a click beside them puts them away. */
function shut(x) { if (x.hidden) return; if (x.contains(document.activeElement)) $(x === logs ? '#logs' : '#opts').focus(); x.hidden = true; }
addEventListener('keydown', e => { if (e.key === 'Escape') { shut(logs); shut(opts); } });
addEventListener('pointerdown', e => { if (!e.target.closest('.sidebox, header')) { shut(logs); shut(opts); } });
if (own) addEventListener('pagehide', () => { fetch('/api/closing', { method: 'POST', headers: { 'X-App': '1' }, body: '', keepalive: true }).catch(() => {}); });
const oops = t => fetch('/api/oops', { method: 'POST', headers: { 'X-App': '1' }, body: String(t).slice(0, 500) }).catch(() => {});
addEventListener('error', e => { if (e.message) oops(`${e.message} (${(e.filename || '').split('/').pop()}, line ${e.lineno})`); });
addEventListener('unhandledrejection', e => { if (!(e.reason instanceof TypeError && /fetch/i.test(e.reason.message))) oops(e.reason?.message || e.reason); });
$('#quit').onclick = async () => { await send('quit', {}).catch(() => {}); document.body.innerHTML = '<main><div class="card empty"><h2>Replay Copilot is closed</h2><p>You can close this window. Open the app again before your next session.</p></div></main>'; };
