// Where the ball goes if nobody touches it: gravity, a little drag, and bounces off the floor, walls and ceiling.
const G = 650, R = 92.75, KEEP = .6, DRAG = .0305;
/** pos and vel are [x, y, z] in game units. Returns points every 1/30 s, ending early if the ball goes in. */
export function flight(pos, vel, seconds, hoops = false, big = false) {
  const X = (hoops ? 2966.7 : big ? 4736 : 4096) - R, Y = (hoops ? 3581 : big ? 5888 : 5120) - R, Z = (hoops ? 1820 : 2044) - R, C = (big ? 9472 : 8064) - R * Math.SQRT2, p = [...pos], v = [...vel], out = [[...p]], dt = 1 / 120;
  const bounce = (n, deep) => { const s = v[0] * n[0] + v[1] * n[1] + v[2] * n[2]; for (let i = 0; i < 3; i++) p[i] += n[i] * deep; if (s >= 0) return; const side = v.map((a, i) => a - s * n[i]), k = Math.max(.7, 1 - .285 * Math.min(1, 2 * Math.abs(s) / (Math.hypot(...side) || 1))); for (let i = 0; i < 3; i++) v[i] = side[i] * (Math.abs(s) < 60 ? 1 : k) - s * n[i] * (Math.abs(s) < 60 ? 0 : KEEP); };
  for (let i = 1; i <= seconds * 120; i++) {
    v[2] -= G * dt; for (let a = 0; a < 3; a++) { v[a] *= 1 - DRAG * dt; p[a] += v[a] * dt; }
    if (p[2] < R) bounce([0, 0, 1], R - p[2]); if (p[2] > Z) bounce([0, 0, -1], p[2] - Z);
    if (Math.abs(p[0]) > X) bounce([-Math.sign(p[0]), 0, 0], Math.abs(p[0]) - X);
    const mouth = !hoops && Math.abs(p[0]) < 893 - R && p[2] < 643 - R;
    if (Math.abs(p[1]) > Y) { if (mouth) { out.push([...p]); break; } bounce([0, -Math.sign(p[1]), 0], Math.abs(p[1]) - Y); }
    if (!hoops && Math.abs(p[0]) + Math.abs(p[1]) > C) { const q = Math.SQRT1_2; bounce([-Math.sign(p[0]) * q, -Math.sign(p[1]) * q, 0], (Math.abs(p[0]) + Math.abs(p[1]) - C) * q); }
    if (i % 4 === 0) out.push([...p]);
  }
  return out;
}
