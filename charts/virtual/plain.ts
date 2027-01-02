// The long list for pages without React: same rules as list.ts, scrolls with the page. Each row is the HTML the page gives for it.
import { Virtualizer, defaultRangeExtractor, measureElement, observeWindowOffset, observeWindowRect, windowScroll, type VirtualItem } from '@tanstack/virtual-core';

interface Saved { key: string; index: number; into: number; sizes: [key: string, size: number][] }
export interface LongListOptions<T> {
  /** An id that stays with the row for good, never its place in the list. */
  key: (item: T) => string;
  /** A height to use until the row has been measured. */
  estimate: (item: T) => number;
  html: (item: T) => string;
  /** Rows drawn past each edge of the window. */
  overscan?: number;
  /** Where the place is kept for coming back. */
  id: string;
  /** Go back to that place now, or start at the top. */
  back?: boolean;
}

const read = (id: string): Saved | null => { try { const s = JSON.parse(sessionStorage.getItem(`list:${id}`) ?? 'null'); return typeof s?.key === 'string' && Array.isArray(s.sizes) ? s : null; } catch { return null; } };
/** How far down the page an element starts. Unlike its rectangle, this ignores animations that are still running. */
const down = (el: HTMLElement | null) => { let y = 0; for (; el; el = el.offsetParent as HTMLElement | null) y += el.offsetTop; return y; };

export function longList<T>(box: HTMLElement, first: readonly T[], o: LongListOptions<T>) {
  let items = first, margin = down(box), held: string | null = null, busy = false, again = false, closed = false;
  const drawn = new Map<string, HTMLElement>(), saved = o.back ? read(o.id) : null, known = new Map(saved?.sizes);
  const place = saved ? items.findIndex(x => o.key(x) === saved.key) : -1, size = (x: T) => known.get(o.key(x)) ?? o.estimate(x);
  const options = () => ({
    count: items.length, getScrollElement: () => window, getItemKey: (i: number) => o.key(items[i]!), estimateSize: (i: number) => o.estimate(items[i]!), overscan: o.overscan ?? 6, scrollMargin: margin, anchorTo: 'end' as const,
    observeElementRect: observeWindowRect, observeElementOffset: observeWindowOffset, scrollToFn: windowScroll, measureElement, onChange: paint,
    // The row with the keyboard focus stays drawn, however far you scroll.
    rangeExtractor: (range: Parameters<typeof defaultRangeExtractor>[0]) => { const shown = defaultRangeExtractor(range), at = held == null ? -1 : items.findIndex(x => o.key(x) === held); return at < 0 || shown.includes(at) ? shown : [...shown, at].sort((a, b) => a - b); },
    initialMeasurementsCache: [...known].map(([key, size], index): VirtualItem<string> => ({ key, index, size, start: 0, end: size, lane: 0 })),
    ...(saved ? { initialOffset: place < 0 ? 0 : margin + saved.into + items.slice(0, place).reduce((y, x) => y + size(x), 0) } : {}),
  });
  const v: Virtualizer<Window, HTMLElement, string> = new Virtualizer<Window, HTMLElement, string>(options());

  function paint() {
    if (closed) return; if (busy) { again = true; return; }
    for (let n = 0; n < 8; n++) {
      busy = true; again = false; box.style.height = `${v.getTotalSize()}px`;
      const rows = v.getVirtualItems(), keep = new Set(rows.map(r => r.key)), fresh: HTMLElement[] = [];
      for (const [key, el] of drawn) if (!keep.has(key)) { el.remove(); drawn.delete(key); }
      let next = box.firstElementChild;
      for (const r of rows) {
        let el = drawn.get(r.key); if (!el) { el = document.createElement('div'); el.className = 'lrow'; el.innerHTML = o.html(items[r.index]!); drawn.set(r.key, el); fresh.push(el); }
        el.dataset.index = String(r.index); el.style.transform = `translateY(${r.start - margin}px)`;
        if (el === next) next = next.nextElementSibling; else box.insertBefore(el, next);
      }
      fresh.forEach(v.measureElement); v.measureElement(null); busy = false; if (!again) break;
    }
  }
  const update = () => { v.setOptions(options()); v._willUpdate(); paint(); };
  const save = () => {
    const y = v.scrollOffset, top = y == null ? undefined : v.getVirtualItemForOffset(y); if (!top || closed) return;
    try { sessionStorage.setItem(`list:${o.id}`, JSON.stringify({ key: top.key, index: top.index, into: y! - top.start, sizes: v.takeSnapshot().map(x => [x.key, x.size]) } satisfies Saved)); } catch { /* storage is full or off: the list opens at its start */ }
  };
  const focus = (e: FocusEvent) => { const i = (e.target as HTMLElement).closest<HTMLElement>('.lrow')?.dataset.index, item = i == null ? undefined : items[+i]; held = item === undefined ? null : o.key(item); };
  const blur = (e: FocusEvent) => { if (!box.contains(e.relatedTarget as Node | null)) held = null; };

  box.classList.add('long'); box.replaceChildren(); box.addEventListener('focusin', focus); box.addEventListener('focusout', blur); addEventListener('pagehide', save);
  const stop = v._didMount(); v._willUpdate(); paint();
  if (saved && place >= 0) { const to = v.getOffsetForIndex(place, 'start'); if (to) v.scrollToOffset(to[0] + saved.into); }
  // When something above the list grows, the rows you are looking at stay where they are. Done here and not by the browser, since Safari doesn't.
  const root = document.documentElement, anchor = root.style.overflowAnchor; root.style.overflowAnchor = 'none';
  const watch = new ResizeObserver(() => { const now = down(box), by = now - margin, y = scrollY, past = y > margin; if (closed || !by) return; margin = now; update(); if (past) v.scrollToOffset(y + by); }); watch.observe(document.body);

  return {
    /** Shows other rows, from the first one on if you were past it. */
    set(list: readonly T[]) { const y = Math.min(scrollY, margin); items = list; drawn.forEach(el => el.remove()); drawn.clear(); held = null; update(); scrollTo(0, y); paint(); },
    /** Draws the rows on screen again, for when what they show has changed. */
    refresh() { for (const [key, el] of drawn) { const item = items.find(x => o.key(x) === key); if (item !== undefined) el.innerHTML = o.html(item); } },
    close() { if (closed) return; save(); closed = true; stop(); watch.disconnect(); root.style.overflowAnchor = anchor; removeEventListener('pagehide', save); box.removeEventListener('focusin', focus); box.removeEventListener('focusout', blur); box.classList.remove('long'); box.style.height = ''; box.replaceChildren(); },
  };
}
