// The goals of a match recorded live: the goal, the field and the list, linked. Point at one and the others follow; pick one and the shot plays.
import { esc, clock } from './util.js';
import { size } from './hits.js';

const R = 56, still = matchMedia('(prefers-reduced-motion: reduce)'), kmh = v => Math.round(v * .036), left = c => c[1] ? `+${clock(c[0])}` : clock(c[0]);

/** The scorer's last touch before the ball went in, out of every touch of the match. The clock stands still until the next kickoff is hit, so from that touch on it's the next play. */
function shotOf(g, hits) {
  const c = g.clock, next = hits.findIndex(h => h[6] && h[6][0] === c[0] && h[6][1] === c[1] && Math.hypot(h[2], h[3]) < 700); let last = null;
  for (const h of next < 0 ? hits : hits.slice(0, next)) if (h[0] === g.p && h[6] && h[6][1] === c[1] && (c[1] ? h[6][0] <= c[0] : h[6][0] >= c[0])) last = h;
  return last && Math.abs(last[6][0] - c[0]) <= 6 ? last : null;
}
/** Balls that would cover each other move apart just enough to see both. */
function apart(spots) {
  for (let n = 0; n < 60; n++) for (let i = 0; i < spots.length; i++) for (let j = 0; j < i; j++) {
    const a = spots[i], b = spots[j], dx = a.x - b.x || .1 * (i - j), dy = a.y - b.y, d = Math.hypot(dx, dy), push = (2 * R + 10 - d) / 2; if (push <= 0) continue;
    for (const [s, w] of [[a, 1], [b, -1]]) { s.x = Math.max(-820, Math.min(820, s.x + w * push * dx / d)); s.y = Math.max(-570, Math.min(-R - 6, s.y + w * push * dy / d)); }
  }
}
const NET = (() => {   // the back of the goal is smaller than its front, so it looks deep
  const X = 770, T = -590, B = -96, lines = []; for (let i = 0; i <= 14; i++) { const k = i / 7 - 1; lines.push(`M${k * X} ${T}V${B}`, `M${k * X} ${B}L${k * 893} 0`, `M${k * X} ${T}L${k * 893} -643`); }
  for (let i = 0; i <= 5; i++) { const k = i / 5; lines.push(`M${-X} ${T + k * (B - T)}H${X}`, `M${-X} ${T + k * (B - T)}L-893 ${-643 + k * 643}`, `M${X} ${T + k * (B - T)}L893 ${-643 + k * 643}`); }
  return lines.join('');
})();

export function goalLab(r, me) {
  const who = p => r.players.find(x => x.id === p), named = p => p === me ? 'You' : esc(who(p)?.name || 'Unknown'), t = who(me)?.team ?? 0, mirror = t ? -1 : 1, hits = r.hits || [], hoops = r.mode === 'Hoops';
  const goals = r.events.filter(e => e.k === 'goal').map((g, i) => { const from = shotOf(g, hits); return { ...g, i, from, far: from && g.at ? Math.hypot(g.at[0] - from[2], g.at[1] - from[3], g.at[2] - from[4]) : null }; });
  if (!goals.length) return '<p class="muted">No goals.</p>';
  const [X, Y] = size(hoops, false, hits), flat = (x, y) => [y * mirror, -x * mirror], tone = g => `style="--c:var(--${g.team ? 'orange' : 'blue'})"`, top = Math.max(...goals.map(g => g.speed));
  const seen = goals.filter(g => g.at), spots = seen.map(g => { const s = g.at[1] > 0 ? -1 : 1, x = Math.max(-820, Math.min(820, g.at[0] * s)), y = -Math.max(R + 6, Math.min(570, g.at[2])); return { x, y, tx: x, ty: y, side: g.from ? Math.max(-950, Math.min(950, g.from[2] * s * .25)) : x }; }); apart(spots);
  const mouth = seen.length && !hoops ? `<figure class="gl-mouth"><svg viewBox="-960 -672 1920 690" role="group" aria-label="Where each goal went in, as the shooter saw it"><path class="net" d="${NET}"/><path class="post" d="M-893 0V-643H893V0"/><path class="turf" d="M-960 0H960"/>
      ${seen.map((g, n) => { const s = spots[n], moved = Math.hypot(s.x - s.tx, s.y - s.ty) > 12; return `<g class="gb${g.p === me ? ' me' : ''}" data-g="${g.i}" data-side="${s.side.toFixed(0)}" data-x="${s.x.toFixed(0)}" ${tone(g)} transform="translate(${s.x.toFixed(1)} ${s.y.toFixed(1)})">${moved ? `<path class="true" d="M0 0L${(s.tx - s.x).toFixed(1)} ${(s.ty - s.y).toFixed(1)}"/>` : ''}<circle class="ring" r="${R}"/><g class="fly"><circle r="${R + 34}" fill="transparent"/><circle class="ball" r="${R}"/><text dy="22">${g.i + 1}</text></g></g>`; }).join('')}</svg><figcaption>The goal, as the shooter saw it</figcaption></figure>` : '';
  const field = `<figure class="gl-field"><svg viewBox="${-Y - 560} ${-X - 60} ${2 * Y + 1120} ${2 * X + 120}" role="group" aria-label="Where each goal was shot from"><rect class="line" x="${-Y}" y="${-X}" width="${2 * Y}" height="${2 * X}" rx="700"/><path class="line" d="M0 ${-X}V${X}"/><circle class="line" r="900"/><rect class="line" x="${-Y - 500}" y="-893" width="500" height="1786" style="stroke:var(--${t ? 'orange' : 'blue'})"/><rect class="line" x="${Y}" y="-893" width="500" height="1786" style="stroke:var(--${t ? 'blue' : 'orange'})"/>
      <g class="touches">${hits.map(h => { const [x, y] = flat(h[2], h[3]), p = named(h[0]); return `<circle cx="${x}" cy="${y}" r="${70 + Math.min(150, h[5]) * .9}" fill="var(--${h[1] ? 'orange' : 'blue'})"${h[0] === me ? ' class="me"' : ''} data-tip="${p} at ${h[5]} km/h${h[6] ? `\n${left(h[6])} on the clock` : ''}"/>`; }).join('')}</g>
      ${goals.filter(g => g.from && g.at).map(g => { const [x, y] = flat(g.from[2], g.from[3]), [a, b] = flat(g.at[0], g.at[1]); return `<g class="gs${g.p === me ? ' me' : ''}" data-g="${g.i}" ${tone(g)}><path class="reach" d="M${x} ${y}L${a} ${b}"/><path class="way" pathLength="1" d="M${x} ${y}L${a} ${b}"/><circle class="roll" r="95" cx="${x}" cy="${y}" data-by="${a - x} ${b - y}"/><g transform="translate(${x} ${y})"><circle r="330" fill="transparent"/><circle class="ball" r="190"/><text dy="72">${g.i + 1}</text></g></g>`; }).join('')}</svg><figcaption>Where it was shot from. ${who(me) ? 'Your' : "Blue's"} goal is on the left.</figcaption></figure>`;
  const rows = goals.map(g => `<li><button type="button" class="gr" data-g="${g.i}" aria-pressed="false" ${tone(g)}><i>${g.i + 1}</i><span class="by"><b>${named(g.p)}</b>${g.assist ? `<small>from ${g.assist === me ? 'you' : named(g.assist)}</small>` : ''}</span><span class="sc">${g.score.join(' - ')}</span><span class="tm">${left(g.clock)}</span><span class="sp"><u style="width:${(100 * g.speed / top).toFixed(0)}%"></u><em>${kmh(g.speed)} km/h</em></span></button></li>`).join('');
  return `<div class="goallab card" data-goals="${esc(JSON.stringify(goals.map(g => ({ p: g.p, speed: g.speed, far: g.far, clock: g.clock, you: g.p === me ? null : g.you?.[me] ?? null }))))}"><div class="gl-bar"><button type="button" class="gl-play" aria-pressed="false">Play every goal</button>${hits.length ? `<button type="button" class="tog gl-all" aria-pressed="false">Show all ${hits.length} touches</button>` : ''}<p class="gl-say" role="status">Point at a goal to find it everywhere. Click it to see the shot.</p></div>
    <div class="gl-views">${mouth}${field}<div class="gl-list"><div class="gr head" aria-hidden="true"><i></i><span>Scorer</span><span class="sc">Score</span><span class="tm">Clock</span><span class="sp">Shot speed</span></div><ol>${rows}</ol></div></div></div>`;
}

/** Makes a goal view work. Everything stops by itself once the page is left. */
export function wireGoals(box, names) {
  if (!box) return;
  const goals = JSON.parse(box.dataset.goals), all = i => box.querySelectorAll(`[data-g="${i}"]`), say = box.querySelector('.gl-say'), play = box.querySelector('.gl-play'); let picked = null, run = 0;
  const light = i => { box.querySelectorAll('.hov').forEach(x => x.classList.remove('hov')); box.classList.toggle('lit', i != null || picked != null); if (i != null) all(i).forEach(x => x.classList.add('hov')); };
  const words = (g, i) => `${i + 1}. ${names(g.p)}, ${kmh(g.speed)} km/h${g.far ? ` from ${Math.round(g.far / 100)} m out` : ''}.${g.you ? ` You had ${g.you.boost} boost${g.you.touch == null ? '' : ` and last touched the ball ${g.you.touch} s before`}.` : ''}`;
  function pick(i, show = true) {
    picked = i; box.querySelectorAll('.on').forEach(x => x.classList.remove('on')); box.querySelectorAll('li .gr').forEach((b, n) => b.setAttribute('aria-pressed', n === i)); light(null); if (i == null) { say.textContent = 'Point at a goal to find it everywhere. Click it to see the shot.'; return 0; }
    all(i).forEach(x => x.classList.add('on')); say.textContent = words(goals[i], i); const row = box.querySelector(`li .gr[data-g="${i}"]`), list = row.closest('ol'); if (list.scrollHeight > list.clientHeight) list.scrollTo({ top: row.offsetTop - list.clientHeight / 2, behavior: still.matches ? 'auto' : 'smooth' });
    if (still.matches || !show) return 0;
    const g = goals[i], ms = Math.max(420, Math.min(1300, 1000 * (g.far || 2000) / Math.max(g.speed, 400))), ball = box.querySelector(`.gb[data-g="${i}"]`), shot = box.querySelector(`.gs[data-g="${i}"]`), go = (el, frames, o) => { el.getAnimations().forEach(a => a.cancel()); el.animate(frames, o); };
    if (ball) {   // it starts on the side it was shot from, and the net gives when it lands
      ball.parentNode.append(ball); go(ball.querySelector('.fly'), [{ transform: `translate(${ball.dataset.side - ball.dataset.x}px, 300px) scale(2.4)`, opacity: 0 }, { opacity: 1, offset: .25 }, { transform: 'none', opacity: 1 }], { duration: ms, easing: 'cubic-bezier(.3, .6, .5, 1)' });
      go(ball.querySelector('.ring'), [{ transform: 'scale(1)', opacity: .9 }, { transform: 'scale(4)', opacity: 0 }], { duration: 700, delay: ms, easing: 'ease-out' });
    }
    if (shot) { const [x, y] = shot.querySelector('.roll').dataset.by.split(' '); go(shot.querySelector('.way'), [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: ms, easing: 'linear' }); go(shot.querySelector('.roll'), [{ transform: 'none', opacity: 1 }, { transform: `translate(${x}px, ${y}px)`, opacity: 1 }], { duration: ms, easing: 'linear' }); }
    return ms;
  }
  const stop = () => { run++; play.textContent = 'Play every goal'; play.setAttribute('aria-pressed', 'false'); };
  play.onclick = async () => {
    if (play.getAttribute('aria-pressed') === 'true') return stop();
    const mine = ++run; play.textContent = 'Stop'; play.setAttribute('aria-pressed', 'true');
    for (let i = 0; i < goals.length; i++) { const ms = pick(i); await new Promise(done => setTimeout(done, ms + 1500)); if (run !== mine || !box.isConnected) return; }
    stop();
  };
  const at = e => { const i = e.target.closest('[data-g]')?.dataset.g; return i == null ? null : +i; };
  box.addEventListener('pointerover', e => light(at(e))); box.addEventListener('pointerleave', () => light(null)); box.addEventListener('focusin', e => light(at(e))); box.addEventListener('focusout', () => light(null));
  box.addEventListener('click', e => { const i = at(e); if (i == null) return; stop(); pick(i); });
  const touches = box.querySelector('.gl-all'); if (touches) touches.onclick = () => { const on = box.classList.toggle('every'); touches.setAttribute('aria-pressed', on); touches.textContent = touches.textContent.replace(/^\w+/, on ? 'Hide' : 'Show'); };
}
