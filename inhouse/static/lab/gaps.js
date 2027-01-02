// How clearly you differ from your opponents in one stat. Used by My stats.
import { has, per5, mean, sd } from './util.js';

// t above 2.5 is beyond normal game-to-game swings.
export function gap(gs, k) {
  const d = gs.filter(g => has(g.me, k) && has(g.opp, k)).map(g => per5(g.me, k) - per5(g.opp, k)), s = sd(d);
  return s && d.length > 1 ? mean(d) / (s / Math.sqrt(d.length)) : 0;
}
