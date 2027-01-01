// The "Under pressure" tab: what decides your games, as plain sentences and charts you can click through to the matches.
import { $, esc, won, when, lineChart, STATS, WINS, has, per5, mean, sd, fmt } from './util.js';
import { flow, swing } from './swings.js';
import { sessions, twoRates, between } from './insights.js';

const CLEAR = 2.5, FEW = 10, ANSWER = 15;
const rec = gs => gs.reduce((r, g) => { const w = won(g); if (w != null) w ? r.w++ : r.l++; return r; }, { w: 0, l: 0 });
const size = r => r.w + r.l, rate = r => size(r) ? Math.round(100 * r.w / size(r)) : 0;
const games = k => `${k} game${k === 1 ? '' : 's'}`;
const without = (all, some) => { const ids = new Set(some.map(g => g.id)); return all.filter(g => !ids.has(g.id)); };

export function pressure(el, everything, shown) {
  const gs = shown.filter(g => won(g) != null), usual = rate(rec(gs)), lists = [];
  const flows = new Map(gs.map(g => [g, flow(g)])), known = gs.filter(g => flows.get(g)), pick = f => known.filter(g => f(flows.get(g), g));
  const link = (title, list) => { lists.push([title, [...list].sort((a, b) => b.epoch - a.epoch)]); return lists.length - 1; };
  const tip = (list, extra = '') => `${extra}${rec(list).w} won, ${rec(list).l} lost\nClick to see these games`;
  // Clear means: further from your other games than luck usually explains.
  const verdict = list => { const z = twoRates(rec(list), rec(without(gs, list))), k = size(rec(list)); return k < FEW ? ['few', 'Too few games'] : Math.abs(z) < CLEAR ? ['', 'About your usual'] : z > 0 ? ['w', 'Much better than usual'] : ['l', 'Much worse than usual']; };

  const first = pick(f => f.first === true), second = pick(f => f.first === false), up = pick(f => f.fair && f.up >= 2), down = pick(f => f.fair && f.down >= 2);
  const close = gs.filter(g => Math.abs(g.score[0] - g.score[1]) === 1), ot = gs.filter(g => g.overtime), late = pick(f => f.fair && f.late != null), ff = gs.filter(g => g.forfeit);
  const SIT = [['You score first', 'The first goal of the game is yours.', first], ['They score first', 'The first goal of the game is theirs.', second], ['You get 2 goals ahead', 'At some point you led by two or more.', up], ['You fall 2 goals behind', 'At some point you trailed by two or more.', down],
    ['You come back', 'You won after trailing by three or more.', gs.filter(g => swing(g)?.kind === 'comeback')], ['You throw', 'You lost after leading by three or more.', gs.filter(g => swing(g)?.kind === 'throw')],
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
  const say = [];
  if (first.length >= FEW && second.length >= FEW) say.push(Math.abs(twoRates(rec(first), rec(second))) >= CLEAR ? ['The first goal matters a lot', `Score first and you win ${R(first)}. Let them score first and you win ${R(second)}.`] : ["The first goal doesn't decide your games", `You win ${R(first)} when you score first and ${R(second)} when they do.`]);
  if (up.length >= FEW && down.length >= FEW) say.push([rate(rec(up)) >= 80 ? 'You hold on to leads' : 'Leads slip away from you', `Two goals up, you win ${R(up)}. Two goals down, you still come back in ${R(down)}.`]);
  if (close.length >= FEW) { const [c] = verdict(close); say.push([c === 'w' ? "You're strong in close games" : c === 'l' ? 'Close games go against you' : 'Close games are no different for you', `You win ${R(close)} of one-goal games. Your usual is ${usual}%.`]); }
  if (long.length >= FEW && early.length >= FEW) say.push(zl <= -CLEAR ? ['You fade in long sessions', `You win ${R(early)} of the first three games, but only ${R(long)} from game 7 on. Think about stopping after six.`] : ['No clear fade in long sessions', `You win ${R(early)} of the first three games and ${R(long)} from game 7 on. That gap could still be luck.`]);

  // Every game in order: where the line climbs most, where it falls most, and what was different in the fall.
  const form = [...gs].sort((a, b) => a.epoch - b.epoch), line = []; form.reduce((a, g) => (line.push(a + (won(g) ? 1 : -1)), line.at(-1)), 0);
  const SPAN = 15, stretch = way => { let top = null; for (let i = 0; i < form.length; i++) { let sum = 0; for (let j = i; j < Math.min(form.length, i + SPAN); j++) { sum += (won(form[j]) ? 1 : -1) * way; if (sum > (top?.sum ?? 0)) top = { from: i, to: j, sum }; } } return top && top.sum >= 4 ? { ...top, list: form.slice(top.from, top.to + 1) } : null; };
  const best10 = stretch(1), worst10 = stretch(-1);
  const changed = s => { const rest = form.filter(g => !s.list.includes(g)), val = (l, k) => l.filter(g => has(g.me, k)).map(g => per5(g.me, k));
    return WINS.map(k => { const a = val(s.list, k), b = val(rest, k); if (a.length < 5 || b.length < 5) return { t: 0 }; const se = Math.sqrt(sd(a) ** 2 / a.length + sd(b) ** 2 / b.length); return { k, a: mean(a), b: mean(b), t: se ? -(mean(a) - mean(b)) / se * STATS[k][2] : 0 }; }).filter(x => x.t >= CLEAR).sort((x, y) => y.t - x.t).slice(0, 2); };
  const runs = () => { const last = form.slice(-10), r = rec(last), box = (cls, name, s) => { const q = rec(s.list); return `<button class="${cls}" data-list="${link(name, s.list)}"><small>${name}</small><b>${q.w} won, ${q.l} lost</b><small>${new Date(s.list[0].epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' })} to ${new Date(s.list.at(-1).epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' })}</small></button>`; };
    const diff = worst10 ? changed(worst10) : [];
    return `<div class="runs">${box('', `Your last ${last.length} games`, { list: last })}${best10 ? box('up', 'Best run', best10) : ''}${worst10 ? box('down', 'Worst slide', worst10) : ''}</div>
      ${worst10 ? `<p class="lead">${diff.length ? `What was different in that slide: ${diff.map(x => `${STATS[x.k][0].toLowerCase()} went from ${fmt(x.k, x.b, 1)} to ${fmt(x.k, x.a, 1)}`).join(', and ')}. Watch that first when you start losing.` : worst10.list.length < 5 ? '' : 'You played about the same in the slide as in your other games, so nothing you did stands out as the cause.'}</p>` : ''}`; };

  const sitRow = ([t, sub, list]) => { const r = rec(list), [c, word] = verdict(list); return `<button class="sit" data-list="${link(t, list)}" data-tip="${esc(tip(list, `${t}\n`))}"><span><b>${t}</b><small>${sub}</small></span><i class="track"><u class="${c}" style="width:${rate(r)}%"></u><em style="left:${usual}%"></em></i><b class="num">${rate(r)}%</b><span class="chip ${c}">${word}</span></button>`; };
  const col = (names, sets) => `<div class="cols" style="--u:${usual}">${sets.map((list, i) => { const r = rec(list), k = size(r); return `<button data-list="${link(names[i], list)}" ${k ? '' : 'disabled'} data-tip="${esc(tip(list, `${names[i]}: ${rate(r)}% won\n`))}" class="${k < FEW ? 'few' : ''}"><b>${k ? rate(r) + '%' : '-'}</b><i><u style="height:${rate(r)}%"></u></i><span>${names[i]}</span><small>${games(k)}</small></button>`; }).join('')}<em style="bottom:calc(46px + ${usual} * 1.4px)"><span>usual ${usual}%</span></em></div>`;
  const top = Math.max(1, ...mins.flatMap(m => [m.us, m.them])), names = ['1st minute', '2nd', '3rd', '4th', 'Last minute', 'Overtime'];

  el.innerHTML = `<div class="says">${say.map(([h, t]) => `<div class="card"><h3>${h}</h3><p>${t}</p></div>`).join('') || '<div class="card">Too few games here to say anything yet. Pick more games above.</div>'}</div>
    ${form.length > 1 ? `<div class="card" id="form"><h3>Runs and slides</h3><p class="muted">The line goes up one for each win and down one for each loss. Click a point to open that game.</p><div id="formline"></div>${runs()}<div class="behind"></div></div>` : ''}
    <p class="muted">Click any bar below to see the games behind it.</p>
    <div class="card"><h3>How often you win when...</h3><p class="muted">The thin line is your usual win rate, ${usual}%. Past it is better than usual.</p>${SIT.map(sitRow).join('')}<div class="behind"></div></div>
    <div class="card"><h3>When do the goals happen?</h3><p class="muted">Goals in each minute of the match, over ${games(known.length)}.</p><div class="legend"><span><i style="background:var(--blue)"></i>Your team</span><span><i style="background:var(--orange)"></i>Them</span></div>
      <div class="mins">${mins.map((m, i) => `<button data-list="${link(`Goals: ${names[i].toLowerCase()}`, [...m.games])}" ${m.us + m.them ? '' : 'disabled'} data-tip="${names[i]}\nYour team: ${m.us}\nThem: ${m.them}\nClick to see these games"><div><i style="height:${130 * m.us / top}px"></i><i class="o" style="height:${130 * m.them / top}px"></i></div><span>${names[i]}</span><small class="${m.us > m.them ? 'win' : m.us < m.them ? 'loss' : 'muted'}">${m.us === m.them ? 'even' : `${m.us > m.them ? '+' : '-'}${Math.abs(m.us - m.them)}`}</small></button>`).join('')}</div>
      <p class="lead">${ours + theirs ? `Your best stretch is the ${names[best].toLowerCase().replace(/^(2nd|3rd|4th)$/, '$1 minute')} (${reg[best].us} for, ${reg[best].them} against)${worst !== best ? `. Your weakest is the ${names[worst].toLowerCase().replace(/^(2nd|3rd|4th)$/, '$1 minute')} (${reg[worst].us} for, ${reg[worst].them} against)` : ''}. ` : ''}${ours && theirs ? `Right after a goal, watch out: they score back within ${ANSWER} seconds of ${Math.round(100 * theyBack / ours)}% of yours. You do it after ${Math.round(100 * weBack / theirs)}% of theirs.` : ''}</p><div class="behind"></div></div>
    <h2>Do you play worse after a while?</h2><div class="grid two"><div class="card"><h3>As a session goes on</h3><p class="muted">Your win rate early and late in a sitting.</p>${col(['Games 1-3', 'Games 4-6', 'Games 7-9', 'Game 10+'], spot)}<div class="behind"></div></div>
      <div class="card"><h3>Right after a win or a loss</h3><p class="muted">Your win rate in the next game.</p>${col(['After a win', 'After 1 loss', 'After 2 losses', 'After 3+'], after)}<div class="behind"></div></div></div>
    <p class="muted">Faded bars have fewer than ${FEW} games, so don't read much into them. A session ends after 30 minutes without a game. Only games you saved are counted${gs.length > known.length ? `, and ${games(gs.length - known.length)} with incomplete goal times ${gs.length - known.length === 1 ? 'is' : 'are'} left out of the goal charts` : ''}.</p>`;

  if (form.length > 1) {
    const only = s => line.map((v, i) => s && i >= s.from - 1 && i <= s.to ? v : null), n = form.length, day = i => new Date(form[i].epoch * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
    lineChart($('#formline', el), [{ name: 'Wins minus losses', color: 'var(--blue)', values: line }, { name: 'Best run', color: 'var(--good)', values: only(best10), quiet: true }, { name: 'Worst slide', color: 'var(--bad)', values: only(worst10), quiet: true }], {
      format: v => `${v > 0 ? '+' : ''}${Math.round(v)}`, pick: i => { location.hash = `#/replay/${form[i].id}/results`; }, xticks: n > 2 ? [0, Math.floor(n / 2), n - 1].map(i => [i, day(i)]) : [],
      labels: i => `${won(form[i]) ? 'Win' : 'Loss'} ${form[i].score[form[i].team]} - ${form[i].score[1 - form[i].team]}, ${when(form[i].epoch)}` });
  }
  el.onclick = e => {
    const b = e.target.closest('[data-list]'); if (!b) return;
    const card = b.closest('.card'), box = $('.behind', card), was = b.classList.contains('on'); card.querySelectorAll('.on').forEach(x => x.classList.remove('on'));
    if (was) { box.innerHTML = ''; return; }
    b.classList.add('on'); const [title, list] = lists[+b.dataset.list], draw = k => {
      box.innerHTML = `<h3>${esc(title)}: ${games(list.length)}</h3>${list.slice(0, k).map(g => `<a class="mini-match ${won(g) ? 'w' : 'l'}" href="#/replay/${esc(g.id)}"><b>${won(g) ? 'Win' : 'Loss'}</b><b>${g.score[g.team]} - ${g.score[1 - g.team]}</b><span>${esc(g.playlist)}</span><span>${when(g.epoch)}</span></a>`).join('')}${list.length > k ? '<button class="moregames">Show all</button>' : ''}`;
      const m = $('.moregames', box); if (m) m.onclick = ev => { ev.stopPropagation(); draw(list.length); };
    }; draw(8);
  };
}
