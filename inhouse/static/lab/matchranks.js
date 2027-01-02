// Players' ranks in a match. They come from Rocket League through an Epic sign-in: this PC's own, or on 6mans the one in the app that sent the match.
import { $, esc, send } from './util.js';
import { dot, full } from './rankcards.js';

const LIST = { 1: [10, '1v1'], 2: [11, '2v2'], 3: [13, '3v3'] }, MODE = { Hoops: [27, 'Hoops'], Rumble: [28, 'Rumble'], Dropshot: [29, 'Dropshot'], 'Snow Day': [30, 'Snow Day'] };

/** Everyone's rank, and which team was ranked higher. */
export function matchRanks(box, r, ps, me) {
  let got = r.ranks || {}, say = '', busy = false;
  const people = ps.filter(p => p.platform !== 'local'), [list, kind] = MODE[r.mode] || LIST[Math.min(3, r.size)] || LIST[3];
  const draw = () => {
    const rows = people.map(p => { const d = got[p.id]; return { p, own: !!d?.list, at: d ? d.list ? d.after : d.now?.[list] : null, before: d?.before, asked: d?.asked }; });
    const has = rows.filter(x => x.at), own = has.some(x => x.own), asked = has.find(x => x.asked)?.asked;
    if (!has.length) {
      if (!r.epic) { box.innerHTML = ''; return; }
      box.innerHTML = `<h3>Ranks</h3><p class="muted">Rocket League keeps the ranks from a match for your last 20 matches only. For this one you can see the ranks the players have today.</p><div class="row"><button id="rlook"${busy ? ' disabled' : ''}>${busy ? 'Looking up ranks' : "Show today's ranks"}</button></div><p class="bad" role="alert">${esc(say)}</p>`;
      $('#rlook', box).onclick = look; return;
    }
    const start = x => x.before || x.at, avg = t => { const v = has.filter(x => x.p.team === t && (own || x.at[0])).map(x => start(x)[2]); return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null; };
    const a = avg(0), b = avg(1), gap = a != null && b != null ? a - b : null, mine = ps.find(p => p.id === me)?.team;
    const side = t => mine == null ? t ? 'Orange' : 'Blue' : t === mine ? 'Your team' : 'The other team', late = asked && asked - r.epoch > 3 * 3600;
    const lead = gap == null ? '' : Math.abs(gap) < 15 ? 'Both teams were ranked about the same.' : `${side(gap > 0 ? 0 : 1)} ${late ? 'is' : 'was'} ranked higher, by ${Math.abs(gap)} MMR on average.`;
    box.innerHTML = `<h3>Ranks</h3><p class="muted">${own ? 'Before this match, and what it changed.' : late ? `${kind} ranks on ${new Date(asked * 1000).toLocaleDateString([], { dateStyle: 'medium' })}, not when this was played.` : `This match had no rank of its own, so these are ${kind} ranks from soon after it.`} ${lead}</p>
      <div class="scroll"><table><thead><tr><th>Player</th><th style="text-align:left">Rank</th><th>MMR</th>${own ? '<th aria-label="Change">+/-</th>' : ''}</tr></thead><tbody>${rows.map(x => { const s = x.at && start(x), ch = x.before && x.at ? x.at[2] - x.before[2] : null, moved = x.before && full(x.before) !== full(x.at); return `<tr${x.p.id === me ? ' class="mine"' : ''}><td><i class="dot t${x.p.team}"></i>${x.p.id === me ? 'You' : esc(x.p.name)}</td><td style="text-align:left">${s ? `${dot(s[0])}${full(s)}${moved ? `<small class="muted rnow">now ${full(x.at)}</small>` : ''}` : '<span class="muted">Not known</span>'}</td><td>${s ? s[2] : ''}</td>${own ? `<td class="${ch > 0 ? 'good' : ch < 0 ? 'bad' : ''}">${ch == null ? '' : ch > 0 ? `+${ch}` : ch}</td>` : ''}</tr>`; }).join('')}</tbody></table></div>`;
  };
  const look = async () => { busy = true; say = ''; draw(); try { got = await send('ranks', { id: r.id }); } catch (e) { say = e.message; } busy = false; if (box.isConnected) draw(); };
  draw();
}
