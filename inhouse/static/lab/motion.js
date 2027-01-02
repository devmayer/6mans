// Takes the stutter out of a replay's positions, for the 3D view only. The numbers everywhere else keep the replay's own data.
// A game sends a car's position late one moment and twice the next. Drawn as it is, a car at a steady speed surges back and forth.
const NONE = -32768, REACH = 150, SIDE = 110, MOST = 60;

/** A copy of the frames' data with steady motion, and without the cars that are waiting to come back from a demo. */
export function steady(r, fr) {
  const S = fr.stride, n = fr.n, T = fr.t, D = Float32Array.from(fr.data), gone = [];
  for (const e of r.events) if (e.k === 'demo') { // the replay leaves a demoed car standing where it was hit
    const k = fr.players.indexOf(e.v); if (k < 0) continue; const o = 3 + 8 * k; let i = 0, b = n - 1; const ms = e.rt * 1000 - 1;
    while (i < b) { const m = (i + b) >> 1; T[m] >= ms ? b = m : i = m + 1; }
    const p = Math.min(n - 1, i + 2) * S + o; if (D[p] === NONE) continue; let j = i;
    while (j < n && T[j] - T[i] < 5000 && D[j * S + o] !== NONE && Math.hypot(D[j * S + o] - D[p], D[j * S + o + 1] - D[p + 1], D[j * S + o + 2] - D[p + 2]) < 90) j++;
    if (j < n && T[j] - T[i] > 500) gone.push([o, i, j]);
  }
  for (const [o, i, j] of gone) for (let k = i; k < j; k++) D[k * S + o] = NONE;
  smooth(D, T, n, S, 0, false); fr.players.forEach((_, k) => smooth(D, T, n, S, 3 + 8 * k, true));
  return D;
}

function smooth(D, T, n, S, o, car) {
  const P = new Float64Array(n * 3), part = new Int32Array(n), at = i => i * S + o; let any = false;
  for (let i = 0; i < n; i++) { any ||= D[at(i)] !== NONE; for (let c = 0; c < 3; c++) P[i * 3 + c] = D[at(i) + c]; } if (!any) return;
  // Parts that belong together: a kickoff, a goal or a demo starts a new one.
  for (let i = 1; i < n; i++) { const a = (i - 1) * 3, b = i * 3; part[i] = part[i - 1] + (P[a] === NONE || P[b] === NONE || T[i] - T[i - 1] > 400 || Math.hypot(P[b] - P[a], P[b + 1] - P[a + 1], P[b + 2] - P[a + 2]) > 600 ? 1 : 0); }
  // A hit or a bounce is a real corner, so it stays one: the speed just before and just after differ by a lot.
  const turn = new Float32Array(n), v = [0, 0, 0], w = [0, 0, 0];
  const line = (a, b, out) => { let t = 0, s = 0; for (let i = a; i <= b; i++) t += T[i]; t /= b - a + 1; for (let i = a; i <= b; i++) s += (T[i] - t) ** 2; for (let c = 0; c < 3; c++) { let q = 0; for (let i = a; i <= b; i++) q += (T[i] - t) * P[i * 3 + c]; out[c] = q / s * 1000; } };
  const span = (i, reach) => { let a = i, b = i; while (a > 0 && part[a - 1] === part[i] && T[i] - T[a - 1] <= reach) a--; while (b < n - 1 && part[b + 1] === part[i] && T[b + 1] - T[i] <= reach) b++; return [a, b]; };
  for (let i = 0; i < n; i++) { if (P[i * 3] === NONE) continue; const [a, b] = span(i, SIDE); if (i - a < 2 || b - i < 2) continue; line(a, i, v); line(i, b, w); turn[i] = Math.max(Math.hypot(w[0] - v[0], w[1] - v[1], w[2] - v[2]) / 950, Math.abs(w[2] - v[2]) / 600); }
  const corner = new Uint8Array(n); for (let i = 1; i < n - 1; i++) if (turn[i] > 1) { const [a, b] = span(i, SIDE); let top = true; for (let j = a; j <= b; j++) if (turn[j] > turn[i] || turn[j] === turn[i] && j < i) { top = false; break; } if (top) corner[i] = 1; }
  const q = [0, 0, 0, 0];
  for (let i = 0; i < n; i++) {
    if (P[i * 3] === NONE) continue; let a = i, b = i;
    if (!corner[i]) { while (a > 0 && part[a - 1] === part[i] && T[i] - T[a - 1] <= REACH) { a--; if (corner[a]) break; } while (b < n - 1 && part[b + 1] === part[i] && T[b + 1] - T[i] <= REACH) { b++; if (corner[b]) break; } }
    if (a < i && b > i && b - a >= 4) { // a curve through the positions around this one, the nearest counting most
      const bent = Math.min(T[i] - T[a], T[b] - T[i]) > REACH / 3; let s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0; const y = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
      for (let j = a; j <= b; j++) { const x = (T[j] - T[i]) / REACH, g = (1 - Math.min(1, Math.abs(x)) ** 3) ** 3 + .001; s0 += g; s1 += g * x; s2 += g * x * x; s3 += g * x ** 3; s4 += g * x ** 4; for (let c = 0; c < 3; c++) { const z = g * P[j * 3 + c]; y[c][0] += z; y[c][1] += z * x; y[c][2] += z * x * x; } }
      const det = bent ? s0 * (s2 * s4 - s3 * s3) - s1 * (s1 * s4 - s3 * s2) + s2 * (s1 * s3 - s2 * s2) : s0 * s2 - s1 * s1;
      if (Math.abs(det) > 1e-9) {
        const go = y.map(([A, B, C], c) => (bent ? A * (s2 * s4 - s3 * s3) - s1 * (B * s4 - s3 * C) + s2 * (B * s3 - s2 * C) : A * s2 - B * s1) / det - P[i * 3 + c]), far = Math.hypot(...go), k = far <= MOST ? 1 : Math.max(0, 2 - far / MOST);
        for (let c = 0; c < 3; c++) D[at(i) + c] = P[i * 3 + c] + go[c] * k;
      }
    }
  }
  if (!car) return;
  // The way a car points comes in the same uneven steps.
  const Q = new Float32Array(n * 4); for (let i = 0; i < n; i++) for (let c = 0; c < 4; c++) Q[i * 4 + c] = D[at(i) + 3 + c];
  for (let i = 0; i < n; i++) { if (P[i * 3] === NONE || corner[i]) continue; const [a, b] = span(i, 75); if (a === i || b === i) continue; q.fill(0); let t = 0, all = 0;
    for (let j = a; j <= b; j++) { let dot = 0; for (let c = 0; c < 4; c++) dot += Q[j * 4 + c] * Q[i * 4 + c]; const g = 1 - Math.abs(T[j] - T[i]) / 90, s = dot < 0 ? -g : g; t += g * (T[j] - T[i]); all += g; for (let c = 0; c < 4; c++) q[c] += s * Q[j * 4 + c]; }
    const l = Math.hypot(...q); if (l > 1000 && Math.abs(t / all) < 12) for (let c = 0; c < 4; c++) D[at(i) + 3 + c] = q[c] / l * 32767; }
}
