// ---------- player cards on a match that's being played ----------
/* Who you're up against: what each player is known for, how they're doing, and how much their games vary. */
const ENOUGH = 3;   // games with replays before a player gets a consistency rating
const KNOWN = { goals: "Goal scorer", assists: "Playmaker", saves: "Shot stopper", shots: "Always shooting" };
const cardsFor = async m => {
  if (["done", "cancelled"].includes(m.phase)) return null;
  const line = `${m.id} ${m.players.map(p => p.id).sort()}`;   // a sub means new cards
  if (page.lineup !== line) { page.cards = await api(`/api/matches/${m.id}/players`).catch(() => null); if (page.cards) page.lineup = line; }
  return page.cards;
};
function highlight(c) {
  const [stat, more] = Object.keys(KNOWN).map(k => [k, c.avg && c.field[k] ? c.avg[k] / c.field[k] - 1 : 0]).sort((a, b) => b[1] - a[1])[0];
  if (c.streak >= 3) return ["On fire", `Won ${c.streak} in a row`];
  if (c.replays >= ENOUGH && more >= .1) return [KNOWN[stat], `${c.avg[stat].toFixed(1)} ${stat} a game, ${Math.round(more * 100)}% above average`];
  if (!c.games) return ["New here", "First match this season"];
  if (c.games >= 5 && c.win_rate >= 55) return ["Winner", `Wins ${c.win_rate}% of matches`];
  if (c.mvps) return ["MVP", `Voted MVP ${c.mvps === 1 ? "once" : `${c.mvps} times`}`];
  if (c.best_streak >= 3) return ["Goes on runs", `Best run: ${c.best_streak} wins in a row`];
  return c.games >= 15 ? ["Regular", `${c.games} matches this season`] : ["Settling in", `${c.games} match${c.games === 1 ? "" : "es"} this season`];
}
function dial(c) {
  const n = c.consistency, about = `How close this player's games stay to their own average score. 100 means every game is the same. It needs ${ENOUGH} games with replays.`;
  const say = n === null ? `Needs ${ENOUGH - c.replays} more game${ENOUGH - c.replays === 1 ? "" : "s"} with replays` : `${n >= 80 ? "Rock solid" : n >= 65 ? "Steady" : n >= 50 ? "Up and down" : "Wild card"}, about ${c.avg.score} points a game`;
  return h`<div class="dial" data-tip="${about}" tabindex="0"><svg viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="18"></circle>${n === null ? "" : h`<circle class="on" cx="22" cy="22" r="18" pathLength="100" stroke-dasharray="${n} 100"></circle>`}<text x="22" y="27">${n ?? "–"}</text></svg><span><b>Consistency</b><small>${say}</small></span></div>`;
}
function playerCards(m, cards) {
  if (!cards) return "";
  const list = [...m.players].sort((a, b) => (a.team ?? 2) - (b.team ?? 2)), cell = (name, v) => h`<div><dt>${name}</dt><dd>${v}</dd></div>`;
  return h`<section><h2>Players</h2><div class="pcards n${Math.min(m.team_size, 3)}">${list.map((p, i) => {
    const c = cards.players[p.id]; if (!c) return "";
    const [name, why] = highlight({ ...c, field: cards.field }), run = c.streak;
    return h`<article class="pcard${p.team === null ? "" : ` t${p.team}`}" data-deal="${p.id}" data-move="card ${p.id}" style="--i:${i}">${who(p, "", m.team_size)}<div class="known"><b>${name}</b><small>${why}</small></div>
      <dl>${cell("MMR", p.mmr)}${cell("Win rate", c.games ? `${c.win_rate}%` : "–")}${cell("Streak", run ? `${Math.abs(run)} ${run > 0 ? "won" : "lost"}` : "–")}
      ${c.replays ? h`${cell("Goals", c.avg.goals.toFixed(1))}${cell("Assists", c.avg.assists.toFixed(1))}${cell("Saves", c.avg.saves.toFixed(1))}` : ""}</dl>${c.replays ? h`<small class="muted">Goals, assists and saves are per game</small>` : ""}${dial(c)}</article>`;
  })}</div></section>`;
}
