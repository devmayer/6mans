// A session next to your usual: every stat on one scale with your usual in the middle. Picking one shows it game by game.
import { useState } from 'react';
import * as m from 'motion/react-m';
import { clamp, spring } from './bits';
import { Trend, type Game } from './Trend';

export interface UsualRow { k: string; name: string; help: string; dir: number; now: number; usual: number | null; spread: number; games: Game[] }   // spread: how much this normally moves by chance
export interface UsualProps { rows: UsualRow[]; say: (k: string, v: number) => string; label: string; note: string }
const far = (r: UsualRow) => r.usual == null || !r.spread ? 0 : clamp((r.now - r.usual) / r.spread, -2.5, 2.5) * (r.dir || 1);
export function Usual({ rows, say, label, note }: UsualProps) {
  const list = [...rows].sort((a, b) => far(b) - far(a)), many = (rows[0]?.games.length ?? 0) > 1, [k, setK] = useState(() => [...rows].sort((a, b) => Math.abs(far(b)) - Math.abs(far(a)))[0]?.k), s = rows.find(r => r.k === k) ?? rows[0];
  if (!s) return <p className="muted">These games have no numbers yet.</p>;
  return <div className={many ? 'usual2 two' : 'usual2'}><div className="usuals"><div className="ushead" aria-hidden="true"><span /><span>{label}</span><span>Worse</span><span>Better</span><span>Usual</span></div>
    {list.map((r, i) => { const d = far(r), c = !r.dir || Math.abs(d) < 1 ? '' : d > 0 ? 'w' : 'l', word = r.usual == null ? '' : c === 'w' ? ', better than usual' : c === 'l' ? ', worse than usual' : ', about usual'; return <button type="button" data-plain key={r.k} className={c} aria-pressed={r === s} aria-label={`${r.name}: ${say(r.k, r.now)}${r.usual == null ? '' : `, usually ${say(r.k, r.usual)}`}${word}`} onClick={() => setK(r.k)}><b>{r.name}</b><strong>{say(r.k, r.now)}</strong><span className="ustrack">{r.usual == null ? null : <><u /><m.i initial={{ left: '50%' }} animate={{ left: `${50 + d * 19}%` }} transition={{ ...spring, delay: Math.min(.4, i * .03) }} /></>}</span><em>{r.usual == null ? '-' : say(r.k, r.usual)}</em></button>; })}</div>
    <div className="usmain"><h3>{s.name}</h3><p className="muted">{s.help}{s.dir < 0 ? ' Lower is better.' : ''}</p>{many ? <Trend key={s.k} name={s.name} games={s.games} dir={s.dir} usual={s.usual} say={v => say(s.k, v)} height={300} /> : null}<p className="muted">{note}</p></div></div>;
}
