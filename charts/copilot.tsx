// The views of Replay Copilot that are made with React. static/view.js loads this and hands over the data.
import type { ComponentType } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { Moves } from './copilot/bits';
import { Boost } from './copilot/Boost';
import { Duels } from './copilot/Duels';
import { Form } from './copilot/Form';
import { Lists } from './copilot/Lists';
import { Live } from './copilot/Live';
import { Mmr } from './copilot/Mmr';
import { PlayerView } from './copilot/Player';
import { Pressure } from './copilot/Pressure';
import { Season } from './copilot/Season';
import { Sessions } from './copilot/Sessions';
import { Shots } from './copilot/Shots';
import { Story } from './copilot/Story';
import { Teams } from './copilot/Teams';
import { Trend } from './copilot/Trend';
import { Usual } from './copilot/Usual';
import { Why } from './copilot/Why';

const VIEWS: Record<string, ComponentType<any>> = { boost: Boost, duels: Duels, form: Form, lists: Lists, live: Live, mmr: Mmr, player: PlayerView, pressure: Pressure, season: Season, sessions: Sessions, shots: Shots, story: Story, teams: Teams, trend: Trend, usual: Usual, why: Why }, roots = new Map<Element, { root: Root; home: Element }>();
export function draw(el: HTMLElement, kind: string, props: { name?: string }) {
  for (const [box, r] of roots) if (!box.isConnected || !r.home.isConnected) { roots.delete(box); r.root.unmount(); }
  let r = roots.get(el); if (!r) { const home = document.createElement('div'); home.className = 'rchome'; el.replaceChildren(home); r = { home, root: createRoot(home) }; roots.set(el, r); }
  const View = VIEWS[kind]!; r.root.render(<Moves><View key={props.name} {...props} /></Moves>);
}
