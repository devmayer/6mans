// Your win rate, and the games behind it: every win is a step up and every loss a step down.
import { useState } from 'react';
import * as m from 'motion/react-m';
import { Num, Pick } from './bits';
import { Climb, Said, type Played } from './Climb';

export interface FormProps { games: Played[]; note: string }   // oldest first
export function Form({ games, note }: FormProps) {
  const [size, setSize] = useState(games.length > 50 ? 50 : 0), [hit, setHit] = useState<Played | null>(null), list = size ? games.slice(-size) : games, w = list.filter(g => g.won).length, rate = Math.round(100 * w / (list.length || 1));
  return <div className="cform"><div className="cring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52" /><m.circle className="won" cx="60" cy="60" r="52" initial={{ pathLength: 0 }} animate={{ pathLength: rate / 100 }} transition={{ duration: .9, ease: [.2, .8, .3, 1] }} transform="rotate(-90 60 60)" /></svg><div><b><Num>{`${rate}%`}</Num></b><span>won</span></div></div>
    <div className="cformmain"><div className="dh"><h2>You win {rate >= 55 ? 'more than you lose' : rate <= 45 ? 'less than you lose' : 'about as often as you lose'}</h2>{games.length > 20 ? <Pick name="Games" value={size} set={v => { setHit(null); setSize(v); }} of={[20, 50].filter(n => n < games.length).map(n => ({ key: n, label: `Last ${n}` })).concat({ key: 0, label: 'All' })} /> : null}</div>
      <p role="status">{hit ? <Said g={hit} /> : <>{w} wins and {list.length - w} losses. {note}</>}</p>
      <Climb list={list} onHit={setHit} />
      <p className="muted small">Wins minus losses, newest on the right. Filled steps are wins, outlined ones are losses. Click a game to open it.</p></div></div>;
}
