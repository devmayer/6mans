// Under pressure: how your win rate moves with what happens in a game, when the goals come, and how long you should play.
import { useState } from 'react';
import { AnimatePresence } from 'motion/react';
import * as m from 'motion/react-m';
import { many, moment, spring, useWidth } from './bits';
import { type Played } from './Climb';

interface Set { name: string; sub?: string; games: Played[] }
interface Minute { name: string; us: number; them: number; games: Played[] }
export interface PressureProps { usual: number; sits: Set[]; runs: (Set & { kind: string })[]; note: string; minutes: Minute[]; goals: string; spot: Set[]; after: Set[]; fade: string }
const FEW = 10, wins = (g: Played[]) => g.filter(x => x.won).length, rate = (g: Played[]) => g.length ? 100 * wins(g) / g.length : 0, record = (g: Played[]) => `${wins(g)} won, ${g.length - wins(g)} lost`;
/** The range your real win rate is likely in, counting luck. Small samples give a wide one. */
function range(g: Played[]) { const n = g.length, p = wins(g) / n, z = 1.96, a = 1 + z * z / n, mid = (p + z * z / (2 * n)) / a, half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / a; return [100 * Math.max(0, mid - half), 100 * Math.min(1, mid + half)] as const; }

function Behind({ games }: { games: Played[] }) {
  const [all, setAll] = useState(false), list = [...games].sort((a, b) => b.at - a.at);
  return <m.div className="prgames" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={spring}><div>{(all ? list : list.slice(0, 8)).map(g => <a key={g.to} href={g.to} className={g.won ? 'w' : 'l'}><b>{g.won ? 'Won' : 'Lost'} {g.score}</b><span>{g.list}</span><small>{moment(g.at)}</small></a>)}{list.length > 8 ? <button type="button" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${list.length}`}</button> : null}</div></m.div>;
}
/** Win rates as points with the range luck allows, against your usual. */
function Rates({ sets, usual, open, set }: { sets: Set[]; usual: number; open: string | null; set: (k: string | null) => void }) {
  return <ul className="prrates">{sets.map((s, i) => { const n = s.games.length, few = n < FEW, r = rate(s.games), [lo, hi] = n ? range(s.games) : [0, 100], c = few ? 'few' : lo > usual ? 'w' : hi < usual ? 'l' : '', on = open === s.name; return <li key={s.name} className={c}><button type="button" data-plain disabled={!n} aria-expanded={on} onClick={() => set(on ? null : s.name)}><span><b>{s.name}</b><small>{s.sub ? `${s.sub} ` : ''}{many(n, 'game')}</small></span>
    <span className="prtrack"><em style={{ left: `${usual}%` }} />{n ? <><m.u initial={{ left: `${usual}%`, right: `${100 - usual}%` }} animate={{ left: `${lo}%`, right: `${100 - hi}%` }} transition={{ ...spring, delay: Math.min(.4, i * .03) }} /><m.i initial={{ left: `${usual}%` }} animate={{ left: `${r}%` }} transition={{ ...spring, delay: Math.min(.4, i * .03) }} /></> : null}</span>
    <strong>{!n ? '-' : few ? `${wins(s.games)} of ${n}` : `${Math.round(r)}%`}</strong></button><AnimatePresence initial={false}>{on ? <Behind games={s.games} /> : null}</AnimatePresence></li>; })}</ul>;
}
function Goals({ minutes, open, set }: { minutes: Minute[]; open: string | null; set: (k: string | null) => void }) {
  const [box, W] = useWidth<HTMLDivElement>(), top = Math.max(1, ...minutes.flatMap(x => [x.us, x.them])), H = 268, mid = 120, tall = 90, step = W / minutes.length, wide = Math.min(74, step * .62), on = minutes.find(x => x.name === open);
  return <><div ref={box} className="prgoals">{W ? <svg width={W} height={H} role="group" aria-label="Goals by minute, yours above and theirs below">{minutes.map((x, i) => { const cx = (i + .5) * step, d = x.us - x.them, has = x.us + x.them > 0; return <g key={x.name} role="button" tabIndex={has ? 0 : -1} aria-expanded={open === x.name} aria-label={`${x.name}: ${x.us} for, ${x.them} against`} className={open === x.name ? 'on' : ''} onClick={() => has && set(open === x.name ? null : x.name)} onKeyDown={e => { if (has && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); set(open === x.name ? null : x.name); } }}>
      <rect className="col" x={i * step + 2} width={Math.max(0, step - 4)} y="0" height={H} rx="6" />
      <m.rect className="us" x={cx - wide / 2} width={wide} rx="4" initial={{ y: mid, height: 0 }} animate={{ y: mid - tall * x.us / top, height: tall * x.us / top }} transition={{ ...spring, delay: i * .04 }} /><m.rect className="them" x={cx - wide / 2} width={wide} rx="4" y={mid + 2} initial={{ height: 0 }} animate={{ height: tall * x.them / top }} transition={{ ...spring, delay: i * .04 }} />
      <text x={cx} y={mid - tall * x.us / top - 7} textAnchor="middle">{x.us}</text><text x={cx} y={mid + 18 + tall * x.them / top} textAnchor="middle">{x.them}</text><text className={`net ${d > 0 ? 'win' : d < 0 ? 'loss' : ''}`} x={cx} y={H - 6} textAnchor="middle">{W < 560 ? '' : `${x.name} `}{d ? `${d > 0 ? '+' : '−'}${Math.abs(d)}` : 'even'}</text></g>; })}<line className="mid" x2={W} y1={mid + 1} y2={mid + 1} /></svg> : null}</div>
    {W && W < 560 ? <div className="prnames" aria-hidden="true">{minutes.map(x => <span key={x.name}>{x.name.replace(' minute', '')}</span>)}</div> : null}<AnimatePresence initial={false}>{on ? <Behind key={on.name} games={on.games} /> : null}</AnimatePresence></>;
}
export function Pressure({ usual, sits, runs, note, minutes, goals, spot, after, fade }: PressureProps) {
  const [open, set] = useState<string | null>(null), run = runs.find(r => r.name === open);
  return <div className="press"><div><section className="card"><h2>How often you win when...</h2><p className="muted">The line is your usual, {usual}%. The wider the bar, the more of it could be luck. Colored means it's more than luck. Click one for its games.</p><Rates sets={sits} usual={usual} open={open} set={set} /></section>
    {runs.length ? <section className="card"><h2>Best run and worst slide</h2><div className="prruns">{runs.map(r => <button type="button" data-plain key={r.name} className={r.kind} aria-expanded={open === r.name} onClick={() => set(open === r.name ? null : r.name)}><span><b>{r.name}</b><small>{r.sub}</small></span><strong>{record(r.games)}</strong><span className="prbox" aria-hidden="true">{r.games.map(g => <i key={g.to} className={g.won ? 'w' : 'l'} />)}</span></button>)}</div><AnimatePresence initial={false}>{run ? <Behind key={run.name} games={run.games} /> : null}</AnimatePresence>{note ? <p>{note}</p> : null}</section> : null}</div>
    <div><section className="card"><h2>When the goals happen</h2><p className="muted">Yours go up, theirs go down.</p><Goals minutes={minutes} open={open} set={set} />{goals ? <p>{goals}</p> : null}</section>
      <section className="card"><h2>Do you play worse after a while?</h2>{fade ? <p>{fade}</p> : null}<h3>As a session goes on</h3><Rates sets={spot} usual={usual} open={open} set={set} /><h3>Right after a win or a loss</h3><Rates sets={after} usual={usual} open={open} set={set} /></section></div></div>;
}
