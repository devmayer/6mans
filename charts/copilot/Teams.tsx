// The two teams of one match, stat by stat: bars that meet in the middle. The bigger the lead, the brighter the side.
import { useState } from 'react';
import * as m from 'motion/react-m';
import { Num, Pick, spring } from './bits';

export interface TeamRow { k: string; name: string; topic: string; a: number; b: number; sayA: string; sayB: string; help?: string }
export function Teams({ rows, names }: { rows: TeamRow[]; names: [string, string] }) {
  const topics = [...new Set(rows.map(r => r.topic))], [topic, setTopic] = useState(topics[0]!), list = rows.filter(r => r.topic === topic);
  return <div className="teams"><div className="tehead"><b className="tea">{names[0]}</b><Pick name="Topic" value={topic} set={setTopic} of={topics.map(t => ({ key: t, label: t }))} /><b className="teb">{names[1]}</b></div>
    <ul>{list.map((r, i) => { const all = r.a + r.b, p = all ? r.a / all : .5, top = Math.max(r.a, r.b) || 1; return <li key={r.name} title={r.help}><strong className={p > .5 ? 'most' : ''}><Num>{r.sayA}</Num></strong><span className="tebar tea"><m.i initial={{ width: 0 }} animate={{ width: `${100 * r.a / top}%`, opacity: p >= .5 ? 1 : .45 }} transition={{ ...spring, delay: i * .03 }} /></span><span>{r.name}</span><span className="tebar teb"><m.i initial={{ width: 0 }} animate={{ width: `${100 * r.b / top}%`, opacity: p <= .5 ? 1 : .45 }} transition={{ ...spring, delay: i * .03 }} /></span><strong className={p < .5 ? 'most' : ''}><Num>{r.sayB}</Num></strong></li>; })}</ul></div>;
}
