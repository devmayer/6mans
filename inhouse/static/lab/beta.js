// On 6mans: what people see before they join the Replay Copilot beta. They can look around with example games, and read what joining means.
import { preview, venn } from './how.js';
import { send } from './util.js';
import { PAUSED } from './getcoach.js';

const step = (n, t, p) => `<li class="card"><b class="n">${n}</b><h3>${t}</h3><p>${p}</p></li>`;

/** Past the example's own address: joining is real. */
const join = async () => { const r = await fetch('/api/lab/beta', { method: 'POST', headers: { 'X-Portal': '1', 'Content-Type': 'application/json' }, body: '{"on":true}' }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work. Try again."); };
const open = async () => (await (await fetch('/api/lab/beta')).json()).open;
const SOON = '<b>Replay Copilot is staff only while we finish it.</b> Until it opens, you can look around with the example games. If you had joined, your games are kept.';

/** The bar above the example games. */
export async function exampleLine(app) {
  const d = document.createElement('aside'); d.className = 'exline'; d.setAttribute('aria-label', 'Example games');
  d.innerHTML = `<span><b>Example games.</b> Real matches with invented names. You're looking at them as Nova.</span>${await open() ? '<a class="btn main" href="#/join">Join the beta</a>' : '<span class="muted">Joining isn\'t open yet.</span><a class="btn" href="#/join">About the beta</a>'}`;
  // The join and live pages have their own button, and this one only leads there.
  const fit = () => { d.hidden = /^#\/(join|live)/.test(location.hash); }; addEventListener('hashchange', fit); fit();
  app.before(d);
}

/** What the beta is and the button to join, or a note that it isn't open to them yet. live: they came for live stats, which have no example. */
export async function offer(app, live) {
  const may = await open();
  app.innerHTML = `${live ? '<p class="note">The live match page comes from your own matches while you play, so there is no example of them.</p>' : ''}<div class="labhead"><img src="${new URL('lab.svg', import.meta.url)}" alt="" width="72" height="72"><h1>${may ? 'Try the Replay Copilot beta' : 'The Replay Copilot beta'}</h1></div><p class="lede">Watch your games in 3D, see what you do well and badly, and get a live playstyle analysis while you play. It's optional. Queues, ranks and MMR work the same either way.</p>
    ${may ? '' : `<p class="note">${SOON}</p>`}<div class="row">${may ? '<button class="main" id="join">Join the beta</button>' : ''}<a class="btn" href="#/">Look at the example games</a><span class="bad" role="alert"></span></div>
    ${preview(true)}<div class="folds"><details class="fold"><summary>What the app does, and what works without it</summary><div>${venn()}</div></details></div>
    <h2>What you need to do</h2><ol class="steps">${step(1, 'Join', may ? 'Press the button above. You can leave at any time.' : 'Once it opens, press Join on this page. You can leave at any time.')}${step(2, 'Save your replays', 'After a game, press Save Replay in Rocket League. 6mans, ranked, casual and tournament games all work. Without a replay there is nothing to show.')}${step(3, 'Send them in', PAUSED ? 'Press Add a game on the Games page. The app that sends them for you is coming soon.' : 'Press Add a game on the Games page. The Replay Copilot app can send private and ranked matches for you.')}${step(4, 'For live analysis, turn it on once', `${PAUSED ? 'Once the app is out: it' : 'The app'} changes one Rocket League setting when you press "Turn it on". Then restart the game.`)}</ol>
    <h2>Before you join</h2><div class="card"><p>It's a beta, so things may break or change, and the analysis can be wrong. It gets better as you add more games.</p><p>Other people in the beta can see the 3D view and stats of 6mans games you played in, whether or not you join. For your other games, like ranked and casual, you choose: public, or only people with the link.</p><p>Every replay helps train the goal and shot estimates, without names or IDs.</p><p>Windows may warn you when you open the app, because it doesn't know it yet.</p></div>`;
  if (may) app.querySelector('#join').onclick = async e => {
    e.target.disabled = true; e.target.textContent = 'Joining...';
    try { await join(); location.href = '/lab'; } catch (x) { e.target.disabled = false; e.target.textContent = 'Join the beta'; app.querySelector('[role=alert]').textContent = x.message; }
  };
}

/** The line at the bottom of every page, with the way out. */
export function leaveLine() {
  const f = document.createElement('div'); f.className = 'betaline'; f.innerHTML = '<span>Replay Copilot is a beta. Things may change, and the analysis can be wrong.</span><button type="button">Leave the beta</button><span class="bad" role="alert"></span>';
  f.querySelector('button').onclick = async e => {
    if (!e.target.dataset.sure) { e.target.dataset.sure = 1; e.target.textContent = 'Yes, leave'; f.firstChild.textContent = 'Replay Copilot goes away for you, and the app stops sending replays. Your games stay, and you can join again.'; return; }
    try { await send('beta', { on: false }); location.href = '/'; } catch (x) { f.querySelector('[role=alert]').textContent = x.message; }
  };
  (document.querySelector('body > footer') || document.body).append(f);
}
