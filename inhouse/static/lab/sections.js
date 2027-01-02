// Which part of Replay Copilot is open: the menu on the left shows the part, and the tabs on top of the page show what's in it.
import { SITE, esc } from './util.js';
import { mark, sideMenu, sideYou } from './sidemenu.js';

const PART = { '': '', groups: '', sessions: '', stats: 'stats', coach: 'stats', how: 'stats', players: 'players', board: 'players', ranked: 'players', live: 'live' };
const TABS = {
  '': [['', 'My games'], ['groups', SITE ? "Everyone's games" : 'Groups'], ['sessions', 'By session']],
  stats: [['stats', 'Overview'], ['stats/season', 'In 3D'], ['coach//habits', 'What to work on'], ['coach//recap', 'Recap'], ['stats/why', 'Why you win'], ['stats/clutch', 'Under pressure'], ['how', 'How this works']],
  ...(SITE ? { players: [['players', 'Everyone'], ['board', 'Leaders']] } : {}),
};
const tabs = document.createElement('nav'); tabs.id = 'tabs'; tabs.setAttribute('aria-label', 'In this part'); tabs.hidden = true;
let now = { at: '' }, you = null, drawn = null;

/** Which tab an address belongs to. */
function tabOf(page, id, at) {
  if (page === 'coach') return `coach//${id === 'voice' ? 'habits' : at === 'habits' ? at : 'recap'}`;
  if (page === 'ranked') return 'board';
  return page === 'stats' && ['why', 'trends', 'clutch', 'season'].includes(id) ? `stats/${id === 'trends' ? 'why' : id}` : page;
}
function paint() {
  const site = { name: '6Mans', picture: '/static/apple-touch-icon.png', home: '/', copilot: '/lab', flask: '/static/lab.svg', beta: true, six: [['/', 'Queues', 'swap'], ['/leaderboard', 'Leaderboard', 'trophy'], ['/matches', 'Matches', 'log']],
    help: [['/guide', 'Docs', 'help'], ['/support', 'Contact support', 'chat'], ...(you?.staff ? [['/admin', 'Staff', 'sliders']] : [])], foot: you ? sideYou(you.face, you.name, `/player/${you.id}`) : '' };
  sideMenu({ ...(SITE ? site : { name: 'Replay Copilot', home: '#/', copilot: '', flask: '/lab.svg', six: [], help: [], foot: '' }), half: 'cop', ...now });
}
/** The games you picked on one tab of My stats stay picked on the others. */
function paintTabs(part, tab, picked) {
  const list = TABS[part], main = document.querySelector('#app'); tabs.hidden = !list || tab == null; if (tabs.hidden) return;
  if (tabs.nextElementSibling !== main) main.before(tabs);
  const href = to => `#/${picked && to.startsWith('coach//') ? to.replace('//', `/${picked}/`) : to}`;
  if (drawn !== part) { drawn = part; tabs.innerHTML = list.map(([to, name]) => `<a data-tab="${to}"><span>${esc(name)}</span></a>`).join(''); tabs.scrollLeft = 0; }
  for (const a of tabs.children) { const on = a.dataset.tab === tab; a.href = href(a.dataset.tab); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); if (on && tabs.scrollWidth > tabs.clientWidth) tabs.scrollTo({ left: a.offsetLeft - tabs.clientWidth / 2 + a.offsetWidth / 2, behavior: 'smooth' }); }
  mark(tabs);
}
export function sections(page, id, at) {
  if (page === 'live' && id === 'add') page = '';   // adding a game belongs to Games
  const part = PART[page] ?? (page === 'join' ? null : ''), room = page === 'replay';
  now = { at: part, room }; paint();
  paintTabs(part, room || part == null ? null : tabOf(page, id, at), page === 'coach' && /^(\d+|last\d+)$/.test(id || '') ? id : '');
}
/** Called when it's known who is signed in. */
export function signedIn(s, face) { you = { ...s, face }; paint(); }
if (SITE) document.addEventListener('click', async e => { if (!e.target.closest('#side [data-act=logout]')) return; await fetch('/auth/logout', { method: 'POST', headers: { 'X-Portal': '1' } }); location.href = '/'; });
