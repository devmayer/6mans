const { sideMenu, sideYou } = (() => {
const icon = sideIcon;
// The menu down the left side. On top you pick a half, 6mans or Replay Copilot, and below it are only that half's pages. On a phone it is a bar across the top.

const $ = s => document.querySelector(s), esc = v => String(v).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), root = document.documentElement;
const COPILOT = [['', 'Games', 'play'], ['stats', 'My stats', 'chart'], ['players', 'Players', 'people'], ['live', 'Live match', 'live']];
const phone = matchMedia('(max-width: 899px)');
const kept = k => { try { return localStorage.getItem(k); } catch { return null; } };
let drawn = '', wired = false, room = false;

/** full: words. rail: icons only, and it opens over the page when you point at it. top: the bar on phones. */
function size() { root.dataset.side = phone.matches ? 'top' : room ? 'rail' : kept('side') || 'full'; $('#fold')?.setAttribute('aria-label', root.dataset.side === 'full' ? 'Make the menu smaller' : 'Keep the menu open'); tall(); }
function tall() { phone.matches ? root.style.setProperty('--bar', `${$('#side').offsetHeight}px`) : root.style.removeProperty('--bar'); }
function show(what, on) { const b = $(what === 'more' ? '#more' : '#helpbtn'); if (!b) return; $('#side').classList.toggle(what, on); b.setAttribute('aria-expanded', on); }
const shown = what => $('#side').classList.contains(what);
function wire() {
  wired = true; size(); new ResizeObserver(tall).observe($('#side'));
  phone.addEventListener('change', () => { show('more', false); show('help', false); size(); });
  document.addEventListener('click', e => {
    if (e.target.closest('#more')) return show('more', !shown('more'));
    if (e.target.closest('#helpbtn')) return show('help', !shown('help'));
    if (e.target.closest('#fold')) { const to = root.dataset.side === 'full' ? 'rail' : 'full'; try { if (!room) localStorage.setItem('side', to); } catch { /* only for now, then */ } root.dataset.side = to; $('#fold').setAttribute('aria-label', to === 'full' ? 'Make the menu smaller' : 'Keep the menu open'); return; }
    if (e.target.closest('#side a') || !e.target.closest('.sidefoot')) { show('more', false); show('help', false); }
  });
  document.addEventListener('keydown', e => { if (e.key !== 'Escape') return; for (const [what, b] of [['help', '#helpbtn'], ['more', '#more']]) if (shown(what)) { show(what, false); $(b).focus(); } });
}

/** Puts the mark at the open page or tab. Its first place is taken at once, and after that it glides. */
const watched = new WeakSet(), moved = new ResizeObserver(all => all.forEach(x => mark(x.target.closest('nav'), false)));
function mark(box, glide = true) {
  const on = box?.querySelector('[aria-current]'); if (!box) return;
  if (!watched.has(box)) { watched.add(box); moved.observe(box); }
  box.style.setProperty('--mark', on ? 1 : 0); if (!on || !on.offsetWidth) return;
  box.classList.toggle('glides', glide && !!box.style.getPropertyValue('--w'));
  for (const [k, v] of [['--x', on.offsetLeft], ['--y', on.offsetTop], ['--w', on.offsetWidth], ['--h', on.offsetHeight]]) if (box.style.getPropertyValue(k) !== `${v}px`) box.style.setProperty(k, `${v}px`);
}

/** o: { name, picture, home, half: 'six' or 'cop', six: [[to, label, icon]], copilot: '/lab' or '' or null, beta, help: [[to, label, icon]], at: the 6mans address or Copilot part that's open, foot: html }
 *  Only what changed is touched, so nothing flickers between pages. */
function sideMenu(o) {
  const cop = o.half === 'cop', both = o.copilot != null && o.six.length, one = ([to, label, pic], at = to) => `<a href="${esc(to)}" data-at="${esc(at)}">${icon(pic)}<span>${esc(label)}</span></a>`;
  const half = (on, to, pic, name, extra = '') => `<a class="${on ? 'on' : ''}" href="${esc(to)}"${on && both ? ' aria-current="true"' : ''}><img src="${esc(pic)}" alt="" width="28" height="28"><span>${esc(name)}${extra}</span></a>`;
  const halves = (o.six.length ? half(!cop, o.home, o.picture, o.name) : '') + (o.copilot == null ? '' : half(cop, `${o.copilot}#/`, o.flask, 'Replay Copilot', o.beta ? '<small class="beta">Beta</small>' : ''));
  const html = (cop ? COPILOT.map(([to, label, pic]) => one([`${o.copilot}#/${to}`, label, pic], to)) : o.six.map(l => one(l))).join(''), help = o.help.map(l => one(l)).join('');
  const side = $('#side'), nav = side.querySelector('nav'), foot = side.querySelector('.sidefoot');
  if (!wired) {
    foot.innerHTML = `<div id="help" role="group" aria-label="Help"></div><div class="sidetools"><button type="button" id="helpbtn" data-plain aria-expanded="false" aria-controls="help">${icon('help')}<span>Help</span></button><button type="button" id="fold" data-plain aria-label="Make the menu smaller"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14 6-6 6 6 6"/></svg></button></div><div class="account"></div>`;
    side.querySelector('.sidehalf').insertAdjacentHTML('afterend', `<button type="button" id="more" data-plain aria-label="Help and account" aria-expanded="false"><svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>`);
    wire();
  }
  if (room !== !!o.room) { room = !!o.room; size(); }   // the 3D viewer gets the space; your own choice comes back after
  side.classList.toggle('solo', !both); side.classList.toggle('room', room);
  const key = halves + html + help; if (key !== drawn) { drawn = key; side.querySelector('.sidehalf').innerHTML = halves; nav.innerHTML = html; $('#help').innerHTML = help; }
  const who = foot.querySelector('.account'); if (who.dataset.was !== o.foot) { who.dataset.was = o.foot; who.innerHTML = o.foot; }
  $('#helpbtn').hidden = !help; side.querySelectorAll('[data-at], .you').forEach(a => { const on = (a.dataset.at ?? a.getAttribute('href')) === o.at; on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
  mark(nav); $('#helpbtn').classList.toggle('on', o.help.some(l => l[0] === o.at));
}
/** Who's signed in, at the bottom of the menu. The buttons carry data-act, as everywhere on 6mans. */
const sideYou = (face, name, to, extra = '') => `<a class="you" href="${esc(to)}">${face}<span><b>${esc(name)}</b><small>My page</small></span></a>${extra}<button type="button" class="quiet" data-act="logout" data-plain aria-label="Sign out" title="Sign out">${icon('leave')}</button>`;
return { sideMenu, sideYou };
})();
