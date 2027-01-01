// A map of shots with a table: every shot is a layer you can pick out, or switch off.
import { esc, clock } from './util.js';
import { outline, viewBox } from './replay.js';

const metres = v => `${Math.max(0, (v - 93) / 100).toFixed(1)} m`; // from the floor to the bottom of the ball
const RESULT = { goal: 'Goal', saved: 'Saved', missed: 'Missed' };
const FACTS = [['speed', 'Speed', v => `${Math.round(v * .036)} km/h`], ['z', 'Height', metres, 'How high the ball was when it was hit'], ['far', 'Distance', v => `${Math.round(v / 100)} m`, 'From the middle of the goal'], ['xg', 'Chance', v => `${Math.round(100 * v)}%`, 'How often shots like this one go in']];
const facts = (list, title) => `<b>${title}</b><dl>${FACTS.map(([k, name, say]) => { const v = list.map(s => s[k]).filter(x => x != null); return v.length ? `<div><dt>${name}</dt><dd>${say(v.reduce((a, x) => a + x, 0) / v.length)}</dd></div>` : ''; }).join('')}</dl>`;
/** shots: [{x, y, tx, ty, out, xg, speed, side, who, at, group, ring, go}]. groups: [[key, name]], the on/off buttons above the map. at: what the "When" column says. go: the attributes of the Watch link. */
export function shotLab(shots, f, { groups, extra = '', ends = '' } = {}) {
  groups ||= [['goal', 'Goals'], ['saved', 'Saved'], ['missed', 'Missed']];
  const way = s => s.side ? -1 : 1; // blue, or your team, attacks to the right
  const list = shots.map((s, i) => ({ ...s, n: i + 1, group: s.group || s.out, far: Math.hypot(s.x, f.y - s.y * way(s)) })), order = { missed: 0, saved: 1, goal: 2 }, sorted = [...list].sort((a, b) => order[a.out] - order[b.out]);
  const cols = FACTS.filter(([k]) => list.some(s => s[k] != null)), people = new Set(list.map(s => s.who)).size > 1, mixed = new Set(list.map(s => s.side)).size > 1 || list.some(s => s.ring);
  const cls = s => `sm t${s.side}line ${s.out}${s.ring ? ' ring' : ''}`, tip = s => esc(`${s.n}. ${s.who ? `${s.who}, ` : ''}${RESULT[s.out].toLowerCase()}\n${cols.filter(([k]) => s[k] != null).map(([k, name, say]) => `${name}: ${say(s[k])}`).join('\n')}`);
  // A ball with a tail behind it: the tail shows where it came from, and is longer for faster shots. Higher balls are bigger.
  const mark = s => {
    const z = Math.max(0, Math.min(1, ((s.z ?? 93) - 93) / 1700)), R = Math.round(85 + 65 * z), tail = Math.round(R + 140 + Math.min(1, s.speed / 3600) * 460), turn = s.tx == null ? null : Math.atan2(s.x - s.tx, s.ty - s.y) * 180 / Math.PI, x = Math.round(s.y), y = Math.round(-s.x);
    return `<g class="${cls(s)}" data-n="${s.n}" data-g="${s.group}" data-tip="${tip(s)}">${s.tx == null ? '' : `<path class="way" d="M${x} ${y}L${Math.round(s.ty)} ${Math.round(-s.tx)}"/><circle class="end" cx="${Math.round(s.ty)}" cy="${Math.round(-s.tx)}" r="60"/>`}<g class="pin" style="transform-origin:${x}px ${y}px">${turn == null ? '' : `<path class="tail" transform="translate(${x} ${y}) rotate(${turn.toFixed(1)})" d="M0 ${-R}L${-tail} 0L0 ${R}Z"/>`}<circle class="ball" cx="${x}" cy="${y}" r="${R}"/></g></g>`;
  };
  const tag = s => s.go.startsWith('href') ? 'a' : 'button', row = s => `<tr data-n="${s.n}" data-g="${s.group}" data-facts="${esc(facts([s], `Shot ${s.n}: ${RESULT[s.out].toLowerCase()}${people && s.who ? `, ${esc(s.who)}` : ''}`))}"><td data-v="${s.n}"><button class="num" aria-pressed="false" aria-label="Pick out shot ${s.n}">${s.n}</button></td>${people ? `<td class="l">${esc(s.who || '')}</td>` : ''}<td class="l">${s.at}</td><td class="l"><span class="res ${cls(s)}"><i></i>${RESULT[s.out]}${s.aerial ? ', aerial' : ''}</span></td>${cols.map(([k, , say]) => `<td data-v="${s[k] ?? -1}">${s[k] == null ? '' : k === 'xg' ? `<span class="pcbar"><i><u style="width:${Math.round(100 * s.xg)}%"></u></i>${say(s.xg)}</span>` : say(s[k])}</td>`).join('')}<td><${tag(s)} class="btn" ${s.go}>Watch</${tag(s)}></td></tr>`;
  // When every shot is at one end, only that half is shown, so the marks get twice the room.
  const box = viewBox(f).split(' ').map(Number), away = list.every(s => s.y > -300 && (s.ty ?? 0) > -300), home = list.every(s => s.y < 300 && (s.ty ?? 0) < 300);
  if (away || home) { box[2] = box[2] / 2 + 300; if (away) box[0] = -300; }
  // The side view: every shot flies to the right, whoever took it. The curve is worked out from speed and gravity.
  const tall = sorted.filter(s => s.z != null && s.tz != null && s.tx != null), far = Math.max(2600, ...tall.map(s => f.y - Math.abs(s.y))) + 350, lift = v => Math.round(2100 - Math.min(2044, Math.max(93, v)));
  const side = s => {
    const w = way(s), x0 = far - (f.y - s.y * w), x1 = Math.min(far + 120, far - (f.y - s.ty * w)), T = Math.hypot(s.tx - s.x, s.ty - s.y) / Math.max(700, s.speed), bow = Math.min(420, 325 * T * T);
    const d = `M${Array.from({ length: 13 }, (_, i) => { const k = i / 12; return `${Math.round(x0 + (x1 - x0) * k)} ${lift(s.z + (s.tz - s.z) * k + 4 * bow * k * (1 - k))}`; }).join('L')}`;
    return `<g class="${cls(s)}" data-n="${s.n}" data-g="${s.group}" data-tip="${tip(s)}"><path class="hit" d="${d}"/><path class="way" d="${d}"/><circle class="ball" cx="${Math.round(x0)}" cy="${lift(s.z)}" r="60"/></g>`;
  };
  const count = k => list.filter(s => s.group === k).length, avg = facts(list, 'Average');
  return `<div class="shotlab${mixed ? '' : ' byres'}"><div class="labbar"><div class="lay">${groups.filter(([k]) => count(k)).map(([k, t]) => `<button class="tog ${k}" data-grp="${k}" aria-pressed="true"><i></i>${t} <b>${count(k)}</b></button>`).join('')}</div>${tall.length ? `<div class="seg"><button class="on" data-side="top" aria-pressed="true">From above</button><button data-side="low" aria-pressed="false">From the side</button></div>` : ''}</div>
    <div class="cols2"><div class="labmap"><svg class="shots" viewBox="${box.join(' ')}" role="img" aria-label="Map of the shots. The table lists each one."><g class="faint">${outline(f)}</g>${ends}${sorted.map(mark).join('')}</svg>
    ${tall.length ? `<svg class="high" hidden viewBox="-60 0 ${Math.round(far + 1000)} 2180" role="img" aria-label="How high each shot was, flying right towards the goal"><path d="M-60 2100H${Math.round(far + 940)}" class="ground"/>${[500, 1000, 1500].map(v => `<path class="rule" d="M-60 ${2100 - v}H${Math.round(far + 940)}"/><text x="-50" y="${2100 - v - 24}">${v / 100} m</text>`).join('')}<path class="net" d="M${far} 2100V${2100 - 642}H${far + 880}V2100"/>${tall.map(side).join('')}</svg>` : ''}
    <div class="facts" data-avg="${esc(avg)}" aria-live="polite">${avg}</div><p class="muted">Each tail points back to where the ball came from. Bigger balls were higher. Pick a shot for its path and numbers.</p>${extra}</div>
    <div class="scroll shotrows"><table><thead><tr><th>Shot</th>${people ? '<th class="l">Who</th>' : ''}<th class="l">When</th><th class="l">Result</th>${cols.map(([, name, , hint]) => `<th${hint ? ` data-tip="${hint}"` : ''}>${name}</th>`).join('')}<th></th></tr></thead><tbody>${list.map(row).join('')}</tbody></table></div></div></div>`;
}
export const goalLines = f => `<path d="M${-f.y} ${-f.gw}V${f.gw}" stroke="var(--blue)" stroke-width="70"/><path d="M${f.y} ${-f.gw}V${f.gw}" stroke="var(--orange)" stroke-width="70"/>`;
export const at = (rt, day = '') => `${day ? `${day}, ` : ''}${clock(rt)}`;

const both = (lab, n) => lab.querySelectorAll(`[data-n="${n}"]`);
function pick(lab, n) {
  const was = lab.dataset.pick, box0 = lab.querySelector('.facts'); lab.querySelectorAll('.picked').forEach(e => e.classList.remove('picked')); lab.querySelectorAll('.num[aria-pressed=true]').forEach(b => b.setAttribute('aria-pressed', false));
  if (!n || was === n) { delete lab.dataset.pick; box0.innerHTML = box0.dataset.avg; return; }
  lab.dataset.pick = n; both(lab, n).forEach(e => e.classList.add('picked'));
  const r = lab.querySelector(`tr[data-n="${n}"]`), box = r.closest('.scroll'); box0.innerHTML = r.dataset.facts; lab.querySelectorAll(`svg [data-n="${n}"]`).forEach(m => m.parentNode.append(m)); r.querySelector('.num').setAttribute('aria-pressed', true);
  const top = r.offsetTop - 40; if (top < box.scrollTop || top + r.offsetHeight + 40 > box.scrollTop + box.clientHeight) box.scrollTo({ top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}
document.addEventListener('click', e => {
  const lab = e.target.closest?.('.shotlab'); if (!lab || e.target.closest('.btn')) return;
  const g = e.target.closest('[data-grp]'), v = e.target.closest('[data-side]'), one = e.target.closest('[data-n]');
  if (g) { const on = g.getAttribute('aria-pressed') !== 'true'; g.setAttribute('aria-pressed', on); lab.querySelectorAll(`[data-g="${g.dataset.grp}"]`).forEach(x => x.toggleAttribute('hidden', !on)); if (!on && lab.querySelector('tr.picked[hidden]')) pick(lab); }
  else if (v) { lab.querySelectorAll('[data-side]').forEach(b => { b.classList.toggle('on', b === v); b.setAttribute('aria-pressed', b === v); }); lab.querySelector('svg.shots').toggleAttribute('hidden', v.dataset.side === 'low'); lab.querySelector('svg.high').toggleAttribute('hidden', v.dataset.side !== 'low'); }
  else if (one) pick(lab, one.dataset.n);
  else if (e.target.closest('svg')) pick(lab);
});
document.addEventListener('pointerover', e => { const lab = e.target.closest?.('.shotlab'); document.querySelectorAll('.shotlab .hov').forEach(x => x.classList.remove('hov')); const one = lab && e.target.closest('[data-n]'); if (one) both(lab, one.dataset.n).forEach(x => x.classList.add('hov')); });
