// Small pieces every Replay Copilot view shares.
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { LazyMotion, MotionConfig, domMax } from 'motion/react';
import * as m from 'motion/react-m';
// @ts-expect-error plain JavaScript, shared with the rest of the site
import { roll } from '../../inhouse/static/lab/roll.js';

export const calm = matchMedia('(prefers-reduced-motion: reduce)');
export const spring = { type: 'spring', stiffness: 260, damping: 32 } as const;
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
export const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
export const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
export const mean = (a: number[]) => a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0;
export const day = (s: number) => new Date(s * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
export const moment = (s: number) => new Date(s * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });

export const Moves = ({ children }: { children: ReactNode }) => <LazyMotion features={domMax} strict><MotionConfig reducedMotion="user">{children}</MotionConfig></LazyMotion>;
/** Text whose digits roll when it changes. */
export function Num({ children, className }: { children: string | number; className?: string }) {
  const el = useRef<HTMLSpanElement>(null), first = useRef(String(children));
  useEffect(() => { if (el.current) roll(el.current, String(children)); }, [children]);
  return <span ref={el} className={className}>{first.current}</span>;
}
/** How wide an element is, kept up to date. */
export function useWidth<T extends HTMLElement>() {
  const el = useRef<T>(null), [w, set] = useState(0);
  useLayoutEffect(() => { const x = el.current; if (!x) return; set(x.clientWidth); const o = new ResizeObserver(() => set(x.clientWidth)); o.observe(x); return () => o.disconnect(); }, []);
  return [el, w] as const;
}
export interface Choice<T> { key: T; label: ReactNode; off?: boolean }
/** Buttons of which one is on. The highlight slides to it. */
export function Pick<T extends string | number>({ name, of, value, set }: { name: string; of: Choice<T>[]; value: T; set: (v: T) => void }) {
  const box = useRef<HTMLDivElement>(null), [at, put] = useState<{ x: number; y: number; width: number; height: number } | null>(null);
  useLayoutEffect(() => { const x = box.current; if (!x) return; const go = () => { const b = x.querySelector<HTMLElement>('[aria-pressed=true]'); put(b ? { x: b.offsetLeft, y: b.offsetTop, width: b.offsetWidth, height: b.offsetHeight } : null); }; go(); const o = new ResizeObserver(go); o.observe(x); return () => o.disconnect(); }, [value, of.length]);
  return <div className="cpick" role="group" aria-label={name} ref={box}>{at ? <m.i initial={false} animate={at} transition={spring} /> : null}{of.map(c => <button type="button" data-plain key={c.key} disabled={c.off} aria-pressed={c.key === value} onClick={() => set(c.key)}>{c.label}</button>)}</div>;
}
