// The 4v4 arenas are bigger than the normal field and have 40 boost pads. Replays list the normal field's 34, so the real ones go in here.
// Measured from real 4v4 games: walls 640 further out, goals 768 further back, same goals and corners.
const SIDE = 4224, MORE = [[0, 1].map(s => [s ? SIDE : -SIDE, 0, 1]), [-1, 1].flatMap(x => [-1, 1].map(y => [x * 3712, y * 4864, 0]))].flat();

/** Games saved before 2027-01-02 can hold one pickup twice. A pad that's still refilling can't be taken, so those repeats go. */
export function pickOnce(r, fr) {
  const last = {}, S = fr.stride, d = fr.data; let gone = 0;
  fr.taken = [...fr.taken].sort((a, b) => a[1] - b[1]).filter(([n, t]) => {
    const [x, y, big] = fr.pads[n], was = last[n];
    if (was == null || t - was >= (big ? 9800 : 3800)) { last[n] = t; return true; }
    let i = fr.t.findIndex(v => v >= was); if (i < 0) i = fr.n - 1;   // the repeat was counted for whoever took it the first time
    let best = null; fr.players.forEach((id, k) => { const o = i * S + 3 + 8 * k; if (d[o] === -32768) return; const far = Math.hypot(d[o] - x, d[o + 1] - y); if (!best || far < best.far) best = { far, id }; });
    const spot = `${x},${y},${big}`, got = best && r.pickups[best.id]; if (got?.[spot] > 1) { got[spot]--; gone++; }
    return false;
  });
  if (gone) for (const p of r.players) { const c = { big_pads: 0, small_pads: 0, big_stolen: 0, small_stolen: 0 }; for (const [spot, n] of Object.entries(r.pickups[p.id] || {})) { const [, y, big] = spot.split(',').map(Number), kind = big ? 'big' : 'small'; c[`${kind}_pads`] += n; if (y && (y > 0) === (p.team === 0)) c[`${kind}_stolen`] += n; } Object.assign(p.s, c); }
}

/** Puts the real pads in, and works out again who picked up which. */
export function chaosPads(r, fr) {
  const pads = [...fr.pads.map(([x, y, big]) => [x, y, y === 0 && Math.abs(x) === 3584 ? 0 : big]), ...MORE], S = fr.stride, d = fr.data, Q = fr.t[fr.n - 1] / fr.n < 60 ? 2 : 1, got = {}, taken = [];
  const sum = {}; let i = 0;
  for (const [, t] of [...fr.taken].sort((a, b) => a[1] - b[1])) {
    while (i < fr.n - 1 && fr.t[i + 1] <= t) i++;
    let best = null;
    fr.players.forEach((id, k) => {
      const o = 3 + 8 * k;
      for (let j = Math.max(1, i - 2 * Q); j <= Math.min(fr.n - 1, i + 3 * Q); j++) {
        const at = j * S + o, was = at - S; if (d[at] === -32768 || d[was] === -32768 || d[at + 2] > 260) continue;
        const gain = (d[at + 7] & 255) - (d[was + 7] & 255);
        pads.forEach(([x, y, big], n) => {
          const far = Math.hypot(d[at] - x, d[at + 1] - y); if (far > 420) return;
          const fits = gain > 40 ? big : gain > 4 ? !big || (d[at + 7] & 255) === 255 : false, score = far + (fits ? 0 : 900); if (!best || score < best.score) best = { score, n, id };
        });
      }
    });
    if (!best) continue;
    const [x, y, big] = pads[best.n], spot = `${x},${y},${big}`; taken.push([best.n, t]); (got[best.id] ||= {})[spot] = (got[best.id][spot] || 0) + 1;
    const team = r.players.find(p => p.id === best.id)?.team, c = sum[best.id] ||= { big_pads: 0, small_pads: 0, big_stolen: 0, small_stolen: 0 }, kind = big ? 'big' : 'small';
    c[`${kind}_pads`]++; if (y && (y > 0) === (team === 0)) c[`${kind}_stolen`]++;
  }
  fr.pads = pads; fr.taken = taken; r.pickups = got; for (const p of r.players) if (sum[p.id]) Object.assign(p.s, sum[p.id]);
}
