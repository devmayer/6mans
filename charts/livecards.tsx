// The graphs on the live match screen. Replay Copilot's app shows them too, next to a running game, so they only move when a number changes.
import type { ComponentType } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { Flow } from './live/Flow';
import { Shots, Touches } from './live/Pitch';
import { Duel, Parts, Ring, Tank } from './live/Meters';

const CARDS: Record<string, ComponentType<any>> = { ball: Ring, chart: Flow, duel: Duel, map: Shots, me: Tank, parts: Parts, touch: Touches }, roots = new Map<Element, { root: Root; home: Element }>();
export function card(el: HTMLElement, kind: string, props: { name?: string }) {
  for (const [box, r] of roots) if (!box.isConnected || !r.home.isConnected) { roots.delete(box); r.root.unmount(); }
  let r = roots.get(el); if (!r) { const home = document.createElement('div'); home.className = 'ncard'; el.replaceChildren(home); r = { home, root: createRoot(home) }; roots.set(el, r); }
  const Card = CARDS[kind]!; r.root.render(<Card key={props.name} {...props} />);
}
