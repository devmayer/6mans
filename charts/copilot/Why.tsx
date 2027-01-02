// What is different when you win. One pick on the left drives both graphs: every game as a dot, and the same number over time.
import { useMemo, useState } from 'react';
import * as m from 'motion/react-m';
import { Num, clamp, mean, moment, spring, useWidth } from './bits';
import { Trend, result, type Game } from './Trend';

export interface WhyStat { k: string; name: string; help: string; dir: number; d: number | null; games: Game[] }   // d: how far apart wins and losses are, in normal spreads
export interface WhyProps { stats: WhyStat[]; say: (k: string, v: number) => string; start?: string; onPick?: (k: string) => void }
const FEW = 8;

/** Every game as a dot: wins piled up, losses hanging down, on one scale. */
function Piles({ s, say }: { s: WhyStat; say: (v: number) => string }) {
  const [box, W] = useWidth<HTMLDivElement>(), [hit, setHit] = useState<Game | null>(null), games = useMemo(() => s.games.filter((g): g is Game & { you: number } => g.you != null && g.won != null), [s]);
  const plan = useMemo(() => {
    if (!W || !games.length) return null; const v = games.map(g => g.you), lo = Math.min(...v), hi = Math.max(...v), L = 12, x = (p: number) => L + 8 + (hi > lo ? (p - lo) / (hi - lo) : .5) * (W - 2 * L - 16); let gap = W < 500 ? 9 : 12, out: { g: Game; x: number; k: number; up: boolean }[] = [], most = [0, 0];
    for (; ; gap -= 1) { const n = new Map<string, number>(); out = [...games].sort((a, b) => a.you - b.you).map(g => { const slot = Math.round(x(g.you) / gap), key = `${slot}${g.won}`, k = n.get(key) ?? 0; n.set(key, k + 1); return { g, x: slot * gap, k, up: !!g.won }; }); most = [true, false].map(u => Math.max(0, ...out.filter(o => o.up === u).map(o => o.k + 1))); if (gap <= 5 || (most[0]! + most[1]!) * gap <= 210) break; }
    return { out, gap, x, lo, hi, mid: 30 + most[0]! * gap, H: 30 + (most[0]! + most[1]!) * gap + 52 };
  }, [games, W]);
  const avg = (w: boolean) => { const v = games.filter(g => g.won === w).map(g => g.you); return v.length ? mean(v) : null; }, aw = avg(true), al = avg(false);
  return <div className="piles"><p role="status">{hit ? <><b>{result(hit.won)} {hit.score}</b>, {moment(hit.at)}. You {say(hit.you!)}.</> : aw != null && al != null ? <>You average <b className="win">{say(aw)}</b> when you win and <b className="loss">{say(al)}</b> when you lose.</> : 'This needs both a win and a loss.'}</p>
    <div ref={box} style={{ minHeight: 160 }}>{plan ? <svg width={W} height={plan.H} role="img" aria-label={`${s.name} in every game, wins above and losses below`} onPointerLeave={() => setHit(null)}>
      <line className="mid" x1="0" x2={W} y1={plan.mid} y2={plan.mid} />
      {plan.out.map(o => <m.circle key={o.g.to} className={`dot ${o.up ? 'w' : 'l'}`} r={hit === o.g ? plan.gap * .6 : plan.gap * .4} initial={false} animate={{ cx: o.x, cy: plan.mid + (o.up ? -1 : 1) * (o.k + .7) * plan.gap }} transition={spring} onPointerEnter={() => setHit(o.g)} onClick={() => { location.hash = o.g.to; }} />)}
      {([[aw, 'w', 18, 'Won'], [al, 'l', plan.H - 26, 'Lost']] as const).map(([v, c, ty, t]) => v == null ? null : <m.g key={c} className={`mark ${c}`} initial={false} animate={{ x: plan.x(v) }} transition={spring}><line y1={plan.mid} y2={c === 'w' ? 24 : plan.H - 42} /><text y={ty} textAnchor={plan.x(v) < 70 ? 'start' : plan.x(v) > W - 70 ? 'end' : 'middle'}>{t}: {say(v)}</text></m.g>)}
      <text x="4" y={plan.H - 6}>{say(plan.lo)}</text><text x={W - 4} y={plan.H - 6} textAnchor="end">{say(plan.hi)}</text></svg> : null}</div></div>;
}
export function Why({ stats, say, start, onPick }: WhyProps) {
  const ranked = useMemo(() => [...stats].sort((a, b) => Math.abs(b.d ?? 0) - Math.abs(a.d ?? 0)), [stats]), clear = ranked.filter(s => Math.abs(s.d ?? 0) >= .2), [all, setAll] = useState(false), [k, setK] = useState(start && stats.some(s => s.k === start) ? start : ranked[0]?.k), s = stats.find(q => q.k === k) ?? ranked[0];
  if (!s) return <p className="muted">These games have no numbers yet.</p>;
  const top16 = (clear.length ? clear : ranked).slice(0, 16), list = all ? ranked : top16, shown = list.includes(s) ? list : [...list, s], top = Math.max(.8, ...shown.map(q => Math.abs(q.d ?? 0))), f = (v: number) => say(s.k, v), recent = s.games.map(g => g.you).filter((v): v is number => v != null), now = recent.slice(-10), before = recent.slice(-50, -10), w = s.games.filter(g => g.won).length, l = s.games.filter(g => g.won === false).length;
  return <div className="why"><div className="whylist"><div className="whyhead" aria-hidden="true"><span>More when you lose</span><span>More when you win</span></div>
    {shown.map((q, i) => { const d = clamp((q.d ?? 0) / top, -1, 1); return <button type="button" data-plain key={q.k} aria-pressed={q === s} onClick={() => { setK(q.k); onPick?.(q.k); }}><b>{q.name}</b><span><m.i initial={{ left: '50%', right: '50%' }} animate={{ left: `${50 + Math.min(0, d) * 50}%`, right: `${50 - Math.max(0, d) * 50}%` }} transition={{ ...spring, delay: Math.min(.4, i * .025) }} /></span></button>; })}
    {ranked.length > top16.length ? <button type="button" className="whyall" onClick={() => setAll(!all)}>{all ? 'Show the biggest gaps' : `Show all ${ranked.length} stats`}</button> : null}</div>
    <div className="whymain"><div className="card"><h2>{s.name}</h2><p className="muted">{s.help}{s.dir < 0 ? ' Lower is better.' : ''}</p>{w < FEW || l < FEW ? <p className="muted">You have {w} wins and {l} losses here. With fewer than {FEW} of each, don't read much into the gap.</p> : null}<Piles s={s} say={f} /></div>
      <div className="card"><div className="dh"><h2>Over time</h2>{now.length === 10 && before.length >= 10 ? <p className="whynow">Last 10 games <b><Num>{f(mean(now))}</Num></b>, the {before.length} before <b><Num>{f(mean(before))}</Num></b></p> : null}</div><Trend key={s.k} name={s.name} games={s.games} dir={s.dir} say={f} /></div></div></div>;
}
