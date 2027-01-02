const { adorn, icon: sideIcon } = (() => {
// Small line icons for Replay Copilot's buttons and headings. Each one sits beside words, so screen readers skip it.
const D = {
  log: '<path d="M5 3h10l4 4v14H5z"/><path d="M9 11h6M9 15h6"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  out: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v6H4V6h6"/>',
  wand: '<path d="M4 20 15 9M17 3v4M15 5h4M20 11v3M18.500 12.500h3"/>',
  power: '<path d="M12 3v8"/><path d="M6.500 7a8 8 0 1 0 11 0"/>',
  live: '<circle cx="12" cy="12" r="2"/><path d="M8 8a5.600 5.600 0 0 0 0 8M16 8a5.600 5.600 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"/>',
  play: '<path d="M7 4.500v15l12-7.500z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="1"/>',
  full: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
  send: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v5h16v-5"/>',
  get: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 15v5h16v-5"/>',
  ball: '<circle cx="12" cy="12" r="8.500"/><path d="m12 8 3.800 2.800-1.500 4.400H9.700l-1.500-4.400zM12 8V3.500M15.800 10.800l4.300-1.400M14.300 15.200l2.600 3.700M9.700 15.200l-2.600 3.700M8.200 10.800 3.900 9.400"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  folder: '<path d="M3 6h6l2 3h10v10H3z"/>',
  warn: '<path d="M12 4 2.500 20h19zM12 10v4M12 17v.5"/>',
  check: '<path d="m4 12.500 5.500 5.500L20 7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  bin: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
  link: '<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-5.700-5.700l-1.300 1.300"/><path d="M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 5.700 5.700l1.300-1.300"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="1.500"/><path d="M16 8V4H4v12h4"/>',
  picture: '<rect x="3" y="5" width="18" height="14" rx="1.500"/><circle cx="8.500" cy="10" r="1.500"/><path d="m4 18 5.500-5 3.500 3 3-2.500 4.500 4"/>',
  find: '<circle cx="10.500" cy="10.500" r="6"/><path d="m15 15 5.500 5.500"/>',
  left: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  right: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4.500 20.500a7.500 7.500 0 0 1 15 0"/>',
  people: '<circle cx="9" cy="8.500" r="3.500"/><path d="M2.500 20a6.500 6.500 0 0 1 13 0M16 5.300a3.500 3.500 0 0 1 0 6.400M18 14.500a6.500 6.500 0 0 1 3.500 5.500"/>',
  trophy: '<path d="M7 4h10v5a5 5 0 0 1-10 0zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4M12 14v4M8 20h8"/>',
  chart: '<path d="M4 4v16h16M8 16v-4M12 16V8M16 16v-6"/>',
  clock: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7v5l3.500 2"/>',
  bell: '<path d="M6 17v-6a6 6 0 0 1 12 0v6l2 2H4zM10 21.500h4"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="1.500"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  unlock: '<rect x="5" y="11" width="14" height="9" rx="1.500"/><path d="M8 11V8a4 4 0 0 1 7.500-2"/>',
  edit: '<path d="m4 20 1-4L16 5l3 3L8 19zM14 7l3 3"/>',
  save: '<path d="M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-6h8v6"/>',
  again: '<path d="M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5"/>',
  sound: '<path d="M4 9.500v5h4l5 4v-13l-5 4zM16.500 9a4 4 0 0 1 0 6M19 6.500a8 8 0 0 1 0 11"/>',
  camera: '<path d="M3 7h4l2-2.500h6L17 7h4v12H3z"/><circle cx="12" cy="13" r="3.500"/>',
  cube: '<path d="m12 3 8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  eye: '<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/>',
  undo: '<path d="M8 4L3.500 8.500 8 13M4 8.500h10.500a5.500 5.500 0 0 1 0 11H9"/>',
  redo: '<path d="M16 4l4.500 4.500L16 13M20 8.500H9.500a5.500 5.500 0 0 0 0 11H15"/>',
  hide: '<path d="M4 4l16 16M9 6a9 9 0 0 1 3-.5c6 0 9.500 6.500 9.500 6.500a16 16 0 0 1-3 3.700M6 8a16 16 0 0 0-3.500 4S6 18.500 12 18.500a9 9 0 0 0 3.500-.7"/>',
  leave: '<path d="M10 4H4v16h6M9 12h11M16 8l4 4-4 4"/>',
  enter: '<path d="M14 4h6v16h-6M4 12h11M11 8l4 4-4 4"/>',
  help: '<circle cx="12" cy="12" r="8.500"/><path d="M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.700.300-1 .800-1 1.700M12 16.500v.2"/>',
  ban: '<circle cx="12" cy="12" r="8.500"/><path d="m6 6 12 12"/>',
  swap: '<path d="M4 8h14l-3-3M20 16H6l3 3"/>',
  target: '<circle cx="12" cy="12" r="8.500"/><circle cx="12" cy="12" r="4"/><path d="M12 12v.1"/>',
  chat: '<path d="M4 5h16v11H10l-5 4v-4H4z"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
  math: '<rect x="5" y="3" width="14" height="18" rx="1.500"/><path d="M8.500 7h7M8.500 12h.1M12 12h.1M15.500 12h.1M8.500 16.500h.1M12 16.500h.1M15.500 16.500h.1"/>',
};
const icon = k => `<svg class="icn" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${D[k]}</svg>`;
/** Puts icons on buttons that are already on the page. */
const mark = (list, root = document) => { for (const [at, k] of Object.entries(list)) { const b = root.querySelector(at); if (b && !b.querySelector('.icn')) b.insertAdjacentHTML('afterbegin', icon(k)); } };

/** Which icon goes with a button's words. The first line that fits wins. Buttons with other words stay plain. */
const SAYS = [
  [/^send to |^send /, 'send'], [/^(not me|cancel|close|no$|no thanks|decline|none of these|skip|clear$)/, 'close'], [/^(stop|turn off)/, 'stop'],
  [/^(done|ok$|yes|ready|save these|accept|tick all|keep my spot)/, 'check'], [/^(save|set rating)/, 'save'], [/^(disconnect|leave|sign out|lift)/, 'leave'],
  [/^(remove|delete|take out|empty|clear it|fire the)/, 'bin'], [/^(download|export|get )/, 'get'], [/^(upload|add a replay|add replays|add games|add a game)/, 'send'],
  [/^(join|sign in|play as)/, 'enter'], [/^(add|new |create)/, 'plus'], [/^(copy.*link|link|share)/, 'link'], [/^copy.*image/, 'picture'], [/^copy/, 'copy'], [/^(pick from a folder|open the app's folder)/, 'folder'],
  [/^(pick|focus|see the moments)/, 'target'], [/^(play(?!er)|watch|highlights|open live)/, 'play'], [/^pause/, 'pause'], [/^connect/, 'plug'], [/^(back|older|previous|‹)/, 'left'], [/^(newer|next|start$|go to|continue|›)/, 'right'],
  [/^(live match|stats api)/, 'live'], [/^(transcript|read transcript|log$|match history|matches|all matches|problems)/, 'log'], [/^(match page|full match|open|details|see the match|see the app|whole series)/, 'out'],
  [/^(leaderboard|stat leaders|season)/, 'trophy'], [/(compare|replays with them)/, 'people'], [/^(start new season|rematch|run it|swap|replace)/, 'swap'], [/^(check|refresh|try again|reload|put panels back)/, 'again'],
  [/(stats|totals|activity)$/, 'chart'], [/^(what to work on|hire the)/, 'target'], [/^(edit|rename)/, 'edit'], [/^(settings|options|preview|show display)/, 'sliders'], [/^show/, 'eye'], [/^(hide|fold)/, 'hide'], [/^undo/, 'undo'], [/^redo/, 'redo'],
  [/^(how it works|about|help|setup guide|contact)/, 'help'], [/^notify/, 'bell'], [/^lock/, 'lock'], [/^unlock/, 'unlock'], [/^ban/, 'ban'], [/^(sound|volume)/, 'sound'], [/^(camera)/, 'camera'], [/^(search|find|look)/, 'find'],
  [/^work it out/, 'math'], [/^(full screen|real size)/, 'full'], [/(profile|6mans page)$/, 'person'], [/^(all sessions|sessions)/, 'clock'], [/^turn it on/, 'power'], [/^(instagram|message)/, 'chat'], [/3d/, 'cube'],
];
/** Gives a button the icon that fits its words. Tabs, table headings and buttons that hold more than words are left alone. */
function dress(b) {
  if (b.childElementCount || b.closest('.seg, .itabs, th, [data-plain]')) return;
  const says = b.textContent.trim().toLowerCase(); if (!says || says.length > 45) return;
  const k = (SAYS.find(([fits]) => fits.test(says)) || [])[1]; if (k) b.insertAdjacentHTML('afterbegin', icon(k));
}
/** Dresses every button on the page now, and any that are drawn later. It runs before the page is painted, so nothing jumps. */
function adorn() {
  const all = 'button, a.btn', look = n => { if (n.nodeType !== 1) return; if (n.matches(all)) dress(n); n.querySelectorAll(all).forEach(dress); };
  look(document.body);
  new MutationObserver(list => { for (const { target, addedNodes } of list) { const b = addedNodes.length && target.nodeType === 1 && target.closest(all); if (b) dress(b); else addedNodes.forEach(look); } }).observe(document.body, { childList: true, subtree: true });
}
return { adorn, icon };
})();
