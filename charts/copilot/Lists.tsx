// Every playlist on one row, so they're easy to compare. A row opens to all of its games.
import { useState } from 'react';
import { AnimatePresence } from 'motion/react';
import * as m from 'motion/react-m';
import { Num, Pick, many, spring } from './bits';
import { Climb, Said, type Played } from './Climb';

interface Row { key: string; name: string; short: string; icon?: string; total: number; games: Played[]; stats: { name: string; v: number | null; say: string }[] }   // games oldest first
export interface ListsProps { rows: Row[]; only: (key: string) => void }
const won = (r: Row) => r.games.filter(g => g.won).length, rate = (r: Row) => r.games.length ? 100 * won(r) / r.games.length : 0;

/** The last 20 games, small: up for a win, down for a loss. */
function Small({ games }: { games: Played[] }) {
  const last = games.slice(-20); return <svg className="lsmall" viewBox="0 0 200 34" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="200" y1="17" y2="17" />{last.map((g, i) => <m.rect key={g.to} className={`st ${g.won ? 'w' : 'l'}`} x={(20 - last.length + i) * 10 + 1.5} width="7" rx="1.5" initial={{ height: 0, y: 17 }} animate={{ height: 13, y: g.won ? 3 : 18 }} transition={{ ...spring, delay: i * .015 }} />)}</svg>;
}
function Open({ r, only }: { r: Row; only: () => void }) {
  const [hit, setHit] = useState<Played | null>(null), w = won(r);
  return <m.div className="lopen" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={spring}><div>
    <div className="dh"><p role="status">{hit ? <Said g={hit} /> : `${many(w, 'win')} and ${many(r.games.length - w, 'loss', 'losses')}. Point at a game to see it, click to open it.`}</p><button type="button" onClick={only}>All stats for {r.name}</button></div>
    <Climb list={r.games} height={190} onHit={setHit} /></div></m.div>;
}
export function Lists({ rows, only }: ListsProps) {
  const [sort, setSort] = useState('games'), [on, setOn] = useState<string | null>(null), tops = rows[0]!.stats.map((_, i) => Math.max(...rows.map(r => r.stats[i]!.v ?? 0)) || 1);
  const list = [...rows].sort((a, b) => sort === 'games' ? b.total - a.total : Number(b.games.length >= 10) - Number(a.games.length >= 10) || rate(b) - rate(a));
  return <div className="lists"><div className="dubar"><p>{rows.reduce((n, r) => n + r.total, 0)} games in {rows.length} playlists. Click one to see its games.</p><Pick name="Order" value={sort} set={setSort} of={[{ key: 'games', label: 'Most played' }, { key: 'rate', label: 'Best win rate' }]} /></div>
    <div className="lhead" aria-hidden="true"><span>Playlist</span><span>Won</span><span>Last 20 games</span>{rows[0]!.stats.map(s => <span key={s.name}>{s.name}</span>)}</div>
    <ul>{list.map(r => <m.li layout="position" key={r.key} transition={spring} className={on === r.key ? 'on' : ''}><button type="button" data-plain aria-expanded={on === r.key} onClick={() => setOn(on === r.key ? null : r.key)}>
      <span className="lname">{r.icon ? <img src={r.icon} alt="" /> : <i>{r.short}</i>}<span><b>{r.name}</b><small>{many(r.total, 'game')}</small></span></span>
      <span className="lrate"><b>{r.games.length ? <Num>{`${Math.round(rate(r))}%`}</Num> : '-'}</b><small>{won(r)} - {r.games.length - won(r)}</small><i><m.u initial={{ width: 0 }} animate={{ width: `${rate(r)}%` }} transition={spring} /></i></span>
      <Small games={r.games} />
      {r.stats.map((s, i) => <span key={s.name} className="lstat"><small>{s.name}</small><b>{s.say}</b><i><m.u initial={{ width: 0 }} animate={{ width: `${100 * (s.v ?? 0) / tops[i]!}%` }} transition={spring} /></i></span>)}
    </button><AnimatePresence initial={false}>{on === r.key && r.games.length ? <Open r={r} only={() => only(r.key)} /> : null}</AnimatePresence></m.li>)}</ul></div>;
}
