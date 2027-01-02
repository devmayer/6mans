// In Replay Copilot: pick from your recent matches, after an optional Epic sign-in. What to know comes before the sign-in.
import { esc, get, send } from './util.js';
import { EPIC } from './epicmark.js';
import { icon } from './icons.js';

const at = s => new Date(s * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const PLACE = { site: '6mans.com', ball: 'ballchasing' };

const risk = `<h3>${EPIC}Before you connect Epic</h3>
  <p>This is unofficial and not supported. The code was taken from open-source GitHub repos, and ours is going to be published as open source too if anyone would like to look.</p>
  <details><summary>What the app does with your sign-in</summary><p>You sign in on Epic's own website, so the app never sees your password. The sign-in is saved encrypted on this PC, locked to your Windows account, and never sent to 6mans.com. The app only asks for your match history, when you press a button for it or after you close the game if you turn that on, and never while Rocket League is open. For ranked matches you upload, everyone's rank in that match goes to 6mans.com too, without account IDs. Disconnect removes it from this PC.</p></details>
  <label class="row"><input type="checkbox" data-ok> I understand this is unofficial and not supported</label>
  <div class="row"><button class="main" data-connect disabled>${EPIC}Connect Epic</button><button data-back>Cancel</button></div>`;

const code = s => `<h3>${EPIC}Sign in to Epic</h3><p>Open Epic's page, check it names the right account, and press <b>Confirm</b>.</p>
  <p class="muted">Use the Epic account you play Rocket League on, or the one linked to it. The page may say Rocket League is asking.</p>
  <div class="row"><a class="btn main" href="${esc(s.code.page)}" target="_blank" rel="noopener noreferrer">${EPIC}Open Epic's page</a><button data-do="cancel">Cancel</button></div><p class="muted" role="status">Waiting for you to approve it.</p>`;

const before = s => s.warned ? '<p class="bad" role="alert">Rocket League sent a warning about your account, so this was turned off and you were signed out. Open the game and read any message there before you use it again.</p>' : '';
const joined = `<p>${EPIC}Epic is connected. There's nothing to pick now: your recent matches will be one click away on the main page.</p><button data-do="off">Disconnect Epic</button>`;

/** Where a match went, as a button that opens it there. */
export const opens = (url, place, text = '') => `<a class="btn go" href="${esc(url)}" target="_blank" rel="noopener"${text ? ` title="${esc(text)}"` : ''}>Open on ${place}<span aria-hidden="true"> ↗</span></a>`;
const sentTo = m => Object.entries(m.sent).map(([w, x]) => x.state === 'sent' && x.url ? opens(x.url, PLACE[w], x.text) : `<span class="light ${x.state === 'sent' ? 'ok' : 'warn'}">${x.state === 'sent' ? 'On' : 'Not on'} ${PLACE[w]}</span>`).join('');
/** Why a place said no, on its own line under the match, so a long reason never widens the list. */
const whyNot = m => Object.entries(m.sent).filter(([, x]) => x.state !== 'sent').map(([w, x]) => `<small class="why">${PLACE[w]}: ${esc(x.text)}</small>`).join('');
const row = (m, on) => `<label class="prow${m.ready ? '' : ' off'}"><input type="checkbox" data-id="${esc(m.id)}"${on ? ' checked' : ''}${m.ready ? '' : ' disabled'}>
  <span><b>${esc(m.mode)}</b> <span class="muted">${esc(m.map)}</span></span><span class="num">${m.won === null ? '' : m.won ? 'Win ' : 'Loss '}${m.score.join('–')}</span><span class="muted">${esc(m.line)}</span><span class="muted">${at(m.at)}</span>
  <span class="to">${m.ready ? sentTo(m) : '<span class="muted">No replay yet</span>'}</span>${m.ready ? whyNot(m) : ''}</label>`;

/** The card above the final score: one button that uploads the match, whatever it takes. */
const names = to => to.map(w => PLACE[w]).join(' and ');
const links = x => Object.entries(x.sent).filter(([, a]) => a.state === 'sent').map(([w, a]) => a.url ? opens(a.url, PLACE[w], a.text) : `<span class="light ok">On ${PLACE[w]}</span>`).join('');
function lastMatch(s, wrong) {
  const m = s.last, what = `<p class="muted">${esc(m.mode)}${m.score ? `, ${m.score.join('–')}` : ''}, ${at(m.at)}</p>`, bad = wrong || s.bad, sorry = bad ? `<p class="bad" role="alert">${esc(bad)}</p>` : '', no = Object.entries(m.sent).filter(([, x]) => x.state !== 'sent').map(([w, x]) => `<p class="bad">${PLACE[w]}: ${esc(x.text)}</p>`).join('');
  const box = (title, text, buttons, more = '') => `<div class="card lost${m.state === 'sent' ? ' done' : ''}"><div role="status"><h3>${icon(m.state === 'sent' ? 'check' : 'send')}${title}</h3>${what}${text}</div><span class="row">${buttons}</span>${more}</div>`;
  const hide = s.on ? '<button data-open>Pick matches</button>' : '', stop = '<button data-do="unwant">Cancel</button>';
  if (m.state === 'sent') return box('Your match is uploaded', '', links(m) + hide, alone(s));
  if (!m.places.length) return box('Upload your last match', '<p>Connect 6mans.com once. After that, it takes one click.</p>', `<a class="btn main" href="${esc(s.url)}/lab#/live/connect" target="_blank" rel="noopener">Connect 6mans.com</a>${hide}`);
  if (m.state === 'sending') return box('Uploading your match', '<progress></progress>', '');
  if (m.wanted && s.code) return box('One sign-in, then it uploads', '', '', `<div class="then">${code(s)}</div>`);
  if (m.wanted && !s.on) return box('This match has to come from Epic', `<p>You didn't save the replay, but Epic still has it. Connect once, and the match uploads by itself.</p>${sorry}`, '', `<div class="then">${risk}</div>`);
  if (m.wanted && s.playing) return box('Close Rocket League, and it uploads', '<p>The app gets it from Epic by itself once the game is closed. You can keep playing first. Leave this app open.</p><p class="muted">Want it right now? Press Save Replay in the game.</p>', stop);
  if (m.wanted && !s.busy && bad) return box("That didn't work", `<p>${esc(s.say)}</p>${sorry}`, `<button class="main big" data-do="recent">${icon('again')}Try again</button>${stop}`);
  if (m.wanted) return box('Uploading your match', `${s.busy ? '<progress></progress>' : ''}<p>${esc(s.say || 'Trying again soon.')}</p>${sorry}`, stop);
  if (s.later) return waits(s, box, stop);
  return box(s.on ? 'Upload your recent matches' : 'Upload your last match', `<p>${s.on ? `Gets this one and any others you haven't sent, and uploads them to ${names(s.places)}.${s.playing ? ' Press it now, and it starts once you close Rocket League.' : ''}` : `It goes to ${names(m.todo)}.`}</p>${no || sorry}`, `<button class="main big" data-do="recent">${icon('send')}${s.on ? 'Upload my recent matches' : 'Upload this match'}</button>${hide}`, (links(m) ? `<div class="then row">${links(m)}</div>` : '') + alone(s));
}

/** The switch that makes the button unnecessary. */
const alone = s => s.on && s.places.length ? `<label class="row then"><input type="checkbox" data-auto${s.auto ? ' checked' : ''}> Upload my ranked and private matches by themselves when I close Rocket League</label>` : '';

/** Pressed while the game was open. */
const waits = (s, box, stop) => box(s.playing ? 'Close Rocket League, and they upload' : 'Uploading your matches', s.playing ? '<p>Got it. You can keep playing first. Leave this app open, and it starts by itself once the game is closed.</p>' : '<progress></progress>', stop);

/** The same card when no match just ended, so the button is always in the same place. */
function recent(s, wrong) {
  const bad = wrong || s.bad, sorry = bad ? `<p class="bad" role="alert">${esc(bad)}</p>` : '', box = (title, text, buttons, more = '') => `<div class="card lost"><div role="status"><h3>${icon('send')}${title}</h3>${text}</div><span class="row">${buttons}</span>${more}</div>`;
  if (s.busy) return box('Uploading your matches', `<progress></progress><p>${esc(s.say)}</p>`, '');
  if (s.later) return waits(s, box, '<button data-do="unwant">Cancel</button>');
  if (!s.places.length) return box('Upload your recent matches', '<p>Connect 6mans.com once. After that, it takes one click.</p>', `<a class="btn main big" href="${esc(s.url)}/lab#/live/connect" target="_blank" rel="noopener">Connect 6mans.com</a>`);
  if (!s.on) return box('Upload your recent matches', `<p>Connect Epic once. The app then gets the matches you played and uploads them, even ones you never saved.</p>${sorry}`, `<button class="main big" data-ask>${EPIC}Connect Epic</button>`);
  return box('Upload your recent matches', `<p>Gets every match you haven't sent yet, and uploads them to ${names(s.places)}.${s.playing ? ' Press it now, and it starts once you close Rocket League.' : ''}</p>${s.say ? `<p>${esc(s.say)}</p>` : ''}${sorry}`, `<button class="main big" data-do="recent">${icon('send')}Upload my recent matches</button><button data-open>Pick matches</button>`, alone(s));
}

export function pickerCard(box, missed) {
  let last = null, reading = false, open = false, drawn = '', to = null, wrong = ''; const ticked = new Set();
  const act = (say, more = {}) => async () => { wrong = ''; try { last = await send('picker', { do: say, ...more }); } catch (x) { wrong = x.message; } drawn = ''; missed.dataset.was = '-'; draw(); }; // both are drawn again, so a pressed button never stays gray

  function matches(s, places) {
    const rows = s.matches, can = rows.filter(m => m.ready), wait = s.busy;
    for (const id of ticked) if (!can.some(m => m.id === id)) ticked.delete(id);
    to = to || new Set(places);
    for (const w of to) if (!places.includes(w)) to.delete(w);
    const off = x => x ? ' disabled' : '';
    return `<div class="dh"><h3>${EPIC}Your last 20 matches</h3><button data-shut>Close</button></div>
      ${s.later ? '<p><b>Got it.</b> They upload once you close Rocket League. Leave this app open. <button data-do="unwant">Cancel</button></p>' : s.playing ? '<p>Rocket League is open, so the newest matches aren\'t listed yet. Press a button now, and it starts once you close the game.</p>' : '<p>These come directly from Epic: your last 20 matches, even ones you never saved. <b>You pick what uploads, and where.</b></p>'}
      ${places.length ? `<div class="row"><span>Send to</span>${places.map(w => `<label><input type="checkbox" data-to="${w}"${to.has(w) ? ' checked' : ''}> ${PLACE[w]}</label>`).join('')}</div><p class="muted">Who can see them follows what you picked above for each place.</p>`
      : `<p>There's nowhere to send them yet. Press <b>Settings</b> at the top to connect 6mans.com or ballchasing.</p>`}
      <div class="row"><button class="${ticked.size ? '' : 'main'}" data-import${off(wait || !to.size)}>Upload all new ones</button>
        ${s.playing ? '' : `<button data-do="look"${off(wait)}>${rows.length ? 'Refresh the list' : 'Pick which ones'}</button>`}</div>
      ${rows.length ? `<div class="plist">${rows.map(m => row(m, ticked.has(m.id))).join('')}</div>
        <div class="row">${ticked.size ? `<button class="main" data-send${off(wait || !to.size)}>Send ${ticked.size} ticked</button>` : ''}<button data-all${off(wait)}>${ticked.size === can.length ? 'Untick all' : 'Tick all'}</button></div>` : ''}`;
  }

  /** Every button in either card. Both are drawn again when something changes, so this runs each time. */
  function wire(root) {
    const s = last, all = (k, f) => root.querySelectorAll(k).forEach(f), on = (k, f) => all(k, b => b.onclick = () => { b.disabled = true; f(); });
    on('[data-ask]', () => { reading = true; draw(); }); on('[data-open]', () => { open = true; if (s.on && s.old && !s.playing && !s.busy) act('look')(); else draw(); }); on('[data-shut]', () => { open = false; draw(); });
    on('[data-back]', () => { wrong = ''; reading = false; if (root === missed) act('unwant')(); else draw(); });
    all('[data-ok]', b => b.onchange = () => { root.querySelector('[data-connect]').disabled = !b.checked; });
    on('[data-connect]', () => { if (root.querySelector('[data-ok]').checked) act('connect', { accepted: true })().then(() => { if (!wrong) reading = false; }); });
    all('[data-auto]', b => b.onchange = () => { b.disabled = true; act('auto', { on: b.checked })(); });
    all('[data-do]', b => b.onclick = () => { b.disabled = true; act(b.dataset.do)(); });
    all('[data-id]', b => b.onchange = () => { ticked[b.checked ? 'add' : 'delete'](b.dataset.id); draw(); });
    all('[data-to]', b => b.onchange = () => { to[b.checked ? 'add' : 'delete'](b.dataset.to); draw(); });
    on('[data-all]', () => { const can = s.matches.filter(m => m.ready), full = ticked.size === can.length; ticked.clear(); if (!full) can.forEach(m => ticked.add(m.id)); draw(); });
    on('[data-import]', act('all', { to: [...to || []] }));
    on('[data-send]', () => act('send', { ids: [...ticked], to: [...to] })().then(() => { if (!wrong) { ticked.clear(); draw(); } }));
  }

  function draw() {
    const s = last; if (!s) return;
    const step = document.body.dataset.step, mine = !step && s.last?.wanted, up = step || open || reading || s.code && !mine ? '' : s.last && !(s.busy && !mine) ? lastMatch(s, wrong) : recent(s, wrong);
    if (missed.dataset.was !== up) { const ok = missed.querySelector('[data-ok]')?.checked; missed.dataset.was = up; missed.innerHTML = up; wire(missed); if (ok && missed.querySelector('[data-ok]')) { missed.querySelector('[data-ok]').checked = true; missed.querySelector('[data-connect]').disabled = false; } }
    const say = `${s.busy ? '<progress></progress>' : ''}${s.busy || !s.on || open || step ? `<p role="status">${esc(s.say)}</p>` : ''}${wrong || s.bad ? `<p class="bad" role="alert">${esc(wrong || s.bad)}</p>` : ''}`;
    const html = s.code ? (mine ? '' : code(s) + say) : s.on ? (step ? joined + say : open ? matches(s, s.places) + say : '') : step || reading ? before(s) + risk + say : s.warned ? before(s) : '';
    if (html === drawn && !!html === !!box.innerHTML) return; drawn = html;
    if (!html) { box.innerHTML = ''; return; }
    const list = box.querySelector('.plist')?.scrollTop || 0, held = document.activeElement?.dataset?.id;
    box.innerHTML = `<div class="card setup picker${s.on && !step && !open ? ' one' : ''}">${html}</div>`;
    if (box.querySelector('.plist')) box.querySelector('.plist').scrollTop = list;
    if (held) box.querySelector(`[data-id="${held}"]`)?.focus({ preventScroll: true });
    wire(box);
  }
  const look = async () => { if (document.hidden) return; try { last = await (await get('/api/picker')).json(); draw(); } catch { /* the app was closed: the light at the top says so */ } };
  addEventListener('setup-step', draw); look(); setInterval(look, 2000);
  return { connect() { reading = true; open = false; draw(); box.scrollIntoView({ block: 'center', behavior: 'smooth' }); } };
}
