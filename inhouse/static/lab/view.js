// Puts one of the React views (charts/copilot.tsx) on the page once it is close to being seen. Pages without one never wait for it.
let lib; const wants = new WeakMap();
const near = new IntersectionObserver(all => { for (const { target: el, isIntersecting } of all) if (isIntersecting) { near.unobserve(el); show(el); } }, { rootMargin: '500px' });
async function show(el) {
  try { const { draw } = await (lib ||= import('./copilot.js')); if (!el.isConnected) return; draw(el, ...wants.get(el)); setTimeout(() => { el.style.minHeight = ''; }, 400); }
  catch (err) { lib = null; console.error(err); el.textContent = 'This part could not load. Reload the page to try again.'; }
}
/** room: about how tall it will be, kept free so nothing jumps when it arrives. */
export function view(el, kind, props, room = 400) {
  const first = !wants.has(el); wants.set(el, [kind, props]);
  if (first) { el.style.minHeight = `${room}px`; near.observe(el); } else if (el.firstElementChild) show(el);
}
