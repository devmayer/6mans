// What the live cards share.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
// @ts-expect-error plain JavaScript, shared with the rest of the site
import { roll } from '../../inhouse/static/lab/roll.js';

export interface Who { id: string; name: string; team: number; you: boolean }
export const TEAM = ['var(--blue)', 'var(--orange)'] as const;
export const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
/** How big an element is, kept up to date. */
export function useBox<T extends HTMLElement>() {
  const [el, hold] = useState<T | null>(null), [box, set] = useState<[number, number]>([0, 0]);
  useLayoutEffect(() => { if (!el) return; const go = () => set(b => b[0] === el.clientWidth && b[1] === el.clientHeight ? b : [el.clientWidth, el.clientHeight]); go(); const o = new ResizeObserver(go); o.observe(el); return () => o.disconnect(); }, [el]);
  return [hold, box[0], box[1]] as const;
}
/** Text whose digits roll when it changes. */
export function Num({ children }: { children: string | number }) {
  const el = useRef<HTMLSpanElement>(null), first = useRef(String(children));
  useEffect(() => { if (el.current) roll(el.current, String(children)); }, [children]);
  return <span ref={el}>{first.current}</span>;
}
