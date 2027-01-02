// Wins minus losses, game by game. Point at a game and it's handed to onHit, click and it opens.
import { useState } from 'react';
import * as m from 'motion/react-m';
import { clamp, moment, spring, useWidth } from './bits';

export interface Played { at: number; to: string; won: boolean; score: string; list: string; ot: boolean }
export function Climb({ list, height = 210, onHit }: { list: Played[]; height?: number; onHit: (g: Played | null) => void }) {
  const [i0, set] = useState<number | null>(null), [box, W] = useWidth<HTMLDivElement>(), at = i0 != null && i0 < list.length ? i0 : null, hit = at == null ? null : list[at]!, go = (i: number | null) => { set(i); onHit(i == null ? null : list[i] ?? null); };
  let sum = 0; const steps = list.map(g => { const was = sum; sum += g.won ? 1 : -1; return { g, was, now: sum }; }), hi = Math.max(0, ...steps.map(s => s.now)), lo = Math.min(0, ...steps.map(s => s.now)), H = height, L = 34, step = Math.min(64, (W - L - 8) / (list.length || 1)), x = (i: number) => L + i * step, y = (v: number) => 12 + (hi - v) / (hi - lo || 1) * (H - 24), wide = Math.max(1, step * .74), near = (px: number) => clamp(Math.floor((px - L) / step), 0, list.length - 1);
  return <div ref={box} className="cclimb" style={{ height: H }} tabIndex={0} role="slider" aria-label="Wins minus losses, game by game" aria-valuemin={1} aria-valuemax={list.length} aria-valuenow={(at ?? list.length - 1) + 1} aria-valuetext={hit ? `${hit.won ? 'Won' : 'Lost'} ${hit.score}, ${moment(hit.at)}` : ''}
    onPointerMove={e => go(near(e.clientX - e.currentTarget.getBoundingClientRect().left))} onPointerLeave={() => go(null)} onBlur={() => go(null)} onClick={() => { if (hit) location.hash = hit.to; }}
    onKeyDown={e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); go(clamp((at ?? list.length) + d, 0, list.length - 1)); } else if (e.key === 'Enter' && hit) location.hash = hit.to; }}>
    {W ? <svg width={W} height={H} aria-hidden="true">{[...new Set([hi, 0, lo])].map(v => <g key={v} className={v ? 'rule' : 'rule zero'}><line x1={L} x2={W - 8} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{v > 0 ? `+${v}` : v < 0 ? `−${-v}` : 0}</text></g>)}
      {steps.map((s, i) => <g key={s.g.to} style={{ opacity: at != null && at !== i ? .4 : 1 }}>{i && step > 3 ? <line className="link" x1={x(i) - step + wide} x2={x(i)} y1={y(s.was)} y2={y(s.was)} /> : null}<m.rect className={`st ${s.g.won ? 'w' : 'l'}`} width={wide} rx={Math.min(3, wide / 3)} initial={{ x: x(i), y: y(s.was), height: 0 }} animate={{ x: x(i), y: y(Math.max(s.was, s.now)), height: Math.max(2, Math.abs(y(s.was) - y(s.now))) }} transition={{ ...spring, delay: Math.min(.6, i * .008) }} /></g>)}</svg> : null}</div>;
}
/** What happened in the game you point at. */
export const Said = ({ g }: { g: Played }) => <><b>{g.won ? 'Won' : 'Lost'} {g.score}{g.ot ? ' in overtime' : ''}</b>, {g.list}, {moment(g.at)}</>;
