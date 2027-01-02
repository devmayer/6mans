// Replay Copilot's four parts, and the tabs inside each. The header's menu only shows the parts.
import { SITE } from './util.js';

const PARTS = {
  games: [['', 'My games'], ['groups', SITE ? "Everyone's games" : 'Groups'], ['sessions', 'By session']],
  stats: [['stats', 'Overview'], ['coach//habits', 'What to work on'], ['coach//recap', 'Recap'], ['stats/trends', 'Over time'], ['coach//playstyle', 'Wins vs losses'], ['stats/clutch', 'Under pressure']],
  players: [['players', 'Players'], ...(SITE ? [['board', 'Leaders']] : [])],
};
const PART = { '': 'games', groups: 'games', sessions: 'games', stats: 'stats', coach: 'stats', how: 'stats', players: 'players', board: 'players', ranked: 'players', live: 'live' };

/** Which tab an address belongs to. Games and sessions you picked stay picked as you change tabs. */
function tabOf(page, id, at) {
  if (page === 'coach') return `coach//${id === 'voice' ? 'habits' : ['habits', 'playstyle'].includes(at) ? at : 'recap'}`;
  if (page === 'ranked') return 'board';
  return page === 'stats' && ['trends', 'clutch'].includes(id) ? `stats/${id}` : page;
}
export function sections(page, id, at) {
  let nav = document.querySelector('#parts'); if (!nav) { nav = document.createElement('nav'); nav.id = 'parts'; nav.className = 'itabs'; document.querySelector('#app').before(nav); }
  if (page === 'live' && id === 'add') page = '';   // adding a game belongs to My games
  const part = PART[page] ?? (page === 'replay' || page === 'join' ? '' : 'games'), tabs = PARTS[part], on = tabOf(part === 'games' && PART[page] == null ? '' : page, id, at);
  document.querySelectorAll('[data-nav]').forEach(a => a.classList.toggle('on', a.dataset.nav === (page === 'replay' ? 'games' : part)));
  nav.hidden = !(tabs?.length > 1); if (nav.hidden) { nav.innerHTML = ''; return; }
  const kept = page === 'coach' && /^(\d+|last\d+)$/.test(id || '') ? id : '', link = ([to, name]) => `<a href="#/${kept ? to.replace('//', `/${kept}/`) : to}"${to === on ? ' class="on" aria-current="page"' : ''}>${name}</a>`;
  nav.setAttribute('aria-label', { games: 'Games', stats: 'My stats', players: 'Players' }[part]);
  nav.innerHTML = `${tabs.map(link).join('')}${part === 'stats' ? `<a href="#/how" class="how${page === 'how' ? ' on' : ''}"${page === 'how' ? ' aria-current="page"' : ''}>How this works</a>` : ''}`;
  const here = nav.querySelector('.on'); if (here) nav.scrollLeft = here.offsetLeft - nav.offsetLeft - 40; // on phones the tabs scroll: start where you are
}
