// The "Under pressure" tab: what decides your games, as plain sentences and charts you can click through to the matches.
import { won, STATS, WINS, has, per5, mean, sd, fmt } from './util.js';
import { view } from './view.js';
import { flow } from './swings.js';
import { sessions, twoRates, between } from './insights.js';

const CLEAR = 2.5, FEW = 10, ANSWER = 15;
const rec = gs => gs.reduce((r, g) => { const w = won(g); if (w != null) w ? r.w++ : r.l++; return r; }, { w: 0, l: 0 });
const size = r => r.w + r.l, rate = r => size(r) ? Math.round(100 * r.w / size(r)) : 0;
const games = k => `${k} game${k === 1 ? '' : 's'}`;
const without = (all, some) => { const ids = new Set(some.map(g => g.id)); return all.filter(g => !ids.has(g.id)); };

export function pressure(el, everything, shown, played) {
  const gs = shown.filter(g => won(g) != null), usual = rate(rec(gs)), list = l => [...l].map(played);
  const flows = new Map(gs.map(g => [g, flow(g)])), known = gs.filter(g => flows.get(g)), pick = f => known.filter(g => f(flows.get(g), g));
  const first = pick(f => f.first === true), second = pick(f => f.first === false), up = pick(f => f.fair && f.up >= 2), down = pick(f => f.fair && f.down >= 2);
  const close = gs.filter(g => Math.abs(g.score[0] - g.score[1]) === 1), ot = gs.filter(g => g.overtime), late = pick(f => f.fair && f.late != null), ff = gs.filter(g => g.forfeit);
  const SIT = [['You score first', 'The first goal of the game is yours.', first], ['They score first', 'The first goal of the game is theirs.', second], ['You get 2 goals ahead', 'At some point you led by two or more.', up], ['You fall 2 goals behind', 'At some point you trailed by two or more.', down],
    ['It ends one goal apart', 'You won or lost by a single goal.', close], ['It goes to overtime', 'Level when the clock ran out.', ot], ['The winning goal comes very late', 'Scored in the last 30 seconds.', late], ['Someone forfeits', 'One team gave up early.', ff]].filter(x => x[2].length);

  // Session position and the results just before, counted over every saved game but measured on the shown ones.
  const ids = new Set(gs.map(g => g.id)), spot = Array.from({ length: 4 }, () => []), after = Array.from({ length: 4 }, () => []);
  for (const ses of sessions(everything)) {
    let last = null, k = 0;
    ses.forEach((g, i) => { const w = won(g); if (w == null) return; if (ids.has(g.id)) { spot[Math.min(3, Math.floor(i / 3))].push(g); if (last != null) after[last ? 0 : Math.min(3, k)].push(g); } k = w === last ? k + 1 : 1; last = w; });
  }

  // Goals by minute, and who answers quickly.
  const mins = Array.from({ length: 6 }, () => ({ us: 0, them: 0, games: new Set() })); let ours = 0, theirs = 0, theyBack = 0, weBack = 0;
  for (const g of known) g.goals.forEach((x, i) => {
    const us = x[0] === g.team, m = mins[x[2] ? 5 : Math.max(0, Math.min(4, Math.floor((300 - x[1]) / 60)))], next = g.goals[i + 1];
    m[us ? 'us' : 'them']++; m.games.add(g); us ? ours++ : theirs++;
    if (next && next[0] !== x[0] && between(x, next) <= ANSWER) us ? theyBack++ : weBack++;
  });
  const reg = mins.slice(0, 5), best = reg.reduce((a, m, i) => m.us - m.them > reg[a].us - reg[a].them ? i : a, 0), worst = reg.reduce((a, m, i) => m.us - m.them < reg[a].us - reg[a].them ? i : a, 0);

  const early = spot[0], long = [...spot[2], ...spot[3]], zl = twoRates(rec(long), rec(early)), R = l => `${rate(rec(l))}%`;
  const fade = long.length < FEW || early.length < FEW ? '' : zl <= -CLEAR ? `Yes. You win ${R(early)} of the first three games, but only ${R(long)} from game 7 on. Think about stopping after six.` : `Not clearly. You win ${R(early)} of the first three games and ${R(long)} from game 7 on. That gap could still be luck.`;

  // Every game in order: your best run, your worst slide, and what was different in the fall.
  const form = [...gs].sort((a, b) => a.epoch - b.epoch);
  const SPAN = 15, stretch = way => { let top = null; for (let i = 0; i < form.length; i++) { let sum = 0; for (let j = i; j < Math.min(form.length, i + SPAN); j++) { sum += (won(form[j]) ? 1 : -1) * way; if (sum > (top?.sum ?? 0)) top = { from: i, to: j, sum }; } } return top && top.sum >= 4 ? { ...top, list: form.slice(top.from, top.to + 1) } : null; };
  const best10 = stretch(1), worst10 = stretch(-1);
  const changed = s => { const rest = form.filter(g => !s.list.includes(g)), val = (l, k) => l.filter(g => has(g.me, k)).map(g => per5(g.me, k));
    return WINS.map(k => { const a = val(s.list, k), b = val(rest, k); if (a.length < 5 || b.length < 5) return { t: 0 }; const se = Math.sqrt(sd(a) ** 2 / a.length + sd(b) ** 2 / b.length); return { k, a: mean(a), b: mean(b), t: se ? -(mean(a) - mean(b)) / se * STATS[k][2] : 0 }; }).filter(x => x.t >= CLEAR).sort((x, y) => y.t - x.t).slice(0, 2); };
  const day = g => new Date(g.epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }), run = (name, kind, s) => s && { name, kind, sub: `${day(s.list[0])} to ${day(s.list.at(-1))}`, games: list(s.list) }, diff = worst10 ? changed(worst10) : [], names = ['1st minute', '2nd', '3rd', '4th', 'Last', 'Overtime'], full = i => i ? i < 4 ? `${names[i]} minute` : 'last minute' : 'first minute';
  const note = !worst10 || worst10.list.length < 5 ? '' : diff.length ? `In that slide, ${diff.map(x => `${STATS[x.k][0].toLowerCase()} went from ${fmt(x.k, x.b, 1)} to ${fmt(x.k, x.a, 1)}`).join(', and ')}. Watch that first when you start losing.` : 'You played about the same in the slide as in your other games, so nothing you did stands out as the cause.';
  const goals = `${ours + theirs ? `Your best stretch is the ${full(best)}${worst !== best ? `, your weakest the ${full(worst)}` : ''}. ` : ''}${ours && theirs ? `They score back within ${ANSWER} seconds of ${Math.round(100 * theyBack / ours)}% of your goals. You do it after ${Math.round(100 * weBack / theirs)}% of theirs.` : ''}`;
  el.innerHTML = `<div id="press"></div><p class="muted">With fewer than ${FEW} games you see the count, not a percentage. A session ends after 30 minutes without a game.${gs.length > known.length ? ` ${games(gs.length - known.length)} with incomplete goal times ${gs.length - known.length === 1 ? 'is' : 'are'} left out of the goal graph.` : ''}</p>`;
  view(el.querySelector('#press'), 'pressure', { name: `${gs.length} ${gs[0]?.id}`, usual, note, goals, fade, sits: SIT.map(([name, sub, l]) => ({ name, sub, games: list(l) })), runs: [run('Best run', 'up', best10), run('Worst slide', 'down', worst10)].filter(Boolean),
    minutes: mins.map((x, i) => ({ name: names[i], us: x.us, them: x.them, games: list(x.games) })), spot: ['Games 1 to 3', 'Games 4 to 6', 'Games 7 to 9', 'Game 10 and on'].map((name, i) => ({ name, games: list(spot[i]) })), after: ['After a win', 'After 1 loss', 'After 2 losses', 'After 3 or more'].map((name, i) => ({ name, games: list(after[i]) })) }, 1100);
}
