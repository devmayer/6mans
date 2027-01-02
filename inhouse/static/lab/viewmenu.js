import { icon } from './icons.js';
// The 3D replay's menu: what opens in a window, what's marked on the timeline and what's drawn on the field.
// Everything in here comes from the replay itself. Something a game has no data for isn't listed.
import { esc, clock } from './util.js';
import { HABITS } from './coach.js';

const SHAPE = { // 12 by 12, drawn in the team's color
  goal: '<circle cx="6" cy="6" r="5"/><circle cx="6" cy="6" r="2" fill="#05070c"/>', shot: '<path d="M6 1l5 9.500H1z"/>', save: '<path d="M1.500 1.500h9V6c0 2.500-2 4.200-4.500 5C3.500 10.200 1.500 8.500 1.500 6z"/>',
  assist: '<path d="M6 .8L11.200 6 6 11.200.8 6z"/>', demo: '<path d="M6 0l1.500 3.200L11 1.500 9.300 4.900 12 6.500 8.800 7.700 9.500 11.500 6 9.200 2.500 11.500l.7-3.800L0 6.500l2.700-1.600L1 1.500l3.500 1.700z"/>',
  kick: '<path d="M2.500.5h1.300v11H2.500zM4.500 1h6L8.800 3.700l1.700 2.800h-6z"/>', touch: '<circle cx="6" cy="6" r="2.600"/>', big: '<path d="M7.500 0L1.800 7h3.400L4.500 12l5.700-7H6.800z"/>', small: '<circle cx="6" cy="6" r="2"/>', slip: '<path d="M5 1h2v6.500H5zM5 9h2v2H5z"/>',
};
const shape = (k, team) => `<svg viewBox="0 0 12 12" class="c${team ?? 'n'}" aria-hidden="true">${SHAPE[k]}</svg>`;
const LINES = [['score', 'Score'], ['goals', 'Goals'], ['assists', 'Assists'], ['saves', 'Saves'], ['shots', 'Shots'], ['touches', 'Touches'], ['aerial_touches', 'Aerial touches'], ['fifty_wins', '50/50s won'], ['fifty_losses', '50/50s lost'], ['demos', 'Demos'], ['speed_flips', 'Speed flips'], ['half_flips', 'Half flips'], ['wavedashes', 'Wavedashes'], ['flicks', 'Flicks'], ['flip_resets', 'Flip resets'], ['air_dribbles', 'Air dribbles'], ['double_taps', 'Double taps'], ['whiffs', 'Missed the ball'], ['big_pads', 'Big boosts'], ['small_pads', 'Small pads'], ['boost_stolen', 'Boost stolen'], ['avg_boost', 'Average boost', 1], ['pct_supersonic', 'Time supersonic', 1, '%'], ['pct_behind_ball', 'Time behind the ball', 1, '%']];

/** Everything that can be marked on the timeline: { key, name, icon, on, list: [{ t, team, who, tip }] }. */
export function markers(r, fr) {
  const name = id => r.players.find(p => p.id === id)?.name || 'Someone', side = id => r.players.find(p => p.id === id)?.team;
  const ev = (k, say) => r.events.filter(e => e.k === k).map(e => ({ t: e.rt, team: e.team ?? side(e.p), who: e.p, tip: say(e) }));
  const where = y => y ? `on ${y < 0 ? 'Blue' : 'Orange'}'s side` : 'on the halfway line';
  const pad = big => fr.taken.filter(([n]) => !!fr.pads[n][2] === big).map(([n, t]) => ({ t: t / 1000, team: null, tip: `${big ? 'Big boost' : 'Small pad'} taken ${where(fr.pads[n][1])}` }));
  const list = [
    { key: 'goal', name: 'Goals', on: 1, list: ev('goal', e => `Goal: ${name(e.p)} (${e.score.join(' - ')})`) },
    { key: 'shot', name: 'Shots', on: 1, list: ev('shot', e => `Shot: ${name(e.p)}`) },
    { key: 'save', name: 'Saves', on: 1, list: ev('save', e => `Save: ${name(e.p)}`) },
    { key: 'assist', name: 'Assists', list: ev('assist', e => `Assist: ${name(e.p)}`) },
    { key: 'demo', name: 'Demos', on: 1, list: ev('demo', e => `Demo: ${name(e.p)}${e.v ? ` on ${name(e.v)}` : ''}`) },
    { key: 'kick', name: 'Kickoffs', list: (r.kicks || []).filter(k => k.rt != null).map(k => ({ t: k.rt, team: k.won, tip: `Kickoff${k.won == null ? '' : ` won by ${k.won ? 'Orange' : 'Blue'}`}` })) },
    { key: 'touch', name: 'Touches', list: (r.hits || []).map(h => ({ t: h[1], team: side(h[0]), who: h[0], tip: `Touch: ${name(h[0])}${h[2] == null ? '' : `, ${h[2] > 0 ? '+' : ''}${h[2]} threat`}` })) },
    { key: 'big', name: 'Big boosts taken', list: pad(true) }, { key: 'small', name: 'Small pads taken', list: pad(false) },
    ...Object.keys(HABITS).map(k => ({ key: `h_${k}`, icon: 'slip', name: HABITS[k].name, slip: 1, list: r.players.flatMap(p => (p.h?.[k] || []).map(t => ({ t, team: p.team, who: p.id, tip: `${HABITS[k].name}: ${p.name}` }))) })),
  ];
  return list.filter(m => m.list.length).map(m => ({ icon: m.key, ...m, list: m.list.sort((a, b) => a.t - b.t) }));
}

/** Strips under the timeline: who had what, when. */
export function views(r, fr, f) {
  const N = 300, end = fr.t[fr.n - 1] / 1000, S = fr.stride, D = fr.data, blue = '#2f86ff', orange = '#ff7a1f', grey = '#8b97a8', T = fr.threat, side = id => r.players.find(p => p.id === id)?.team;
  const rows = []; let at = 0; for (let b = 0; b < N; b++) { const ms = (b + .5) / N * end * 1000; while (at < fr.n - 1 && fr.t[at + 1] <= ms) at++; rows.push(at); }
  const strip = bin => `<svg viewBox="0 0 ${N} 10" preserveAspectRatio="none" aria-hidden="true">${rows.map((i, b) => { const x = fr.live[i] && bin(i, b, (b + .5) / N * end); return x ? `<rect x="${b}" width="1.04" y="0" height="10" fill="${x[0]}" opacity="${x[1]}" data-t="${(b / N * end).toFixed(1)}" data-tip="${x[2]}"/>` : ''; }).join('')}</svg>`;
  const ballY = i => D[i * S] === -32768 ? null : D[i * S + 1], out = [];
  if (T?.t.length) {
    const most = Array.from({ length: N }, () => [0, 0]); T.t.forEach((t, i) => { const m = most[Math.min(N - 1, Math.floor(t / end / 1000 * N))]; m[0] = Math.max(m[0], T.a[i]); m[1] = Math.max(m[1], T.b[i]); });
    out.push({ key: 'threat', name: 'Threat', on: 1, svg: () => strip((i, b) => { const [x, y] = most[b], t = y > x ? 1 : 0, v = Math.max(x, y); return v < 6 ? null : [t ? orange : blue, Math.min(1, .15 + v / 70).toFixed(2), `Threat: chance of a goal in the next 5 seconds\nBlue ${x}%, Orange ${y}%`]; }) });
  }
  if (r.hits?.length) out.push({ key: 'poss', name: 'Possession', svg: () => { let h = -1; return strip((i, b, t) => { while (h < r.hits.length - 1 && r.hits[h + 1][1] <= t) h++; const team = h < 0 ? null : side(r.hits[h][0]), kick = (r.kicks || []).some(k => k.rt <= t && k.rt > (r.hits[h]?.[1] ?? 0)); return team == null || kick ? null : [team ? orange : blue, .85, `${team ? 'Orange' : 'Blue'} touched it last`]; }); } });
  out.push({ key: 'half', name: 'Half control', svg: () => strip(i => { const y = ballY(i); return y == null ? null : [y > 0 ? blue : orange, .85, `Ball in ${y > 0 ? "Orange's half, Blue is pressing" : "Blue's half, Orange is pressing"}`]; }) });
  out.push({ key: 'third', name: 'Third control', svg: () => strip(i => { const y = ballY(i), k = f.y / 3; return y == null ? null : Math.abs(y) < k ? [grey, .5, 'Ball in the middle third'] : [y > 0 ? blue : orange, .85, `Ball in ${y > 0 ? "Orange's third, Blue is pressing" : "Blue's third, Orange is pressing"}`]; }) });
  out.push({ key: 'lead', name: 'Boost lead', svg: () => strip(i => { const s = [0, 0], n = [0, 0]; fr.players.forEach((id, k) => { const o = i * S + 3 + 8 * k, t = side(id); if (D[o] !== -32768) { s[t] += (D[o + 7] & 255) / 2.55; n[t]++; } }); if (!n[0] || !n[1]) return null; const d = s[0] / n[0] - s[1] / n[1]; return [d > 0 ? blue : orange, Math.min(1, .1 + Math.abs(d) / 55).toFixed(2), `${d > 0 ? 'Blue' : 'Orange'} has ${Math.round(Math.abs(d))} more boost per player`]; }) });
  return out;
}

const chip = (attr, name, on, n) => `<label class="chip"><input type="checkbox" ${attr}${on ? ' checked' : ''}><span>${esc(name)}</span><em></em>${n == null ? '' : `<b>${n}</b>`}</label>`;
const ICONS = { meters: 'chart', camera: 'camera', score: 'trophy', play: 'clock', events: 'log', shots: 'target', pads: 'plus', kicks: 'swap', player: 'person', team: 'people' }, SHORT = { meters: 'Boost', score: 'Score', events: 'Events', shots: 'Shots', pads: 'Pickups', player: 'Player', team: 'Team' };
const win = (key, title, body, wide) => `<section class="vwin${wide ? ' wide' : ''}" data-win="${key}" aria-label="${esc(title)}" hidden><div class="wh"><b>${esc(title)}</b><button data-hide="${key}">Hide</button></div><div class="wb">${body}</div></section>`;

/** Puts the menu, the windows and the timeline's extras in the view. o: what the viewer shares, see viewer.js. */
export function buildMenu(box, o) {
  const { r, fr, f, end, cars, mine, kept, save, seek, camera, inline } = o, on = (k, d) => kept.on?.[k] ?? d ?? 0, K = markers(r, fr), V = inline ? [] : views(r, fr, f);
  const byTeam = [0, 1].map(t => cars.filter(c => c.p.team === t)), has = k => r.players.some(p => p.s?.[k] != null), lines = LINES.filter(([k]) => has(k));
  const jump = (m, kind) => `<button data-t="${m.t}"${m.who ? ` data-who="${esc(m.who)}"` : ''}>${shape(kind.icon, m.team)}<span>${esc(m.tip)}</span><small>${clock(m.t)}</small></button>`;
  const shots = (r.shots || []).filter(s => s.from), OUT = { goal: 'Goal', saved: 'Saved', missed: 'Missed' };
  const chart = () => `<svg viewBox="${-f.y - 500} ${-f.x - 60} ${2 * f.y + 1000} ${2 * f.x + 120}" style="display:block;width:100%;aspect-ratio:${2 * f.y + 1000} / ${2 * f.x + 120}" role="img" aria-label="Where every shot was taken"><g fill="none" stroke="#ffffff3d" stroke-width="26"><rect x="${-f.y}" y="${-f.x}" width="${2 * f.y}" height="${2 * f.x}" rx="700"/><path d="M0 ${-f.x}V${f.x}"/><circle r="900"/></g><path d="M${-f.y} ${-f.gw}V${f.gw}" stroke="#2f86ff" stroke-width="110"/><path d="M${f.y} ${-f.gw}V${f.gw}" stroke="#ff7a1f" stroke-width="110"/>${shots.map(s => { const c = s.team ? '#ff7a1f' : '#2f86ff', rad = 120 + 260 * Math.sqrt(s.xg || 0); return `<circle class="go" cx="${s.from[1]}" cy="${s.from[0]}" r="${Math.round(rad)}" fill="${s.out === 'goal' ? c : '#05070c'}" fill-opacity="${s.out === 'goal' ? 1 : .6}" stroke="${c}" stroke-width="60" data-t="${s.rt - 1}" data-tip="${esc(r.players.find(p => p.id === s.p)?.name || 'Shot')}: ${OUT[s.out] || s.out}\n${Math.round(s.speed * .036)} km/h${s.xg == null ? '' : `, ${Math.round(s.xg * 100)}% chance`}"/>`; }).join('')}</svg><p>Filled went in. Bigger had a better chance. Click one to watch it.</p>`;
  const num = (v, x) => v == null ? '-' : `${Math.round(v)}${x || ''}`;
  const player = id => { const s = r.players.find(p => p.id === id).s; return lines.map(([k, n, , x]) => `<div><span>${n}</span><b>${num(s[k], x)}</b></div>`).join(''); };
  const team = () => lines.map(([k, n, avg, x]) => { const [a, b] = [0, 1].map(t => { const v = r.players.filter(p => p.team === t).map(p => p.s[k]).filter(q => q != null); return v.length ? v.reduce((p, q) => p + q, 0) / (avg ? v.length : 1) : null; }), sum = (a || 0) + (b || 0); return `<div class="tl2"><b>${num(a, x)}</b><span>${n}</span><b>${num(b, x)}</b><i><u style="width:${sum ? 100 * (a || 0) / sum : 50}%"></u></i></div>`; }).join('');
  const kicks = (r.kicks || []).filter(k => k.rt != null).map((k, i) => `<button data-t="${k.rt}">${shape('kick', k.won)}<span>Kickoff ${i + 1}${k.from && k.from !== 'unknown' ? `, ${esc(k.from.replace(/_/g, ' '))}` : ''}<em>${k.won == null ? 'Nobody came out ahead' : `${k.won ? 'Orange' : 'Blue'} came out ahead`}</em></span><small>${clock(k.rt)}</small></button>`).join('');
  const padRows = cars.map(c => { const s = c.p.s || {}; return s.big_pads == null ? '' : `<tr><td><i class="dot t${c.p.team}"></i>${esc(c.p.name)}</td><td>${num(s.big_pads)}</td><td>${num(s.small_pads)}</td><td>${num(s.boost_stolen)}</td></tr>`; }).join('');
  const W = [
    ...(inline ? [] : [['meters', 'Boost meters']]), ['camera', 'Camera'], ['score', 'Scoreboard'], ...(inline ? [] : [['play', 'Playback']]), ['events', 'Event list'],
    ...(shots.length ? [['shots', 'Shot chart']] : []), ...(padRows ? [['pads', 'Boost pickups']] : []), ...(kicks ? [['kicks', 'Kickoffs']] : []), ...(lines.length ? [['player', 'Player stats'], ['team', 'Team stats']] : []),
  ];
  const slider = (key, name, a, b, step, v, show) => `<label class="knob"><span>${name}</span><input type="range" data-c="${key}" min="${a}" max="${b}" step="${step}" value="${v}"><b data-c="${key}v">${show}</b></label>`, ui = kept.ui || 115;
  const SPEEDS = [.25, .5, 1, 1.5, 2, 4];
  box.insertAdjacentHTML('beforeend', `
    ${win('score', 'Scoreboard', `<table><thead><tr><th></th>${['G', 'A', 'SV', 'SH', 'Boost'].map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${byTeam.flat().map(c => `<tr data-row="${cars.indexOf(c)}"><td><i class="dot t${c.p.team}"></i>${esc(c.p.name)}</td><td></td><td></td><td></td><td></td><td></td></tr>`).join('')}</tbody></table><p>Counted up to this moment in the replay.</p>`)}
    ${inline ? '' : win('meters', 'Boost', `<div class="meters">${byTeam.flat().map(c => `<button class="t${c.p.team}" data-meter="${cars.indexOf(c)}" title="Follow ${esc(c.p.name)}"><span>${esc(c.p.name)}</span><b></b><i><u></u></i></button>`).join('')}</div>`)}
    ${win('play', 'Playback', `<div class="pick row"><button data-c="prev">Previous goal</button><button data-c="next">Next goal</button><button data-c="back">Back 5 s</button><button data-c="fwd">Forward 5 s</button></div><label class="knob two"><span>Speed</span><select data-c="speed" aria-label="Speed">${SPEEDS.map(s => `<option value="${s}"${s === 1 ? ' selected' : ''}>${s}x</option>`).join('')}</select></label><div class="chips">${chip('data-c="skip"', 'Skip stoppages', on('skip', 1))}${chip('data-c="sound"', 'Sounds')}</div><p class="time"></p>`)}
    ${win('events', 'Event list', `<div class="list" data-list></div>`)}
    ${shots.length ? win('shots', 'Shot chart', chart(), 1) : ''}
    ${padRows ? win('pads', 'Boost pickups', `<table><thead><tr><th></th><th>Big</th><th>Small</th><th>Stolen</th></tr></thead><tbody>${padRows}</tbody></table><p>Whole match. Stolen is boost taken on the other team's side.</p>`) : ''}
    ${kicks ? win('kicks', 'Kickoffs', `<div class="list">${kicks}</div>`) : ''}
    ${lines.length ? win('player', 'Player stats', `<select data-pick-player aria-label="Player">${cars.map((c, i) => `<option value="${esc(c.p.id)}"${i === Math.max(0, mine) ? ' selected' : ''}>${esc(c.p.name)}</option>`).join('')}</select><div class="pairs"></div>`) + win('team', 'Team stats', `<div class="tl2 head"><b>Blue</b><span></span><b>Orange</b></div>${team()}`) : ''}
    <div role="navigation" class="vmenu" id="vmenu" aria-label="3D replay menu" hidden>
      
      <h3>Sizes</h3><div class="sizes">${slider('uisize', 'Menus', 60, 200, 5, ui, `${ui}%`)}${slider('bsize', 'Ball', 50, 200, 5, kept.ball || 100, `${kept.ball || 100}%`)}${slider('tsize', 'Name tags', 50, 300, 10, kept.tags || 100, `${kept.tags || 100}%`)}${slider('msize', 'Map', 90, 480, 2, 132, '')}${slider('len', 'Trails', 1, 10, 1, 2, '2 s')}<div class="pick row"><button type="button" data-c="home">Put everything back</button></div></div>
      ${inline ? `<h3>Windows</h3><div class="mlist">${W.map(([k, t]) => `<button data-open="${k}" aria-pressed="false">${t}</button>`).join('')}</div>` : ''}
      ${inline ? '' : `<h3>Timeline markers</h3><div class="chips">${K.filter(m => !m.slip).map(m => chip(`data-mark="${m.key}"`, m.name, on(`m_${m.key}`, m.on), m.list.length)).join('')}</div>
      ${K.some(m => m.slip) ? `<h3>Mistakes on the timeline</h3><div class="chips">${K.filter(m => m.slip).map(m => chip(`data-mark="${m.key}"`, m.name, on(`m_${m.key}`), m.list.length)).join('')}</div>` : ''}
      <h3>Timeline views</h3><div class="chips">${V.map(v => chip(`data-view="${v.key}"`, v.name, on(`v_${v.key}`, v.on))).join('')}</div>`}
      <h3>In the picture</h3><div class="chips">${[['names', 'Name tags', 1], ['boost', 'Boost in name tags', 1], ['plates', 'Players on top', kept.plates ?? 1], ...(fr.threat?.t.length ? [['chance', 'Threat meter', 1]] : []), ['map', 'Map', kept.map ?? 0], ['btrail', 'Ball trail', 1], ['path', 'Ball path ahead', 1], ['super', 'Supersonic trails', 1], ['ctrail', 'Car trails'], ['rings', 'Touch rings', 1], ['lines', 'Field thirds'], ['pads', 'Boost pads', 1], ['dust', 'Floating specks', 1], ['fine', 'High quality', 1]].map(([k, t, d]) => chip(`data-c="${k}"`, t, on(k, d))).join('')}</div>
    </div>
    ${inline ? '' : `<div class="vtop" role="toolbar" aria-label="Windows">${W.map(([k, t]) => `<button data-open="${k}" aria-pressed="false" title="${t}">${icon(ICONS[k])}<span>${SHORT[k] || t}</span></button>`).join('')}<div class="acts" data-actions></div></div>`}
    <button class="burger" data-c="menu" aria-label="Menu" title="Menu" aria-expanded="false" aria-controls="vmenu"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" fill="none" stroke="currentColor" stroke-width="2.200" stroke-linecap="round"/></svg></button>`);

  const pick = s => box.querySelector(s), menu = pick('.vmenu'), burger = pick('.burger'), lane = pick('.marks'), under = pick('.strips'), wins = { camera: pick('.campanel') };
  box.querySelectorAll('[data-win]').forEach(w => { wins[w.dataset.win] = w; }); Object.entries(wins).forEach(([k, w]) => { w.dataset.win = k; });
  const shown = k => box.querySelector(`[data-mark="${k}"]`)?.checked;
  const paint = () => {
    if (lane) lane.innerHTML = K.filter(m => shown(m.key)).sort((a, b) => b.list.length - a.list.length).map(m => m.list.map(e => `<b class="m-${m.key}" style="left:${(100 * e.t / end).toFixed(2)}%" data-t="${e.t}" data-tip="${esc(e.tip)}">${shape(m.icon, e.team)}</b>`).join('')).join('');
    const all = K.filter(m => inline ? m.on : shown(m.key)).flatMap(m => m.list.map(e => [e, m])).sort((a, b) => a[0].t - b[0].t); pick('[data-list]').innerHTML = all.length ? all.map(([e, m]) => jump(e, m)).join('') : '<p>Turn on some timeline markers in the menu to list them here.</p>';
  };
  const strips = () => { if (under) under.innerHTML = V.filter(v => pick(`[data-view="${v.key}"]`).checked).map(v => `<div data-name="${v.name}">${v.svg()}</div>`).join(''); };
  let top = 10; const front = w => { if (+w.style.zIndex !== top) w.style.zIndex = ++top; }; // whatever was opened or touched last is in front
  for (const w of [menu, ...Object.values(wins)]) w.addEventListener('pointerdown', () => front(w), true);
  const open = (k, want) => { const w = wins[k], now = want ?? w.hidden; w.hidden = !now; pick(`[data-open="${k}"]`)?.setAttribute('aria-pressed', now); if (now) { if (k === 'player') who(); front(w); o.opened(k, w); } if (k === 'camera') box.dispatchEvent(new CustomEvent('campanel', { detail: now })); };
  const who = () => { pick('.pairs').innerHTML = player(pick('[data-pick-player]').value); };
  const flip = now => { menu.hidden = !now; burger.setAttribute('aria-expanded', now); box.classList.toggle('menuopen', now); if (now) front(menu); if (now) (menu.querySelector('button') || menu).focus({ preventScroll: true }); };
  burger.onclick = () => flip(menu.hidden); if (pick('[data-pick-player]')) pick('[data-pick-player]').onchange = who;
  box.addEventListener('click', e => {
    const b = e.target.closest('[data-open], [data-hide], [data-t], [data-meter]'); if (!b || b.closest('.reelcap')) return; e.stopPropagation();
    const keep = (k, v) => { (kept.wins ||= {})[k] = v ? 1 : 0; save(); };
    if (b.dataset.meter) camera(b.dataset.meter); else if (b.dataset.open) { open(b.dataset.open); keep(b.dataset.open, !wins[b.dataset.open].hidden); } else if (b.dataset.hide) { open(b.dataset.hide, false); keep(b.dataset.hide, false); } else if (b.dataset.t && !inline) { seek(Math.max(0, +b.dataset.t - (b.closest('.strips') ? 0 : 3)), !b.closest('.strips')); if (b.dataset.who && b.closest('.list')) camera(String(cars.findIndex(c => c.p.id === b.dataset.who))); }
  });
  box.addEventListener('change', e => {
    const d = e.target.dataset, key = d.mark ? `m_${d.mark}` : d.view ? `v_${d.view}` : e.target.type === 'checkbox' && d.c && d.c !== 'sound' ? d.c : null; if (!key) return;
    (kept.on ||= {})[key] = e.target.checked ? 1 : 0; save(); if (d.mark) paint(); if (d.view) strips();
  });
  const sizes = v => { kept.ui = v; pick('[data-c=uisizev]').textContent = `${v}%`; };
  { const s = pick('[data-c=uisize]'); s.oninput = () => sizes(+s.value); s.onchange = () => { sizes(+s.value); save(); o.resize(); }; } // the size changes on letting go, or the slider would move away from the mouse
  paint(); strips();

  const gauges = [...box.querySelectorAll('[data-meter]')].map(b => [+b.dataset.meter, b, b.querySelector('b')]), cells = [...box.querySelectorAll('[data-row]')].map(tr => [cars[+tr.dataset.row], [...tr.children].slice(1)]), KINDS = ['goal', 'assist', 'save', 'shot'];
  const text = (el, v) => { if (el.textContent !== v) el.textContent = v; };
  return {
    /** The open window that was touched longest ago, other than this one and the boost meters. */
    oldest: w => Object.entries(wins).filter(([k, x]) => x !== w && !x.hidden && k !== 'meters').sort((a, b) => (+a[1].style.zIndex || 0) - (+b[1].style.zIndex || 0))[0]?.[0],
    wins, open, get shown() { return !menu.hidden; }, flip,
    /** Called with every picture. boosts: each car's boost, or null while it's demoed. */
    tick(time, boosts) { if (wins.meters && !wins.meters.hidden) for (const [n, b, t] of gauges) { const v = boosts[n], s = v == null ? 'Demoed' : String(v); if (t.textContent !== s) { t.textContent = s; b.style.setProperty('--b', `${v || 0}%`); b.classList.toggle('low', v != null && v < 12); } }
      if (!wins.score.hidden) for (const [c, td] of cells) { KINDS.forEach((k, n) => text(td[n], String(r.events.filter(e => e.k === k && e.p === c.p.id && e.rt <= time).length))); const b = boosts[cars.indexOf(c)]; text(td[4], b == null ? 'Demoed' : String(b)); } },
  };
}
