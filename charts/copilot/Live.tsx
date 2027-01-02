// The numbers of a match recorded live: yours next to your own earlier matches, and everyone's next to each other.
import { useMemo, useState } from 'react';
import * as m from 'motion/react-m';
import { Num, clamp, clock, day, spring, useWidth } from './bits';

interface Player { id: string; name: string; you: boolean; team: number; s: Record<string, number | undefined> }
interface Past { id: string; epoch: number; won: boolean | null; s: Record<string, number | undefined> }
export interface LiveProps { players: Player[]; past: Past[]; kind: string; duration: number }
interface Stat { key: string; name: string; way: number; say: (v: number) => string; small?: (v: number) => string; what: string }

const mid = (a: number[]) => { const s = [...a].sort((x, y) => x - y), i = s.length >> 1; return s.length % 2 ? s[i]! : (s[i - 1]! + s[i]!) / 2; };
/** Dots that would touch move up or down, so each one can be seen. */
function spread(xs: number[], r: number, most: number) {
  const put: [number, number][] = []; return xs.map(x => { let y = 0; for (let k = 0; k < 40; k++) { const t = (k % 2 ? 1 : -1) * Math.ceil(k / 2) * r * .9; y = t; if (Math.abs(t) <= most && !put.some(([a, b]) => Math.hypot(a - x, b - t) < 2 * r)) break; } y = clamp(y, -most, most); put.push([x, y]); return y; });
}
function Strip({ stat, players, past }: { stat: Stat; players: Player[]; past: Past[] }) {
  const [box, w] = useWidth<HTMLDivElement>(), [hit, setHit] = useState<Past | null>(null), you = players.find(p => p.you) ?? players[0]!, v = you.s[stat.key]!, H = 92, pad = 16;
  const list = useMemo(() => past.filter(g => g.s[stat.key] != null), [past, stat.key]), all = [...list.map(g => g.s[stat.key]!), ...players.map(p => p.s[stat.key]).filter((x): x is number => x != null)];
  const lo = Math.min(...all), hi = Math.max(...all), x = (n: number) => pad + (w - 2 * pad) * (hi > lo ? (n - lo) / (hi - lo) : .5), ys = useMemo(() => spread(list.map(g => x(g.s[stat.key]!)), 4, 36), [list, w, lo, hi]);
  const usual = list.length >= 5 ? mid(list.map(g => g.s[stat.key]!)) : null, off = usual == null ? 0 : v - usual, close = usual == null || Math.abs(off) < .08 * Math.max(usual, hi - lo), good = off * stat.way > 0, word = usual == null ? '' : close ? 'Like usual' : `${off > 0 ? 'More' : 'Less'} than usual`;
  return <div className="lvrow" onMouseLeave={() => setHit(null)}>
    <div className="lvsay"><span>{stat.name}</span><b><Num>{stat.say(v)}</Num>{stat.small ? <small>{stat.small(v)}</small> : null}</b>{usual == null ? null : <em className={close || !stat.way ? '' : good ? 'lvgood' : 'lvbad'}>{word}<small>{stat.say(usual)}</small></em>}</div>
    <div className="lvplot" ref={box}>{w ? <svg width={w} height={H} role="group" aria-label={`${stat.name}: ${stat.what}`}>
      <line x1={pad} x2={w - pad} y1={H / 2} y2={H / 2} />
      {list.map((g, i) => <m.a key={g.id} href={`#/replay/${encodeURIComponent(g.id)}`} tabIndex={-1} className={g.won ? 'w' : 'l'} onMouseEnter={() => setHit(g)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(.5, i * .008) }}><circle cx={x(g.s[stat.key]!)} cy={H / 2 + ys[i]!} r="9" className="grab" /><circle cx={x(g.s[stat.key]!)} cy={H / 2 + ys[i]!} r={hit === g ? 7 : 4} /></m.a>)}
      {usual == null ? null : <path className="usual" d={`M${x(usual)} 5V${H - 5}`} />}
      {players.filter(p => p !== you && p.s[stat.key] != null).map(p => <m.g key={p.id} className="mate" initial={{ x: w / 2, y: H / 2 }} animate={{ x: x(p.s[stat.key]!), y: H / 2 }} transition={spring}><circle r="8" /><text y="-14" textAnchor={x(p.s[stat.key]!) > w - 60 ? 'end' : x(p.s[stat.key]!) < 60 ? 'start' : 'middle'}>{p.name}</text></m.g>)}
      <m.g className="you" initial={{ x: x(usual ?? v), y: H / 2 }} whileInView={{ x: x(v), y: H / 2 }} viewport={{ once: true }} transition={{ ...spring, delay: .25 }}><circle r="10" /></m.g>
    </svg> : null}<p role="status">{hit ? <>{day(hit.epoch)}, {hit.won == null ? 'no result' : hit.won ? 'won' : 'lost'}: <b>{stat.say(hit.s[stat.key]!)}</b></> : stat.what}</p></div>
  </div>;
}
function Everyone({ players }: { players: Player[] }) {
  const [on, setOn] = useState<string | null>(null), ROWS: [string, string, (v: number) => string][] = [['touches', 'Touches', v => `${v}`], ['on_ball', 'Time on ball', v => `${Math.round(v)} s`], ['demos', 'Demolished someone', v => `${v}`], ['deaths', 'Got demolished', v => `${v}`]];
  const held = [0, 1].map(t => players.find(p => p.team === t)?.s.held), shown = ROWS.filter(([k]) => players.some(p => p.s[k]));
  return <div className="lvall" onMouseLeave={() => setOn(null)}>
    {held[0] != null && held[1] != null ? <div className="lvheld"><span><b><Num>{`${Math.round(held[0])}%`}</Num></b> Blue</span><strong>Had the ball</strong><span>Orange <b><Num>{`${100 - Math.round(held[0])}%`}</Num></b></span><div>{held.map((v, t) => <m.i key={t} data-side={t} initial={{ flexGrow: 50 }} whileInView={{ flexGrow: v }} viewport={{ once: true }} transition={spring} />)}</div></div> : null}
    <div className="lvgrid">{shown.map(([k, name, say]) => { const top = Math.max(...players.map(p => p.s[k] ?? 0)) || 1; return <section key={k}><h3>{name}</h3><ul>{[...players].sort((a, b) => (b.s[k] ?? 0) - (a.s[k] ?? 0)).map(p => <li key={p.id} data-side={p.team} className={`${p.you ? 'lvyou' : ''}${on && on !== p.id ? ' dim' : ''}`} onMouseEnter={() => setOn(p.id)}><span>{p.you ? 'You' : p.name}</span><i><m.u initial={{ width: 0 }} whileInView={{ width: `${100 * (p.s[k] ?? 0) / top}%` }} viewport={{ once: true }} transition={spring} /></i><b>{say(p.s[k] ?? 0)}</b></li>)}</ul></section>; })}</div>
  </div>;
}
export function Live({ players, past, kind, duration }: LiveProps) {
  const time = (v: number) => clock(duration * v / 100), pct = (v: number) => `${Math.round(v)}%`, own = players.filter(p => p.s.avg_boost != null || p.s.avg_speed != null), you = own.find(p => p.you) ?? own[0];
  const GROUPS: [string, Stat[]][] = [['Boost', [{ key: 'avg_boost', name: 'In the tank', way: 1, say: v => `${Math.round(v)}`, what: 'How much boost you had on average, from 0 to 100.' }, { key: 'pct_zero_boost', name: 'Empty', way: -1, say: pct, small: time, what: 'Time with no boost at all.' }, { key: 'pct_full_boost', name: 'Full', way: 0, say: pct, small: time, what: 'Time with a full tank.' }]],
    ['Speed', [{ key: 'avg_speed', name: 'On average', way: 1, say: v => `${Math.round(v * .036)} km/h`, what: 'How fast you drove.' }, { key: 'pct_supersonic', name: 'Supersonic', way: 1, say: pct, small: time, what: 'Time at top speed.' }, { key: 'pct_slow', name: 'Slow', way: -1, say: pct, small: time, what: 'Time spent driving slowly.' }]]];
  return <div className="livenums">
    {you ? <><h2>Boost and speed</h2><p className="lvkey"><span><i className="you" />{you.you ? 'This match' : you.name}</span>{own.length > 1 ? <span><i className="mate" />{own.length > 2 ? 'Teammates' : 'Teammate'}</span> : null}{past.length ? <><span><i className="w" />{kind} you won</span><span><i className="l" />{kind} you lost</span>{past.length >= 5 ? <span><i className="usual" />Your usual</span> : null}</> : null}</p>
      <div className="lvcols">{GROUPS.map(([name, stats]) => { const list = stats.filter(s => you.s[s.key] != null); return list.length ? <section className="card" key={name}><h3>{name}</h3>{list.map(s => <Strip key={s.key} stat={s} players={own} past={you.you ? past : []} />)}</section> : null; })}</div></> : null}
    <h2>Ball and demos</h2><div className="card"><Everyone players={players} /></div>
  </div>;
}
