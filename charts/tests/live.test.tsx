import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';
import { Flow } from '../live/Flow';
import { Duel, Parts, Ring, Tank } from '../live/Meters';
import { Shots, Touches } from '../live/Pitch';

const PLAYERS = [{ id: 'a', name: 'Ana', team: 0, you: true, ball: 30 }, { id: 'b', name: 'Ben', team: 0, you: false, ball: 10 }, { id: 'c', name: 'Cam', team: 1, you: false, ball: 60 }];
test('possession ring: everyone gets their share of the circle', () => {
  const { container } = render(<Ring held={40} team={0} players={PLAYERS} />), arcs = [...container.querySelectorAll<SVGElement>('.narc')];
  expect(arcs).toHaveLength(3); expect(arcs.map(a => parseFloat(a.style.strokeDasharray))).toEqual([59.1, 9.1, 29.1]); expect(screen.getByRole('img').getAttribute('aria-label')).toContain('40%');
});
test('possession ring: pointing at a name shows that player in the middle', async () => {
  const { container } = render(<Ring held={40} team={0} players={PLAYERS} />); expect(container.querySelector('p')!.textContent).toBe('40%your team');
  await userEvent.hover(screen.getByText('Cam')); expect(container.querySelector('p')!.textContent).toBe('60 sCam');
});
test('possession ring: waits for the first touch', () => { render(<Ring held={null} team={0} players={PLAYERS} />); expect(screen.getByText(/Fills in/)).toBeTruthy(); });

const NOW = { boost: 5, empty: 40, full: 3, slow: 20, fast: 11, fast_share: 10, fast_boost: 120, small: 4, big: 2 };
test('boost: a nearly empty tank and bad habits stand out', () => {
  const { container } = render(<Tank now={NOW} usual={{ empty: 10, full: 5, slow: 30 }} mates={[{ id: 'b', name: 'Ben', boost: 80 }]} last={3} />);
  expect(container.querySelector('.ndial.mega')!.className).toContain('low'); expect(screen.getByText('Out of boost').closest('button')!.className).toContain('bad'); expect(screen.getByText('Driving slowly').closest('button')!.className).not.toContain('bad'); expect(container.querySelectorAll('.ndial')).toHaveLength(2);
});
test('boost: nothing to show while not driving', () => { render(<Tank now={null} usual={{ empty: 0, full: 0, slow: 0 }} mates={[]} last={null} />); expect(screen.getByText('Shown while you play.')).toBeTruthy(); });

test('team against team: bars share out, the side behind is dimmer, 0 - 0 is empty', () => {
  const { container } = render(<Duel team={0} rows={[{ name: 'Goals', a: 3, b: 1 }, { name: 'Saves', a: 0, b: 0 }]} />), bars = [...container.querySelectorAll<HTMLElement>('u')];
  expect(bars.map(b => b.style.width)).toEqual(['75%', '25%', '0%', '0%']); expect(bars.map(b => b.style.opacity)).toEqual(['1', '0.42', '1', '1']);
});
test('time split: percentages add up even when the numbers do not', () => { render(<Parts kind="spd" names={['Slow', 'Boost speed', 'Supersonic']} players={[{ id: 'a', name: 'Ana', team: 0, you: true, v: [100, 50, 50] }]} />); expect(['50%', '25%'].map(t => screen.getAllByText(t).length)).toEqual([1, 2]); });
test('amounts: one bar each, longest is full', () => { const { container } = render(<Parts kind="pads" names={['Small']} players={[{ id: 'a', name: 'Ana', team: 0, you: true, v: [20] }, { id: 'b', name: 'Ben', team: 0, you: false, v: [5] }]} />); expect([...container.querySelectorAll('u')].map(u => u.style.width)).toEqual(['100%', '25%']); });

const flow = (range = vi.fn()) => ({ n: 101, max: 100, even: true, colors: ['blue', 'orange'] as [string, string], label: 'Possession', series: [{ name: 'Last 30 seconds', color: 'blue', values: Array.from({ length: 101 }, (_, i) => i < 5 ? null : i) }], events: [{ i: 50, goal: true, color: 'blue', text: 'Goal: Ana' }, { i: 51, goal: false, color: 'blue', text: 'Save: Ana' }], say: Array.from({ length: 101 }, (_, i) => `${i}s`), unit: '%', range });
test('graph: a goal wins over a save on the same spot', () => { const { container } = render(<Flow {...flow()} />); expect(container.querySelectorAll('.ngoal')).toHaveLength(1); expect(container.querySelectorAll('.nsave')).toHaveLength(0); });
test('graph: dragging zooms in, the button brings the whole match back', async () => {
  const range = vi.fn(), { container } = render(<Flow {...flow(range)} />), svg = container.querySelector('svg')!;
  fireEvent.pointerDown(svg, { clientX: 11, button: 0, pointerId: 1 }); fireEvent.pointerMove(svg, { clientX: 300 }); fireEvent.pointerUp(svg);
  expect(range).toHaveBeenCalledWith(0, 50); await userEvent.click(screen.getByText('Whole match')); expect(range).toHaveBeenLastCalledWith(null); expect(screen.queryByText('Whole match')).toBeNull();
});
test('graph: a small slip of the mouse does not zoom', () => { const range = vi.fn(), { container } = render(<Flow {...flow(range)} />), svg = container.querySelector('svg')!; fireEvent.pointerDown(svg, { clientX: 100, button: 0, pointerId: 1 }); fireEvent.pointerMove(svg, { clientX: 106 }); fireEvent.pointerUp(svg); expect(range).not.toHaveBeenCalled(); });
test('graph: pointing at it shows the value there', () => { const { container } = render(<Flow {...flow()} />); fireEvent.pointerMove(container.querySelector('svg')!, { clientX: 300 }); expect(container.querySelector('.ntip')!.textContent).toContain('50%'); });

test('shots: pointing at a ball tells whose it was, how fast and how high', () => {
  const { container } = render(<Shots team={0} X={4096} shots={[{ id: '0a', who: 'You', team: 0, u: .5, v: 0, z: .5, speed: 92.4, clock: '4:19' }]} />); fireEvent.mouseEnter(container.querySelector('.nshot')!); fireEvent.mouseOver(container.querySelector('.nshot')!); const tip = container.querySelector('.ntip')!.textContent!; expect(tip).toContain('You'); expect(tip).toContain('92 km/h'); expect(tip).toContain('10.2 m');
});
test('touches: counts the ones around the pointer', () => { const { container } = render(<Touches team={0} X={4096} hits={[[0, 0], [.05, 0], [.9, .9]]} />), f = container.querySelector('.nfield')!; let most = ''; for (let y = 60; y < 300; y += 10) { fireEvent.pointerMove(f, { clientX: 300, clientY: y }); const t = container.querySelector('.ntip b')?.textContent ?? ''; if (t > most) most = t; } expect(most).toBe('2 touches'); });
