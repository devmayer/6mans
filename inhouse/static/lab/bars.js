// Side-by-side bars for a match: every player, or both teams, for boost, positioning and movement.
import { esc, clock, STATS, HELP, fmt, mean } from './util.js';

// Only share-of-time stats are saved, so the seconds come from the tracked time.
const SECS = ['pct_zero_boost', 'pct_full_boost', 'pct_b0_25', 'pct_b25_50', 'pct_b50_75', 'pct_b75_100', 'pct_def_third', 'pct_neu_third', 'pct_off_third', 'pct_def_half', 'pct_off_half', 'pct_behind_ball', 'pct_ahead_ball', 'pct_slow', 'pct_boost_speed', 'pct_supersonic', 'pct_ground', 'pct_low_air', 'pct_high_air', 'pct_wall', 'pct_air'];
const LONGEST = ['longest_first_man'], ADD = ['bpm', 'bcpm', 'time', 'boost_used', 'boost_big', 'boost_small'];
const num = (k, v) => STATS[k] ? fmt(k, v) : Math.round(v).toLocaleString();
export const cell = (k, s) => s[k] == null ? '-' : SECS.includes(k) && s.time ? `${clock(s[k] * s.time / 100)} <small>${Math.round(s[k])}%</small>` : num(k, s[k]);

/** Both teams as if each were one player: counts and times are added up, averages stay averages. */
export function teams(ps) {
  return [0, 1].filter(t => ps.some(p => p.team === t)).map(t => {
    const own = ps.filter(p => p.team === t), s = {};
    for (const k of Object.keys(own[0].s)) { const v = own.map(p => p.s[k]).filter(x => typeof x === 'number'); s[k] = !v.length ? null : LONGEST.includes(k) ? Math.max(...v) : ADD.includes(k) || STATS[k]?.[3] ? v.reduce((a, b) => a + b, 0) : mean(v); }
    if (s.shots) s.shooting_pct = 100 * s.goals / s.shots;
    return { id: `team${t}`, name: t ? 'Orange' : 'Blue', team: t, s };
  });
}
const shade = ps => { const n = [0, 0]; return ps.map(p => `c${p.team}${Math.min(3, n[p.team]++)}`); };
export const legend = (ps, me) => { const c = shade(ps); return `<div class="legend pwho">${ps.map((p, i) => `<button data-pick="${i}" aria-pressed="false"><i class="${c[i]}"></i>${p.id === me ? 'You' : esc(p.name)}</button>`).join('')}</div>`; };

/** The bars without a card. Everything shares a scale, so only put stats with the same unit together. */
export function columns(ps, keys, me) {
  const c = shade(ps), val = (p, k) => SECS.includes(k) ? (p.s[k] || 0) * (p.s.time || 0) / 100 : p.s[k] || 0;
  const top = Math.max(...keys.flatMap(([k]) => ps.map(p => val(p, k)))) || 1;
  const text = (p, k) => p.s[k] == null ? '-' : SECS.includes(k) ? `${Math.round(val(p, k))}s` : num(k, p.s[k]).replace(/ (km\/h|km|m)$/, '');
  return `<div class="sb">${keys.map(([k, label]) => `<div class="sbg" style="--n:${ps.length}"><div class="sbc">${ps.map((p, i) => `<div data-bar="${i}" data-tip="${p.id === me ? 'You' : esc(p.name)}\n${esc(label)}: ${cell(k, p.s).replace(/<small>(.*)<\/small>/, '($1)')}"><b>${text(p, k)}</b><i class="${c[i]}" style="height:${(100 * val(p, k) / top).toFixed(1)}%"></i></div>`).join('')}</div><span>${label}</span></div>`).join('')}</div>`;
}
/** What was open stays open when you switch between players and teams. */
const opened = new Set();
/** One line per player: name, bar, number. parts stack inside the bar, and "of" draws one number inside another. */
function lines(ps, { keys, of, top }, me) {
  const c = shade(ps), val = (p, k) => p.s[k] || 0, sum = p => keys.reduce((a, [k]) => a + val(p, k), 0), most = top || Math.max(...ps.map(sum)) || 1, many = keys.length > 1;
  return `<div class="sln">${ps.map((p, i) => {
    const who = p.id === me ? 'You' : esc(p.name), full = sum(p), said = keys.map(([k, l]) => `${l ? `${esc(l)}: ` : ''}${cell(k, p.s).replace(/<small>(.*)<\/small>/, '($1)')}`).join('\n') + (of ? `\n${esc(of[1])}: ${cell(of[0], p.s)}` : '');
    const inside = keys.map(([k, l], n) => { const w = full ? 100 * val(p, k) / full : 0; return w ? `<i class="${c[i]}" style="flex:${w.toFixed(2)};--k:${n}">${many && w * full / most > 16 ? `<em>${SECS.includes(k) ? `${Math.round(val(p, k))}%` : num(k, val(p, k))}</em>` : ''}${of && val(p, k) ? `<u style="width:${Math.min(100, 100 * val(p, of[0]) / val(p, k)).toFixed(1)}%"></u>` : ''}</i>` : ''; }).join('');
    const right = many && SECS.includes(keys[0][0]) ? '' : many ? num(keys[0][0], full) : cell(keys[0][0], p.s);
    return `<div data-bar="${i}" style="--i:${i}" data-tip="${who}\n${said}"><span>${who}</span><div class="slt"><div style="width:${Math.min(100, 100 * full / most).toFixed(1)}%">${inside}</div></div><b>${right}${of ? ` <small>${num(of[0], val(p, of[0]))} ${esc(of[1]).toLowerCase()}</small>` : ''}</b></div>`;
  }).join('')}</div>${many ? `<div class="slk">${keys.map(([, l], n) => `<span><i style="--k:${n}"></i>${l}</span>`).join('')}</div>` : ''}`;
}
/** A stat with the ones that explain it folded inside. Press it to open. */
export function stack({ id, title, note, parts = [], ...main }, ps, me) {
  const has = ks => ks.filter(([k]) => ps.some(p => p.s[k] != null)), head = has(main.keys); if (!head.length) return '';
  const known = parts.map(x => ({ ...x, keys: has(x.keys) })).filter(x => x.keys.length), none = known.filter(x => x.keys.every(([k]) => ps.every(p => !p.s[k]))), inner = known.filter(x => !none.includes(x)), on = opened.has(id);
  const name = `<h3>${title}</h3>`, body = `${lines(ps, { ...main, keys: head }, me)}${note ? `<p class="muted">${note}</p>` : ''}${none.length ? `<p class="muted">None this match: ${none.map(x => x.title.toLowerCase()).join(', ')}.</p>` : ''}`;
  if (!inner.length) return `<div class="card nest"><div class="nh">${name}</div>${body}</div>`;
  return `<div class="card nest${on ? ' open' : ''}" data-nest="${id}"><button class="nh" aria-expanded="${on}" aria-controls="n-${id}">${name}<span>${inner.length} inside</span><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button>${body}
    <div class="nb" id="n-${id}"${on ? '' : ' inert'}><div><div class="ng">${inner.map(x => `<section><h4>${x.title}</h4>${lines(ps, x, me)}${x.note ? `<p class="muted">${x.note}</p>` : ''}</section>`).join('')}</div></div></div></div>`;
}
/** Opens or folds the card that was pressed. */
export function nest(e) {
  const b = e.target.closest?.('.nest > button.nh'); if (!b) return;
  const card = b.parentElement, on = card.classList.toggle('open'); b.setAttribute('aria-expanded', on); card.querySelector('.nb').inert = !on; opened[on ? 'add' : 'delete'](card.dataset.nest);
}

/** Share of time in each third and half, laid out the way the map below it is: Blue's goal on the left. */
export function zones(p) {
  const row = ks => `<div>${(p.team ? [...ks].reverse() : ks).map(k => `<span data-tip="${STATS[k][0]}: ${cell(k, p.s).replace(/<small>(.*)<\/small>/, '($1)')}"><i class="t${p.team}" style="height:${p.s[k] || 0}%"></i><b>${(p.s[k] || 0).toFixed(1)}%</b></span>`).join('')}</div>`;
  return p.s.pct_def_third == null ? '' : `<div class="zshare">${row(['pct_def_third', 'pct_neu_third', 'pct_off_third'])}${row(['pct_def_half', 'pct_off_half'])}</div>`;
}
/** Blue's players on the left, Orange's on the right. */
export const sides = (ps, card) => `<div class="sides">${[0, 1].map(t => `<div>${ps.map((p, i) => p.team === t ? card(p, i) : '').join('')}</div>`).join('')}</div>`;

const TOPICS = { Attack: ['shots', 'shooting_pct', 'assists', 'o_centers', 'o_aerial_hits'], Defence: ['saves', 'o_epic_saves', 'o_clears', 'demos'], Ball: ['held', 'on_ball', 'touches'], Boost: ['bpm', 'boost_collected', 'boost_stolen', 'big_pads', 'small_pads'], Speed: ['avg_speed', 'pct_supersonic', 'distance'] };
/** Blue and Orange stat by stat, for the Team against team graph. */
export function versus(ps, r) {
  const [a, b] = teams(ps); if (!a || !b) return [];
  const row = (topic, name, x, y, say, help = '') => ({ topic, name, a: x, b: y, sayA: say(x), sayB: say(y), help }), pc = v => `${Math.round(v)}%`, rows = Object.entries(TOPICS).flatMap(([topic, ks]) => ks.filter(k => a.s[k] || b.s[k]).map(k => row(topic, k === 'boost_collected' ? 'Boost collected' : k === 'held' ? 'Possession' : STATS[k][0], a.s[k] || 0, b.s[k] || 0, v => fmt(k, v), HELP[k])));
  const more = [['Clear control', r.possession?.team_zero, r.possession?.team_one, 'Only this team near the ball.'], ['Ball in their half', r.ball_half?.team_one_side, r.ball_half?.team_zero_side, 'How long the ball was in the other team\'s half.']].filter(x => x[1] || x[2]).map(([n, x, y, h]) => row('Ball', n, x || 0, y || 0, pc, h));
  const at = rows.findLastIndex(x => x.topic === 'Ball') + 1; rows.splice(at || rows.length, 0, ...more); return rows;
}
