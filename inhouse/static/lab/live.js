import { swingTag } from './swings.js';
import { $, esc, place, clock, get, send, when } from './util.js';
import { table, result } from './replay.js';
import { hitMap, goalMouth } from './hits.js';

/** A match recorded from the running game: scoreboard and goals, but no 3D replay. */
export async function livePage(app, id, me, current, removed) {
  const r = await (await get(`/api/replay/${encodeURIComponent(id)}`)).json(); if (!current()) return;
  const name = p => esc(r.players.find(x => x.id === p)?.name || 'Unknown'), ps = [...r.players].sort((a, b) => a.team - b.team || b.s.score - a.s.score);
  const goals = r.events.filter(e => e.k === 'goal'), at = c => c[1] ? `+${clock(c[0])}` : clock(c[0]), boosted = ps.filter(p => p.s.avg_boost != null);
  const placed = goals.filter(g => g.at), mine = ps.find(p => p.id === me), fast = ps.filter(p => p.s.avg_speed != null), special = (r.log || []).filter(x => x.p);
  const { won, headline, boards } = result(r, ps, me);
  app.innerHTML = `<div class="top"><div><h1 class="${won == null ? '' : won ? 'win' : 'loss'}">${headline}${r.overtime ? ' in overtime' : ''}${r.forfeit ? ' by forfeit' : ''}</h1>${swingTag(r, ps.find(p => p.id === me)?.team)} <span class="muted">${esc(r.playlist)} · ${esc(place(r.map))} · ${when(r.epoch)} · ${clock(r.duration)} played</span></div><button id="drop-live">Remove from library</button></div>
    ${r.winner == null ? '<div class="note" style="margin-top:16px">The recording stopped before the result was known.</div>' : r.guess ? '<div class="note" style="margin-top:16px">The match stopped early and the game sent no result, so it counts as a forfeit by the team that was behind.</div>' : r.left ? '<div class="note" style="margin-top:16px">The game stopped sending this match before the final whistle with the score level, so it counts as you leaving: a loss.</div>' : ''}
    ${boards}
    <h2>Goals</h2>${goals.length ? `<div class="scroll"><table><thead><tr><th>Scorer</th><th>Time left</th><th>Score</th><th>Speed</th></tr></thead><tbody>${goals.map(g => `<tr><td><i class="dot t${g.team}"></i>${name(g.p)}</td><td>${at(g.clock)}</td><td>${g.score.join(' - ')}</td><td>${Math.round(g.speed * .036)} km/h</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">No goals.</p>'}
    ${boosted.length ? `<h2>Boost</h2>${table(boosted, ['avg_boost', 'pct_zero_boost', 'pct_full_boost', 'pct_supersonic'], me)}<p class="muted">The game shares this only for your own team.</p>` : ''}
    ${r.hits?.length ? `<div class="grid two" style="margin-top:32px"><div class="card"><h3>Where the ball was hit</h3><p class="muted">${mine ? 'Your' : "Blue's"} goal is on the left. Bigger dots are harder hits.${mine ? ' Yours have a dark edge.' : ''}</p>${hitMap(r.hits, mine?.team ?? 0, r.mode === 'Hoops', me, id => r.players.find(p => p.id === id))}</div>${placed.length ? `<div class="card"><h3>Where the goals went in</h3><p class="muted">Seen by the shooter. Point at a dot for details.</p>${goalMouth(placed, name)}</div>` : ''}</div>` : ''}
    ${fast.length ? `<h2>Speed</h2>${table(fast, ['avg_speed', 'pct_slow', 'pct_supersonic'], me)}` : ''}
    ${special.length ? `<h2>Special plays</h2><div class="card">${special.map(x => `<div class="finding"><span><b>${esc(x.label)}</b> by ${x.p === me ? 'you' : name(x.p)}</span><span class="muted">${x.clock ? at(x.clock) : ''}</span></div>`).join('')}</div>` : ''}
    <h2>More numbers</h2>${table(ps, ['shooting_pct', 'touches', 'demos', 'deaths'], me)}
    <p class="muted">Recorded live from the game. For the 3D view and full stats, save the replay in Rocket League and it takes this entry's place.</p>`;
  $('#drop-live').onclick = async () => { await send('hide', { replays: [id] }); await removed(); };
}
