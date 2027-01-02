// The live cards that compare amounts: who has the ball, your boost, team against team, and how time was spent.
import { useState, type ReactNode } from 'react';
import { Num, TEAM, useBox, type Who } from './bits';

interface Holder extends Who { ball: number }
/** Possession as one ring: your team on the left, them on the right, and in each half who had the ball for how long. */
export function Ring({ held, team, players }: { held: number | null; team: number; players: Holder[] }) {
  const [box, w, h] = useBox<HTMLDivElement>(), [on, setOn] = useState('');
  if (held == null) return <p className="muted">Fills in once the ball is hit.</p>;
  const ours = players.filter(p => p.team === team).sort((a, b) => b.ball - a.ball), theirs = players.filter(p => p.team !== team).sort((a, b) => b.ball - a.ball), all = players.reduce((a, p) => a + p.ball, 0) || 1, wide = w > 1.25 * h, size = Math.max(0, wide ? Math.min(h, w * .46) : Math.min(w, h * .55)), lit = players.find(p => p.id === on); let at = 0;
  const shade = (p: Holder) => 1 - .24 * (p.team === team ? ours : theirs).indexOf(p), parts = [...theirs, ...[...ours].reverse()].map(p => { const v = 100 * p.ball / all, from = at; at += v; return { p, v, from }; });
  const row = (p: Holder) => <li key={p.id} className={on && on !== p.id ? 'dim' : ''} onMouseEnter={() => setOn(p.id)}><i style={{ background: TEAM[p.team], opacity: shade(p) }} /><span>{p.you ? 'You' : p.name}</span><b>{Math.round(p.ball)} s</b></li>;
  return <div className={`nring${wide ? ' wide' : ''}`} ref={box} onMouseLeave={() => setOn('')}>
    {size ? <div style={{ width: size, height: size }}><svg viewBox="0 0 120 120" role="img" aria-label={`Your team had the ball ${Math.round(held)}% of the time`}><circle className="nback" cx="60" cy="60" r="50" />
      {parts.map(({ p, v, from }) => <circle key={p.id} className={`narc${on && on !== p.id ? ' dim' : ''}`} cx="60" cy="60" r="50" pathLength="100" stroke={TEAM[p.team]} onMouseEnter={() => setOn(p.id)} style={{ strokeDasharray: `${Math.max(0, v - .9)} 100`, strokeDashoffset: -from, strokeOpacity: shade(p) }} />)}</svg>
      <p>{lit ? <><b>{Math.round(lit.ball)} s</b><span>{lit.you ? 'You' : lit.name}</span></> : <><b><Num>{`${Math.round(held)}%`}</Num></b><span>your team</span></>}</p></div> : null}
    <ul>{ours.map(row)}</ul><ul>{theirs.map(row)}</ul>
  </div>;
}

interface Boost { boost: number; empty: number; full: number; slow: number; fast: number | null; fast_share: number; fast_boost: number; small: number; big: number }
function Dial({ v, name, big }: { v: number; name?: string; big?: boolean }) {
  return <div className={`ndial${big ? ' mega' : ''}${v < 12 ? ' low' : ''}`}><svg viewBox="0 0 120 104" role="img" aria-label={`${name ?? 'Your'} boost: ${v}`}>
    <path className="nback" d="M24.600 95.400A50 50 0 1 1 95.400 95.400" /><path className="nfill" pathLength="100" d="M24.600 95.400A50 50 0 1 1 95.400 95.400" style={{ strokeDasharray: `${v} 200`, strokeOpacity: v ? 1 : 0 }} /></svg><p><b>{v}</b>{name ? <span>{name}</span> : null}</p></div>;
}
export function Tank({ now, usual, mates, last }: { now: Boost | null; usual: { empty: number; full: number; slow: number }; mates: { id: string; name: string; boost: number }[]; last: number | null }) {
  if (!now) return <p className="muted">Shown while you play.</p>;
  const meter = (m: string, label: string, v: number, was: number, limit: number) => <button type="button" data-plain data-m={m} className={`nmeter${v >= limit ? ' bad' : ''}`} title={`Your usual is ${Math.round(was)}%. Click to chart ${m}.`}><span>{label}</span><i><u style={{ width: `${Math.min(100, v)}%` }} />{was ? <em style={{ left: `${Math.min(100, was)}%` }} /> : null}</i><b><Num>{`${v}%`}</Num></b></button>;
  const fact = (v: ReactNode, say: string, bad?: boolean) => <div className={bad ? 'bad' : ''}><b>{v}</b><span>{say}</span></div>;
  return <div className="ntank"><div className="ndials"><Dial big v={now.boost} />{mates.length ? <div>{mates.map(p => <Dial key={p.id} v={p.boost} name={p.name} />)}</div> : null}</div>
    <div className="nmeters"><h4>Your last minute</h4>{meter('boost', 'Out of boost', now.empty, usual.empty, Math.max(30, usual.empty * 1.6))}{meter('boost', 'Full tank', now.full, usual.full, 25)}{meter('speed', 'Driving slowly', now.slow, usual.slow, Math.max(65, usual.slow + 20))}</div>
    {now.fast == null ? null : <div className="nfacts"><h4>This match</h4>{fact(<Num>{`${Math.round(now.fast)} s`}</Num>, 'supersonic')}{fact(<Num>{now.fast_boost}</Num>, 'wasted at top speed', now.fast_boost >= 100)}{fact(<Num>{now.small}</Num>, 'small pads')}{fact(<Num>{now.big}</Num>, 'big boosts')}</div>}
    <p className="muted">{last == null ? 'No touch yet.' : `Last touch ${last} s ago.`}</p></div>;
}

/** Every stat as two bars that grow away from the middle. The side that leads is bright. */
export function Duel({ rows, team }: { rows: { name: string; a: number; b: number; say?: string; off?: boolean }[]; team: number }) {
  const show = (v: number, s?: string) => s === '%' ? `${v.toFixed(0)}%` : s === 's' ? `${Math.round(v)} s` : String(Math.round(v));
  return <div className="nduel">{rows.map(r => { const sum = r.a + r.b, side = (v: number, o: number, t: number, left: boolean) => <i data-to={left ? 'l' : 'r'}><u style={{ width: `${sum ? 100 * v / sum : 0}%`, background: TEAM[t], opacity: v < o ? .42 : 1 }} /></i>;
    return <div key={r.name}><b className={r.a < r.b ? 'less' : ''}><Num>{show(r.a, r.say)}</Num></b>{side(r.a, r.b, team, true)}<span>{r.name}</span>{side(r.b, r.a, 1 - team, false)}<b className={r.b < r.a ? 'less' : ''}><Num>{show(r.b, r.say)}</Num></b></div>; })}</div>;
}

interface Own extends Who { v: number[] }
const HUES: Record<string, string[]> = { lvl: ['#f0605f', '#e8a23d', '#3fbfae', '#52a8ff'], spd: ['#5b6a86', '#3f8fe0', '#7ff0ff'], air: ['#4b7bd6', '#a97bf0', '#58e0d0'] };
/** How time was split, one strip for each player you have numbers for. Or plain amounts, one bar each. */
export function Parts({ kind, names, players }: { kind: string; names: string[]; players: Own[] }) {
  const [on, setOn] = useState(-1), hue = HUES[kind]; if (!players.length) return <p className="muted">Shown while you play.</p>;
  if (hue) return <div className="nparts" onMouseLeave={() => setOn(-1)}><p>{names.map((n, i) => <span key={n} className={on >= 0 && on !== i ? 'dim' : ''} onMouseEnter={() => setOn(i)}><i style={{ background: hue[i] }} />{n}</span>)}</p>
    {players.map(p => { const sum = p.v.reduce((a, b) => a + b, 0) || 1; return <div key={p.id}><span>{p.you ? 'You' : p.name}</span><div>{p.v.map((v, i) => <i key={i} className={on >= 0 && on !== i ? 'dim' : ''} onMouseEnter={() => setOn(i)} style={{ flexGrow: v / sum, background: hue[i] }} title={`${names[i]}: ${Math.round(100 * v / sum)}%`}>{v / sum > .1 || on === i ? <b>{Math.round(100 * v / sum)}%</b> : null}</i>)}</div></div>; })}</div>;
  const top = Math.max(1, ...players.flatMap(p => p.v));
  return <div className="nbars">{names.map((n, i) => <section key={n}><h4>{n}</h4>{players.map((p, k) => <div key={p.id}><span>{p.you ? 'You' : p.name}</span><i><u style={{ width: `${100 * p.v[i]! / top}%`, background: TEAM[p.team], opacity: k ? .55 : 1 }} /></i><b><Num>{Math.round(p.v[i]!).toLocaleString()}</Num></b></div>)}</section>)}</div>;
}
