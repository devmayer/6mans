// In Replay Copilot: where new replays go by themselves. 6mans.com and ballchasing are switched on separately.
// The page shows what was sent. Who can see it, and disconnecting, are in the Settings panel.
import { esc, get, send } from './util.js';
import { icon } from './icons.js';
import { EPIC } from './epicmark.js';
import { opens } from './picker.js';

const WHO = [['private', 'Only me'], ['unlisted', 'Anyone with the link'], ['public', 'Everyone']];
const pick = who => `<label>Who can see them on ballchasing <select data-who>${WHO.map(([v, t]) => `<option value="${v}"${v === who ? ' selected' : ''}>${t}</option>`).join('')}</select></label>`;
const SEEN = [['me', 'Only me'], ['unlisted', 'Unlisted: people in the beta with the link'], ['public', "Public: in Everyone's games"]];
const list = (p, place) => `${p.problem ? `<p class="bad" role="status">${esc(p.problem)}</p>` : ''}${p.sent.map(x => `<div class="finding"><span class="light ${x.state === 'sent' ? 'ok' : 'warn'}">${esc(x.text)}</span>${x.url ? opens(x.url, place) : ''}<span class="muted">${new Date(x.at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span></div>`).join('') || '<p class="muted">Nothing sent yet.</p>'}`;

export function replayCard(box) {
  let seen = '', asking = false;
  const on = (k, f) => { const b = box.querySelector(k); if (b) b.onclick = async () => { b.disabled = true; try { await f(); } catch (x) { b.disabled = false; const p = box.querySelector('[role=alert]'); if (p) p.textContent = x.message; } }; };
  const back = () => { asking = false; seen = ''; return look(); };
  const head = (k, name, p) => `<div class="dh"><h3>${k === 'ball' ? icon('ball') : '<img src="/lab.svg" alt="" width="20" height="20">'}${name}</h3>${p.name ? `<span class="light ${p.problem ? 'warn' : 'ok'}">${p.problem ? 'Needs a look' : 'On'}</span>` : ''}</div>`;
  async function link() {
    const key = /^#connect=([\w-]+)$/.exec(location.hash)?.[1]; if (!key) return;
    history.replaceState(null, '', location.pathname); asking = true;
    box.innerHTML = '<div class="card setup"><h3>Connecting to 6mans.com</h3><progress></progress></div>';
    try {
      const { name } = await send('whose', { key });
      box.innerHTML = `<div class="card setup"><h3>Send your 6mans replays as ${esc(name)}?</h3><p>After a private or ranked match, press Save Replay in Rocket League. The app sends it to 6mans.com for you, starting with the next one you save. You pick who can see your ranked matches, and they never change 6mans results or MMR. Casual and tournament matches aren't sent. You can turn ranked off later.</p><div class="row"><button class="main" data-yes>Yes, connect</button><button data-no>Not me, cancel</button></div><span class="bad" role="alert"></span></div>`;
      on('[data-yes]', async () => { await send('connect', { key }); await back(); });
    } catch (x) { box.innerHTML = `<div class="card setup"><h3>That didn't work</h3><p>${esc(x.message)}</p><button data-no>OK</button></div>`; }
    on('[data-no]', back);
  }
  function key() {
    asking = true;
    box.innerHTML = `<div class="card setup"><h3>Connect ballchasing</h3><p>The app uses your own ballchasing key. Sign in at <a href="https://ballchasing.com/upload" target="_blank" rel="noopener"><u>ballchasing.com/upload</u></a>, create an upload token there, and paste it here. It's kept on this PC and only ever sent to ballchasing.</p>
      <form><label>Your ballchasing key <input type="password" data-key autocomplete="off" spellcheck="false" required></label><div class="row">${pick('private')}</div><p class="muted">Every match you save from now on is uploaded, not just 6mans. Each gets a title with the date, your name and the mode, ending in "uploaded by https://6mans.com automation".</p><div class="row"><button class="main">Connect</button><button type="button" data-no>Cancel</button></div><span class="bad" role="alert"></span></form></div>`;
    const form = box.querySelector('form'), go = form.querySelector('button.main'); box.querySelector('[data-key]').focus(); on('[data-no]', back);
    form.onsubmit = async e => { e.preventDefault(); go.disabled = true; try { await send('ball', { key: box.querySelector('[data-key]').value, who: box.querySelector('[data-who]').value }); await back(); } catch (x) { go.disabled = false; box.querySelector('[role=alert]').textContent = x.message; } };
  }
  async function look() {
    if (asking || document.hidden) return;
    try {
      const r = await (await get('/api/replays')).json(), now = JSON.stringify(r) + !!document.body.dataset.step; if (now === seen || asking || box.contains(document.activeElement) && document.activeElement.matches('select')) return; seen = now;
      // What was skipped stays off the normal page. It's in Settings.
      const all = !!document.body.dataset.step, show = ['site', 'ball'].filter(w => all || r[w].name), cards = {
        site: () => `<div class="card">${head('six', '6mans.com', r.site)}${r.site.name ? `<p class="muted">Private${r.site.ranked ? ' and ranked' : ''} matches, as ${esc(r.site.name)}</p>${list(r.site, '6mans.com')}` : `<p>Adds private matches to the right 6mans match, and ranked matches to My games. You pick who can see those.</p><a class="btn main" href="${esc(r.url)}/lab#/live/connect" target="_blank" rel="noopener">Connect on 6mans.com</a>`}</div>`,
        ball: () => `<div class="card">${head('ball', 'ballchasing', r.ball)}${r.ball.name ? `<p class="muted">Every match you save, as ${esc(r.ball.name)}</p>${list(r.ball, 'ballchasing')}` : '<p>Uploads every match you save to your own ballchasing account.</p><button class="main" data-ball>Connect ballchasing</button>'}</div>` };
      box.innerHTML = !show.length ? '' : `<div class="dh"><h2>${icon('check')}Sent lately</h2></div><div class="grid${show.length > 1 ? ' two' : ''}">${show.map(w => cards[w]()).join('')}</div><span class="bad" role="alert"></span>`;
      on('[data-ball]', async () => key());
    } catch { /* the app was closed: the light at the top says so */ }
  }
  addEventListener('hashchange', link); addEventListener('setup-step', look); link(); look(); setInterval(look, 3000);
  return { ball: key };
}

/** The same places in the Settings panel: what goes there, who sees it, and connecting or disconnecting. */
export async function places(box, ask) {
  const [r, p] = await Promise.all(['replays', 'picker'].map(async x => (await get(`/api/${x}`)).json())), again = () => places(box, ask);
  const row = (mark, name, who, body, button) => `<section class="place"><div class="dh"><h3>${mark}${name}</h3>${button}</div>${who ? `<p class="muted">Connected as ${esc(who)}</p>` : ''}${body}</section>`, six = '<img src="/lab.svg" alt="" width="20" height="20">';
  box.innerHTML = row(six, '6mans.com', r.site.name, r.site.name ? `<label class="row"><input type="checkbox" data-ranked${r.site.ranked ? ' checked' : ''}> Send ranked matches too</label><label>Who can see ranked matches <select data-seen>${SEEN.map(([v, t]) => `<option value="${v}"${v === r.site.how ? ' selected' : ''}>${t}</option>`).join('')}</select></label>` : '', r.site.name ? '<button data-off="disconnect">Disconnect</button>' : `<a class="btn main" href="${esc(r.url)}/lab#/live/connect" target="_blank" rel="noopener">Connect</a>`)
    + row(icon('ball'), 'ballchasing', r.ball.name, r.ball.name ? pick(r.ball.who) : '', r.ball.name ? '<button data-off="ball/off">Disconnect</button>' : '<button class="main" data-ask="ball">Connect</button>')
    + row(EPIC, 'Epic Games', '', `<p class="muted">${p.on ? 'Connected. ' : ''}Gets matches you didn't save.</p>`, p.on ? '<button data-epic>Disconnect</button>' : '<button class="main" data-ask="epic">Connect</button>') + '<span class="bad" role="alert"></span>';
  const say = e => { box.querySelector('[role=alert]').textContent = e.message; }, on = (k, f) => box.querySelectorAll(k).forEach(b => { b[b.matches('button') ? 'onclick' : 'onchange'] = () => f(b).catch(e => { say(e); }); });
  on('[data-off]', async b => { await send(b.dataset.off, {}); await again(); }); on('[data-epic]', async () => { await send('picker', { do: 'off' }); await again(); }); on('[data-ask]', async b => ask(b.dataset.ask));
  on('[data-ranked]', b => send(b.checked ? 'ranked' : 'ranked/off', {})); on('[data-seen]', b => send('site/who', { who: b.value })); on('[data-who]', b => send('ball/who', { who: b.value }));
}
