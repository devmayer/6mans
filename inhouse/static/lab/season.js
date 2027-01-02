// Your whole season in 3D (charts/copilot/Season.tsx). Three.js and where you drove are only fetched here.
import { $, STATS, fmt, get, per5 } from './util.js';
import { view } from './view.js';

const TRAITS = ['goals', 'assists', 'saves', 'shots', 'beaten', 'first_touches', 'aerial_touches', 'avg_speed', 'pct_supersonic', 'bcpm', 'pct_zero_boost', 'whiffs'], NAMES = { first_touches: 'First to the ball', beaten: 'Beaten to the ball', bcpm: 'Boost picked up', pct_zero_boost: 'Time without boost', avg_speed: 'Speed', aerial_touches: 'Aerials' };
export async function seasonPage(app, lib, current) {
  const games = lib.games.filter(g => g.me && !g.live && g.team != null && g.mode === 'Soccar' && g.size <= 3 && g.me.time > 60);
  if (games.length < 5) { app.innerHTML = `<h1>Your season in 3D</h1><div class="card empty">This needs at least 5 saved replays. You have ${games.length}.</div>`; return; }
  app.innerHTML = '<h1 class="sn-h">Your season in 3D</h1><div id="season"><p class="muted">Loading your season</p></div>';
  const heat = async () => (await get('/api/heat')).json(), [THREE, { OrbitControls }, first] = await Promise.all([import('./vendor/three.module.js'), import('./vendor/OrbitControls.js'), heat().catch(() => null)]); if (!current()) return;
  const kit = { THREE, OrbitControls }, traits = TRAITS.map(k => ({ name: NAMES[k] || STATS[k][0], way: STATS[k][2] || 1, say: v => fmt(k, v, 1) }));
  const list = games.map(g => ({ id: g.id, epoch: g.epoch, list: g.playlist, us: g.score[g.team], them: g.score[1 - g.team], side: g.team, won: g.winner == null ? null : g.winner === g.team, goals: g.goals || [], mates: g.players.filter(p => p.team === g.team && p.id !== lib.me).map(p => ({ id: p.id, name: p.name })),
    shots: g.shots || [], kicks: g.kicks || [], routes: g.routes || {}, points: g.me.score, scored: g.me.goals, v: TRAITS.map(k => per5(g.me, k) ?? null) }));
  const draw = ride => view($('#season'), 'season', { kit, games: list, ride: ride?.games ? ride : null, traits }, 600); draw(first);
  for (let ride = first, was; ride?.left && ride.left !== was;) { was = ride.left; ride = await heat().catch(() => null); if (!current()) return; if (ride) draw(ride); } // the first visit reads every match once
}
