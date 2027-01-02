// The graphs, drawn with Recharts. React is only used in here, and the page loads this file when a graph comes into view.
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Area, Bar, CartesianGrid, ComposedChart, LabelList, Line, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, useChartWidth } from 'recharts';

const calm = matchMedia('(prefers-reduced-motion: reduce)');
const INK = { fill: 'var(--ink2)' };
const moving = () => ({ isAnimationActive: !calm.matches, animationDuration: 450, animationEasing: 'ease-out' });

function Words({ text, rows = [] }) {
  const [first, ...rest] = text.split('\n');
  return <div className="rctip"><b>{first}</b>{rows.map(r => <span key={r.name}><i style={{ background: r.color }} />{r.name}: <strong>{r.value}</strong></span>)}{rest.map((t, i) => <span key={i}>{t}</span>)}</div>;
}
/** The first and last label stay inside the graph. */
function Tick({ x, y, payload, ends, say }) {
  const side = payload.value === ends[0] ? 'start' : payload.value === ends[1] ? 'end' : 'middle';
  return <text x={x} y={y + 12} textAnchor={side}>{say(payload.value)}</text>;
}

function Lines({ series, x, labels, format = String, min, max, xticks = [], marks = [], pick, dots, on, area, name }) {
  const n = series[0].values.length, at = i => x ? x[i] : i, names = new Map(xticks.map(([i, t]) => [at(i), t])), ends = [at(0), at(n - 1)], seen = { i: null };
  const data = Array.from({ length: n }, (_, i) => Object.assign({ i, x: at(i) }, ...series.map((s, k) => ({ [`v${k}`]: s.values[i] }))));
  const tip = ({ active, payload }) => {
    const d = active && payload?.[0]?.payload; seen.i = d ? d.i : null; if (!d) return null;
    return <Words text={labels(d.i)} rows={series.map((s, k) => ({ ...s, value: d[`v${k}`] })).filter(s => !s.quiet && s.value != null).map(s => ({ name: s.name, color: s.color, value: format(s.value) }))} />;
  };
  const dot = !dots ? false : ({ cx, cy, index }) => cx == null || cy == null || !dots[index] ? null : <circle key={index} cx={cx} cy={cy} r={index === on ? 6 : n > 60 ? 2 : 3.5} fill={dots[index]} stroke={index === on ? 'currentColor' : 'none'} strokeWidth="2" />;
  const chosen = s => { const i = s?.activeTooltipIndex; if (i != null) pick(Number(i)); };
  return <div className={pick ? 'rcin rcgo' : 'rcin'} onKeyDown={pick && (e => { if (e.key === 'Enter' && seen.i != null) { e.preventDefault(); pick(seen.i, true); } })}>
    <ResponsiveContainer width="100%" height="100%"><ComposedChart data={data} margin={{ top: 18, right: 12, bottom: 0, left: 0 }} onClick={pick && chosen} title={name}>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="x" type="number" domain={ends[0] === ends[1] ? ['dataMin - 1', 'dataMax + 1'] : ends} ticks={[...names.keys()]} interval={0} height={26} axisLine={false} tickLine={false} tick={<Tick ends={ends} say={v => names.get(v)} />} />
      <YAxis width={52} domain={[min ?? 'auto', max ?? 'auto']} tickCount={5} tick={INK} axisLine={false} tickLine={false} tickFormatter={v => format(v).replace(/ .*/, '')} />
      {marks.map(([v, t, color]) => <ReferenceLine key={t} y={v} ifOverflow="extendDomain" stroke={color || 'currentColor'} strokeOpacity=".55" strokeDasharray="5 4" label={{ value: t, position: 'insideBottomRight', fill: color || 'currentColor' }} />)}
      <Tooltip content={tip} isAnimationActive={false} cursor={{ stroke: 'currentColor', strokeOpacity: .5 }} />
      {series.map((s, k) => area && !k
        ? <Area key={s.name} dataKey={`v${k}`} type="linear" stroke={s.color} fill={s.color} fillOpacity={.14} strokeWidth={2} dot={dot} activeDot={{ r: 5 }} {...moving()} />
        : <Line key={s.name} dataKey={`v${k}`} type="linear" stroke={s.color} strokeWidth={2} dot={dot} activeDot={{ r: 5 }} {...moving()} />)}
    </ComposedChart></ResponsiveContainer></div>;
}

/** In a narrow box only every sixth hour has room for its name. */
function Hour({ x, y, payload: { value: i }, bars }) {
  return useChartWidth() < 480 && i % 6 ? null : <text x={x} y={y + 14} textAnchor={i ? 'middle' : 'start'} dx={i ? 0 : -6}>{bars[i]?.label}</text>;
}
/** A name beside the web, in short lines when there is little room. */
function Corner({ x, y, textAnchor, payload, narrow }) {
  const lines = narrow ? payload.value.split(' ').reduce((a, w) => { a.length && `${a.at(-1)} ${w}`.length <= 9 ? a.push(`${a.pop()} ${w}`) : a.push(w); return a; }, []) : [payload.value];
  return <text x={x} y={y + 4 - 7 * (lines.length - 1)} textAnchor={textAnchor}>{lines.map((t, i) => <tspan key={i} x={x} dy={i ? 15 : 0}>{t}</tspan>)}</text>;
}

/** 24 bars, one for each hour. bars: { value, tip, label, strong, now, href, said, picked } */
export function Hours({ bars, color, name }) {
  const most = Math.max(...bars.map(b => b.value)), data = bars.map((b, i) => ({ ...b, i }));
  const shape = ({ x, y, width, height, background: bg, payload: b }) => {
    const r = Math.min(4, width / 2, height), tall = Math.max(height, 2), top = y + height - tall;
    const bar = <><rect x={bg.x} y={bg.y} width={bg.width} height={bg.height} fill="transparent" /><path d={`M${x} ${top + tall}V${top + r}q0 ${-r} ${r} ${-r}h${width - 2 * r}q${r} 0 ${r} ${r}V${top + tall}Z`} fill={color} fillOpacity={b.strong || b.picked ? 1 : .45} />{b.now || b.picked ? <rect x={x} y={bg.y + bg.height} width={width} height="2" fill="currentColor" /> : null}</>;
    return b.href ? <a href={b.href} aria-label={b.said} className={b.picked ? 'picked' : undefined}>{bar}</a> : <g>{bar}</g>;
  };
  return <div className="rcin"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={data} barCategoryGap="8%" margin={{ top: 22, right: 0, bottom: 0, left: 0 }} title={name}>
    <XAxis dataKey="i" interval={0} height={28} axisLine={false} tickLine={false} tick={<Hour bars={bars} />} />
    <YAxis hide domain={[0, 'dataMax']} />
    <Tooltip isAnimationActive={false} cursor={{ fill: 'currentColor', fillOpacity: .08 }} content={({ active, payload }) => active && payload?.[0] ? <Words text={payload[0].payload.tip} /> : null} />
    <Bar dataKey="value" shape={shape} background={{ fill: 'transparent' }} {...moving()}><LabelList dataKey="value" position="top" fill="var(--ink)" formatter={v => v && v === most ? v : ''} /></Bar>
  </ComposedChart></ResponsiveContainer></div>;
}

/** rows: { label, tip, and a number from 0 to 100 for each series }. base is the dashed ring. */
function Web({ rows, series, base, name }) {
  const [wide, resized] = useState(600), narrow = wide < 440, data = rows.map(r => ({ ...r, base }));
  return <div className="rcin"><ResponsiveContainer width="100%" height="100%" onResize={resized}><RadarChart data={data} outerRadius={narrow ? '58%' : '80%'} title={name}>
    <PolarGrid /><PolarAngleAxis dataKey="label" tick={<Corner narrow={narrow} />} /><PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
    <Radar dataKey="base" stroke="currentColor" strokeOpacity=".6" strokeDasharray="4 4" fill="none" activeDot={false} isAnimationActive={false} />
    {series.map(s => <Radar key={s.key} dataKey={s.key} stroke={s.color} strokeWidth={2} fill={s.color} fillOpacity={s.fill ? .16 : 0} dot={s.fill ? { r: 4, fillOpacity: 1 } : false} {...moving()} />)}
    <Tooltip isAnimationActive={false} content={({ active, payload }) => active && payload?.[0] ? <Words text={payload[0].payload.tip} /> : null} />
  </RadarChart></ResponsiveContainer></div>;
}

const KINDS = { lines: Lines, hours: Hours, web: Web }, roots = new Map();
export function draw(el, kind, props) {
  for (const [box, r] of roots) if (!box.isConnected) { roots.delete(box); r.root.unmount(); }
  let r = roots.get(el);
  if (r && !r.home.isConnected) { roots.delete(el); r.root.unmount(); r = null; }  // the page emptied the box itself
  if (!r) { const home = document.createElement('div'); home.className = 'rchome'; el.replaceChildren(home); r = { home, root: createRoot(home) }; roots.set(el, r); }
  const Kind = KINDS[kind]; r.root.render(<Kind key={props.name} {...props} />);
}
