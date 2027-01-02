// Boost in one match: every tank on one timeline, linked to the field with the pads they took.
import { memo, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import * as m from 'motion/react-m';
import { NONE, search, type Frames, type Player } from './frames';
import { Pick, calm, clamp, clock, mean, spring } from './bits';

interface Replay { events: { k: string; rt: number; team: number; p: string }[]; pickups: Record<string, Record<string, number>> }
export interface BoostProps { ps: Player[]; me: string; r: Replay; fr: Frames; box: string; lines: string; go: (sec: number, id: string | null) => void }
type Sum = [total: number, readings: number, empty: number];

const BINS = 420;
const HOT = [[0, 58, 66, 88], [.35, 168, 84, 40], [.7, 255, 150, 40], [1, 255, 226, 120]] as const;   // dark to bright, so it also reads without colour
const hot = (v: number) => { const i = Math.max(1, HOT.findIndex(h => h[0] >= v)), a = HOT[i - 1]!, b = HOT[i]!, k = (v - a[0]) / (b[0] - a[0]); return `rgb(${([1, 2, 3] as const).map(c => Math.round(a[c] + (b[c] - a[c]) * k))})`; };
const X = (b: number) => ((b + .5) / BINS * 1000).toFixed(1);

function prepare({ ps, r, fr }: BoostProps) {
  const S = fr.stride, off = ps.map(p => 3 + 8 * fr.players.indexOf(p.id)), end = fr.play[fr.n - 1]! / 1000 || 1, sum: Sum[][] = ps.map(() => Array.from({ length: BINS }, (): Sum => [0, 0, 0]));
  const tankAt = (j: number, i: number) => { const at = j * S + off[i]!; return fr.data[at] === NONE ? null : (fr.data[at + 7]! & 255) / 2.55; };
  for (let j = 0; j < fr.n; j++) if (fr.live[j]) { const b = Math.min(BINS - 1, Math.floor(fr.play[j]! / 1000 / end * BINS)); ps.forEach((_, i) => { const v = tankAt(j, i); if (v == null) return; const c = sum[i]![b]!; c[0] += v; c[1]++; if (v < 1) c[2]++; }); }
  const tank = sum.map(l => l.map(c => c[1] ? c[0] / c[1] : null)), side = (t: number, b: number) => ps.flatMap((p, i) => p.team === t && tank[i]![b] != null ? [tank[i]![b]!] : []);
  const edge = Array.from({ length: BINS }, (_, b) => { const a = side(0, b), c = side(1, b); return a.length && c.length ? mean(a) - mean(c) : 0; }), soft = edge.map((_, b) => mean(edge.slice(Math.max(0, b - 5), b + 6)));
  const goals = r.events.filter(e => e.k === 'goal').map(e => ({ at: fr.play[search(fr.t, e.rt * 1000)]! / 1000, team: e.team, by: ps.find(p => p.id === e.p)?.name ?? '' }));
  // Who took a pad: whoever was closest to it then.
  const taken = fr.taken.flatMap(([pad, ms]) => { const j = search(fr.t, ms), [x, y] = fr.pads[pad]!; let i = -1, near = 1e9; off.forEach((o, n) => { const at = j * S + o; if (fr.data[at] === NONE) return; const d = Math.hypot(fr.data[at]! - x, fr.data[at + 1]! - y); if (d < near) { near = d; i = n; } }); return i < 0 ? [] : [{ pad, i, at: fr.play[j]! / 1000 }]; });
  const play = fr.play.map(v => v / 1000), frame = (sec: number) => search(play, sec);
  return { end, sum, tank, soft, goals, taken, now: (sec: number) => { const j = frame(sec); return ps.map((_, i) => tankAt(j, i)); }, real: (sec: number) => fr.t[frame(sec)]! / 1000 };
}

const Lane = memo(function Lane({ tank, sum, late }: { tank: (number | null)[]; sum: Sum[]; late: number }) {
  const runs: [number, number][][] = []; let run: [number, number][] | null = null;
  tank.forEach((v, b) => { if (v == null) { run = null; return; } if (!run) runs.push(run = []); run.push([b, v]); });
  return <m.svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true" initial={{ clipPath: 'inset(0 100% 0 0)' }} animate={{ clipPath: 'inset(0 0% 0 0)' }} transition={{ duration: .9, delay: late * .07, ease: [.2, .8, .3, 1] }}>
    {runs.map(l => { const line = l.map(([b, v]) => `${X(b)} ${(96 - v * .92).toFixed(1)}`).join('L'); return <g key={l[0]![0]}><path className="fill" d={`M${X(l[0]![0])} 100L${line}L${X(l.at(-1)![0])} 100Z`} /><path className="top" d={`M${line}`} /></g>; })}
    <path className="dry" d={sum.map((c, b) => c[1] && c[2] / c[1] > .5 ? `M${(b / BINS * 1000).toFixed(1)} 86h${(1000 / BINS + .3).toFixed(1)}v14h-${(1000 / BINS + .3).toFixed(1)}z` : '').join('')} /></m.svg>;
});
const Edge = memo(function Edge({ soft }: { soft: number[] }) {
  const area = (way: 1 | -1) => `M${X(0)} 50${soft.map((n, b) => `L${X(b)} ${(50 - (way > 0 ? Math.max(0, n) : Math.min(0, n)) * .9).toFixed(1)}`).join('')}L${X(BINS - 1)} 50Z`;
  return <m.svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true" initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ duration: .7, ease: [.2, .8, .3, 1] }}><path className="up" d={area(1)} /><path className="down" d={area(-1)} /></m.svg>;
});

const ring = (k: number, rad: number) => { const a = Math.min(.9999, k) * 2 * Math.PI; return `M0 ${-rad}A${rad} ${rad} 0 ${k > .5 ? 1 : 0} 0 ${(-rad * Math.sin(a)).toFixed(1)} ${(-rad * Math.cos(a)).toFixed(1)}`; };
const Field = memo(function Field({ ps, pads, all, who, box, lines }: { ps: Player[]; pads: Frames['pads']; all: number[][]; who: number; box: string; lines: string }) {
  const num = all.map(by => who < 0 ? by.reduce((a, v) => a + v, 0) : by[who]!), most = [0, 1].map(b => Math.max(1, ...num.filter((_, n) => pads[n]![2] === b))), one = who >= 0;
  return <svg viewBox={box} role="group" aria-label="Boost pads on the field"><g dangerouslySetInnerHTML={{ __html: lines }} /><defs><radialGradient id="padglow"><stop offset="0" stopColor="#ffb13d" stopOpacity=".55" /><stop offset=".5" stopColor="#ff6a2b" stopOpacity=".2" /><stop offset="1" stopColor="#ff4a1f" stopOpacity="0" /></radialGradient></defs>
    {pads.map(([x, y, big], n) => <m.circle key={n} cx={y} cy={-x} fill="url(#padglow)" initial={false} animate={{ r: one && num[n] ? (big ? 1300 : 900) * (.35 + .65 * num[n]! / most[big]!) : 1, opacity: one && num[n] ? .25 + .75 * num[n]! / most[big]! : 0 }} transition={spring} />)}
    {pads.map(([x, y, big], n) => {
      const v = num[n]!, by = all[n]!, k = v / most[big]!, rad = v ? big ? 250 + 150 * Math.sqrt(k) : 130 + 120 * Math.sqrt(k) : big ? 200 : 90, blue = ps.reduce((a, p, i) => a + (p.team ? 0 : by[i]!), 0), base = big ? 400 : 250;
      const list = ps.map((p, i) => [by[i]!, p.name] as const).filter(t => t[0]).sort((a, b) => b[0] - a[0]).map(t => `\n${t[1]}: ${t[0]}`).join('');
      return <g key={n} className="pad" data-pad={n} data-tip={`${big ? 'Big' : 'Small'} pad: taken ${v} time${v === 1 ? '' : 's'}${one ? '' : list}`} transform={`translate(${y} ${-x})`}><circle r={Math.max(rad, 330)} fill="transparent" /><m.g initial={false} animate={{ scale: rad / base }} transition={spring} className="in">
        {!v ? <circle className="none" r={base} /> : one ? <circle r={base} fill={hot(k)} /> : <><circle className="hub" r={base} />{blue ? <path d={ring(blue / v, base)} stroke="var(--blue)" /> : null}{v - blue ? <path d={ring((v - blue) / v, base)} transform="scale(-1 1)" stroke="var(--orange)" /> : null}</>}
        </m.g>{v ? <text dy=".36em" className={one && k > .5 ? 'dark' : ''} style={{ fontSize: big ? 300 : 210 }}>{v}</text> : null}</g>;
    })}</svg>;
});

export function Boost(props: BoostProps) {
  const { ps, me, r, fr, go } = props, d = useMemo(() => prepare(props), [fr]), { end } = d, [who, setWho] = useState(-1), [range, setRange] = useState<[number, number] | null>(null), [now, setNow] = useState<number | null>(null), [playing, setPlaying] = useState(false);
  const over = useRef<HTMLDivElement>(null), field = useRef<HTMLDivElement>(null), run = useRef(0), from = useRef<{ x: number; at: number; drag: boolean } | null>(null);
  const all = useMemo(() => { if (!range) return fr.pads.map(([x, y, big]) => ps.map(p => r.pickups[p.id]?.[`${x},${y},${big}`] ?? 0)); const c = fr.pads.map(() => ps.map(() => 0)); for (const t of d.taken) if (t.at >= range[0] && t.at <= range[1]) c[t.pad]![t.i]!++; return c; }, [range, d]);
  const spot = (e: PointerEvent) => { const b = over.current!.getBoundingClientRect(); return clamp((e.clientX - b.left) / b.width * end, 0, end); }, stop = () => { run.current++; setPlaying(false); };
  const watch = (sec: number, y?: number) => { const row = y == null ? undefined : [...over.current!.parentElement!.querySelectorAll<HTMLElement>('[data-lane]')].find(x => { const b = x.getBoundingClientRect(); return y >= b.top && y <= b.bottom; }), i = row ? +row.dataset.lane! : who; go(d.real(sec), ps[i]?.id ?? null); };
  const keys = (e: KeyboardEvent) => { const step = { ArrowLeft: -1, ArrowRight: 1, PageDown: -15, PageUp: 15 }[e.key]; if (step) { e.preventDefault(); e.stopPropagation(); setNow(clamp((now ?? 0) + step, 0, end)); } else if (e.key === 'Enter' && now != null) { e.preventDefault(); watch(now); } else if (e.key === 'Escape' && range) { e.stopPropagation(); setRange(null); } };
  function play() {
    if (playing) { stop(); setNow(null); return; }
    const mine = ++run.current, [a, b] = range ?? [0, end], took = (b - a) / end * 16000 + 2500, t0 = performance.now(), due = d.taken.filter(t => t.at >= a && t.at <= b && (who < 0 || t.i === who)).sort((x, y) => x.at - y.at); let k = 0; setPlaying(true);
    requestAnimationFrame(function step(t) {
      if (run.current !== mine || !over.current) return; const sec = a + (b - a) * clamp((t - t0) / took, 0, 1); setNow(sec);
      for (; k < due.length && due[k]!.at <= sec; k++) field.current?.querySelector(`[data-pad="${due[k]!.pad}"]`)?.animate([{ filter: 'brightness(2.6) drop-shadow(0 0 160px #fff)' }, { filter: 'none' }], { duration: 480, easing: 'ease-out' });
      if (sec < b) requestAnimationFrame(step); else { setPlaying(false); setNow(null); }
    });
  }
  const tanks = now == null ? null : d.now(now), lead = now == null ? 0 : Math.round(d.soft[Math.min(BINS - 1, Math.floor(now / end * BINS))]!), gap = [15, 30, 60, 120].find(g => end / g <= 6) ?? 240, pct = (s: number) => `${100 * s / end}%`;
  const say = useMemo(() => {
    const a = range ? Math.floor(range[0] / end * BINS) : 0, b = range ? Math.max(a + 1, Math.ceil(range[1] / end * BINS)) : BINS;
    const part = (is: number[]) => { const c = is.flatMap(i => d.sum[i]!.slice(a, b)), n = c.reduce((s, v) => s + v[1], 0) || 1; let big = 0, small = 0, theirs = 0; fr.pads.forEach((p, k) => is.forEach(i => { const v = all[k]![i]!; if (p[2]) big += v; else small += v; if (p[1] && p[1] > 0 === (ps[i]!.team === 0)) theirs += v; })); return { tank: Math.round(c.reduce((s, v) => s + v[0], 0) / n), dry: Math.round(100 * c.reduce((s, v) => s + v[2], 0) / n), big, small, theirs }; };
    const when = range ? `${clock(range[0])} to ${clock(range[1])}: ` : '', team = (t: number) => part(ps.flatMap((p, i) => p.team === t ? [i] : []));
    if (who >= 0) { const x = part([who]), p = ps[who]!; return `${when}${p.id === me ? 'You' : p.name} took ${x.big} big and ${x.small} small pads${x.big + x.small ? `, ${x.theirs} of them on the other half` : ''}. ${x.tank} boost on average, empty ${x.dry}% of the time.`; }
    const x = team(0), y = team(1); return `${when}Blue took ${x.big + x.small} pads and had ${x.tank} boost on average. Orange took ${y.big + y.small} and had ${y.tank}.`;
  }, [all, who]);
  return <div className={`boostlab${who < 0 ? '' : ' one'}`}><div className="dh"><h2>Boost over time</h2>{calm.matches ? null : <button type="button" className="bl-play" data-plain onClick={play}>{playing ? 'Stop' : 'Play the match'}</button>}</div><p className="muted">Click the timeline to watch that moment in 3D. Drag across it to count only that part on the field.</p>
    <div className="bl-time"><div className="bl-row bl-edge" data-side={lead > 0 ? 0 : lead < 0 ? 1 : ''}><span>More boost</span><Edge soft={d.soft} /><em>{now == null ? '' : lead ? `+${Math.abs(lead)}` : '0'}</em></div>
      {ps.map((p, i) => <div key={p.id} className={`bl-row${who === i ? ' on' : ''}`} data-lane={i} style={{ '--c': `var(--${p.team ? 'orange' : 'blue'})` } as React.CSSProperties}><button type="button" data-plain className="bl-who" aria-pressed={who === i} onClick={() => setWho(who === i ? -1 : i)}><i className={`dot t${p.team}`} /><b>{p.name}</b>{p.id === me ? <small>You</small> : null}</button><Lane tank={d.tank[i]!} sum={d.sum[i]!} late={i} /><em>{tanks ? tanks[i] == null ? '–' : Math.round(tanks[i]!) : ''}</em></div>)}
      <div className="bl-axis">{Array.from({ length: Math.ceil((end - gap * .3) / gap) }, (_, i) => <span key={i} style={{ left: pct(i * gap) }}>{clock(i * gap)}</span>)}</div>
      <div className="bl-over" ref={over} tabIndex={0} role="slider" aria-label="Time in the match" aria-valuemin={0} aria-valuemax={Math.round(end)} aria-valuenow={Math.round(now ?? 0)} aria-valuetext={clock(now ?? 0)} onKeyDown={keys}
        onPointerDown={e => { if (e.button) return; stop(); from.current = { x: e.clientX, at: spot(e), drag: false }; e.currentTarget.setPointerCapture(e.pointerId); }}
        onPointerMove={e => { const at = spot(e), f = from.current; if (!playing || f) setNow(at); if (f) { if (Math.abs(e.clientX - f.x) > 6) f.drag = true; if (f.drag) setRange([Math.min(at, f.at), Math.max(at, f.at)]); } }}
        onPointerUp={e => { const f = from.current; from.current = null; if (f && !f.drag) watch(f.at, e.clientY); }} onPointerCancel={() => { from.current = null; }} onPointerLeave={() => { if (!from.current && !playing) setNow(null); }}>
        {d.goals.map((g, i) => <u key={i} className={`t${g.team}`} style={{ left: pct(g.at) }} data-tip={`${clock(g.at)}\nGoal by ${g.by}`} />)}{range ? <i className="bl-range" style={{ left: pct(range[0]), width: pct(range[1] - range[0]) }} /> : null}{now == null ? null : <i className="bl-now" data-at={clock(now)} style={{ left: pct(now) }} />}</div></div>
    <div className="bl-field" id="s-pickups" ref={field}><div className="dh"><h3>Pads taken</h3></div><Pick name="Whose pads" value={who} set={setWho} of={[{ key: -1, label: 'Everyone' }, ...ps.map((p, i) => ({ key: i, label: <><i className={`dot t${p.team}`} />{p.name}</> }))]} />
      <div className="bl-say"><p role="status">{say}</p>{range ? <button type="button" data-plain onClick={() => setRange(null)}>Whole match</button> : null}</div><Field ps={ps} pads={fr.pads} all={all} who={who} box={props.box} lines={props.lines} />
      <p className="bl-key muted">{who < 0 ? "A bigger circle means taken more often. Its edge shows each team's share." : 'Brighter and bigger means taken more often.'}</p></div></div>;
}
