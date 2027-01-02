const plot = (() => {
// Draws a graph with Recharts once it is close to being seen. The library is only fetched then, so pages without graphs never wait for it.
let lib; const wants = new WeakMap(), SKETCH = { lines: 240, hours: 178, web: 320 };
const near = new IntersectionObserver(all => { for (const { target: el, isIntersecting } of all) if (isIntersecting) { near.unobserve(el); show(el); } }, { rootMargin: '400px' });
async function show(el) {
  try { const { draw } = await (lib ||= import($("meta[name='charts']").content)); if (el.isConnected) { draw(el, ...wants.get(el)); } }
  catch (err) { lib = null; console.error(err); el.textContent = 'The graph could not load. Reload the page to try again.'; }
}
function plot(el, kind, props) {
  const first = !wants.has(el); wants.set(el, [kind, props]); el.classList.add('rc');
  el.style.height = props.height === 'fill' ? '100%' : `${props.height || SKETCH[kind]}px`;  // its room is kept, so nothing jumps when it arrives
  if (first) near.observe(el); else if (el.firstElementChild) show(el);
}
return plot;
})();
