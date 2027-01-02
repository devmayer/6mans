// Picking and switching off layers on the kickoff and boost route maps, and links to a moment.
import { esc, clock } from './util.js';
import { outline, viewBox } from './replay.js';

const metres = v => `${Math.max(0, (v - 93) / 100).toFixed(1)} m`; // from the floor to the bottom of the ball
const RESULT = { goal: 'Goal', saved: 'Saved', missed: 'Missed' };
const FACTS = [['speed', 'Speed', v => `${Math.round(v * .036)} km/h`], ['z', 'Height', metres, 'How high the ball was when it was hit'], ['far', 'Distance', v => `${Math.round(v / 100)} m`, 'From the middle of the goal'], ['xg', 'Chance', v => `${Math.round(100 * v)}%`, 'How often shots like this one go in']];
const facts = (list, title) => `<b>${title}</b><dl>${FACTS.map(([k, name, say]) => { const v = list.map(s => s[k]).filter(x => x != null); return v.length ? `<div><dt>${name}</dt><dd>${say(v.reduce((a, x) => a + x, 0) / v.length)}</dd></div>` : ''; }).join('')}</dl>`;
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
