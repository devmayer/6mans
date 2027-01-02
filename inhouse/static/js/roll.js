const { roll } = (() => {
// Rolling digits: when a number on the page changes, the old digits leave and the new ones come in from the other side.
const still = matchMedia('(prefers-reduced-motion: reduce)'), SPRING = 'linear(0, .18 8%, .62 20%, .93 31%, 1.06 42%, 1.08 50%, 1.03 65%, .99 80%, 1)';
/** What an element says, also while its digits are still moving. */
const says = el => el._says ?? el.textContent;
/** Writes text into an element. Only the digits that changed move: up when the digit grows, down when it shrinks. Afterwards it is plain text again. */
function roll(el, text, was = says(el)) {
  text = String(text); if (text === was && says(el) === text) return;
  clearTimeout(el._rolling); el._says = text;
  const settle = () => { el._rolling = 0; delete el._says; el.textContent = text; };
  if (still.matches || document.hidden || !/\d/.test(was) || was.length !== text.length && !/^[\d\s%.,-]+$/.test(text)) return settle();
  const old = was.padStart(text.length), moves = [];
  el.replaceChildren(...[...text].map((c, i) => {
    const from = old[old.length - text.length + i], cell = document.createElement('span'), now = document.createElement('span');
    cell.className = 'rd'; now.textContent = c; cell.append(now); if (c === from || !/\d/.test(c)) return cell;
    const up = !/\d/.test(from) || +c > +from, far = up ? 1 : -1;
    moves.push([now, [{ transform: `translateY(${.7 * far}em) scale(.7)`, opacity: 0, filter: 'blur(6px)' }, { transform: 'none', opacity: 1, filter: 'none' }], SPRING]);
    if (/\d/.test(from)) { const gone = document.createElement('span'); gone.textContent = from; gone.ariaHidden = 'true'; cell.append(gone); moves.push([gone, [{ transform: 'none', opacity: 1, filter: 'none' }, { transform: `translateY(${-.7 * far}em) scale(.7)`, opacity: 0, filter: 'blur(5px)' }], 'ease-out']); }
    return cell;
  }));
  for (const [x, frames, easing] of moves) x.animate(frames, { duration: 420, easing, fill: 'both' });
  el._rolling = setTimeout(settle, 430);
}
return { roll };
})();
