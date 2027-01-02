import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';
import { Moves } from '../copilot/bits';
import { Pressure } from '../copilot/Pressure';
import { Sessions } from '../copilot/Sessions';
import { Teams } from '../copilot/Teams';
import { Trend, type Game } from '../copilot/Trend';
import { Usual } from '../copilot/Usual';
import { Why } from '../copilot/Why';

const games = (n: number, f = (i: number) => i): Game[] => Array.from({ length: n }, (_, i) => ({ at: 1e9 + i * 1e5, to: `#/g${i}`, won: i % 2 === 0, score: '3 - 1', you: f(i), them: 5 })), say = (v: number) => v.toFixed(1), show = (x: React.ReactNode) => render(<Moves>{x}</Moves>);

test('over time: every game is a dot, and single games turn into an average of ten from 30 on', () => {
  const { container, rerender } = show(<Trend name="Goals" games={games(12)} dir={1} say={say} />);
  expect(container.querySelectorAll('circle.dot')).toHaveLength(12); expect(container.querySelectorAll('circle.w')).toHaveLength(6); expect(screen.queryByText(/average of ten/)).toBeNull();
  rerender(<Moves><Trend name="Goals" games={games(30)} dir={1} say={say} /></Moves>); expect(screen.getByText(/average of ten/)).toBeTruthy();
});
test('over time: arrow keys walk the games and Enter opens one', () => {
  show(<Trend name="Goals" games={games(5)} dir={1} say={say} />); const plot = screen.getByRole('slider'); fireEvent.keyDown(plot, { key: 'ArrowLeft' }); expect(screen.getByRole('status').textContent).toContain('You 4.0, them 5.0');
  fireEvent.keyDown(plot, { key: 'ArrowLeft' }); fireEvent.keyDown(plot, { key: 'Enter' }); expect(location.hash).toBe('#/g3');
});
test('over time: games without the number are skipped, and one game draws nothing', () => {
  const { container } = show(<Trend name="Goals" games={games(5).map((g, i) => i === 2 ? { ...g, you: null } : g)} dir={1} say={say} />); expect(container.querySelectorAll('circle')).toHaveLength(4); expect(container.innerHTML).not.toContain('NaN');
  show(<Trend name="x" games={games(1).map(g => ({ ...g, them: null }))} dir={1} say={say} />); expect(screen.getByText(/None of these games/)).toBeTruthy();
});
test('why you win: biggest gap first, one pick drives both graphs', async () => {
  const pick = vi.fn(), stats = [{ k: 'a', name: 'Shots', help: '', dir: 1, d: .3, games: games(20) }, { k: 'b', name: 'Empty tank', help: '', dir: -1, d: -.9, games: games(20) }, { k: 'c', name: 'Passes', help: '', dir: 1, d: .05, games: games(20) }];
  const { container } = show(<Why stats={stats} say={(_, v) => say(v)} onPick={pick} />); const names = () => [...container.querySelectorAll('.whylist [aria-pressed] b')].map(x => x.textContent);
  expect(names()).toEqual(['Empty tank', 'Shots']); expect(container.querySelector('h2')!.textContent).toBe('Empty tank'); await userEvent.click(screen.getByText('Show all 3 stats')); expect(names()).toHaveLength(3);
  await userEvent.click(screen.getByText('Shots')); expect(container.querySelector('h2')!.textContent).toBe('Shots'); expect(pick).toHaveBeenCalledWith('a'); expect(container.querySelectorAll('.piles circle')).toHaveLength(20);
});
test('why you win: says so when there are too few games, and lists a start stat that is not a clear gap', () => {
  const stats = [{ k: 'a', name: 'Shots', help: '', dir: 1, d: .6, games: games(6) }, { k: 'c', name: 'Passes', help: '', dir: 1, d: 0, games: games(6) }]; const { container } = show(<Why stats={stats} say={(_, v) => say(v)} start="c" />);
  expect(screen.getByText(/don't read much/)).toBeTruthy(); expect(container.querySelector('[aria-pressed=true]')!.textContent).toBe('Passes');
});
const row = (k: string, now: number, usual: number | null, dir = 1, n = 3) => ({ k, name: k, help: 'What it is.', dir, now, usual, spread: 1, games: games(n) });
test('your usual: lower is better is turned around, and normal ups and downs get no color', () => {
  show(<Usual rows={[row('Goals', 5, 2), row('Empty', 5, 2, -1), row('Saves', 2.5, 2)]} say={(_, v) => say(v)} label="Average" note="n" />); const c = (n: RegExp) => screen.getByRole('button', { name: n }).className;
  expect(c(/^Goals.*better/)).toBe('w'); expect(c(/^Empty.*worse/)).toBe('l'); expect(c(/^Saves.*about usual/)).toBe('');
});
test('your usual: one game has no line over time, and no usual leaves the track empty', () => { const { container } = show(<Usual rows={[row('Goals', 5, null, 1, 1)]} say={(_, v) => say(v)} label="This game" note="n" />); expect(container.querySelector('.trend')).toBeNull(); expect(container.querySelector('.ustrack i')).toBeNull(); });

const played = (n: number, w: number) => Array.from({ length: n }, (_, i) => ({ at: i, to: `#/p${i}`, won: i < w, score: '1 - 0', list: 'Ranked', ot: false }));
test('under pressure: small counts are numbers, clear gaps get a color, and a click shows the games', async () => {
  const { container } = show(<Pressure usual={50} sits={[{ name: 'First goal', games: played(100, 75) }, { name: 'Overtime', games: played(4, 1) }, { name: 'Never', games: [] }]} runs={[]} note="" goals="" fade="" spot={[]} after={[]} minutes={[{ name: '1st minute', us: 2, them: 5, games: played(3, 1) }]} />), li = container.querySelectorAll('.prrates li');
  expect(li[0]!.className).toBe('w'); expect(li[0]!.textContent).toContain('75%'); expect(li[1]!.className).toBe('few'); expect(li[1]!.textContent).toContain('1 of 4'); expect(li[2]!.querySelector('button')!.disabled).toBe(true); expect(container.querySelector('.net')!.textContent).toBe('1st minute −3');
  await userEvent.click(li[0]!.querySelector('button')!); expect(container.querySelectorAll('.prgames a')).toHaveLength(8); await userEvent.click(screen.getByText('Show all 100')); expect(container.querySelectorAll('.prgames a')).toHaveLength(100);
});
test('sessions: only a session above the players you face turns red, and Enter opens it', () => {
  const open = vi.fn(), { container } = show(<Sessions picked="b" open={open} list={[{ id: 'a', at: 1, games: 2, you: .2, them: .5 }, { id: 'b', at: 2, games: 1, you: .9, them: .5 }, { id: 'c', at: 3, games: 1, you: null, them: .5 }]} />);
  expect(container.querySelectorAll('.over')).toHaveLength(1); const s = screen.getByRole('slider'); fireEvent.keyDown(s, { key: 'ArrowLeft' }); fireEvent.keyDown(s, { key: 'ArrowLeft' }); fireEvent.keyDown(s, { key: 'Enter' }); expect(open).toHaveBeenCalledWith('b');
});
test('teams: topics switch the rows, and the side ahead is marked', async () => {
  const rows = [{ k: 's', name: 'Shots', topic: 'Attack', a: 4, b: 7, sayA: '4', sayB: '7' }, { k: 'd', name: 'Demos', topic: 'Defence', a: 0, b: 0, sayA: '0', sayB: '0' }], { container } = show(<Teams rows={rows} names={['Blue', 'Orange']} />);
  expect(container.querySelector('.most')!.textContent).toBe('7'); await userEvent.click(screen.getByText('Defence')); expect(container.querySelectorAll('li')).toHaveLength(1); expect(container.querySelector('.most')).toBeNull(); expect(container.innerHTML).not.toContain('NaN');
});
