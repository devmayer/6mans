import { beforeEach, expect, test } from 'vitest';
// @ts-expect-error plain JavaScript, shared with the rest of the site
import { deck } from '../../inhouse/static/lab/layout.js';

const NAMES = { a: 'Roster', b: 'Graph', c: 'Shots', d: 'Events' }, LAYOUT = { Balanced: [[1, ['a', 1], ['b', 1]], [1, ['c', 1], ['d', 1]]] }; let box: HTMLElement, bar: HTMLElement, cards: any;
type Spot = [number, number, number, number];
const spots = () => Object.fromEntries([...box.querySelectorAll<HTMLElement>('[data-c]')].filter(e => e.style.position === 'absolute').map(e => [e.dataset.c!, ['left', 'top', 'width', 'height'].map(k => Math.round(parseFloat((e.style as any)[k]))) as Spot]));
const button = (t: string) => bar.querySelector<HTMLButtonElement>(`[data-t=${t}]`)!, clash = () => { const s = Object.values(spots()); return s.some((p, i) => s.some((q, j) => i < j && p[0] < q[0] + q[2] - 1 && q[0] < p[0] + p[2] - 1 && p[1] < q[1] + q[3] - 1 && q[1] < p[1] + p[3] - 1)); };
function pull(k: string, edge: string, dx: number, dy: number) { const at = box.querySelector(`[data-k=${k}]${edge ? ` [data-edge=${edge}]` : ''}`)!, go = (el: EventTarget, type: string, x: number, y: number) => el.dispatchEvent(new MouseEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0 })); go(at, 'pointerdown', 100, 100); go(window, 'pointermove', 100 + dx, 100 + dy); go(window, 'pointerup', 100 + dx, 100 + dy); }
const start = () => { box = document.createElement('div'); bar = document.createElement('div'); box.innerHTML = Object.keys(NAMES).map(k => `<div data-c="${k}"></div>`).join(''); document.body.append(box, bar); box.style.fontSize = '10px'; const tools = () => cards.tools(bar, () => cards.edit(false)); cards = deck(box, NAMES, Object.fromEntries(Object.keys(NAMES).map(k => [k, [8, 4]])), () => { if (cards.editing()) tools(); }); cards.use('wide', LAYOUT); cards.edit(true); tools(); };
beforeEach(start);

test('a card gets narrower without changing any other card', () => { const was = spots(); pull('a', 'r', -60, 0); const now = spots(); expect(now.a![2]).toBeLessThan(was.a![2]); for (const k of ['b', 'c', 'd']) expect(now[k]).toEqual(was[k]); });
test('a bigger card pushes others away, and nothing overlaps', () => { const was = spots(); pull('a', 'br', 120, 60); const now = spots(); expect(now.a![2]).toBeGreaterThan(was.a![2]); expect(now.a![3]).toBeGreaterThan(was.a![3]); for (const k of ['b', 'c', 'd']) expect(now[k]!.slice(2)).toEqual(was[k]!.slice(2)); expect(clash()).toBe(false); });
test('undo and redo go back and forth one change at a time', () => {
  const first = spots(); expect(button('undo').disabled).toBe(true); pull('a', 'r', -60, 0); const second = spots(); pull('c', 'b', 0, 40); const third = spots();
  button('undo').click(); expect(spots()).toEqual(second); button('undo').click(); expect(spots()).toEqual(first); expect(button('undo').disabled).toBe(true); button('redo').click(); button('redo').click(); expect(spots()).toEqual(third); expect(button('redo').disabled).toBe(true);
});
test('Ctrl+Z works, and a new change clears redo', () => { const first = spots(); pull('a', 'r', -60, 0); document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true })); expect(spots()).toEqual(first); expect(button('redo').disabled).toBe(false); pull('d', 'r', -50, 0); expect(button('redo').disabled).toBe(true); });
test('hide and bring back a card', () => { box.querySelector<HTMLElement>('[data-k=b] [data-go=hide]')!.click(); expect(Object.keys(spots())).toHaveLength(3); const add = bar.querySelector<HTMLSelectElement>('[data-t=add]')!; add.value = 'b'; add.dispatchEvent(new Event('change', { bubbles: true })); expect(Object.keys(spots())).toHaveLength(4); expect(clash()).toBe(false); });
test('the layout is still there after closing and opening again', () => { pull('a', 'r', -60, 0); cards.edit(false); const was = spots(); document.body.innerHTML = ''; start(); expect(spots()).toEqual(was); });
test('a layout saved by an older version still opens', () => { document.body.innerHTML = ''; localStorage.setItem('live-layout', JSON.stringify({ wide: { cols: [{ w: 2, cards: [['a', 1]] }, { w: 1, cards: [['c', 1], ['d', 1]] }] } })); start(); expect(Object.keys(spots()).sort()).toEqual(['a', 'c', 'd']); pull('a', 'b', 0, -50); expect(clash()).toBe(false); });
