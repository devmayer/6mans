// On 6mans: the page for live analysis, and the notice that it needs an app on your PC.
import { preview, shot, venn } from './how.js';
import { esc, get, send } from './util.js';
import { typedPanel } from './typed.js';

const APP = '/api/lab/coach-app';
/** Takes the download away, such as while a new version is being finished. APP_PAUSED in web.py goes with it. */
export const PAUSED = true;
const HERE = 'http://127.0.0.1:8713/', KNOWN = 'coach-app';
/** Whether the app is running on this PC: its own icon loads, or it doesn't. Nothing else can be read from it. */
const running = () => new Promise(done => { const i = new Image(), t = setTimeout(() => done(false), 4000), end = v => () => { clearTimeout(t); done(v); }; i.onload = end(true); i.onerror = end(false); i.src = `${HERE}icon.svg?${Date.now()}`; });
/** Some browsers ask people before a website may look for an app on their PC. 'prompt' means it would ask now, so wait for a click. */
async function allowed() {
  for (const name of ['loopback-network', 'local-network-access']) try { return (await navigator.permissions.query({ name })).state; } catch { /* this browser doesn't know it */ }
  return 'granted';
}
/** Swaps the install banner for a short line while the app runs, and puts it back when it doesn't. */
async function lookForApp(app, connect) {
  const link = app.querySelector('#linkapp'), now = app.querySelector('#connectnow'), fold = link.closest('details');
  const show = on => { if (on) localStorage.setItem(KNOWN, '1'); app.querySelectorAll('[data-install]').forEach(x => x.hidden = on); app.querySelector('[data-running]').hidden = !on; place(on); };
  // With the app here, connecting it is the next thing to do, so it isn't left in a fold.
  function place(on) { const top = on || connect, to = top ? now : fold.lastElementChild; if (link.parentElement !== to) to.append(link); now.hidden = !top; fold.hidden = top; }
  place(!!localStorage.getItem(KNOWN));
  const look = async () => { show(await allowed() !== 'prompt' && await running()); };
  const again = () => app.querySelector('[data-running]') ? document.visibilityState === 'visible' && look() : document.removeEventListener('visibilitychange', again);
  document.addEventListener('visibilitychange', again);
  app.querySelector('[data-have]').onclick = async e => {
    const b = e.currentTarget, say = app.querySelector('[data-haveout]'); b.disabled = true; say.textContent = 'Looking for it. If your browser asks, press Allow.';
    const on = await new Promise(async done => { for (let i = 0; i < 15; i++) { if (await running()) return done(true); if (await allowed() !== 'prompt') return done(await running()); } done(false); });
    b.disabled = false; say.textContent = on ? '' : await allowed() === 'denied' ? "Your browser doesn't let this page look for the app. You can still open it yourself." : "Can't find it. Start Replay Copilot, then press this again."; show(on);
  };
  await look();
}
/** True only for the app file with this fingerprint. Rebuilding the app makes a new file: have it checked again and update all of this. */
const SAFETY = `<details class="note safety"><summary><b>Your antivirus may flag this app</b><span>Microsoft says its scanners found nothing, but other programs may still block it. See why, and what to do.</span></summary><p>It's new, it isn't signed yet, and it unpacks itself when it starts, which some antivirus programs don't trust. We believe these are false alarms.</p>
    <ul><li><b>Microsoft:</b> Windows Defender blocked our first version, so we sent them this one too. On January 1, 2027 they answered: "Our scanners show no positive detection". Their page still lists the final decision as pending, and it isn't an endorsement.</li><li><b>Others:</b> 9 of 67 antivirus scanners flagged the version before this one, Symantec among them. We don't have a count for this version yet.</li></ul>
    ${shot('microsoft-report.webp', 1116, 392, 'Microsoft\'s Submission details page for 6mans-coach.exe. The analyst comment says: Our scanners show no positive detection, and we have no telemetry indicators for the files submitted either.', 'Microsoft\'s page about our file, with our email hidden.')}
    <p><b>If yours blocks it,</b> don't turn your protection off. Update it and try once more. For Windows Defender, that's Windows Security, Virus &amp; threat protection, Check for updates. If it still blocks it, skip the app and press "Add games by hand" to upload your replays. Everything except live stats works without it.</p>
    <details><summary>Check that you have the same file</summary><p>Microsoft submission ID: 647da7f0-c288-480b-a67f-983981a0bdc7</p><p style="overflow-wrap:anywhere">SHA-256 fingerprint: cae1b240681a86f7d1c0f7eea474e763814d1743b5736cda3b2035575e126456</p></details></details>`;

/** sub: add, or connect, which is where the app's own button goes. */
export function getCoach(app, sub) {
  if (sub === 'add') { addGame(app); return; }
  const step = (n, t, p) => `<li class="card"><b class="n">${n}</b><h3>${t}</h3><p>${p}</p></li>`, fold = (t, body, cls = '') => `<details class="fold"${cls}><summary>${t}</summary><div>${body}</div></details>`;
  app.innerHTML = `<h1>${sub === 'connect' ? 'Connect the app' : 'Live match'}</h1>
    <section class="card" id="connectnow" hidden><h2>Send your replays automatically</h2></section>
    <div class="card hello"><div class="say">
        <div data-install><h2>Live stats while you play</h2><p>Boost, possession and tips, next to your game. This needs our free app, because a website can't see Rocket League.</p>
          <div class="row">${PAUSED ? '<span class="btn big soon">Coming soon</span><a class="btn main big" href="https://devmayer.github.io/replay-copilot/" target="_blank" rel="noopener">See the app on GitHub</a>' : `<a class="btn main big" href="${APP}" download="Replay Copilot.exe">Download for Windows</a>`}<a class="btn big" href="/docs/app-guide">Setup guide with pictures</a></div>
          <p class="muted have">Already have it? <button type="button" class="plain" data-have>Check if it's running</button> <span data-haveout role="status"></span></p></div>
        <div data-running hidden><h2 class="good">&#10003; Replay Copilot is running</h2><p>Open it to see your live stats.</p><div class="row"><a class="btn main big" href="${HERE}" target="_blank" rel="noopener">Open live stats</a></div></div>
        <p class="muted">Don't want an app? <a href="#/live/add"><u>Add games by hand</u></a>. Only live stats need it.</p></div>
      ${preview()}</div>
    <div data-install>${PAUSED ? `<p class="note"><b>The app is coming soon.</b> We're finishing a new version, and you can <a href="https://devmayer.github.io/replay-copilot/" target="_blank" rel="noopener"><u>read how it works on GitHub</u></a>. Until then, you can <a href="#/live/add"><u>add games by hand</u></a>. Everything except live stats works without the app.</p>` : SAFETY}</div>
    <div class="folds">${fold(PAUSED ? 'How setup will work' : 'Set it up in 3 steps', `<ol class="steps">${step(1, 'Download and open it', 'It\'s one file, with nothing to install. It opens in its own window, and its icon sits by the clock. Windows may warn you about an app it doesn\'t know.')}${step(2, 'Press "Turn it on"', "This switches on Rocket League's own Stats API by changing one setting. Then restart the game.")}${step(3, 'Play', 'The light turns green when it\'s connected. Keep the page on a second screen. To stop it, press Quit there or on the icon.')}</ol><p><a href="/docs/app-guide"><u>The full guide, with pictures</u></a></p>`)}
      ${fold('Send your replays automatically', '<div id="linkapp"><progress></progress></div>', ' data-link-fold')}
      ${fold('What the app does, and what works without it', venn() + '<p class="muted"><a href="#/how"><u>How the analysis works</u></a></p>')}
      ${fold('Privacy and limits', `<p>The app only listens to what Rocket League sends out on your own PC. It doesn't change the game or read its memory, and your live stats stay on your PC.</p><p>It sends replays to 6Mans only if you connect it, and only private and ranked matches you save after that. You pick who can see the ranked ones, and you can turn them off in the app. To add casual or tournament games, press "Add games by hand". You can disconnect it here or in the app at any time.</p><p>It can also upload every match you save to your own ballchasing account. You switch that on in the app with your own ballchasing key. The key stays on your PC and 6Mans never sees it.</p><p>It needs a Windows PC. It doesn't work with consoles.</p><p><a href="/docs/privacy"><u>What the site keeps</u></a> · <a href="/docs/faq"><u>FAQ</u></a></p>`)}</div>`;
  if (localStorage.getItem(KNOWN)) { app.querySelectorAll('[data-install]').forEach(x => x.hidden = true); app.querySelector('[data-running]').hidden = false; } // no flash of the download while it looks
  lookForApp(app, sub === 'connect');
  linkCard(app.querySelector('#linkapp'));
}
/** A page of its own: upload replays, or type a game in. */
async function addGame(app) {
  app.innerHTML = '<h1>Add a game</h1><div id="adding"><progress></progress></div>'; const box = app.querySelector('#adding');
  try { await typedPanel(box); } catch (x) { box.textContent = ''; const p = box.appendChild(document.createElement('div')); p.className = 'card bad'; p.textContent = x.message; }
}

async function linkCard(box) {
  let how = 'me'; const SEEN = [['me', 'Only me'], ['unlisted', 'Unlisted: people in the beta with the link'], ['public', "Public: in Everyone's games"]];
  let timer = 0; const SAY = ['Connect the app once.', '<b>Not finished yet.</b> No app has this connection. Press Connect again, then open the app and say yes there.', '<b>Almost done.</b> Say yes in the app, if you haven\'t yet.', '<span class="good">&#10003; Your app is connected.</span> If the app still says Connect on 6mans.com, press Connect again.'];
  const draw = (step, key) => {
    const linked = step > 0; clearInterval(timer);
    if (key) timer = setInterval(async () => { if (!box.isConnected) return clearInterval(timer); try { const a = await (await get('/api/app')).json(); if (a.step > step) draw(a.step, a.step < 3 && key); } catch { /* asks again */ } }, 2000);
    box.innerHTML = `<p>${key && step < 2 ? '' : SAY[step]} After each private or ranked match, press Save Replay in Rocket League, and the app sends it here for you.</p>
      ${linked ? `<p><label>Who can see the ranked matches it sends <select data-seen>${SEEN.map(([v, t]) => `<option value="${v}"${v === how ? ' selected' : ''}>${t}</option>`).join('')}</select></label> <span class="muted" data-seenout role="status"></span></p>` : ''}
      ${key ? `<p><b>One more step:</b> open the app on this PC and say yes there.</p><a class="btn main" href="http://127.0.0.1:8713/#connect=${esc(key)}" target="_blank" rel="noopener">Open the app</a><p class="muted">Nothing opens? Start Replay Copilot first, then press it again.</p>` : `<button class="${linked ? '' : 'main'}" data-link>${linked ? 'Connect again' : 'Connect the app'}</button>${linked ? ' <button data-unlink>Disconnect</button>' : ''}${linked ? '<p class="muted">Only the newest connection works, so connect again if you change PCs.</p>' : ''}`}<span class="bad" role="alert"></span>`;
    const on = (k, f) => { const b = box.querySelector(k); if (b) b.onclick = async () => { b.disabled = true; try { await f(); } catch (x) { b.disabled = false; box.querySelector('[role=alert]').textContent = x.message; } }; };
    const sn = box.querySelector('[data-seen]'); if (sn) sn.onchange = async () => { const out = box.querySelector('[data-seenout]'); try { how = (await send('app/share', { how: sn.value })).how; out.textContent = 'Saved. It counts from the next match.'; } catch (x) { sn.value = how; out.textContent = x.message; } };
    on('[data-link]', async () => draw(1, (await send('app', {})).key));
    on('[data-unlink]', async () => { await send('app/forget', {}); draw(0); });
  };
  try { const a = await (await get('/api/app')).json(); how = a.how; draw(a.step ?? (a.linked ? 3 : 0)); } catch (x) { box.textContent = x.message; }
}
