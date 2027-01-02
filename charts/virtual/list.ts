// Long lists that only draw the rows you can see. This file has no markup and no looks: the page owns the scroll box, the list and every row,
// and spreads listProps and rowProps(row) onto its own elements. useWindowList scrolls with the page, useElementList inside a box.
import { defaultRangeExtractor, useVirtualizer, useWindowVirtualizer, type Range, type VirtualItem, type Virtualizer } from '@tanstack/react-virtual';
import { useCallback, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type FocusEvent, type RefObject } from 'react';

/** Where you were: the row at the top, how far into it, and the height of every row measured so far. */
export interface Snapshot { key: string; index: number; into: number; atEnd: boolean; sizes: [key: string, size: number][] }
export interface SnapshotStore { read(id: string): Snapshot | null; write(id: string, snapshot: Snapshot): void }

export interface ListOptions<T> {
  items: readonly T[];
  /** An id that stays with the item for good. Never its place in the list: that changes when rows are added on top. */
  getKey: (item: T) => string;
  /** A height to use until the row has been measured. Too big is better than too small. */
  estimate: (item: T, index: number) => number;
  /** Rows drawn past each edge, so fast scrolling doesn't show gaps. Each one costs drawing time. */
  overscan?: number;
  gap?: number;
  /** A feed opens at the newest row and follows it, unless you have scrolled away from the end. */
  feed?: boolean;
  /** How close to the end, in pixels, still counts as being there. */
  nearEnd?: number;
  /** Comes back to the same row after leaving. If rows can be open or closed, keep that in the page too. */
  restore?: { id: string; store: SnapshotStore };
}
type Row = VirtualItem<string>;
type Engine = Virtualizer<any, HTMLElement, string>;

/** Snapshots for as long as the browser tab lives, reloads included. */
export const sessionStore: SnapshotStore = {
  read(id) { try { const s: Snapshot | null = JSON.parse(sessionStorage.getItem(`list:${id}`) ?? 'null'); return s && typeof s.key === 'string' && Array.isArray(s.sizes) ? s : null; } catch { return null; } },
  write(id, snapshot) { try { sessionStorage.setItem(`list:${id}`, JSON.stringify(snapshot)); } catch { /* storage is full or off: the list just opens at its start */ } },
};

function usePrepare<T>({ items, getKey, estimate, overscan = 4, gap = 0, feed = false, nearEnd = 80, restore }: ListOptions<T>, box: () => HTMLElement | null) {
  const list = useRef<HTMLElement>(null), engine = useRef<Engine>(null), settled = useRef(false);
  const [saved] = useState(() => restore?.store.read(restore.id) ?? null), [margin, setMargin] = useState<number | null>(null), [held, setHeld] = useState<string | null>(null);
  const latest = useRef({ restore, box }); latest.current = { restore, box };

  // Declared before the virtualizer, so leaving the page saves the place before the virtualizer lets go of the scroll box.
  useLayoutEffect(() => {
    const save = () => {
      const v = engine.current, { restore: r } = latest.current; if (!r || !v || !settled.current || v.scrollOffset == null) return;
      const top = v.getVirtualItemForOffset(v.scrollOffset); if (!top) return;
      r.store.write(r.id, { key: top.key, index: top.index, into: v.scrollOffset - top.start, atEnd: v.isAtEnd(), sizes: v.takeSnapshot().map(x => [x.key, x.size]) });
    };
    addEventListener('pagehide', save); return () => { removeEventListener('pagehide', save); save(); };
  }, []);

  // How far down the scroll box the list starts. Follows anything above it that grows or shrinks.
  useLayoutEffect(() => {
    const el = list.current; if (!el) return;
    const read = () => { const b = latest.current.box(); setMargin(Math.round(el.getBoundingClientRect().top - (b ? b.getBoundingClientRect().top + b.clientTop - b.scrollTop : -scrollY))); };
    read(); const watch = new ResizeObserver(read); watch.observe(latest.current.box() ? el.parentElement ?? el : document.body); return () => watch.disconnect();
  }, []);

  // The row with the keyboard focus stays drawn, however far you scroll, so the focus is never lost.
  const at = useMemo(() => held == null ? -1 : items.findIndex(x => getKey(x) === held), [held, items, getKey]);
  const rangeExtractor = useCallback((range: Range) => { const shown = defaultRangeExtractor(range); return at < 0 || shown.includes(at) ? shown : [...shown, at].sort((a, b) => a - b); }, [at]);
  const getItemKey = useCallback((i: number) => getKey(items[i]!), [items, getKey]);
  const sizes = useMemo(() => saved?.sizes.map(([key, size], index): Row => ({ key, index, size, start: 0, end: size, lane: 0 })) ?? [], [saved]);
  // Starts drawing about where you were. Drawing the top rows first would measure them, and every new height would move the place to go back to.
  const [initialOffset] = useState(() => {
    if (!saved && !feed) return undefined;
    const known = new Map(saved?.sizes), same = saved ? items.findIndex(x => getKey(x) === saved.key) : -1, stop = !saved || feed && saved.atEnd ? items.length : same < 0 ? Math.min(saved.index, items.length) : same;
    let y = same < 0 || stop === items.length ? 0 : saved!.into; for (let i = 0; i < stop; i++) y += (known.get(getKey(items[i]!)) ?? estimate(items[i]!, i)) + gap; return y;
  });
  return {
    list, engine, settled, saved, margin, setHeld, items, getKey, feed,
    options: { count: items.length, getItemKey, estimateSize: (i: number) => estimate(items[i]!, i), overscan, gap, scrollMargin: margin ?? 0, rangeExtractor, anchorTo: 'end' as const, followOnAppend: feed, scrollEndThreshold: nearEnd, initialMeasurementsCache: sizes, ...(initialOffset === undefined ? {} : { initialOffset }) },
  };
}

function useFinish<T, V extends Engine>(p: ReturnType<typeof usePrepare<T>>, v: V) {
  const { items, getKey, feed, saved, margin, settled, setHeld } = p, ready = margin != null && items.length > 0; p.engine.current = v;
  useLayoutEffect(() => {
    if (!ready || settled.current) return; settled.current = true;
    if (!saved || feed && saved.atEnd) { if (feed) v.scrollToEnd(); return; }
    const same = items.findIndex(x => getKey(x) === saved.key), start = v.getOffsetForIndex(same < 0 ? Math.min(saved.index, items.length - 1) : same, 'start');
    if (start) v.scrollToOffset(start[0] + (same < 0 ? 0 : saved.into));
  }, [ready]);
  const rowStyle = (row: Row): CSSProperties => ({ position: 'absolute', top: 0, left: 0, width: '100%', transform: `translateY(${row.start - v.options.scrollMargin}px)` });
  return {
    rows: v.getVirtualItems(), atEnd: v.isAtEnd(), virtualizer: v,
    listProps: {
      ref: (el: HTMLElement | null) => { p.list.current = el; }, style: { position: 'relative', height: v.getTotalSize() } satisfies CSSProperties,
      onFocus: (e: FocusEvent<HTMLElement>) => { const i = (e.target as HTMLElement).closest<HTMLElement>('[data-index]')?.dataset.index, item = i == null ? undefined : items[+i]; setHeld(item === undefined ? null : getKey(item)); },
      onBlur: (e: FocusEvent<HTMLElement>) => { if (!e.currentTarget.contains(e.relatedTarget)) setHeld(null); },
    },
    /** Goes on the row's own element, next to key={row.key}. That element must not have a margin or a set height. */
    rowProps: (row: Row) => ({ ref: v.measureElement, 'data-index': row.index, 'aria-posinset': row.index + 1, 'aria-setsize': items.length, style: rowStyle(row) }),
    toStart: () => v.scrollToOffset(0), toEnd: () => v.scrollToEnd(),
  };
}

export function useWindowList<T>(options: ListOptions<T>) {
  const p = usePrepare(options, () => null);
  useLayoutEffect(() => { if (!options.restore) return; const was = history.scrollRestoration; history.scrollRestoration = 'manual'; return () => { history.scrollRestoration = was; }; }, [!options.restore]);
  return useFinish(p, useWindowVirtualizer<HTMLElement, string>(p.options));
}
export function useElementList<T>(options: ListOptions<T> & { box: RefObject<HTMLElement | null> }) {
  const p = usePrepare(options, () => options.box.current);
  return useFinish(p, useVirtualizer<HTMLElement, HTMLElement, string>({ ...p.options, getScrollElement: () => options.box.current }));
}
