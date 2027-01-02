import { swingTag } from './swings.js';
import { $, esc, place, clock, get, send, when } from './util.js';
import { result } from './replay.js';
import { view } from './view.js';
import { goalLab, wireGoals } from './goallab.js';

/** A match recorded from the running game: scoreboard and goals, but no 3D replay. */
export async function livePage(app, id, me, games, current, removed) {
  const r = await (await get(`/api/replay/${encodeURIComponent(id)}`)).json(); if (!current()) return;
  const name = p => esc(r.players.find(x => x.id === p)?.name || 'Unknown'), ps = [...r.players].sort((a, b) => a.team - b.team || b.s.score - a.s.score);
  const at = c => c[1] ? `+${clock(c[0])}` : clock(c[0]);
  const special = (r.log || []).filter(x => x.p);
  const { won, headline, boards } = result(r, ps, me);
  app.innerHTML = `<div class="top"><div><h1 class="${won == null ? '' : won ? 'win' : 'loss'}">${headline}${r.overtime ? ' in overtime' : ''}${r.forfeit ? ' by forfeit' : ''}</h1>${swingTag(r, ps.find(p => p.id === me)?.team)} <span class="muted">${esc(r.playlist)} · ${esc(place(r.map))} · ${when(r.epoch)} · ${clock(r.duration)} played</span></div><button id="drop-live">Remove from library</button></div>
    ${r.winner == null ? '<div class="note" style="margin-top:16px">The recording stopped before the result was known.</div>' : r.guess ? '<div class="note" style="margin-top:16px">The match stopped early and the game sent no result, so it counts as a forfeit by the team that was behind.</div>' : r.left ? '<div class="note" style="margin-top:16px">The game stopped sending this match before the final whistle with the score level, so it counts as you leaving: a loss.</div>' : ''}
    ${boards}
    <h2>Goals</h2>${goalLab(r, me)}
    <div id="live-nums"></div>
    ${special.length ? `<h2>Special plays</h2><div class="card">${special.map(x => `<div class="finding"><span><b>${esc(x.label)}</b> by ${x.p === me ? 'you' : name(x.p)}</span><span class="muted">${x.clock ? at(x.clock) : ''}</span></div>`).join('')}</div>` : ''}
    <p class="muted">Recorded live from the game. For the 3D view and full stats, save the replay in Rocket League and it takes this entry's place.</p>`;
  wireGoals($('.goallab'), p => p === me ? 'You' : r.players.find(x => x.id === p)?.name || 'Unknown');
  const past = games.filter(g => g.size === r.size && g.mode === r.mode && g.id !== id && g.me && g.me.avg_speed !== 0 && g.duration > 120).sort((a, b) => b.epoch - a.epoch).slice(0, 60);
  view($('#live-nums'), 'live', { name: id, duration: r.duration, kind: `${r.size}v${r.size} games`, players: ps.map(p => ({ id: p.id, name: p.name, you: p.id === me, team: p.team, s: p.s })), past: past.map(g => ({ id: g.id, epoch: g.epoch, won: g.winner == null ? null : g.winner === g.team, s: g.me })) }, 900);
  $('#drop-live').onclick = async () => { await send('hide', { replays: [id] }); await removed(); };
}
