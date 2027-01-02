// You against them: every stat as a pull to your side or theirs. Opening one shows it game by game.
import { useMemo, useState } from 'react';
import { AnimatePresence } from 'motion/react';
import * as m from 'motion/react-m';
import { Num, Pick, clamp, mean, moment, spring, useWidth } from './bits';

export interface StatGame { at: number; to: string; you: number; them: number; won: boolean | null; score: string }
export interface Stat { k: string; name: string; help: string; dir: number; topic: string; a: number; b: number; t: number; games: StatGame[] }
export interface DuelsProps { stats: Stat[]; say: (k: string, v: number) => string }
const lead = (s: Stat) => (s.a - s.b) / (Math.max(Math.abs(s.a), Math.abs(s.b)) || 1) * (s.dir || 1), sure = (s: Stat) => Math.abs(s.t) >= 2.5;
const word = (s: Stat) => !sure(s) ? ['', 'About even'] : !s.dir ? ['', s.t > 0 ? 'You do more' : 'You do less'] : s.t * s.dir > 0 ? ['w', 'Better'] : ['l', 'Worse'];

/** One stat over the last games: your line and theirs, with the result under each game. */
function Games({ s, say }: { s: Stat; say: DuelsProps['say'] }) {
  const [box, W] = useWidth<HTMLDivElement>(), [at, setAt] = useState<number | null>(null), list = useMemo(() => s.games.slice(0, 40).reverse(), [s]), H = 190, L = 8, vals = list.flatMap(g => [g.you, g.them]), top = Math.max(...vals) || 1, low = Math.min(...vals), from = low > top * .4 ? low - (top - low) * .15 : 0;
  const step = (W - 2 * L) / list.length, x = (i: number) => L + (i + .5) * step, y = (v: number) => 14 + (1 - (v - from) / (top - from || 1)) * (H - 56), path = (k: 'you' | 'them') => `M${list.map((g, i) => `${x(i).toFixed(1)} ${y(g[k]).toFixed(1)}`).join('L')}`, g = at == null ? null : list[at];
  const win = list.filter(q => q.won).map(q => q.you), loss = list.filter(q => q.won === false).map(q => q.you), near = (px: number) => clamp(Math.floor((px - L) / step), 0, list.length - 1);
  return <div className="dugames"><p className="dusay" role="status">{g ? <><b>{moment(g.at)}</b> {g.won == null ? 'No result' : g.won ? 'Won' : 'Lost'} {g.score}. You {say(s.k, g.you)}, them {say(s.k, g.them)}.</> : <>{win.length && loss.length ? <>You average <b>{say(s.k, mean(win))}</b> in wins and <b>{say(s.k, mean(loss))}</b> in losses. </> : null}Point at a game to see it, click to open it.</>}</p>
    <div ref={box} style={{ height: H }} tabIndex={0} role="slider" aria-label={`${s.name}, game by game`} aria-valuemin={1} aria-valuemax={list.length} aria-valuenow={(at ?? list.length - 1) + 1} aria-valuetext={g ? `${moment(g.at)}, you ${say(s.k, g.you)}, them ${say(s.k, g.them)}` : ''}
      onPointerMove={e => setAt(near(e.clientX - e.currentTarget.getBoundingClientRect().left))} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)} onClick={() => { if (g) location.hash = g.to; }}
      onKeyDown={e => { const w = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (w) { e.preventDefault(); setAt(clamp((at ?? list.length) + w, 0, list.length - 1)); } else if (e.key === 'Enter' && g) location.hash = g.to; }}>
      {W ? <svg width={W} height={H} aria-hidden="true">{at == null ? null : <rect className="col" x={x(at) - step / 2} width={step} y="0" height={H} rx="4" />}
        {(['them', 'you'] as const).map(k => <g key={k} className={k}><line x1={L} x2={W - L} y1={y(mean(list.map(q => q[k])))} y2={y(mean(list.map(q => q[k])))} /><m.path d={path(k)} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: .7, ease: 'easeOut' }} />{list.map((q, i) => <circle key={i} cx={x(i)} cy={y(q[k])} r={at === i ? 6 : step > 14 ? 3.5 : 2} />)}</g>)}
        {list.map((q, i) => <rect key={i} className={q.won == null ? '' : q.won ? 'w' : 'l'} x={x(i) - Math.min(9, step * .36)} width={Math.min(18, step * .72)} y={H - 20} height="12" rx="3" />)}</svg> : null}</div>
    <p className="dukey muted"><span className="you">You</span><span className="them">Them</span><span>Dashed: average</span><span className="w">Won</span><span className="l">Lost</span></p></div>;
}

export function Duels({ stats, say }: DuelsProps) {
  const topics = ['All', ...new Set(stats.map(s => s.topic))], [topic, setTopic] = useState('All'), [order, setOrder] = useState('gap'), [open, setOpen] = useState<string | null>(null);
  const list = useMemo(() => { const l = stats.filter(s => topic === 'All' || s.topic === topic); return order === 'topic' ? l : [...l].sort((x, y) => order === 'worst' ? x.t * x.dir - y.t * y.dir || Math.abs(y.t) - Math.abs(x.t) : y.t * y.dir - x.t * x.dir || Math.abs(y.t) - Math.abs(x.t)); }, [stats, topic, order]);
  const good = stats.filter(s => word(s)[0] === 'w').length, bad = stats.filter(s => word(s)[0] === 'l').length;
  return <div className="duels"><div className="dubar"><p><b><Num>{good}</Num></b> better, <b><Num>{bad}</Num></b> worse, <b><Num>{stats.length - good - bad}</Num></b> about even</p><Pick name="Topic" value={topic} set={setTopic} of={topics.map(t => ({ key: t, label: t }))} /><Pick name="Order" value={order} set={setOrder} of={[{ key: 'gap', label: 'Best first' }, { key: 'worst', label: 'Worst first' }, { key: 'topic', label: 'By topic' }]} /></div>
    <div className="duhead" aria-hidden="true"><span /><span>You</span><span>Them ahead</span><span>You ahead</span><span>Them</span><span /></div>
    <ul>{list.map((s, i) => { const v = clamp(lead(s) * 1.6, -1, 1), [cls, say2] = word(s), on = open === s.k; return <m.li key={s.k} layout="position" transition={spring} className={`du ${cls} ${on ? 'on' : ''}`}>
      <button type="button" data-plain aria-expanded={on} onClick={() => setOpen(on ? null : s.k)}><span className="duname"><b>{s.name}</b><small>{s.help}{s.dir < 0 ? ' Lower is better.' : ''}</small></span><em>{say(s.k, s.a)}</em>
        <span className="dupull"><m.i initial={{ left: '50%', right: '50%' }} animate={{ left: `${50 + Math.min(0, v) * 50}%`, right: `${50 - Math.max(0, v) * 50}%` }} transition={{ ...spring, delay: Math.min(.5, i * .025) }} /><m.u initial={{ left: '50%' }} animate={{ left: `${50 + v * 50}%` }} transition={{ ...spring, delay: Math.min(.5, i * .025) }} /></span><em>{say(s.k, s.b)}</em><span className={`chip ${cls}`}>{say2}</span></button>
      <AnimatePresence initial={false}>{on ? <m.div className="duopen" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={spring}>{s.games.length > 1 ? <Games s={s} say={say} /> : <p className="muted">Not enough games recorded this.</p>}</m.div> : null}</AnimatePresence></m.li>; })}</ul></div>;
}
