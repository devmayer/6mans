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
};
export const icon = k => `<svg class="icn" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${D[k]}</svg>`;
/** Puts icons on buttons that are already on the page. */
export const mark = (list, root = document) => { for (const [at, k] of Object.entries(list)) { const b = root.querySelector(at); if (b && !b.querySelector('.icn')) b.insertAdjacentHTML('afterbegin', icon(k)); } };
