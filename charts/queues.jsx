// The Queues page in React. The rest of 6mans hands over its data and helpers (T) and calls show() whenever something changed.
import { Suspense, lazy, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { roll } from '../inhouse/static/lab/roll.js';

let T;   // what the site hands over, see showReact in drawing.js
const Hours = lazy(() => import('./charts.jsx').then(m => ({ default: m.Hours })));
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const plural = (n, word) => T.count(n, word);

/* ---- small pieces ---- */
const Icon = ({ k }) => <svg className="icn" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" dangerouslySetInnerHTML={{ __html: T.icon(k).replace(/^<svg[^>]*>|<\/svg>$/g, '') }} />;
function Avatar({ p }) {
  const [lost, setLost] = useState('');
  return p.avatar && lost !== p.avatar ? <img className="av" src={p.avatar} alt="" loading="lazy" onError={() => setLost(p.avatar)} />
    : <span className="av" style={{ background: `hsl(${T.hue(p.id) * 47 % 360} 60% 72%)` }} aria-hidden="true">{p.name[0]}</span>;
}
/** Someone's own rank in Rocket League. size is players a side: a 2v2 queue shows their 2v2 rank. */
function Real({ p, size, all = T.S.real?.[p.id] }) {
  const keys = all ? Object.keys(all) : []; if (!keys.length) return null;
  const k = all[size] ? `${size}` : keys.sort((a, b) => all[b][0] - all[a][0] || all[b][2] - all[a][2])[0], [t] = all[k];
  return <span className="real" data-tip={T.realTip(k, all[k])}><img src={`/static/tiers/${t}.png`} alt={`Rocket League rank ${T.tier(t)}`} loading="lazy" />{T.tierShort(t)}{k === `${size}` ? null : <> <small>{k}v{k}</small></>}</span>;
}
const Rank = ({ p }) => !p.rank ? <span className="rank">Placing {p.placement[0]}/{p.placement[1]}</span>
  : <span className="rank">{p.rank.icon ? <img src={`/static/ranks/${p.rank.icon}.png`} alt={`Rank ${p.rank.name}`} title={`Rank ${p.rank.name}`} /> : <><i style={{ background: p.rank.color }} />{p.rank.name}</>}</span>;
/** Counts up from a moment. React leaves its text alone, so the digits can roll. */
function Clock({ from, rolls }) {
  const el = useRef(null);
  useLayoutEffect(() => {
    el.current.textContent = T.since(from);
    const t = setInterval(() => { const say = T.since(from); if (rolls) roll(el.current, say); else if (el.current.textContent !== say) el.current.textContent = say; }, 500);
    return () => clearInterval(t);
  }, [from, rolls]);
  return <span className="num" ref={el} />;
}
/** Waits for the server and can't be pressed twice meanwhile. */
function Act({ name, arg, icon, className, disabled, children }) {
  const [busy, setBusy] = useState(false), alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  return <button type="button" className={className} disabled={disabled || busy} onClick={async () => { setBusy(true); await T.act(name, arg); if (alive.current) setBusy(false); }}>{icon && <Icon k={icon} />}{children}</button>;
}
/** Players glide from their old spot to the new one, also from a queue up into their match. */
function useGlide(root) {
  const was = useRef(null);
  useLayoutEffect(() => {
    const at = root.current.getBoundingClientRect(), now = new Map();
    for (const x of root.current.querySelectorAll('[data-glide]')) { const r = x.getBoundingClientRect(); now.set(x.dataset.glide, [x, r.left - at.left, r.top - at.top]); }
    if (was.current && !calm.matches) for (const [k, [x, left, top]] of now) {
      const old = was.current.get(k), dx = old ? old[1] - left : 0, dy = old ? old[2] - top : 0;
      if (!old) x.animate([{ opacity: 0, transform: 'translateX(-12px)' }, { opacity: 1, transform: 'none' }], { duration: 260, easing: 'ease-out' });
      else if (Math.abs(dx) > 1 || Math.abs(dy) > 1) x.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], { duration: 360, easing: 'cubic-bezier(.2, .8, .2, 1)' });
    }
    was.current = now;
  });
}

/* ---- a match being played ---- */
const Names = ({ list, size }) => <ul>{list.map(p => <li key={p.id} data-glide={`m${p.id}`}><Avatar p={p} /><b>{p.name}</b><Real p={p} size={size} /></li>)}</ul>;
function Match({ m, me }) {
  const mine = me && m.players.some(p => p.id === me.id), size = m.players.length / 2, free = m.players.filter(p => p.team === null);
  const side = t => <div className={`t${t}`}><h3>{T.TEAMS[t]}{m.skill[t] ? <> <small>{m.skill[t]}</small></> : null}</h3><Names list={m.players.filter(p => p.team === t)} size={size} /></div>;
  const mid = <div className="vsmid"><p className="muted">{mine ? 'Your match' : m.queue}, #{m.id}</p><p className="vsclock num"><Clock from={m.phase === 'live' ? m.live_at : m.created_at} rolls /></p>
    <p className="muted small">{T.PHASE[m.phase]}{m.map ? `, ${m.map}` : ''}</p><a className={`btn over${mine ? ' go' : ''}`} href={T.here(`/match/${m.id}`)}><Icon k="out" />Open match</a></div>;
  return free.length === m.players.length ? <article className="vs pool">{mid}<Names list={free} size={size} /></article>
    : <article className="vs">{side(0)}{mid}{side(1)}{free.length ? <Names list={free} size={size} /> : null}</article>;
}

/* ---- a queue ---- */
const HOW = { balanced: 'balanced teams, ', random: 'random teams, ', captains: 'captains pick teams, ', vote: 'captains or random by vote, ' };
function MyRank({ id, r }) {
  const c = r.climb, at = c?.ranks[c.level], part = c?.next ? c.at * (c.ranks.length - 1) - c.level : 1;
  return <a className="myrank" href={T.here(`/player/${id}`)}>{at?.icon ? <img src={`/static/ranks/${at.icon}.png`} alt={`Rank ${at.name}`} /> : <span />}<span>You: <b className="num">{r.mmr}</b> MMR</span>
    <span className="muted small">{r.placement ? `${r.placement[0]} of ${r.placement[1]} placement matches` : c ? c.next ? `about ${plural(c.wins, 'win')} to ${c.next}` : 'Top rank' : ''}</span>
    {c ? <span className="bar" style={{ '--at': `${(100 * part).toFixed(1)}%`, '--tone': at.color }}><i /></span> : null}</a>;
}
function Queue({ q, me, demo }) {
  const n = q.players.length, size = q.config.team_size, mine = me?.match, inIt = me && q.players.some(p => p.id === me.id), full = useRef(null), before = useRef(n);
  useEffect(() => { if (before.current !== n && !calm.matches) full.current.animate([{ transform: 'none' }, { transform: 'scale(1.22)', offset: .35 }, { transform: 'none' }], { duration: 300, easing: 'ease-out' }); before.current = n; }, [n]);
  return <article className="queue"><div className="head"><h3>{q.name}</h3><span className="num" ref={full}>{n}/{q.size}</span></div>
    <p className="muted">{size}v{size}, {size === 1 ? '' : HOW[q.config.team_mode]}season {q.season}{q.config.locked ? ', locked by staff' : ''}</p>
    <div className="dots" role="img" aria-label={`${n} of ${q.size} spots taken`}>{Array.from({ length: q.size }, (_, i) => <i key={i} className={i < n ? 'on' : ''} />)}</div>
    {n ? <><p className="muted small" data-tip="How long the first player in line has been waiting">Waiting <Clock from={Math.min(...q.players.map(p => p.joined_at))} /></p>
      <div className="seats">{q.players.map(p => <div className="seat" key={p.id} data-glide={`q${q.id} ${p.id}`}><a className="who" href={T.here(`/player/${p.id}`)}><Avatar p={p} /><span><b>{p.name}</b><span className="ranks2"><Rank p={p} /><Real p={p} size={size} /></span></span></a><span className="end">{p.mmr}</span></div>)}</div></> : null}
    {me?.ranks[q.id] ? <MyRank id={me.id} r={me.ranks[q.id]} /> : null}
    {me ? <div className="act">{inIt ? <Act name="leave" arg={q.id} icon="leave">Leave queue</Act> : <Act name="join" arg={q.id} icon="enter" className="go" disabled={!!mine || q.config.locked}>Join queue</Act>}{demo && !mine ? <Act name="fill" arg={q.id}>Fill with bots</Act> : null}</div> : null}</article>;
}

/* ---- best times ---- */
/** The graph is only fetched once it is close to being seen. Its room is kept, so nothing jumps. */
function Graph(props) {
  const box = useRef(null), [near, setNear] = useState(false);
  useEffect(() => { const eye = new IntersectionObserver(seen => { if (seen.some(x => x.isIntersecting)) { setNear(true); eye.disconnect(); } }, { rootMargin: '400px' }); eye.observe(box.current); return () => eye.disconnect(); }, []);
  return <div className="rc" ref={box} style={{ height: 178 }}>{near ? <Suspense fallback={null}><div className="rchome"><Hours {...props} /></div></Suspense> : null}</div>;
}
const longDay = i => new Date(2023, 0, 1 + i).toLocaleDateString([], { weekday: 'long' });
const span = (a, b) => `${T.hourName(a % 24)} to ${T.hourName(b % 24)}`;
function Times({ d, hour }) {
  const [queue, setQueue] = useState(0), [picked, setPicked] = useState(null);
  const names = useMemo(() => Object.entries(d.queues).filter(([id]) => d.fills.some(f => f[0] === +id)), [d]), only = names.some(([id]) => +id === queue) ? queue : 0;
  const { heat, hours, days, top, total } = useMemo(() => {
    const list = d.fills.filter(f => !only || f[0] === only), heat = Array.from({ length: 7 }, () => Array(24).fill(0));
    for (const [, t] of list) { const x = new Date(t * 1000); heat[x.getDay()][x.getHours()]++; }
    return { heat, hours: Array.from({ length: 24 }, (_, i) => heat.reduce((a, row) => a + row[i], 0)), days: heat.map(row => row.reduce((a, v) => a + v, 0)), top: Math.max(...heat.flat()), total: list.length };
  }, [d, only]);
  // The best hour of the next 24. The same hour on other days counts a little, since one weekday alone has few queues.
  const now = new Date(), today = now.getDay(), day = picked ?? today, ahead = useMemo(() => Array.from({ length: 24 }, (_, i) => { const x = new Date(); x.setHours(x.getHours() + i, 0, 0, 0); return [heat[x.getDay()][x.getHours()] + hours[x.getHours()] / 7, x, i]; }).reduce((a, b) => b[0] > a[0] ? b : a), [heat, hours, hour]);
  const [, next, off] = ahead, row = day === 'all' ? hours : heat[day] || hours, run = i => row[i] + (row[i + 1] || 0) + (row[i + 2] || 0), at = row.reduce((a, _, i) => i < 22 && run(i) > run(a) ? i : a, 0), where = day === 'all' ? 'any day' : `${longDay(day)}s`, dayTop = Math.max(...days);
  const Pick = (k, label, share, tip) => <button type="button" key={k} aria-pressed={k === day} data-tip={tip} onClick={() => setPicked(k)}><span>{label}</span>{share == null ? null : <i style={{ '--s': `${Math.round(100 * share)}%` }} />}</button>;
  return <section className="times"><h2>Best times to queue</h2>
    <p className="nextup">{off ? <>Next good time: <b>{next.getDay() === today ? 'today' : 'tomorrow'} at {T.hourName(next.getHours())}</b> <span className="muted">in about {plural(off, 'hour')}</span></> : <><b>Now is a good time.</b> <span className="muted">This is the busiest hour of the next 24</span></>}</p>
    {names.length > 1 ? <div className="chips">{[[0, 'All queues'], ...names].map(([id, name]) => <button type="button" className="chip" key={id} aria-pressed={+id === only} onClick={() => setQueue(+id)}>{name}</button>)}</div> : null}
    <div className="daypick" role="group" aria-label="Day">{days.map((v, i) => Pick(i, i === today ? 'Today' : T.dayName(i), dayTop ? v / dayTop : 0, `${longDay(i)}: ${plural(v, 'queue')} filled`))}{Pick('all', 'Any day', null, 'Every day added together')}{Pick('week', 'Whole week', null, 'Every day and hour at once')}</div>
    {day === 'week' ? <div className="heat" role="img" aria-label="How many queues filled by weekday and hour">{heat.flatMap((r, i) => [<span key={i}>{T.dayName(i)}</span>, ...r.map((v, j) => <i key={`${i} ${j}`} className={v ? 'on' : ''} style={v ? { '--a': (.2 + .8 * v / top).toFixed(2) } : undefined} data-tip={`${T.dayName(i)} ${T.hourName(j)}: ${v ? `${plural(v, 'queue')} filled` : 'none filled'}`} />)])}<span />{[0, 6, 12, 18].map(i => <small key={i}>{T.hourName(i)}</small>)}</div>
      : Math.max(...row) ? <><p className="says"><b>{span(at, at + 3)}</b> is best on {where}. {plural(run(at), 'queue')} filled then in the last {d.days} days{day === 'all' ? '' : `, about ${(run(at) / (d.days / 7)).toFixed(1).replace(/\.0$/, '')} each ${longDay(day)}`}.</p>
        <Graph color="#4db2ff" name={`Queues filled by hour on ${where}`} bars={row.map((v, i) => ({ value: v, label: i % 3 ? '' : T.hourName(i), strong: i >= at && i < at + 3, now: i === now.getHours() && (day === today || day === 'all'), tip: `${span(i, i + 1)}\n${v ? `${plural(v, 'queue')} filled` : 'None filled'}` }))} /></>
        : <p className="says">No queues filled on {where} in the last {d.days} days.</p>}
    <p className="muted small">From {plural(total, 'queue')} that filled in the last {d.days} days. Times are in your timezone.{day === 'week' ? ' Brighter means more.' : ' The brighter bars are the best three hours.'}</p></section>;
}

/* ---- results and the top 6 ---- */
function Result({ m }) {
  const side = t => <div className={m.winner === t ? 'w' : m.winner === -1 ? '' : 'l'}><span className={`dot t${t}`} />{m.players.filter(p => p.team === t).map((p, i) => <span key={p.id}>{i ? ', ' : ''}{p.name}<Real p={p} size={m.players.length / 2} /></span>)}{m.winner === t ? ` won${T.score(m)}` : ''}</div>;
  return <a className="game" href={T.here(`/matches#m${m.id}`)}><div>{m.queue} #{m.id}<br /><span className="muted small">{T.when(m.finished_at)}{m.winner === -1 ? ' · tie' : ''}{m.ranked ? '' : ' · MMR off'}</span></div>{side(0)}{side(1)}</a>;
}
/** The best players of the first queue, asked for again after a minute. It's an extra, so the page does without if that fails. */
function TopSix({ q, tick }) {
  const [list, setList] = useState([]), asked = useRef({});
  useEffect(() => {
    if (asked.current.id === q.id && Date.now() - asked.current.at < 60000) return;
    const mine = asked.current = { id: q.id, at: Date.now() };
    T.api(`/api/queues/${encodeURIComponent(q.id)}/leaderboard`).then(d => { if (asked.current === mine) setList(d.players.filter(p => p.rank).slice(0, 6)); }, () => {});
  }, [q.id, tick]);
  return !list.length ? null : <section className="six"><h2>Top 6 {q.name}</h2><ol>{list.map((p, i) => <li key={p.id}><a href={T.here(`/player/${p.id}`)}><em>{i + 1}</em><Avatar p={p} /><b>{p.name}</b><Real p={p} size={q.config.team_size} /><span>{Math.round(p.mmr)}</span></a></li>)}</ol><a className="all" href={T.here(`/leaderboard/${q.id}`)}>See everyone</a></section>;
}

/* ---- the page ---- */
function Queues({ S, times, tick }) {
  const root = useRef(null), me = S.me, mine = me?.match; useGlide(root);
  const active = [...S.active].sort((a, b) => (mine ? (b.id === mine.id) - (a.id === mine.id) : 0) || b.id - a.id);
  return <div className="rq" ref={root}>{me ? null : <div className="hello" dangerouslySetInnerHTML={{ __html: T.signIn() }} />}<h1>Queues</h1>
    {me?.party.length > 1 ? <p className="muted">Your party: {me.party.map(p => p.name).join(', ')}. When one of you joins a queue, everyone does.</p> : null}
    {active.length ? <section className="plays" aria-label="Matches in play">{active.map(m => <Match key={m.id} m={m} me={me} />)}</section> : null}
    {S.queues.length ? <>{me ? <><h2>Join a queue</h2>{mine ? <p className="muted">You can queue again after match #{mine.id}.</p> : null}</> : null}<div className="queues">{S.queues.map(q => <Queue key={q.id} q={q} me={me} demo={S.demo} />)}</div></>
      : <p className="muted">There are no queues yet. {me?.staff ? <><a href={T.here('/admin')}>Create the first one</a>.</> : 'Ask a staff member to create one.'}</p>}
    <div className="under">{times && times.fills.length >= 5 ? <Times d={times} hour={new Date().getHours()} /> : null}{S.recent.length ? <section className="latest"><h2>Latest results</h2>{S.recent.map(m => <Result key={m.id} m={m} />)}</section> : null}{me && S.queues[0] ? <TopSix q={S.queues[0]} tick={tick} /> : null}</div></div>;
}

/** Puts the page in an element. show() draws it again with the newest data, close() takes it away. */
export function open(el, tools) {
  T = tools; const home = document.createElement('div'); el.replaceChildren(home); const root = createRoot(home); let tick = 0;
  return { show() { root.render(<Queues S={T.S} times={T.times} tick={++tick} />); }, close() { root.unmount(); } };
}
