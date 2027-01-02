// ---------- motion ----------
/* Small animations that show what changed. They only ever play on top of a finished page, so nothing waits for them,
   and a live update never replays them. Devices set to reduce motion get none. */
const calm = matchMedia("(prefers-reduced-motion: reduce)"), EASE = "cubic-bezier(.4,0,.2,1)";
const still = () => calm.matches || document.hidden;
function slide(el, from, to) {
  el.style.overflow = "hidden";
  const at = px => px ? { height: `${px}px`, opacity: 1 } : { height: 0, opacity: 0, paddingTop: 0, paddingBottom: 0, marginTop: 0, marginBottom: 0, borderWidth: 0 }, time = to ? 320 : 220;
  const move = el.animate([at(from), at(to)], { duration: time, easing: EASE, fill: to ? "none" : "forwards" });
  // Browsers pause animations in tabs nobody is looking at, so don't wait on them for long.
  return Promise.race([move.finished.catch(() => { }), new Promise(done => setTimeout(done, time + 60))]).then(() => { if (to) el.style.overflow = ""; });
}
/* Slide shut whatever the next drawing won't have. */
function closing(el, html) {
  if (still()) return null;
  const next = document.createElement("template"); next.innerHTML = put(html);
  const stay = new Set([...next.content.querySelectorAll("[data-slide]")].map(x => x.dataset.slide));
  const gone = [...el.querySelectorAll("[data-slide]")].filter(x => !stay.has(x.dataset.slide));
  if (gone.length) el.html = null;                // so the next drawing isn't skipped
  return Promise.all(gone.map(x => slide(x, x.offsetHeight, 0)));
}
/* What's on the page before a drawing:
   data-slide opens and closes, data-row glides within its table, data-move glides anywhere on the page,
   data-bump gives a nudge when its value changes, data-phase is where a match is. */
const spot = x => { const r = x.getBoundingClientRect(), from = x.dataset.row ? x.parentElement.getBoundingClientRect() : { left: 0, top: 0 }; return { x: r.left - from.left, y: r.top - from.top, w: r.width, seen: r.bottom > -100 && r.top < innerHeight + 100 }; };
const keyed = (el, k) => [...el.querySelectorAll(`[data-${k}]`)];
const places = el => [...keyed(el, "row"), ...keyed(el, "move")];
const placeKey = x => x.dataset.row ? `row ${x.dataset.row}` : x.dataset.move;
const value = x => x.dataset.value ?? x.textContent;
function snapshot(el) {
  return {
    slides: new Map(keyed(el, "slide").map(x => [x.dataset.slide, x.offsetHeight])), places: new Map(places(el).map(x => [placeKey(x), spot(x)])),
    values: new Map(keyed(el, "bump").map(x => [x.dataset.bump, value(x)])), dealt: new Set(keyed(el, "deal").map(x => x.dataset.deal)), phase: keyed(el, "phase")[0]?.dataset.phase, tall: el.open ? el.offsetHeight : 0,
  };
}
let ended = 0;   // when the match on screen finished, so its result keeps playing if the page updates meanwhile
function animateFrom(was, el, fresh) {
  // An open popup grows or shrinks to fit what's now in it.
  if (was.tall && Math.abs(was.tall - el.offsetHeight) > 1) el.animate([{ height: `${was.tall}px`, overflow: "hidden" }, { height: `${el.offsetHeight}px`, overflow: "hidden" }], { duration: 240, easing: EASE });
  for (const x of keyed(el, "slide")) { const from = was.slides.get(x.dataset.slide) || 0, to = x.offsetHeight; if (Math.abs(to - from) > 1) slide(x, from, to); }
  deal(keyed(el, "deal").filter(x => fresh || !was.dealt.has(x.dataset.deal)));
  if (fresh) return;
  // Read every position first, then move things, so the browser only lays the page out once.
  const all = places(el).map(x => [x, was.places.get(placeKey(x)), spot(x)]);
  for (const [x, a, b] of all) {
    const dx = a ? a.x - b.x : 0, dy = a ? a.y - b.y : 0;
    if (!b.seen && !(a && a.seen)) continue;
    if (!a || Math.abs(dy) > innerHeight * .8) x.animate([{ opacity: 0, transform: x.dataset.row ? "none" : "translateX(-12px)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: EASE });
    else if (Math.abs(dx) > 1 || Math.abs(dy) > 1) {
      // A box that lands somewhere narrower or wider changes size on the way, so its text and padding stay together.
      const size = !x.dataset.row && Math.abs(a.w - b.w) > 1;
      x.animate([{ transform: `translate(${dx}px,${dy}px)`, ...size && { width: `${a.w}px` } }, { transform: "none", ...size && { width: `${b.w}px` } }], { duration: 360, easing: EASE });
    }
  }
  for (const x of keyed(el, "bump")) { const old = was.values.get(x.dataset.bump); if (old === undefined || old === value(x)) continue;
    // A button lights up as a whole. Only things with no box around them grow.
    if (x.matches("button")) x.animate([{ backgroundColor: "#00b4ff59" }, { backgroundColor: getComputedStyle(x).backgroundColor }], { duration: 500, easing: "ease-out" });
    else x.animate([{ transform: "none" }, { transform: "scale(1.22)", offset: .35 }, { transform: "none" }], { duration: 300, easing: "ease-out" }); }
  const phase = keyed(el, "phase")[0]?.dataset.phase;
  if (phase === "done" && was.phase && was.phase !== "done") ended = performance.now();
  if (phase === "done" && ended && performance.now() - ended < 1200) finale(el);
}
/* Player cards are dealt one after another, then each consistency ring fills. */
function deal(cards) {
  cards.forEach((x, i) => {
    const wait = i * 90, go = (part, frames, duration, delay) => part?.animate(frames, { duration, delay, easing: "cubic-bezier(.2,.8,.3,1)", fill: "backwards" });
    go(x, [{ opacity: 0, transform: "perspective(900px) translateY(26px) rotateY(-28deg)" }, { opacity: 1, transform: "perspective(900px)" }], 520, wait);
    go(x.querySelector(".known"), [{ opacity: 0, transform: "translateX(-14px)" }, { opacity: 1, transform: "none" }], 380, wait + 260);
    go(x.querySelector(".on"), [{ strokeDasharray: "0 100" }, { strokeDasharray: x.querySelector(".on")?.getAttribute("stroke-dasharray") }], 900, wait + 380);
  });
}
/* The match just ended: the winning side lights up, and MMR counts to where it landed. */
function finale(el) {
  const gone = performance.now() - ended;
  for (const x of keyed(el, "won")) { const tone = getComputedStyle(x).borderTopColor, glow = x.animate([{ boxShadow: "inset 0 0 0 0 transparent" }, { boxShadow: `inset 0 0 60px -12px ${tone}`, offset: .3 }, { boxShadow: "inset 0 0 0 0 transparent" }], { duration: 1200, easing: "ease-out" }); glow.currentTime = gone; }
  for (const x of keyed(el, "count")) {
    const [from, to] = x.dataset.count.split(",").map(Number), write = n => x.textContent = x.dataset.signed ? `${to < 0 ? "−" : "+"}${Math.abs(n)}` : n;
    const step = () => { const t = Math.min(1, (performance.now() - ended) / 800); write(Math.round(from + (to - from) * (1 - (1 - t) ** 3))); if (t < 1 && x.isConnected) requestAnimationFrame(step); };
    step();
  }
}
// The light on queue cards and matches follows the mouse.
addEventListener("pointermove", e => {
  const card = e.pointerType === "mouse" && e.target.closest?.(".queue, .vs"); if (!card) return;
  const r = card.getBoundingClientRect(); card.style.setProperty("--mx", `${e.clientX - r.left}px`); card.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });
