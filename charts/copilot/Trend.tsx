// Any number, game by game: every game is a dot, the line is you and the dashed line is the players you faced.
import { useState } from 'react';
import * as m from 'motion/react-m';
import { Num, clamp, mean, moment, useWidth } from './bits';

export interface Game { at: number; to: string; won: boolean | null; score: string; you: number | null; them?: number | null }   // oldest first
const TEN = 10, roll = (v: (number | null | undefined)[], n: number) => v.map((_, i) => { if (i < n - 1) return null; const p = v.slice(i - n + 1, i + 1).filter(x => x != null); return p.length * 2 >= n ? mean(p) : null; });
export const result = (w: boolean | null) => w == null ? 'No result' : w ? 'Won' : 'Lost';

/** Where you are ahead of them and where behind, as colored gaps between the two lines. */
function gaps(a: (number | null)[], b: (number | null)[], x: (i: number) => number, y: (v: number) => number) {
  const out = { up: '', down: '' }, p = (px: number, py: number) => `${px.toFixed(1)} ${py.toFixed(1)}`;
  for (let i = 1; i < a.length; i++) {
    const [a0, a1, b0, b1] = [a[i - 1], a[i], b[i - 1], b[i]]; if (a0 == null || a1 == null || b0 == null || b1 == null) continue;
    const d0 = a0 - b0, d1 = a1 - b1, side = (d: number) => d >= 0 ? 'up' : 'down';
    if (d0 * d1 >= 0) out[side(d0 || d1)] += `M${p(x(i - 1), y(a0))}L${p(x(i), y(a1))}L${p(x(i), y(b1))}L${p(x(i - 1), y(b0))}Z`;
    else { const k = d0 / (d0 - d1), cx = x(i - 1) + k * (x(i) - x(i - 1)), cy = y(a0 + k * (a1 - a0)); out[side(d0)] += `M${p(x(i - 1), y(a0))}L${p(cx, cy)}L${p(x(i - 1), y(b0))}Z`; out[side(d1)] += `M${p(cx, cy)}L${p(x(i), y(a1))}L${p(x(i), y(b1))}Z`; }
  }
  return out;
}
export interface TrendProps { name: string; games: Game[]; dir: number; say: (v: number) => string; usual?: number | null; height?: number; picked?: string; onPick?: (to: string) => void; foot?: string }
export function Trend({ name, games, dir, say, usual, height = 250, picked, onPick, foot }: TrendProps) {
  const [box, W] = useWidth<HTMLDivElement>(), [hover, setHover] = useState<number | null>(null), [drag, setDrag] = useState<[number, number] | null>(null), [zoom, setZoom] = useState<[number, number] | null>(null);
  const list = zoom ? games.slice(zoom[0], zoom[1] + 1) : games, n = list.length, tens = n >= 3 * TEN, size = tens ? TEN : 1, H = height, at = hover != null && hover < n ? hover : null, hit = at == null ? null : list[at]!;
  const you = roll(list.map(g => g.you), size), them = roll(list.map(g => g.them), size), facing = them.some(v => v != null), vals = [...list.map(g => g.you), ...them, usual].filter((v): v is number => v != null);
  if (vals.length < 2) return <p className="muted">None of these games recorded this.</p>;
  const top = Math.max(...vals), low = Math.min(...vals), pad = (top - low) * .08 || 1, hi = top + pad, lo = low >= 0 ? Math.max(0, low - pad) : low - pad, L = 62, R = 14, x = (i: number) => n > 1 ? L + 8 + (W - L - R - 8) * i / (n - 1) : (W + L) / 2, y = (v: number) => 10 + (hi - v) / (hi - lo) * (H - 40), step = (W - L - R) / Math.max(1, n - 1);
  const near = (e: { clientX: number; currentTarget: Element }) => clamp(Math.round((e.clientX - e.currentTarget.getBoundingClientRect().left - L - 8) / step), 0, n - 1);
  const path = (v: (number | null)[]) => { let d = '', on = false; v.forEach((p, i) => { if (p == null) { if (tens) on = false; return; } d += `${on ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p).toFixed(1)}`; on = true; }); return d; }, between = facing ? gaps(you, them, x, y) : null, better = dir < 0 ? 'down' : 'up';
  const end = () => { if (drag) { const [a, b] = [...drag].sort((p, q) => p - q) as [number, number]; if (b - a >= 2) { setZoom([(zoom?.[0] ?? 0) + a, (zoom?.[0] ?? 0) + b]); setHover(null); } else if (hit) onPick ? onPick(hit.to) : location.hash = hit.to; } setDrag(null); };
  const won = list.filter(g => g.won).length, lost = list.filter(g => g.won === false).length, yours = list.map(g => g.you).filter(v => v != null);
  return <div className="trend"><div className="trsay"><p role="status">{hit ? <><b>{result(hit.won)} {hit.score}</b>, {moment(hit.at)}. You {hit.you == null ? 'have no number here' : <b>{say(hit.you)}</b>}{hit.them == null ? '' : <>, them <b>{say(hit.them)}</b></>}.</> : <><b><Num>{say(mean(yours))}</Num></b> a game over {n} games, {won} won and {lost} lost.</>}</p>{zoom ? <button type="button" onClick={() => setZoom(null)}>Show all</button> : null}</div>
    <div ref={box} className="trplot" style={{ height: H }} tabIndex={0} role="slider" aria-label={`${name}, game by game`} aria-valuemin={1} aria-valuemax={n} aria-valuenow={(at ?? n - 1) + 1} aria-valuetext={hit ? `${result(hit.won)} ${hit.score}, ${moment(hit.at)}, you ${hit.you == null ? 'no number' : say(hit.you)}` : ''}
      onPointerDown={e => { if (e.button) return; const i = near(e); setHover(i); setDrag([i, i]); }} onPointerMove={e => { const i = near(e); setHover(i); if (drag) setDrag([drag[0], i]); }} onPointerUp={end} onPointerCancel={() => setDrag(null)} onPointerLeave={() => { setHover(null); setDrag(null); }} onBlur={() => setHover(null)}
      onKeyDown={e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); setHover(clamp((at ?? n) + d, 0, n - 1)); } else if (e.key === 'Enter' && hit) onPick ? onPick(hit.to) : location.hash = hit.to; }}>
      {W ? <svg width={W} height={H} aria-hidden="true">{[hi - pad / 2, (hi + lo) / 2, lo + pad / 2].map((v, i) => <g key={i} className="rule"><line x1={L} x2={W} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{say(v)}</text></g>)}
        {usual != null ? <g className="usual"><line x1={L} x2={W} y1={y(usual)} y2={y(usual)} /><text x={L + 6} y={y(usual) + (y(usual) > 30 ? -6 : 16)}>Your usual, {say(usual)}</text></g> : null}
        {between ? <m.g key={`${name}${n}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: .5, delay: .25 }}><path className="ahead" d={between[better]} /><path className="behind" d={between[better === 'up' ? 'down' : 'up']} /></m.g> : null}
        {facing ? <path className="them" d={path(them)} /> : null}
        <m.path key={`${name}${n}${zoom?.[0]}`} className="you" d={path(you)} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: .7, ease: 'easeOut' }} />
        {list.map((g, i) => g.you == null ? null : <circle key={`${g.to}${i}`} className={g.won == null ? 'dot' : g.won ? 'dot w' : 'dot l'} cx={x(i)} cy={y(g.you)} r={at === i || picked === g.to ? 7 : step > 16 ? 5 : tens ? 2.5 : 4} style={{ opacity: at === i || !tens ? 1 : .55 }} />)}
        {at != null ? <line className="cross" x1={x(at)} x2={x(at)} y1="6" y2={H - 26} /> : null}
        {drag && Math.abs(drag[1] - drag[0]) > 1 ? <rect className="npick" x={Math.min(x(drag[0]), x(drag[1]))} y="6" width={Math.abs(x(drag[1]) - x(drag[0]))} height={H - 32} /> : null}
        {(n > 2 && W > 420 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1]).map((i, k, l) => <text key={k} x={x(i)} y={H - 6} textAnchor={k === 0 ? 'start' : k === l.length - 1 ? 'end' : 'middle'}>{new Date(list[i]!.at * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' })}</text>)}</svg> : null}</div>
    <p className="dukey muted"><span className="w">Won</span><span className="l">Lost</span><span className="you">You{tens ? ', average of ten' : ''}</span>{facing ? <><span className="them">Them</span>{dir ? <span className="ahead">You were better</span> : null}</> : null}<span>{foot ?? 'Click a game to open it, drag to zoom in.'}</span></p></div>;
}
