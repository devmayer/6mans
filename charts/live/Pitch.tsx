// The pitch seen from the stand: touches as glowing ground, shots as balls in the air. Your team always attacks to the right.
import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import { TEAM, clamp, useBox } from './bits';

/** From the pitch (u along it, v across it, both -1 to 1, and how high) to the screen. */
function stand(w: number, h: number, lift: number) {
  const H = Math.min(h - lift - 14, w * .62), W = Math.min(w / 2 - 12, H * 1.25), top = Math.max(lift, (h - H) / 2 + lift * .25), wide = (v: number) => .8 + .1 * (v + 1);
  const row = (v: number) => top + H * ((v + 1) / 2) ** 1.12;
  return { at: (u: number, v: number, z = 0): [number, number] => [w / 2 + u * W * wide(v), row(v) - z * lift], back: (x: number, y: number): [number, number] => { const v = 2 * clamp((y - top) / H, 0, 1) ** (1 / 1.12) - 1; return [(x - w / 2) / (W * wide(v)), v]; } };
}
type Stand = ReturnType<typeof stand>;
const poly = (s: Stand, p: [number, number, number?][]) => p.map(([u, v, z], i) => `${i ? 'L' : 'M'}${s.at(u, v, z).map(n => n.toFixed(1)).join(' ')}`).join('');
function Lines({ s, team, X }: { s: Stand; team: number; X: number }) {
  const g = 893 / X, high = .32, goal = (u: number) => poly(s, [[u, -g], [u, -g, high], [u, g, high], [u, g]]), c = .15, round = Array.from({ length: 33 }, (_, i) => [.18 * Math.cos(i * Math.PI / 16), .225 * Math.sin(i * Math.PI / 16)] as [number, number]);
  return <g className="npitch"><path d={`${poly(s, [[-1 + c, -1], [1 - c, -1], [1, -1 + c], [1, 1 - c], [1 - c, 1], [-1 + c, 1], [-1, 1 - c], [-1, -1 + c]])}Z`} /><path d={poly(s, [[0, -1], [0, 1]])} /><path d={poly(s, round)} /><path className="ngate" d={goal(-1)} style={{ stroke: TEAM[team] }} /><path className="ngate" d={goal(1)} style={{ stroke: TEAM[1 - team] }} /></g>;
}
const STOPS: [number, number, number, number][] = [[0, 42, 74, 120], [.25, 58, 140, 200], [.5, 79, 224, 216], [.78, 255, 213, 102], [1, 255, 255, 255]];
function heat(v: number) { let i = 1; while (i < STOPS.length - 1 && v > STOPS[i]![0]) i++; const a = STOPS[i - 1]!, b = STOPS[i]!, k = clamp((v - a[0]) / (b[0] - a[0]), 0, 1), mix = (j: 1 | 2 | 3) => Math.round(a[j] + (b[j] - a[j]) * k); return `rgb(${mix(1)} ${mix(2)} ${mix(3)})`; }
/** hits: [u, v] of every touch. */
export function Touches({ hits, team, X }: { hits: [number, number][]; team: number; X: number }) {
  const [box, w, h] = useBox<HTMLDivElement>(), canvas = useRef<HTMLCanvasElement>(null), [tip, setTip] = useState<{ x: number; y: number; n: number } | null>(null), lift = clamp(h * .24, 20, 90), s = stand(w, h, lift), count = hits.length;
  useEffect(() => {
    const c = canvas.current; if (!c || !w || h < 40) return; const dpr = Math.min(2, devicePixelRatio || 1); c.width = w * dpr; c.height = h * dpr; const g = c.getContext('2d')!; g.scale(dpr, dpr); g.globalCompositeOperation = 'lighter';
    const A = 48, B = 36, grid = new Float32Array(A * B); let top = 0;
    for (const [u, v] of hits) { const x = (u + 1) / 2 * (A - 1), y = (v + 1) / 2 * (B - 1); for (let j = Math.max(0, Math.floor(y - 7)); j <= Math.min(B - 1, y + 7); j++) for (let i = Math.max(0, Math.floor(x - 7)); i <= Math.min(A - 1, x + 7); i++) top = Math.max(top, grid[j * A + i]! += Math.exp(-((i - x) ** 2 + (j - y) ** 2) / 11)); }
    const rows = clamp(Math.round(h / 3.4), 30, 90), cols = clamp(Math.round(w / 5), 50, 150); let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const u = -1 + 2 * (i + rnd()) / cols, v = -1 + 2 * (j + rnd()) / rows; if (Math.abs(u) + Math.abs(v) > 1.85) continue;
      const e = top ? (grid[Math.round((v + 1) / 2 * (B - 1)) * A + Math.round((u + 1) / 2 * (A - 1))]! / top) ** .7 : 0, [x, y] = s.at(u, v, e), r = (.8 + .5 * (v + 1) / 2) * (1 + .7 * e); g.globalAlpha = .3 + .7 * e; g.fillStyle = heat(e); g.fillRect(x - r / 2, y - r / 2, r, r);
    }
  }, [count, hits[0], hits[count - 1], w, h]);
  const over = (e: PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, [u, v] = s.back(x, y); setTip(Math.abs(u) > 1 ? null : { x, y, n: hits.filter(p => Math.hypot(p[0] - u, (p[1] - v) * .8) < .2).length }); };
  return <div className="nfield" ref={box} onPointerMove={over} onPointerLeave={() => setTip(null)}><canvas ref={canvas} role="img" aria-label={`Where the ball was touched, ${count} times`} />{w ? <svg width={w} height={h}><Lines s={s} team={team} X={X} /></svg> : null}{tip ? <div className="ntip" style={{ top: Math.max(0, tip.y - 44), ...(tip.x > w / 2 ? { right: w - tip.x + 10 } : { left: tip.x + 10 }) }}><b>{tip.n} {tip.n === 1 ? 'touch' : 'touches'}</b><span>around here</span></div> : null}</div>;
}
interface Shot { id: string; who: string; team: number; u: number; v: number; z: number; speed: number; clock: string }
export function Shots({ shots, team, X }: { shots: Shot[]; team: number; X: number }) {
  const [box, w, h] = useBox<HTMLDivElement>(), [on, setOn] = useState(''), lift = clamp(h * .28, 24, 130), s = stand(w, h, lift), list = useMemo(() => [...shots].sort((a, b) => a.v - b.v), [shots]), lit = shots.find(x => x.id === on), spot = lit && s.at(lit.u, lit.v, lit.z);
  return <div className="nfield" ref={box}>{w && h > 40 ? <svg width={w} height={h} role="img" aria-label={`${shots.length} shots`}><Lines s={s} team={team} X={X} />
    {list.map(x => { const [gx, gy] = s.at(x.u, x.v), [bx, by] = s.at(x.u, x.v, x.z), end = s.at(x.team === team ? 1 : -1, clamp(x.v, -.12, .12), .14), r = 3.5 + 4 * clamp(x.speed / 130, 0, 1), c = TEAM[x.team];
      return <g key={x.id} className={`nshot${on && on !== x.id ? ' dim' : ''}`} onMouseEnter={() => setOn(x.id)} onMouseLeave={() => setOn('')}><path d={`M${bx} ${by}Q${(bx + end[0]) / 2} ${Math.min(by, end[1]) - lift * .35} ${end[0]} ${end[1]}`} stroke={c} /><line x1={gx} x2={bx} y1={gy} y2={by} stroke={c} /><ellipse cx={gx} cy={gy} rx={r} ry={r * .45} /><circle cx={bx} cy={by} r={r * 2.1} fill={c} opacity=".22" /><circle cx={bx} cy={by} r={r} fill={c} /><circle cx={bx} cy={by} r="14" fill="transparent" /></g>; })}</svg> : null}
    {lit && spot ? <div className="ntip" style={{ top: Math.max(0, spot[1] - 64), ...(spot[0] > w / 2 ? { right: w - spot[0] + 14 } : { left: spot[0] + 14 }) }}><b>{lit.who}</b><span>{Math.round(lit.speed)} km/h, {(lit.z * 20.44).toFixed(1)} m up</span><span>{lit.clock} on the clock</span></div> : null}</div>;
}
