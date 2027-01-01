// On 6mans: add replays of any game, or type the numbers in by hand. Typed-in games are only for you and never count in Stat leaders.
import { $, esc, SITE, get, post } from './util.js';
import { folderPicker, markSent } from './folder.js';

const LINE = [['goals', 'Goals'], ['assists', 'Assists'], ['saves', 'Saves'], ['shots', 'Shots']];
const s = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`, sum = (gs, k) => gs.reduce((a, g) => a + g[k], 0);
const day = e => new Date(e * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const nap = ms => new Promise(r => setTimeout(r, ms));

/** Asks which player they are, when nobody in the game has their name. Gives null if they skip it. */
const whoAreYou = (out, file, names, saved) => new Promise(done => {
  out.innerHTML = `<h3>Which player are you?</h3><p>${esc(file)} has nobody with your name on this site. Replay Copilot remembers your pick for next time.</p><div class="row">${[...new Set(names)].map(n => `<button type="button" data-n="${esc(n)}"${n === saved ? ' class="main"' : ''}>${esc(n)}</button>`).join('')}<button type="button" data-skip>None of these, skip it</button></div>`;
  out.onclick = e => { const b = e.target.closest('button'); if (!b) return; out.onclick = null; done(b.dataset.n ?? null); };
});

function uploader(box, open, current) {
  box.innerHTML = `<fieldset class="seen"><legend>Who can see it?</legend><label><input type="radio" name="seen" value="unlisted"><span><b>Unlisted</b><small>You, and people in the beta with the link</small></span></label><label><input type="radio" name="seen" value="public"><span><b>Public</b><small>Also listed in Everyone's games</small></span></label></fieldset>
    ${open.length ? `<label class="pick">Match<select id="which"><option value="">Work it out from the file</option>${open.map(m => `<option value="${m.id}">${esc(m.name)}, ${day(m.to || m.from)}</option>`).join('')}</select></label>` : ''}
    <label class="dropbox"><b>Choose replays</b><span>or drop them here, as many as you like</span><input type="file" accept=".replay" multiple></label><div class="folder"></div>
    <details class="fold quietfold"><summary>Where are my replays, and where do they go?</summary><div><p>They're in Documents\\My Games\\Rocket League\\TAGame\\Demos. Press Save Replay in Rocket League after the game first.</p><ul><li><b>6mans matches</b> go to the right match by themselves and count in <a href="#/board"><u>Stat leaders</u></a>. Everyone in the beta can see them. Add them within a week.</li><li><b>Everything else</b> goes in My games, and your choice above decides who sees it. Those never change 6mans results, MMR or Stat leaders.</li></ul><p><a href="/docs/faq#who-can-see-the-games-i-add"><u>More about who can see your games</u></a></p></div></details><div id="sent" aria-live="polite"></div>`;
  let seen = 'unlisted'; try { if (localStorage.getItem('seen') === 'public') seen = 'public'; } catch { }
  box.querySelectorAll('[name=seen]').forEach(x => { x.checked = x.value === seen; x.onchange = () => { seen = x.value; try { localStorage.setItem('seen', seen); } catch { } }; });
  const input = box.querySelector('.dropbox [type=file]'), zone = box.querySelector('.dropbox'), out = box.querySelector('#sent');
  const send = async list => {
    if (input.disabled) return;
    const files = [...list].filter(f => /\.replay$/i.test(f.name)).sort((a, b) => a.lastModified - b.lastModified), picked = open.find(m => m.id === +$('#which', box)?.value);
    if (!files.length) { out.innerHTML = '<p class="bad">Those aren\'t replay files. Their names end in .replay.</p>'; return; }
    input.disabled = true; const notes = [], touched = new Map(), count = { own: 0, again: 0 };
    let full = false;
    const failed = await get('/api/own').then(r => r.json()).then(x => x.failed).catch(() => 0);
    const show = (busy, at, of) => { out.innerHTML = `${busy ? `<p>${busy}</p><progress${of ? ` value="${at}" max="${of}"` : ''}></progress>` : ''}${count.own ? `<p class="good">${s(count.own, 'game')} added to My games.</p>` : ''}${count.again ? `<p>${s(count.again, 'game')} ${count.again === 1 ? 'was' : 'were'} already there.</p>` : ''}${notes.slice(-30).map(n => `<p class="${n.ok ? 'good' : 'bad'}">${esc(n.text)}</p>`).join('')}`; };
    for (const [i, f] of files.entries()) {
      if (full) break;
      const label = files.length > 1 ? `replay ${i + 1} of ${files.length}` : 'the replay'; let me = '';
      try {
        for (;;) {
          if (!current()) return;
          show(`Sending ${label}. Keep this page open.`, i, files.length);
          const r = picked ? await fetch(`/api/matches/${picked.id}/replays`, { method: 'POST', headers: { 'X-Portal': '1' }, body: f }) : await post(`/api/replay?share=${seen}${me ? `&me=${encodeURIComponent(me)}` : ''}`, f), j = await r.json().catch(() => ({}));
          if (r.headers.get('X-Limit')) { full = true; notes.push({ text: `${j.error}${files.length - i > 1 ? ` ${files.length - i} weren't sent.` : ''}` }); break; }
          if (r.status === 429) { show(`Reading the ones you've sent, then ${label} is next. Keep this page open.`, i, files.length); await nap(6000); continue; }
          if (!r.ok) throw new Error(typeof j.error === 'string' ? j.error : "I couldn't read that one.");
          if (j.who) { me = await whoAreYou(out, f.name, j.who, j.saved); if (me == null) { notes.push({ text: `${f.name}: skipped.` }); break; } continue; }
          markSent(f.name); if (j.own) { count[j.again ? 'again' : 'own']++; if (j.note) notes.push({ text: `${f.name}: ${j.note} It's in My games instead.` }); break; }
          const m = picked || { id: j.id, name: j.match }; touched.set(m.id, m);
          notes.push({ ok: 1, text: j.again ? `${m.name} already counted this game, so only its 3D view and stats are added.` : `Added to ${m.name}.` }); break;
        }
      } catch (x) { notes.push({ text: `${f.name}: ${x.message}` }); }
    }
    input.value = ''; input.disabled = false;
    let left = 1;
    for (let n = 0; (touched.size || count.own) && left && n < 900; n++) {
      const own = count.own ? await get('/api/own').then(r => r.json()).catch(() => ({ waiting: 1, failed })) : { waiting: 0, failed };
      const games = n < 90 ? (await Promise.all([...touched.keys()].map(id => get(`/api/match/${id}`).then(r => r.json()).then(x => x.reading.length).catch(() => 1)))).reduce((a, b) => a + b, 0) : 0;
      if (!current()) return;
      left = own.waiting + games; if (!left && own.failed > failed) notes.push({ text: `${s(own.failed - failed, 'replay')} couldn't be read in full.` });
      if (left) { show(`Getting the 3D view and stats ready: ${s(left, 'game')} left. ${left > 5 ? 'A big batch can take an hour, so the site stays fast for everyone. ' : ''}You can leave this page.`); await nap(3000); if (!current()) return; }
    }
    show(''); if (touched.size || count.own) document.dispatchEvent(new Event('newgames'));
    if (touched.size || count.own) out.insertAdjacentHTML('beforeend', `<div class="row">${count.own ? '<a class="btn main" href="#/">My games</a>' : ''}${[...touched.values()].map(m => `<a class="btn" href="#/groups/${m.id}">See ${esc(m.name)}</a>`).join('')}${touched.size ? '<a class="btn" href="#/board">Stat leaders</a>' : ''}</div>`);
  };
  input.onchange = () => send(input.files); folderPicker(box.querySelector('.folder'), send);
  zone.ondragover = e => { e.preventDefault(); zone.classList.add('over'); }; zone.ondragleave = () => zone.classList.remove('over');
  zone.ondrop = e => { e.preventDefault(); e.stopPropagation(); zone.classList.remove('over'); send(e.dataTransfer.files); };
}

/** Goes inside the notice about the app. */
export async function typedPanel(app) {
  const current = () => app.isConnected;
  let [games, open] = await Promise.all(['/api/typed', '/api/open'].map(async u => (await get(u)).json())); if (!current()) return;
  const num = (k, t) => `<label>${t}<input type="number" inputmode="numeric" name="${k}" min="0" max="99" step="1" required placeholder="0"></label>`;
  app.innerHTML = `<section class="card up" id="up"></section>
    <details class="fold"><summary>No replay? Type it in</summary><div><form class="typed" id="typed"><p class="muted">Copy it from the final scoreboard. This is only a private note for you.</p><p><b>It doesn't count.</b> Stat leaders and My stats only use uploaded replays.</p>
      <div class="fields"><label>Team size<select name="size"><option value="1">1v1</option><option value="2">2v2</option><option value="3" selected>3v3</option></select></label>${num('us', 'Your team')}${num('them', 'Their team')}</div>
      <div class="fields">${LINE.map(([k, t]) => num(k, `Your ${t.toLowerCase()}`)).join('')}</div>
      <div class="row"><button class="main">Save</button><span class="bad" id="wrong" role="alert"></span></div></form></div></details><div id="mine" aria-live="polite"></div>`;
  uploader($('#up'), open, current);
  const f = $('#typed'), draw = () => {
    const n = games.length, w = games.filter(g => g.us > g.them).length, shots = sum(games, 'shots');
    const tile = (v, t) => `<div class="card"><b>${v}</b><span class="muted">${t}</span></div>`;
    $('#mine').innerHTML = n ? `<h2>Your typed-in games</h2><p class="muted">Only you can see these. They don't count anywhere else.</p><div class="sums">${tile(`${w} - ${n - w}`, 'Won - lost')}${LINE.map(([k, t]) => tile((sum(games, k) / n).toFixed(1), `${t} a game`)).join('')}${tile(shots ? `${Math.round(sum(games, 'goals') / shots * 100)}%` : '-', 'Shots that went in')}</div>
      <div class="scroll"><table data-fixed><thead><tr><th>When</th><th>Score</th>${LINE.map(([, t]) => `<th>${t}</th>`).join('')}<th></th></tr></thead><tbody>${games.map(g => `<tr><td>${day(g.epoch)} <span class="tag">${g.size}v${g.size}</span></td><td class="${g.us > g.them ? 'win' : 'loss'}">${g.us} - ${g.them}</td>${LINE.map(([k]) => `<td>${g[k]}</td>`).join('')}<td><button data-gone="${g.id}" aria-label="Remove this game">Remove</button></td></tr>`).join('')}</tbody></table></div>` : '';
  };
  f.onsubmit = async e => {
    e.preventDefault(); const d = new FormData(f), g = {}, wrong = t => { $('#wrong').textContent = t; }; wrong('');
    for (const k of ['size', 'us', 'them', ...LINE.map(x => x[0])]) g[k] = +d.get(k);
    if (g.us === g.them) return wrong('One team has to win. Check the score.');
    if (g.goals + g.assists > g.us) return wrong('Your goals and assists add up to more than your team scored.');
    const b = f.querySelector('.main'); b.disabled = true;
    try {
      const r = await post('/api/typed', JSON.stringify(g)), j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof j.error === 'string' ? j.error : 'Check the numbers: one of them is too high or isn\'t a whole number.');
      games = j; const size = f.size.value; f.reset(); f.size.value = size; draw(); $('#mine').scrollIntoView({ block: 'nearest' });
    } catch (x) { wrong(x.message || "That couldn't be saved. Try again."); }
    b.disabled = false;
  };
  $('#mine').onclick = async e => {
    const b = e.target.closest('[data-gone]'); if (!b) return;
    if (b.textContent !== 'Sure?') { b.textContent = 'Sure?'; setTimeout(() => { if (b.isConnected) b.textContent = 'Remove'; }, 3000); return; }
    const r = await post(`/api/typed/${b.dataset.gone}/remove`, '{}'); if (r.ok) { games = await r.json(); draw(); }
  };
  draw();
}
