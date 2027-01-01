// Kickoffs: who came out with the ball, where it went, how fast and how high, and how quickly you got there.
import { esc, clock, mean, won } from './util.js';
import { field, outline, viewBox } from './replay.js';
import { at, goalLines } from './shots.js';

const SPOT = { diagonal: 'Corner', center_offset: 'Beside the middle', center: 'Straight back', unknown: 'Not clear' }, HOW = { speed_flip: 'Speed flip', boost_into_ball: 'Boosted straight in', diagonal_flip: 'Diagonal flip', fake_go_for_boost: 'Fake, went for boost', unknown: 'Not clear' };
const label = (m, k) => m[k] || (k ? String(k).replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()) : 'Not clear'), plural = n => `${n} kickoff${n === 1 ? '' : 's'}`;
const RESULT = [['won', 'Won', 'var(--good)'], ['even', 'Even', 'var(--ink2)'], ['lost', 'Lost', 'var(--orange)']], FEW = 8, ink = r => RESULT.find(x => x[0] === r)[2], word = r => RESULT.find(x => x[0] === r)[1];
/** The ball's speed over the first third of a second after the touch, and its highest point. Games read before heights were kept have none. */
const flight = p => ({ speed: p.length > 1 ? Math.hypot(...p[1].map((v, i) => v - p[0][i])) / .33 : null, top: p[0]?.length > 2 ? Math.max(...p.map(q => q[2])) : null });
const rows = gs => gs.flatMap(g => (g.kicks || []).map(k => ({ g, t: k[0], mine: !!k[1], spot: String(k[2] || 'unknown'), res: k[3] === 1 ? 'won' : k[3] === 0 ? 'lost' : 'even', goal: k[4], how: String(k[5] || 'unknown'), sec: k[6], hit: !!k[7], them: k[8], first: k[9], path: k[10] || [], ...flight(k[10] || []) })));
const share = (l, r) => l.length ? Math.round(100 * l.filter(k => k.res === r).length / l.length) : 0;
const FACTS = [['speed', 'Ball speed', v => `${Math.round(v * .036)} km/h`, 'How fast the ball left the kickoff'], ['top', 'Height', v => `${Math.max(0, (v - 93) / 100).toFixed(1)} m`, 'The highest the ball got in the next four seconds'], ['sec', 'To the ball', v => `${v.toFixed(2)} s`, 'How long your car took to reach it']];
const facts = (l, title) => `<b>${title}</b><dl>${FACTS.map(([k, name, say]) => { const v = l.map(x => x[k]).filter(x => x != null); return v.length ? `<div><dt>${name}</dt><dd>${say(mean(v))}</dd></div>` : ''; }).join('')}</dl>`;

/** box: where to draw. gs: the games shown. all: every game, for "usually". */
export function kickoffs(box, gs, all) {
  const now = rows(gs), ever = rows(all); if (!now.length) { box.innerHTML = ''; return; }
  const solo = gs.every(g => g.size === 1); let role = 'took', only = '';
  const draw = () => {
    const mine = l => l.filter(k => solo || k.mine === (role === 'took')), list = mine(now), usual = mine(ever), [f, v] = only.split(':'), shown = list.filter(k => !f || String(k[f]) === v).map((k, i) => ({ ...k, n: i + 1 })), me = solo || role === 'took';
    const bar = (name, l, u, key) => `<button class="kick${only === key ? ' on' : ''}" data-only="${esc(key)}" data-tip="${RESULT.map(([r, n]) => `${l.filter(k => k.res === r).length} ${n.toLowerCase()}`).join(', ')}\nClick to show only these"><span>${name}<small>${plural(l.length)}</small></span><i class="stack">${RESULT.map(([r, , c]) => { const n = l.filter(k => k.res === r).length; return n ? `<i style="flex:${n};background:${c}"></i>` : ''; }).join('')}</i><b class="${l.length < FEW ? 'few' : ''}">${share(l, 'won')}%</b><small>${u.length >= FEW ? `usually ${share(u, 'won')}%` : ''}</small></button>`;
    const by = key => { const m = {}; list.forEach(k => (m[k[key]] ||= []).push(k)); return Object.entries(m).sort((a, b) => b[1].length - a[1].length).map(([k, l]) => bar(label(key === 'spot' ? SPOT : HOW, k), l, usual.filter(x => x[key] === k), `${key}:${k}`)).join(''); };
    const us = list.filter(k => k.goal === 1).length, them = list.filter(k => k.goal === 0).length, firsts = list.filter(k => k.first === 1), wasted = firsts.filter(k => k.res === 'lost'), missed = list.filter(k => !k.hit).length;
    const timed = list.filter(k => k.sec && k.them), gap = timed.length ? mean(timed.map(k => k.sec - k.them)) : 0, stat = (n, t, key) => `<button class="kstat${key && only === key ? ' on' : ''}" ${key ? `data-only="${key}" data-tip="Click to show only these"` : 'disabled'}><b>${n}</b>${t}</button>`;
    const stats = [stat(`${share(list, 'won')}%`, usual.length >= FEW ? `won, usually ${share(usual, 'won')}%` : 'won'), stat(us, 'you scored within 10 s', us ? 'goal:1' : ''), stat(them, 'they scored within 10 s', them ? 'goal:0' : ''), stat(`${wasted.length} of ${firsts.length}`, 'touched first, still lost it'),
      me && timed.length ? stat(Math.abs(gap) < .015 ? 'Level' : `${Math.abs(gap).toFixed(2)} s`, Math.abs(gap) < .015 ? 'reaching the ball' : gap > 0 ? 'later to the ball than them' : 'sooner to the ball than them') : '', missed && me ? stat(missed, 'missed the ball', 'hit:false') : ''].join('');
    box.innerHTML = `<div class="card"><div class="dh"><h3>Kickoffs</h3>${solo ? '' : `<div class="seg"><button data-role="took"${role === 'took' ? ' class="on"' : ''}>You went for it</button><button data-role="back"${role === 'took' ? '' : ' class="on"'}>Teammate went</button></div>`}</div>
      <p class="muted">Won means your team came out with the ball, not just that you touched it first.</p>
      ${list.length ? `<div class="kstats">${stats}</div>${f ? `<p class="konly">Showing ${plural(shown.length)}: ${f === 'goal' ? v === '1' ? 'you scored from it' : 'they scored from it' : f === 'hit' ? 'missed the ball' : label(f === 'spot' ? SPOT : HOW, v).toLowerCase()} <button data-only="">Show all</button></p>` : ''}${lab(shown, me)}
      <div class="kby"><div><h3 class="kh">By starting spot</h3>${by('spot')}</div>${me ? `<div><h3 class="kh">By how you drove</h3>${by('how')}</div>` : ''}</div>${list.length < FEW * 3 ? `<p class="muted">Faded numbers come from fewer than ${FEW} kickoffs, so don't read much into them.</p>` : ''}` : '<p class="muted">None in these games.</p>'}</div>`;
  };
  box.onclick = e => {
    const p = e.target.closest('[data-only]'), r = e.target.closest('[data-role]');
    if (p) { only = only === p.dataset.only ? '' : p.dataset.only; draw(); } else if (r) { role = r.dataset.role; only = ''; draw(); }
  };
  draw();
}

/** The map and table. shots.js does the picking out and switching off, so the class names are the same as there. */
function lab(list, me) {
  const fd = field(false), cols = FACTS.filter(([k]) => (k !== 'sec' || me) && list.some(x => x[k] != null)), flew = list.filter(k => k.path.length > 2), tall = flew.filter(k => k.top != null), avg = facts(me ? list : list.map(k => ({ ...k, sec: null })), 'Average');
  const end = k => k.goal === 1 ? 'you scored from it' : k.goal === 0 ? 'they scored from it' : '', tip = k => esc(`${k.n}. ${label(SPOT, k.spot)}, ${word(k.res).toLowerCase()}${end(k) ? `, ${end(k)}` : ''}\n${cols.filter(([c]) => k[c] != null).map(([c, name, say]) => `${name}: ${say(k[c])}`).join('\n')}`);
  const mark = (k, pts, r) => { const d = `M${pts.map(p => p.join(' ')).join('L')}`, e = pts.at(-1); return `<g class="sm kline" data-n="${k.n}" data-g="${k.res}" data-tip="${tip(k)}" style="--c:${ink(k.res)}"><path class="hit" d="${d}"/><path class="way" pathLength="1" d="${d}"/><circle class="tipend" cx="${e[0]}" cy="${e[1]}" r="${k.goal == null ? r : r * 1.7}"/></g>`; };
  const lift = z => Math.round(2100 - Math.min(2044, Math.max(93, z))), count = r => list.filter(k => k.res === r).length, W = 2 * fd.y;
  const row = k => `<tr data-n="${k.n}" data-g="${k.res}" data-facts="${esc(facts([me ? k : { ...k, sec: null }], `Kickoff ${k.n}: ${word(k.res).toLowerCase()}${end(k) ? `, ${end(k)}` : ''}`))}"><td data-v="${k.n}"><button class="num" aria-pressed="false" aria-label="Pick out kickoff ${k.n}">${k.n}</button></td><td class="l" data-v="${k.g.epoch + k.t}">${at(k.t, new Date(k.g.epoch * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }))}</td><td class="l">${label(SPOT, k.spot)}</td><td class="l"><span class="res" style="--c:${ink(k.res)}"><i></i>${word(k.res)}${k.goal == null ? '' : k.goal ? ', goal' : ', conceded'}</span></td>${cols.map(([c, , say]) => `<td data-v="${k[c] ?? -1}">${k[c] == null ? '' : say(k[c])}</td>`).join('')}<td><a class="btn" href="#/replay/${esc(k.g.id)}/${k.t}">Watch</a></td></tr>`;
  return `<div class="shotlab kicklab"><div class="labbar"><div class="lay">${RESULT.filter(([r]) => count(r)).map(([r, n, c]) => `<button class="tog" data-grp="${r}" aria-pressed="true" style="--c:${c}"><i></i>${n} <b>${count(r)}</b></button>`).join('')}</div>${tall.length ? '<div class="seg"><button class="on" data-side="top" aria-pressed="true">From above</button><button data-side="low" aria-pressed="false">From the side</button></div>' : ''}</div>
    <div class="cols2"><div class="labmap"><svg class="shots" viewBox="${viewBox(fd)}" role="img" aria-label="Where the ball went after each kickoff. The table lists each one."><g class="faint">${outline(fd)}</g>${goalLines(fd)}${flew.map(k => mark(k, k.path.map(p => [p[1], -p[0]]), 110)).join('')}</svg>
    ${tall.length ? `<svg class="high" hidden viewBox="${-fd.y - 200} 0 ${W + 400} 2180" role="img" aria-label="How high the ball went after each kickoff. Your goal is on the left."><path class="ground" d="M${-fd.y} 2100H${fd.y}"/>${[500, 1000, 1500].map(v => `<path class="rule" d="M${-fd.y} ${2100 - v}H${fd.y}"/><text x="${-fd.y + 20}" y="${2100 - v - 30}">${v / 100} m</text>`).join('')}<path class="net" d="M${-fd.y} 2100V${2100 - 642}"/><path class="net" d="M${fd.y} 2100V${2100 - 642}"/>${tall.map(k => mark(k, k.path.map(p => [p[1], lift(p[2])]), 60)).join('')}</svg>` : ''}
    <div class="facts" data-avg="${esc(avg)}" aria-live="polite">${avg}</div><p class="muted">The four seconds after the first touch. You attack to the right. Big dots led to a goal. Pick a kickoff for its numbers.</p></div>
    <div class="scroll shotrows"><table><thead><tr><th>#</th><th class="l">When</th><th class="l">Start</th><th class="l">Result</th>${cols.map(([, name, , hint]) => `<th data-tip="${hint}">${name}</th>`).join('')}<th></th></tr></thead><tbody>${list.map(row).join('')}</tbody></table></div></div></div>`;
}
