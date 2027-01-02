import * as THREE from './vendor/three.module.js';
import { OrbitControls } from './vendor/OrbitControls.js';
import { EffectComposer } from './vendor/EffectComposer.js';
import { RenderPass } from './vendor/RenderPass.js';
import { UnrealBloomPass } from './vendor/UnrealBloomPass.js';
import { OutputPass } from './vendor/OutputPass.js';
import { addLights } from './lights.js';
import { $, esc, clock } from './util.js';
import { flight } from './flight.js';
import { movable } from './panels.js';
import { buildMenu } from './viewmenu.js';
import { speaker } from './sound.js';
import { steady } from './motion.js';
import { TEAM, softDot, buildArena, buildBall, buildCar, customModel, ribbon } from './scene.js';
export { loadModels } from './scene.js';

const ICON = { play: 'M7 4l14 8-14 8z', pause: 'M6 4h4v16H6zM14 4h4v16h-4z', prev: 'M5 4h3v16H5zM20 4v16L9 12z', next: 'M16 4h3v16h-3zM4 4l11 8L4 20z', full: 'M4 4h6v2.5H6.500V10H4zM14 4h6v6h-2.500V6.500H14zM4 14h2.500v3.500H10V20H4zM17.500 14H20v6h-6v-2.500h3.500z' };
const icon = n => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;

/** A rounded name tag that keeps the same size on screen: boost on a fill that empties, then the name. */
function nameplate(name, team) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 128; const x = c.getContext('2d'), t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, transparent: true, sizeAttenuation: false, toneMapped: false })); s.scale.set(.072, .018, 1); s.center.set(.5, -.35); s.renderOrder = 5; let was;
  const color = team ? '#ff7a1f' : '#2f86ff', dim = team ? '#5c2c0c' : '#12346b', FONT = '600 50px "Segoe UI",sans-serif';
  return { sprite: s, set(boost, bar) {
    if (was === `${boost}${bar}`) return; was = `${boost}${bar}`;
    x.clearRect(0, 0, 512, 128); x.font = FONT; x.textBaseline = 'middle'; const num = bar ? 112 : 0, most = 500 - num - 52, w = Math.min(most, x.measureText(name).width), all = num + w + 52, L = (512 - all) / 2, y = 20, h = 88;
    x.save(); x.beginPath(); x.roundRect(L, y, all, h, 44); x.clip(); x.fillStyle = 'rgba(5,8,14,.84)'; x.fillRect(L, y, all, h); if (bar) { x.fillStyle = dim; x.fillRect(L, y, num, h); x.fillStyle = color; x.fillRect(L, y + h * (1 - boost / 100), num, h); } x.restore();
    x.strokeStyle = color; x.lineWidth = 5; x.beginPath(); x.roundRect(L, y, all, h, 44); x.stroke();
    x.fillStyle = '#fff'; x.fillText(name, L + num + 24, y + h / 2 + 3, most); if (bar) { x.font = '700 50px "Segoe UI",sans-serif'; x.textAlign = 'center'; x.fillText(boost, L + num / 2 + 4, y + h / 2 + 3); x.textAlign = 'left'; }
    t.needsUpdate = true;
  } };
}

export function createViewer(box, r, fr, f, me) {
  const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' }); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.08; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; box.append(renderer.domElement);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(50, 1, 15, 90000), orbit = new OrbitControls(cam, renderer.domElement); scene.fog = new THREE.Fog(0x04060b, 16000, 46000);
  orbit.maxPolarAngle = Math.PI * .97; orbit.minDistance = 60; orbit.enabled = false; orbit.rotateSpeed = .55; orbit.maxDistance = 16000; orbit.enableDamping = true;
  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 })), bloom = new UnrealBloomPass(new THREE.Vector2(4, 4), .42, .45, 1.05);
  composer.addPass(new RenderPass(scene, cam)); composer.addPass(bloom); composer.addPass(new OutputPass());

  const pads = buildArena(scene, f, fr.pads), padHits = fr.pads.map(() => []); for (const [n, t] of fr.taken) padHits[n].push(t);
  const orb = buildBall(), ball = new THREE.Group(); ball.add(orb); scene.add(ball);
  const marker = new THREE.Mesh(new THREE.RingGeometry(86, 100, 48), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .55, depthWrite: false })); marker.rotation.x = -Math.PI / 2; scene.add(marker);
  const ballTrail = ribbon(0xbfd8ff, 16); scene.add(ballTrail.mesh);
  const pathGeo = new THREE.BufferGeometry(); pathGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(120 * 3), 3)); const path = new THREE.Line(pathGeo, new THREE.LineBasicMaterial({ color: 0xffe08a, transparent: true, opacity: .85 })); path.frustumCulled = false; scene.add(path);
  const FL = 34;
  const cars = fr.players.map(id => {
    const p = r.players.find(q => q.id === id), model = buildCar(p.team, p.car, p.hitbox), g = new THREE.Group(); g.add(model.group); const tag = nameplate(p.name, p.team), trail = ribbon(TEAM[p.team], 20), streaks = [0, 1].map(() => ribbon(new THREE.Color(TEAM[p.team]).lerp(new THREE.Color(0xffffff), .35), 11, 32, .6));
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(FL * 3), 3)); fg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(FL * 3), 3));
    const flame = new THREE.Points(fg, new THREE.PointsMaterial({ size: 85, map: softDot, vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })); flame.frustumCulled = false;
    scene.add(g, tag.sprite, trail.mesh, flame, ...streaks.map(s => s.mesh)); return { p, g, model, tag, trail, flame, streaks };
  });
  // Goal and demo explosions are computed from the time since the event, so scrubbing shows them correctly.
  const BN = 420, bg = new THREE.BufferGeometry(), bdir = Array.from({ length: BN }, () => new THREE.Vector3().randomDirection().multiplyScalar(.35 + Math.random() * .65)); bg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(BN * 3), 3));
  const burst = new THREE.Points(bg, new THREE.PointsMaterial({ size: 130, map: softDot, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })); burst.frustumCulled = false; burst.visible = false;
  const shock = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 24), new THREE.MeshBasicMaterial({ transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })); shock.visible = false; scene.add(burst, shock);

  const lights = addLights(scene, renderer, f, cars, ball), boosting = cars.map(() => false); let boom = null;

  const HITS = (r.hits || []).map(h => [h[1], r.players.find(p => p.id === h[0])?.team]), ringGeo = new THREE.RingGeometry(.93, 1, 72), ripples = Array.from({ length: 5 }, () => { const m = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending })); m.visible = false; scene.add(m); return m; });
  const thirds = new THREE.Group(); for (const z of [-f.y / 3, f.y / 3]) { const m = new THREE.Mesh(new THREE.PlaneGeometry(2 * f.x, 26), new THREE.MeshBasicMaterial({ color: TEAM[z < 0 ? 0 : 1], transparent: true, opacity: .75, depthWrite: false })); m.rotation.x = -Math.PI / 2; m.position.set(0, 4, z); thirds.add(m); } scene.add(thirds);
  /** A ring where the ball was hit, in the hitter's color, that grows and fades. */
  function rings() {
    thirds.visible = q('lines').checked; if (dust) dust.visible = q('dust').checked; const now = q('rings').checked ? HITS.filter(h => h[0] <= time && time - h[0] < .9).slice(-5) : [];
    ripples.forEach((m, n) => { const h = now[n]; m.visible = !!h && sample(h[0], 0, m.position); if (!m.visible) return; const u = (time - h[0]) / .9, away = cam.position.distanceTo(m.position), near = Math.min(1, away / 3200); m.quaternion.copy(cam.quaternion);
      m.scale.setScalar(Math.min(110 + 330 * (1 - (1 - u) ** 2), away * .15)); // never more than a small part of the picture, however close the camera is
      m.material.color.set(h[1] == null ? 0xffffff : TEAM[h[1]]); m.material.opacity = (.3 + .55 * near) * (1 - u) ** 1.5; });
  }
  const dust = scene.getObjectByName('dust');

  let gone = false;
  const swap = (promise, apply) => promise.then(m => { if (m && !gone) apply(m); }).catch(e => console.warn('Could not load a custom model:', e));
  swap(customModel(['ball']), m => { if (orb.geometry) { orb.geometry.dispose(); orb.geometry = new THREE.BufferGeometry(); } orb.clear(); orb.add(m); });
  cars.forEach(c => swap(customModel([c.p.car, c.p.hitbox], c.p.hitbox), m => { c.model.group.clear(); c.model.group.add(m); }));

  const D = steady(r, fr), S = fr.stride, end = fr.t[fr.n - 1] / 1000, goals = r.events.filter(e => e.k === 'goal'), booms = r.events.filter(e => e.k === 'goal' || e.k === 'demo'), nameOf = id => r.players.find(p => p.id === id)?.name || 'Unknown';
  const index = t => { let a = 0, b = fr.n - 1; const ms = t * 1000; while (a < b) { const m = (a + b + 1) >> 1; fr.t[m] <= ms ? a = m : b = m - 1; } return a; };
  const qa = new THREE.Quaternion(), qc = new THREE.Quaternion(), qd = new THREE.Quaternion(), qb = new THREE.Quaternion();
  /** Position (and rotation) of an object at a moment; false while it does not exist. */
  // Replays hold 20 to 30 positions a second. Straight lines between them make everything kink that often, so this draws
  // a curve through them. Where the speed changes at once, like a hit or a bounce, the corner is real and stays.
  const far = (a, b, gap) => D[a] === -32768 || D[b] === -32768 || gap > 400 || gap <= 0 || Math.hypot(D[b] - D[a], D[b + 1] - D[a + 1]) > 1500, bend = [0, 0, 0, 0, 0, 0];
  /** Speed at one end of a stretch: between this stretch's and the one next to it. put: where in bend it goes. */
  function speedAt(a, c, gap, p, q, near, put) {
    const ok = !far(p, q, near); let d = 0; for (let n = 0; n < 3; n++) { bend[put + n] = (D[c + n] - D[a + n]) / gap; if (ok) d += ((D[q + n] - D[p + n]) / near - bend[put + n]) ** 2; }
    if (!ok) return; const w = Math.max(0, Math.min(1, (1.4 - Math.sqrt(d)) / .8)) * gap / (gap + near); for (let n = 0; n < 3; n++) bend[put + n] += ((D[q + n] - D[p + n]) / near - bend[put + n]) * w;
  }
  function sample(t, off, pos, quat) {
    const i = index(t), j = Math.min(i + 1, fr.n - 1), a = i * S + off, b = j * S + off; if (D[a] === -32768) return false;
    const gap = fr.t[j] - fr.t[i], jump = far(a, b, gap), u = jump ? 0 : Math.min(1, (t * 1000 - fr.t[i]) / gap), c = jump ? a : b, h = Math.max(0, i - 1), k = Math.min(fr.n - 1, j + 1);
    if (!u) pos.set(D[a], D[a + 2], D[a + 1]);
    else {
      speedAt(a, c, gap, h * S + off, a, fr.t[i] - fr.t[h], 0); speedAt(a, c, gap, c, k * S + off, fr.t[k] - fr.t[j], 3);
      const u2 = u * u, u3 = u2 * u, A = 2 * u3 - 3 * u2 + 1, B = (u3 - 2 * u2 + u) * gap, C = 3 * u2 - 2 * u3, E = (u3 - u2) * gap, at = n => A * D[a + n] + B * bend[n] + C * D[c + n] + E * bend[3 + n];
      pos.set(at(0), Math.max(Math.min(D[a + 2], D[c + 2]) - 8, at(2)), at(1));
    }
    // Swapping two axes mirrors space, which negates the rotation axis.
    if (quat) {
      const turned = (q, o) => q.set(-D[o + 3], -D[o + 5], -D[o + 4], D[o + 6]).normalize(); turned(qa, a); turned(qb, c); if (qa.dot(qb) < 0) qb.set(-qb.x, -qb.y, -qb.z, -qb.w);
      if (!u || qa.dot(qb) < .8) quat.copy(qa.slerp(qb, u));
      else { // the same kind of curve for turning
        const before = h !== i && !far(h * S + off, a, fr.t[i] - fr.t[h]), after = k !== j && !far(c, k * S + off, fr.t[k] - fr.t[j]), v = u * u, w = v * u; turned(qc, before ? h * S + off : a); turned(qd, after ? k * S + off : c);
        if (qc.dot(qa) < 0) qc.set(-qc.x, -qc.y, -qc.z, -qc.w); if (qd.dot(qb) < 0) qd.set(-qd.x, -qd.y, -qd.z, -qd.w);
        const r0 = before ? gap / (gap + fr.t[i] - fr.t[h]) : 1, r1 = after ? gap / (gap + fr.t[k] - fr.t[j]) : 1, mix = n => (2 * w - 3 * v + 1) * qa[n] + (w - 2 * v + u) * (qb[n] - qc[n]) * r0 + (3 * v - 2 * w) * qb[n] + (w - v) * (qd[n] - qa[n]) * r1;
        quat.set(mix('x'), mix('y'), mix('z'), mix('w')).normalize();
      }
    }
    return true;
  }

  const p1 = new THREE.Vector3(), p2 = new THREE.Vector3();

  const odds = t => { const T = fr.threat; if (!T?.t.length) return null; let a = 0, b = T.t.length - 1; const ms = t * 1000; while (a < b) { const m = (a + b + 1) >> 1; T.t[m] <= ms ? a = m : b = m - 1; } return Math.abs(ms - T.t[a]) < 1200 ? [T.a[a], T.b[a]] : null; };

  // Interface
  const mine = cars.findIndex(c => c.p.id === me), inline = !!box.closest('.stage.inline');
  const pills = t => cars.map((c, i) => c.p.team === t ? `<button data-follow="${i}" title="Follow ${esc(c.p.name)}"><b data-n="${i}"></b><span>${esc(c.p.name)}</span></button>` : '').join('');
  const kept = (() => { try { return JSON.parse(localStorage.viewer || '{}'); } catch { return {}; } })(), save = () => { try { localStorage.viewer = JSON.stringify(kept); } catch {} };
  box.insertAdjacentHTML('beforeend', `<div class="hud"><span></span><span></span><span></span></div><div class="bars lft">${pills(0)}</div><div class="bars r">${pills(1)}</div>
    <div class="odds" hidden data-tip="Threat: chance of a goal in the next 5 seconds"><span></span><i><u></u></i><i class="t1"><u></u></i><span></span></div><div class="minimap"><canvas width="660" height="810" aria-label="Map of the field"></canvas></div><div class="goalmsg" hidden></div><section class="campanel vwin" aria-label="Camera" hidden></section><div class="pcard" hidden></div>
    <div class="dock">${inline ? '' : `<button data-c="play" class="main" aria-label="Play or pause">${icon('play')}</button><div class="line"><div class="marks"></div><input type="range" data-c="at" min="0" max="${end}" step="0.01" value="0" aria-label="Replay position"><div class="strips"></div></div><span class="left"></span>`}<button data-c="full" aria-label="Full screen" title="Full screen">${icon('full')}</button></div>`);
  const camPick = `<select data-c="cam" aria-label="Camera"><option value="free">Free camera</option><optgroup label="Player view">${cars.map((c, i) => `<option value="${i}">${esc(c.p.name)}${i === mine ? ' (you)' : ''}</option>`).join('')}</optgroup><optgroup label="Automatic"><option value="auto">Auto follow</option><option value="tv">Broadcast</option><option value="top">Overhead</option><option value="side">Diagonal</option></optgroup></select>`;
  const tiles = (name, w) => { // a new window takes the first free spot, and stays where it's dragged
    if (places[name] && places[name][2] !== 'auto') return panels.all(); delete places[name]; panels.all();
    w.style.maxHeight = ''; const b = box.getBoundingClientRect(), me2 = w.getBoundingClientRect(), G = 8, low = b.bottom - 80 * (me2.width / w.offsetWidth || 1), most = Math.min(me2.height, 260), left = b.left + G + (menu.shown ? box.querySelector('.vmenu').getBoundingClientRect().width : 0);
    const others = Object.values(menu.wins).filter(x => x !== w && !x.hidden).map(x => x.getBoundingClientRect()); let best = null;
    for (let x = me2.left; x >= left && !best; x -= 24) for (let y = me2.top; y + most <= low && !best; y += 24) { const h = Math.min(me2.height, low - y); if (!others.some(o => x < o.right + G && x + me2.width > o.left - G && y < o.bottom + G && y + h > o.top - G)) best = [x, y]; }
    const old = !best && menu.oldest(w); if (old) { menu.open(old, false); return tiles(name, w); } // no room left: the one used longest ago makes way, so windows never pile up
    if (!best) best = [Math.max(left, me2.left - 26 * others.length), me2.top + 26 * others.length]; // full up: overlap, but leave every title showing
    w.style.maxHeight = `${(low - best[1]) / (me2.width / w.offsetWidth || 1)}px`;
    places[name] = [(best[0] - me2.left) / box.clientWidth, (best[1] - me2.top) / box.clientHeight, 'auto']; panels.all();
  };
  let places, panels; // where everything was dragged to, set up further down
  const menu = buildMenu(box, { r, fr, f, end, cars, mine, kept, save, inline, seek: (t, go) => seek(t, go), camera: v => camera(v), opened: tiles, resize: () => { size(); panels.all(); } });
  const none = document.createElement('input'), q = n => box.querySelector(`[data-c=${n}]`) || none, range = inline ? none : q('at'), hud = [...box.querySelectorAll('.hud span')], card = $('.pcard', box), msg = $('.goalmsg', box), timeText = $('.time', box), leftText = $('.left', box);
  const nums = cars.map((_, i) => box.querySelector(`[data-n="${i}"]`)), boosts = cars.map(() => 0);
  const text = (el, v) => { if (el.textContent !== v) el.textContent = v; };

  let pace = null, time = 0, playing = false, last = 0, raf = 0, mode = 'tv', visible = true, snap = true, slow = 0, count = 0, struggles = 0;
  const pts = Array.from({ length: 160 }, () => new THREE.Vector3()), tmp = new THREE.Vector3(), dir = new THREE.Vector3(), want = new THREE.Vector3(), look = new THREE.Vector3(), spin = new THREE.Quaternion(), oldBall = new THREE.Vector3(), before = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0);

  function drawTrail(rb, off, on, secs) {
    if (!on) { rb.mesh.visible = false; return; }
    let n = 0; const steps = rb.max - 1;
    for (let k = 0; k <= steps; k++) { const t = time - secs * k / steps; if (t < 0 || !sample(t, off, pts[n]) || (n && pts[n].distanceTo(pts[n - 1]) > 700)) break; if (!n || pts[n].distanceToSquared(pts[n - 1]) > 9) n++; }
    rb.set(pts, n, cam.position);
  }
  const larger = at => Math.min(2, Math.max(1, cam.position.distanceTo(at) / 3600));
  /** When each car was supersonic, as in the game: from 2,200 a second, until it has been under 2,100 for a second. */
  const quick = cars.map((_, n) => {
    const off = 3 + 8 * n, out = new Uint8Array(fr.n); let on = false, slowed = 0;
    for (let i = 0; i < fr.n; i++) {
      const a = Math.max(0, i - 2), b = Math.min(fr.n - 1, i + 2), t = fr.t[i] / 1000;
      const A = a * S + off, B = b * S + off; if (b === a || D[i * S + off] === -32768 || D[A] === -32768 || D[B] === -32768) { on = false; continue; }
      const v = Math.hypot(D[B] - D[A], D[B + 1] - D[A + 1], D[B + 2] - D[A + 2]) / (fr.t[b] - fr.t[a]) * 1000; if (v > 4000) { on = false; continue; } // put back after a goal or a demo
      if (v >= 2190) { on = true; slowed = 0; } else if (on && v < 2100) { slowed ||= t; if (t - slowed > 1) { on = false; slowed = 0; } } else slowed = 0;
      out[i] = on ? 1 : 0;
    }
    return out;
  });
  /** Two bright lines from the back wheels while a car is supersonic. They shrink away once it slows down. */
  function drawStreaks(c, n, off, on, k) {
    c.streaks.forEach((s, side) => {
      let m = 0, gap = 0; const steps = s.max - 1;
      if (on) for (let j = 0; j <= steps; j++) {
        const t = time - .65 * j / steps; if (t < 0) break;
        if (!quick[n][index(t)]) { if (m) break; gap = j; continue; }
        if (!sample(t, off, pts[m], spin)) break;
        pts[m].add(dir.set(c.model.tailX * .8, 4, side ? 27 : -27).multiplyScalar(k).applyQuaternion(spin)); pts[m].y += 17 * (k - 1); if (m && pts[m].distanceTo(pts[m - 1]) > 400) break; m++;
      }
      s.set(pts, gap > steps - 3 ? 0 : m, cam.position);
    });
  }
  function drawFlame(c, off, now) {
    const p = c.flame.geometry.attributes.position, col = c.flame.geometry.attributes.color;
    // Up close the additive glow would hide the car, so it is smaller and dimmer there.
    const near = Math.min(1, cam.position.distanceTo(c.g.position) / 2200), glow = .16 + .84 * near; c.flame.material.size = 34 + 51 * near;
    for (let k = 0; k < FL; k++) {
      const age = k / FL * .34, t = time - age, i = t > 0 ? index(t) : 0; let f = 0;
      if (now && t > 0 && D[i * S + off] !== -32768 && D[i * S + off + 7] >= 256 && sample(t, off, tmp, spin)) { dir.set(c.model.tailX - age * 260, 3, 0).applyQuaternion(spin); tmp.add(dir); f = (1 - k / FL) ** 1.6; p.setXYZ(k, tmp.x, tmp.y, tmp.z); }
      const hot = 1 - k / FL; col.setXYZ(k, 1.7 * f * glow, (.45 + .65 * hot) * f * glow, (.08 + .5 * hot * hot) * f * glow);
    }
    p.needsUpdate = col.needsUpdate = true;
  }
  function drawBurst() {
    const e = booms.filter(b => time >= b.rt && time - b.rt < 1.5).pop(); burst.visible = shock.visible = false; boom = null; if (!e) return false;
    const goal = e.k === 'goal', u = (time - e.rt) / 1.5, reach = (goal ? 2300 : 480) * (1 - (1 - u) ** 3), color = goal ? TEAM[e.team] : 0xffa040;
    if (goal) { if (!sample(Math.max(0, e.rt - .05), 0, tmp)) return true; } else tmp.set(e.x, 40, e.y);
    const p = bg.attributes.position; bdir.forEach((d, i) => p.setXYZ(i, tmp.x + d.x * reach, Math.max(8, tmp.y + d.y * reach - (goal ? 500 : 100) * u * u), tmp.z + d.z * reach)); p.needsUpdate = true;
    burst.visible = shock.visible = true; burst.material.color.set(color).multiplyScalar(2.2 * (1 - u) ** 1.5); shock.position.copy(tmp); shock.scale.setScalar(reach * .75 + 1); shock.material.color.set(color).multiplyScalar(.5 * (1 - u) ** 3); boom = { at: tmp.clone(), color, power: (goal ? 9000 : 2200) * (1 - u) ** 2 }; return goal;
  }
  /** Keep plates one size on screen at any zoom, and stack the ones that would cover each other. */
  function placeTags() {
    cam.updateMatrixWorld(); const z = Math.tan(cam.fov * Math.PI / 360) / Math.tan(21 * Math.PI / 180) * (kept.tags || 100) / 100, P = cam.projectionMatrix.elements, w = .072 * z * P[0], h = .018 * z * P[5], placed = [];
    const list = cars.filter(c => c.tag.sprite.visible).map(c => { const v = c.tag.sprite.position.clone().project(cam); return { s: c.tag.sprite, x: v.x, y: v.y, z: v.z }; }).filter(o => o.z < 1).sort((a, b) => a.y - b.y);
    for (const o of list) { let y = o.y; for (const b of placed) if (Math.abs(b.x - o.x) < w && Math.abs(b.y - y) < h * 1.08) y = b.y + h * 1.08; o.s.scale.set(.072 * z, .018 * z, 1); o.s.center.y = -.35 - (y - o.y) / h; placed.push({ x: o.x, y }); placed.sort((a, b) => a.y - b.y); }
  }
  const pa = new THREE.Vector3(), pb = new THREE.Vector3(), oddsBox = $('.odds', box), mapBox = $('.minimap', box), mx = $('canvas', mapBox).getContext('2d'); mx.scale(3, 3); // sharp when it's made bigger
  function drawPath() {
    path.visible = q('path').checked && ball.visible && !!fr.live[index(time)] && sample(Math.max(0, time - .1), 0, pa) && sample(time, 0, pb); if (!path.visible || time < .1) return;
    const vel = [pb.x - pa.x, pb.z - pa.z, pb.y - pa.y].map(v => v / .1); if (Math.hypot(...vel) > 6500) { path.visible = false; return; }
    const list = flight([pb.x, pb.z, pb.y], vel, 3, r.mode === 'Hoops', f.big), p = pathGeo.attributes.position; list.slice(0, 120).forEach(([x, y, z], i) => p.setXYZ(i, x, z, y)); p.needsUpdate = true; pathGeo.setDrawRange(0, Math.min(120, list.length));
  }
  function drawMap() {
    mapBox.hidden = !q('map').checked; if (mapBox.hidden) return; const W = 220, H = 270, s = Math.min((W - 24) / (2 * f.x), (H - 30) / (2 * f.y)), px = x => W / 2 - x * s, py = y => H / 2 - y * s; // your side's goal is not flipped: Blue defends the bottom
    mx.clearRect(0, 0, W, H); mx.fillStyle = 'rgba(10,15,26,.8)'; mx.beginPath(); mx.roundRect(0, 0, W, H, 10); mx.fill(); mx.strokeStyle = '#ffffff55'; mx.lineWidth = 2; mx.beginPath(); mx.roundRect(px(f.x), py(f.y), 2 * f.x * s, 2 * f.y * s, 18); mx.moveTo(px(f.x), H / 2); mx.lineTo(px(-f.x), H / 2); mx.stroke();
    for (const [y, c] of [[f.y, '#ff7a1f'], [-f.y, '#2f86ff']]) { mx.strokeStyle = c; mx.lineWidth = 5; mx.beginPath(); mx.moveTo(px(f.gw), py(y)); mx.lineTo(px(-f.gw), py(y)); mx.stroke(); }
    cars.forEach((c, n) => { if (!c.g.visible) return; const x = px(c.g.position.x), y = py(c.g.position.z); dir.set(1, 0, 0).applyQuaternion(c.g.quaternion); const a = Math.atan2(-dir.z, -dir.x); mx.save(); mx.translate(x, y); mx.rotate(a); mx.fillStyle = c.p.team ? '#ff7a1f' : '#2f86ff'; mx.beginPath(); mx.moveTo(10, 0); mx.lineTo(-7, 6.5); mx.lineTo(-7, -6.5); mx.closePath(); mx.fill(); if (n === mine) { mx.strokeStyle = '#fff'; mx.lineWidth = 2; mx.stroke(); } mx.restore(); });
    if (ball.visible) { mx.fillStyle = '#fff'; mx.beginPath(); mx.arc(px(ball.position.x), py(ball.position.z), 5, 0, 7); mx.fill(); }
  }
  // Louder when it's close to the camera and when the ball was hit harder.
  let audio = null, speak = null, heard = 0, hissing = false; const taps = [...(r.hits || []).map(h => [h[1], 'hit']), ...booms.map(b => [b.rt, b.k, b])].sort((a, b) => a[0] - b[0]), ear = new THREE.Vector3();
  function sounds() {
    const on = q('sound').checked && playing;
    if (on && !audio) { audio = new AudioContext(); speak = speaker(audio); }
    if (on && time > heard && time - heard < 1) for (const [t, k, b] of taps) if (t > heard && t <= time) {
      if (k === 'goal') { speak.goal(); continue; }
      if (b) ear.set(b.x, 40, b.y); else if (!sample(t, 0, ear)) continue;
      const near = Math.max(0, 1 - cam.position.distanceTo(ear) / 9000) ** 2; let hard = .4;
      if (!b && t > .1 && sample(t - .08, 0, pa) && sample(t, 0, pb)) { dir.subVectors(pb, pa).divideScalar(.08); if (sample(t + .08, 0, pa)) hard = Math.min(1, pa.sub(pb).divideScalar(.08).sub(dir).length() / 3200); }
      const side = tmp.copy(ear).project(cam).x; b ? speak.demo(near, side) : speak.hit(hard, near, side);
    }
    const jet = on && !!boosting[+mode]; if (speak && jet !== hissing) speak.boost(hissing = jet);
    heard = time;
  }
  // ---- the camera panel ----
  const view = { tags: 45, ball: 'player', theirs: true, fov: 110, distance: 270, height: 100, angle: -3, stiffness: .5, ...kept.view }, side = new THREE.Vector3(), panel = $('.campanel', box); let auto = false, since = 0, wasKey = '', swing = 0, aim = [0, 0, 700, 50], gapAim = [0, 0, 0, 0], lostCar = false; const follow = new THREE.Vector3(), turn = a => a - 2 * Math.PI * Math.round(a / (2 * Math.PI)); // the short way round
  const remember = () => { kept.view = view; save(); };
  /** The lens in use: the player's own settings from the replay, or the ones on the panel. */
  const lens = c => { const p = view.theirs && c?.p.camera; return Object.fromEntries(['fov', 'distance', 'height', 'angle', 'stiffness'].map(k => [k, p?.[k] ?? (view.theirs ? { fov: 110, distance: 270, height: 100, angle: -3, stiffness: .5 } : view)[k]])); };
  const ballCam = c => { if (view.ball !== 'player') return view.ball === 'on'; let on = 1; for (const [t, v] of fr.cams?.[c.p.id] || []) { if (t > time * 1000) break; on = v; } return !!on; };
  // ---- the follow camera ----
  // A replay knows what comes next, so the camera never chases. Where it would like to be is worked out 30 times a second, and
  // it takes an average of those from a little before to a little after now. That starts and stops every move gently, with no lag.
  const HZ = 30, spots = new Map(), q1 = new THREE.Quaternion(), heading = new THREE.Vector3(), roof = new THREE.Vector3();
  const ballCamAt = (c, t) => { if (view.ball !== 'player') return view.ball === 'on'; let on = 1; for (const [s, v] of fr.cams?.[c.p.id] || []) { if (s > t * 1000) break; on = v; } return !!on; };
  const inside = (x, z) => { let a = Math.max(60 - f.x, Math.min(f.x - 60, x)), b = Math.max(60 - f.y, Math.min(f.y - 60, z)); const over = (Math.abs(a) + Math.abs(b) - (f.x + f.y - 1230)) / 2; if (over > 0) { a -= Math.sign(a) * over; b -= Math.sign(b) * over; } return [a, b]; };
  /** Where the camera wants to be at step k: the car, [turn, tilt, how far ahead to look, how high], how sure the turn is, and the push off a wall. */
  function spot(k, off, c, set, dist, high) {
    if (spots.has(k)) return spots.get(k); if (spots.size > 400) spots.clear();
    const t = k / HZ; let s = null;
    if (t >= 0 && t <= end && sample(t, off, p1, q1)) {
      const at = [p1.x, p1.y, p1.z]; let yaw, tilt = 0, ahead = 1000, up = high + (1000 + dist) * Math.tan(set.angle * Math.PI / 180), sure = 1;
      if (ballCamAt(c, t) && sample(t, 0, p2)) { const x = p2.x - at[0], y = p2.y - at[1], z = p2.z - at[2], flat = Math.hypot(x, z); yaw = Math.atan2(z, x); tilt = Math.atan2(y * .6, Math.max(flat, 500)); ahead = 700; up = high * .55; sure = .6 + Math.min(1, flat / 500); }
      else { // car cam: behind the way the car points, or behind its flight while it's in the air
        heading.set(1, 0, 0).applyQuaternion(q1); heading.y = 0; if (at[1] > 90 && sample(Math.max(0, t - .1), off, p2)) { const x = at[0] - p2.x, z = at[2] - p2.z, v = Math.hypot(x, z); if (v < 400) { heading.multiplyScalar(40); heading.x += x; heading.z += z; } }
        roof.copy(UP).applyQuaternion(q1); yaw = Math.atan2(heading.z, heading.x); sure = .04 + Math.min(1, heading.length()) * Math.max(0, roof.y); // mid-flip the nose points the wrong way, so that counts for little
      }
      s = { at, aim: [yaw, tilt, ahead, up], sure, push: [0, 0] };
      if (Math.abs(at[0]) < f.x && Math.abs(at[2]) < f.y) { const x = at[0] - Math.cos(tilt) * Math.cos(yaw) * dist, z = at[2] - Math.cos(tilt) * Math.sin(yaw) * dist, [a, b] = inside(x, z); s.push = [a - x, b - z]; }
    }
    spots.set(k, s); return s;
  }
  /** The camera's place now, out of the steps around it. Stops at a demo or a kickoff, where the car really does jump. */
  function glide(off, c, set, dist, high) {
    const here = time * HZ, reach = 1.25 - .5 * set.stiffness, far = 1.3 * reach, near = .16 * reach, n = Math.ceil(far * HZ), mid = Math.round(here), out = { at: [0, 0, 0], aim: [0, 0, 0, 0], push: [0, 0] }; let wa = 0, wy = 0, wp = 0;
    const first = spot(mid, off, c, set, dist, high); if (!first) return null;
    const add = (s, k, yaw) => { const d = Math.abs(k - here) / HZ, a = d < far ? .5 + .5 * Math.cos(Math.PI * d / far) : 0, p = d < near ? .5 + .5 * Math.cos(Math.PI * d / near) : 0; wa += a; wy += a * s.sure; wp += p; out.aim[0] += a * s.sure * yaw; for (const i of [1, 2, 3]) out.aim[i] += a * s.aim[i]; for (const i of [0, 1]) out.push[i] += a * s.push[i]; for (const i of [0, 1, 2]) out.at[i] += p * s.at[i]; };
    add(first, mid, first.aim[0]);
    for (const way of [-1, 1]) { let was = first, yaw = first.aim[0]; for (let j = 1; j <= n; j++) { const s = spot(mid + way * j, off, c, set, dist, high); if (!s || Math.hypot(s.at[0] - was.at[0], s.at[1] - was.at[1], s.at[2] - was.at[2]) > 260) break; yaw += turn(s.aim[0] - was.aim[0]); add(s, mid + way * j, yaw); was = s; } }
    out.aim = out.aim.map((v, i) => v / (i ? wa : wy)); out.push = out.push.map(v => v / wa); out.at = out.at.map(v => v / wp); return out;
  }
  // From one player to the next the camera flies over instead of cutting. What's left of the way shrinks while the new car keeps driving.
  let moving = false, trip = null; const gapAt = new THREE.Vector3(), gapTurn = new THREE.Quaternion(), bit2 = new THREE.Quaternion(), still = new THREE.Quaternion(), shownAt = new THREE.Vector3(), shownTurn = new THREE.Quaternion();
  function travel(dt) {
    if (snap || !cars[mode]) trip = null;
    else if (moving) { gapAt.subVectors(shownAt, cam.position); gapTurn.copy(shownTurn).multiply(bit2.copy(cam.quaternion).invert()); trip = { at: 0, for: Math.min(2, .9 + gapAt.length() / 6000) }; }
    moving = false; if (trip) { trip.at += dt / trip.for; const u = Math.min(1, trip.at), left = 1 - u * u * u * (u * (6 * u - 15) + 10); cam.position.addScaledVector(gapAt, left); cam.position.y = Math.max(25, cam.position.y); cam.quaternion.premultiply(bit2.copy(still).slerp(gapTurn, left)); if (u === 1) trip = null; }
    shownAt.copy(cam.position); shownTurn.copy(cam.quaternion);
  }
  /** Auto follow: the car closest to the ball, without hopping back and forth. */
  function pickCar(now) {
    const gap = c => c.g.visible ? c.g.position.distanceTo(ball.position) : Infinity; let best = -1; cars.forEach((c, n) => { if (best < 0 || gap(c) < gap(cars[best])) best = n; });
    const cur = cars[mode], held = time - since; if (best < 0 || String(best) === mode) return;
    if (now || !cur || !cur.g.visible || held < 0 || held > 3.5 && gap(cars[best]) < gap(cur) - 600) { if (now || held < 0) snap = true; else moving = true; mode = String(best); since = time; orbit.enabled = false; cam.up.copy(UP); }
  }
  const KNOBS = [['fov', 'FOV', 60, 110, 1], ['distance', 'Distance', 100, 400, 10], ['height', 'Height', 40, 200, 10], ['angle', 'Angle', -15, 0, 1], ['stiffness', 'Stiffness', 0, 1, .05]];
  panel.innerHTML = `<div class="wh"><b>Camera</b><button data-p="hide">Hide</button></div><div class="wb">${camPick}
    <div class="pick">${[['free', 'Free'], ['follow', 'Follow'], ['top', 'Overhead'], ['side', 'Diagonal']].map(([k, t]) => `<button data-p="${k}">${t}</button>`).join('')}</div>
    <label><input type="checkbox" data-p="auto"> Auto follow <small>whoever is closest to the ball</small></label>
    <div class="lab">Ball cam</div><div class="pick three">${[['off', 'Off'], ['on', 'On'], ['player', 'Player']].map(([k, t]) => `<button data-ball="${k}">${t}</button>`).join('')}</div><small data-p="note"></small>
    <label><input type="checkbox" data-p="theirs"> Use player camera settings</label>
    ${KNOBS.map(([k, t, a, b, s]) => `<label class="knob"><span>${t}</span><input type="range" data-knob="${k}" min="${a}" max="${b}" step="${s}"><b></b></label>`).join('')}
    <label class="knob"><span>Name height</span><input type="range" data-knob="tags" min="0" max="300" step="5"><b></b></label></div>`;
  const bit = n => panel.querySelector(`[data-p=${n}]`), knobs = [...panel.querySelectorAll('[data-knob]')];
  function drawPanel(c) {
    const now = c ? 'follow' : mode, set = lens(c), on = (el, v) => { if (el.getAttribute('aria-pressed') !== String(v)) el.setAttribute('aria-pressed', v); };
    for (const k of ['free', 'follow', 'top', 'side']) on(bit(k), now === k); panel.querySelectorAll('[data-ball]').forEach(b => on(b, b.dataset.ball === view.ball));
    bit('auto').checked = auto; bit('theirs').checked = view.theirs; const seen = fr.cams && c && fr.cams[c.p.id]?.length;
    text(bit('note'), view.ball !== 'player' ? '' : !c ? 'Switches when the player did. Pick a player to see it.' : seen ? `${c.p.name} has ball cam ${ballCam(c) ? 'on' : 'off'} right now` : "This replay doesn't say, so ball cam stays on.");
    for (const el of knobs) { const k = el.dataset.knob, own = k === 'tags', v = own ? view.tags : set[k]; el.disabled = !own && view.theirs; if (document.activeElement !== el && +el.value !== v) el.value = v; text(el.nextElementSibling, own || !view.theirs || c ? String(+(+v).toFixed(2)) : '-'); }
  }
  panel.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return; if (b.dataset.ball) { view.ball = b.dataset.ball; remember(); return; }
    const p = b.dataset.p; if (p === 'hide') flip(false); else if (p === 'follow') { if (!cars[mode]) camera(mine < 0 ? 0 : mine); } else camera(p);
  });
  panel.addEventListener('input', e => { const k = e.target.dataset.knob; if (k) { view[k] = +e.target.value; remember(); } });
  panel.addEventListener('change', e => { const p = e.target.dataset.p; if (p === 'auto') { if (e.target.checked) camera('auto'); else { auto = false; q('cam').value = mode; } } if (p === 'theirs') { view.theirs = e.target.checked; remember(); } });
  const flip = on => menu.open('camera', on);

  // The ball's own spin from the replay. Games read before that was kept get a guess: it rolls on the floor, keeps its
  // spin in the air, and never turns faster than the game allows, which is 6 radians a second.
  let spun = 0; const rolling = new THREE.Vector3();
  function turnBall(passed) {
    if (fr.spin) {
      const i = index(time), j = Math.min(i + 1, fr.n - 1), at = (q, n) => { const o = n * S + fr.spin; return q.set(-D[o], -D[o + 2], -D[o + 1], D[o + 3]).normalize(); };
      at(qa, i); at(qb, D[j * S] === -32768 ? i : j); orb.quaternion.copy(qa.slerp(qb, j > i ? Math.min(1, Math.max(0, (time * 1000 - fr.t[i]) / (fr.t[j] - fr.t[i]))) : 0)); return;
    }
    if (passed <= 0 || passed > .25) return;
    tmp.subVectors(ball.position, oldBall).divideScalar(passed); if (ball.position.y < 115 && tmp.lengthSq() < 4e7) rolling.crossVectors(UP, tmp).divideScalar(92.75).clampLength(0, 6);
    const fast = rolling.length(); if (fast > .01) orb.quaternion.premultiply(spin.setFromAxisAngle(dir.copy(rolling).divideScalar(fast), fast * passed));
  }

  function draw(dt) {
    const i = index(time), hq = q('fine').checked, showBoost = q('boost').checked, showNames = q('names').checked, secs = +q('len').value;
    oldBall.copy(ball.position); const scored = drawBurst(); ball.visible = sample(time, 0, ball.position) && !scored; marker.visible = ball.visible; marker.position.set(ball.position.x, 5, ball.position.z);
    if (ball.visible) turnBall(time - spun);
    const big = larger(ball.position) * (kept.ball || 100) / 100; orb.scale.setScalar(big); orb.position.y = Math.max(0, 92.75 * big - ball.position.y); // the game's size next to the cars, times the slider, and never sunk into the floor
    marker.scale.setScalar(big);
    spun = time;
    drawTrail(ballTrail, 0, q('btrail').checked && ball.visible, secs);
    cars.forEach((c, n) => {
      const off = 3 + 8 * n; before.copy(c.g.position); const on = sample(time, off, c.g.position, c.g.quaternion), v = D[i * S + off + 7], boost = on ? Math.round((v & 255) / 2.55) : 0, me2 = String(n) === mode;
      c.g.visible = on; c.tag.sprite.visible = on && showNames && !me2;
      // Cars are drawn somewhat larger when far away, so they stay readable on the full field.
      const k = larger(c.g.position); c.model.group.scale.setScalar(k); c.g.position.y += 17 * (k - 1);
      c.tag.sprite.position.copy(c.g.position); c.tag.sprite.position.y += view.tags * k; if (on) c.tag.set(boost, showBoost);
      tmp.subVectors(c.g.position, before); dir.set(1, 0, 0).applyQuaternion(c.g.quaternion); const roll = tmp.dot(dir) / 16; if (Math.abs(roll) < 30) c.model.wheels.forEach(w => { w.rotation.y -= roll; });
      drawFlame(c, off, on); drawTrail(c.trail, off, on && q('ctrail').checked, secs); drawStreaks(c, n, off, on && q('super').checked, k); boosting[n] = on && v >= 256; if (boosts[n] !== (on ? boost : null)) { boosts[n] = on ? boost : null; text(nums[n], on ? String(boost) : 'X'); nums[n].title = on ? '' : 'Demoed'; nums[n].style.setProperty('--b', `${boost}%`); }
    });
    const ms = time * 1000, showPads = q('pads').checked; pads.forEach((p, n) => { const wait = fr.pads[n][2] ? 10000 : 4000; p.base.visible = showPads; p.live.visible = showPads && !padHits[n].some(t => t <= ms && ms < t + wait); if (p.live.userData.orb) p.live.userData.orb.position.y = 115 + 12 * Math.sin(time * 2.4 + n); });

    drawPath(); drawMap(); sounds(); const ch = q('chance').checked && fr.live[i] ? odds(time) : null; oddsBox.hidden = !ch; if (ch) { const [n1, i1, i2, n2] = oddsBox.children; text(n1, `${ch[0]}%`); text(n2, `${ch[1]}%`); i1.firstChild.style.width = ch[0] + '%'; i2.firstChild.style.width = ch[1] + '%'; }
    const g = goals.filter(e => e.rt <= time + .01).at(-1), sc = g?.score || [0, 0], ot = fr.ot != null && fr.t[i] >= fr.ot;
    text(hud[0], String(sc[0])); text(hud[2], String(sc[1])); text(hud[1], (ot ? '+' : '') + clock(fr.sr[i])); if (!inline) { text(timeText, `${clock(time)} of ${clock(end)}`); const rest = Math.max(0, end - time); text(leftText, `-${Math.floor(rest / 60)}:${(rest % 60).toFixed(2).padStart(5, '0')}`); range.style.setProperty('--at', `${100 * time / end}%`); } menu.tick(time, boosts); rings();
    const fresh = g && time - g.rt < 2.6; msg.hidden = !fresh; if (fresh && msg.dataset.at !== String(g.rt)) { msg.dataset.at = g.rt; msg.className = `goalmsg t${g.team}`; msg.innerHTML = `<b>${g.tags?.includes('psycho') ? 'PSYCHO' : 'GOAL'}</b><span>${esc(nameOf(g.p))} · ${Math.round(g.speed * .036)} km/h</span>`; }

    if (auto) pickCar(); const c = cars[mode]; card.hidden = !c; if (!panel.hidden) drawPanel(c);
    if (c) {
      const off = 3 + 8 * +mode, boost = c.g.visible ? Math.round((D[i * S + off + 7] & 255) / 2.55) : 0, t0 = Math.max(0, time - .12), kmh = sample(t0, off, tmp) && sample(time, off, before) && time > t0 ? before.distanceTo(tmp) / (time - t0) * .036 : 0, cnt = k => r.events.filter(e => e.k === k && e.p === c.p.id && e.rt <= time).length;
      card.className = `pcard t${c.p.team}`; const html = `<div><strong>${esc(c.p.name)}</strong><span>G ${cnt('goal')} &nbsp; A ${cnt('assist')} &nbsp; SV ${cnt('save')} &nbsp; SH ${cnt('shot')}</span><span>${Math.min(83, Math.round(kmh))} km/h</span></div><div class="dial" style="--b:${boost}"><b>${boost}</b><small>Boost</small></div>`; if (card.dataset.h !== html) { card.dataset.h = html; card.innerHTML = html; }
    }
    const fov = v => { if (Math.abs(cam.fov - v) > .1) { cam.fov = v; cam.updateProjectionMatrix(); } };
    if (c?.g.visible) {
      if (lostCar) snap = true; // back from a demo
      const set = lens(c), dist = set.distance + 70, high = set.height + 25, off = 3 + 8 * +mode, key = [mode, view.ball, view.theirs, ...Object.values(set)].join(), fresh = key !== wasKey; if (fresh) spots.clear();
      const go = glide(off, c, set, dist, high) || { at: c.g.position.toArray(), aim, push: [0, 0] };
      // Another ball cam setting swings the camera around the car from wherever it is. Cutting straight across would go through the car.
      if (snap || moving) swing = 0; else if (fresh) { gapAim = go.aim.map((v, n) => n ? aim[n] - v : turn(aim[0] - v)); swing = 1; }
      wasKey = key; swing = Math.max(0, swing - dt / .6); const left = swing * swing * (3 - 2 * swing); aim = go.aim.map((v, n) => v + gapAim[n] * left);
      dir.set(Math.cos(aim[1]) * Math.cos(aim[0]), Math.sin(aim[1]), Math.cos(aim[1]) * Math.sin(aim[0])); follow.fromArray(go.at);
      want.copy(follow).addScaledVector(dir, -dist); want.y += high; want.x += go.push[0]; want.z += go.push[1]; look.copy(follow).addScaledVector(dir, aim[2]); look.y += aim[3];
      if (Math.abs(follow.x) < f.x && Math.abs(follow.z) < f.y) [want.x, want.z] = inside(want.x, want.z); // never outside the walls or the cut-off corners
      // With a wall right behind the car there's no room, so the camera rises and looks down at the car instead of sitting on its roof.
      const tight = Math.max(0, 1 - Math.hypot(want.x - follow.x, want.z - follow.z) / (dist * Math.cos(aim[1]))), near = Math.min(1, tight * 1.5); want.y += tight * tight * dist * .3; look.lerp(tmp.copy(follow).addScaledVector(dir, 90), near * near * (3 - 2 * near) * .85);
      cam.position.copy(want); cam.position.y = Math.max(25, want.y); lostCar = false; cam.up.copy(UP); const tall = 2 * Math.atan(Math.tan(set.fov * Math.PI / 360) / cam.aspect);
      cam.lookAt(look); fov(tall * 180 / Math.PI);
    } else if (c) lostCar = true; else if (mode === 'tv') {
      fov(cam.aspect > 1.3 ? 42 : Math.min(72, 55 / cam.aspect)); want.set(-f.x * 1.42, 2700, ball.position.z * .62); tmp.set(ball.position.x * .55 + 250, ball.position.y * .4, ball.position.z * .8);
      if (snap) { cam.position.copy(want); look.copy(tmp); } else { const k = 1 - Math.exp(-2.6 * dt); cam.position.lerp(want, k); look.lerp(tmp, k); } cam.up.copy(UP); cam.lookAt(look);
    } else if (mode === 'top') { fov(50); cam.up.set(1, 0, 0); cam.position.set(0, Math.max((f.x + 500) / Math.tan(25 * Math.PI / 180), (f.y + 1100) / Math.tan(25 * Math.PI / 180) / cam.aspect), 0); cam.lookAt(0, 0, 0); }
    else if (mode === 'side') { fov(cam.aspect > 1.3 ? 42 : Math.min(78, 55 / cam.aspect)); cam.up.copy(UP); cam.position.set(-f.x * 1.55, 5600, -f.y * 1.6); cam.lookAt(0, 0, 0); }
    else if (mode === 'free') { fly(dt); orbit.update(); cam.position.y = Math.max(20, cam.position.y); }
    travel(playing ? dt : 1); snap = false; placeTags(); lights.update(boosting, boom); if (dust) dust.rotation.y = performance.now() / 260000; bloom.enabled = hq; composer.render();
  }
  function frame(now) {
    raf = requestAnimationFrame(frame); const raw = now - last, dt = Math.min(.1, raw / 1000); last = now; if (!visible) return;
    if (playing) {
      time += dt * (pace ?? +q('speed').value);
      if (q('skip').checked) { let i = index(time); if (!fr.live[i]) { while (i < fr.n - 1 && !fr.live[i]) i++; const g = goals.filter(e => e.rt <= time).pop(); if ((!g || time - g.rt > 1.6) && fr.live[i]) { time = Math.max(time, fr.t[i] / 1000); snap = true; } } }
      if (time >= end) { time = end; play(false); }
      range.value = time;
      // Drop the costly effects only if this computer can't keep up for a long while. A short hiccup must not make it look worse for good.
      if (raw < 500) { slow += raw; if (++count === 60 && sharp > 1 && !kept.sharp && slow / count > 21) { sharp = sharp > 1.5 ? 1.5 : 1; size(); slow = count = 0; } if (count === 120) { struggles = slow / count > 50 ? struggles + 1 : 0; if (struggles >= 4 && q('fine').checked) { q('fine').checked = false; quality(); } slow = count = 0; } }
    }
    draw(dt);
  }
  const play = on => { playing = on; q('play').innerHTML = icon(on ? 'pause' : 'play'); slow = count = 0; };
  const seek = (t, go) => { time = Math.max(0, Math.min(end, t)); range.value = time; snap = true; if (go) play(true); };
  const toggle = () => { if (!playing && time >= end) seek(0); play(!playing); };
  /** Turning and zooming happen around whatever is in the middle of the view right now, so nothing ties the camera to one spot. */
  const anchor = () => { cam.getWorldDirection(dir); const d = dir.y < -.02 ? -cam.position.y / dir.y : 2500; orbit.target.copy(cam.position).addScaledVector(dir, Math.min(6000, Math.max(500, d))); };
  /** Lets go of the camera where it is now, so it can be dragged, zoomed and flown from there. */
  const detach = () => {
    auto = false;
    if (mode === 'top') cam.position.x -= 1; // exactly straight down has no direction to turn in
    cam.up.copy(UP); if (mode === 'top') cam.lookAt(0, 0, 0); anchor(); mode = 'free'; q('cam').value = mode; orbit.enabled = true;
  };
  const held = new Set(), MOVES = { KeyW: [0, 0, 1], KeyS: [0, 0, -1], KeyA: [-1, 0, 0], KeyD: [1, 0, 0], KeyE: [0, 1, 0], KeyQ: [0, -1, 0] }, step = new THREE.Vector3();
  function fly(dt) {
    if (!held.size) return; cam.getWorldDirection(dir); side.crossVectors(dir, UP).normalize(); step.set(0, 0, 0);
    for (const k of held) { const [x, y, z] = MOVES[k]; step.addScaledVector(side, x).addScaledVector(UP, y).addScaledVector(dir, z); }
    if (step.lengthSq() < 1e-6) return; step.normalize().multiplyScalar(3200 * dt); if (cam.position.y + step.y < 20) step.y = 20 - cam.position.y;
    cam.position.add(step); orbit.target.add(step);
  }
  // A drag or a scroll takes the camera; a plain click does not.
  let grab = null, press = null; const el = renderer.domElement;
  if (!inline) { // a plain left click anywhere on the picture plays or pauses. Turning the camera doesn't
    const flash = document.createElement('div'); flash.className = 'flash'; flash.hidden = true; box.append(flash);
    box.addEventListener('pointerdown', e => { press = e.target === el && e.button === 0 && e.isPrimary ? [e.clientX, e.clientY] : null; }, true);
    el.addEventListener('pointermove', e => { if (press && Math.hypot(e.clientX - press[0], e.clientY - press[1]) > 4) press = null; }, true);
    el.addEventListener('click', () => { if (!press) return; press = null; toggle(); flash.innerHTML = icon(playing ? 'play' : 'pause'); flash.hidden = true; void flash.offsetWidth; flash.hidden = false; });
    flash.addEventListener('animationend', () => { flash.hidden = true; });
  }
  box.addEventListener('pointerdown', e => { if (e.target !== el) return; if (mode === 'free') return anchor(); grab = [e.clientX, e.clientY]; orbit.enabled = true; }, true);
  el.addEventListener('pointermove', e => { if (grab && Math.hypot(e.clientX - grab[0], e.clientY - grab[1]) > 4) { grab = null; detach(); } }, true);
  const let_go = () => { if (grab) { grab = null; orbit.enabled = mode === 'free'; } }; addEventListener('pointerup', let_go); addEventListener('pointercancel', let_go);
  box.addEventListener('wheel', e => { if (e.target !== el) return; mode === 'free' ? anchor() : detach(); }, { capture: true, passive: true });
  const camera = v => { if (String(v) === 'free') { if (mode !== 'free') detach(); return; } auto = v === 'auto'; if (auto) { pickCar(true); q('cam').value = 'auto'; return; } const fly = cars[mode] && cars[v]; mode = String(v); q('cam').value = mode; if (fly && playing) moving = true; else snap = true; orbit.enabled = mode === 'free'; cam.up.copy(UP); };
  let sharp = 2; // drawn up to twice as large as the screen and scaled down, which keeps thin lines and far cars crisp. The first thing to go on a slower PC
  const MOST = 9e6; // dots in one picture, a little over 4K
  const quality = () => { const hq = q('fine').checked; lights.quality(hq); size(); };
  const size = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; const zoom = Math.max(.6, Math.min(Math.max(1, Math.min(w / 1350, h / 760, 2.4)) * (kept.ui || 115) / 100, Math.max(1, w / 340), Math.max(1, h / 300))); (box.closest('.stage') || box).style.setProperty('--z', zoom.toFixed(3)); box.dataset.fit = w / zoom < 640 ? 's' : w / zoom < 1080 ? 'm' : 'l'; const pr = q('fine').checked ? Math.max(1, Math.min(Math.max(sharp, Math.min(devicePixelRatio, 2)), Math.sqrt(MOST / (w * h)))) : 1; renderer.setPixelRatio(pr); renderer.setSize(w, h); composer.setPixelRatio(pr); composer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); };
  q('play').onclick = toggle; q('back').onclick = () => seek(time - 5); q('fwd').onclick = () => seek(time + 5); range.oninput = () => seek(+range.value); q('fine').onchange = quality; q('cam').onchange = e => { camera(e.target.value); e.target.blur(); };
  q('prev').onclick = () => seek((goals.filter(e => e.rt - 5 < time - 1.5).pop()?.rt ?? 5) - 5); q('next').onclick = () => { const g = goals.find(e => e.rt - 5 > time + .5); if (g) seek(g.rt - 5); };
  q('len').oninput = e => { q('lenv').textContent = `${e.target.value} s`; }; 
  const plates = () => { box.querySelectorAll('.bars').forEach(b => { b.hidden = !q('plates').checked; }); };
  q('plates').addEventListener('change', plates);
  plates();
  const shell = box.closest('.stage') || box;
  // Some embedded browsers ignore full-screen requests; fill the window there instead.
  const fill = on => { shell.classList.toggle('filled', on); };
  q('full').onclick = () => { if (shell.classList.contains('filled')) return fill(false); if (document.fullscreenElement) return document.exitFullscreen(); shell.requestFullscreen?.()?.catch(() => {}); setTimeout(() => { if (!gone && !document.fullscreenElement) fill(true); }, 400); };
  box.querySelectorAll('[data-follow]').forEach(b => { b.onclick = () => camera(mode === b.dataset.follow ? 'free' : b.dataset.follow); }); renderer.domElement.ondblclick = () => q('full').click();
  const keys = e => {
    if (!visible || e.ctrlKey || e.altKey || e.metaKey || e.target.matches('input:not([type=range]):not([type=checkbox]),select')) return;
    if (MOVES[e.code]) { if (mode !== 'free') detach(); held.add(e.code); return; }
    if (e.key === 'Escape') { if (menu.shown) { menu.flip(false); q('menu').focus(); } else fill(false); } else if (e.code === 'Space') { e.preventDefault(); toggle(); } else if (e.code === 'ArrowLeft' || e.code === 'ArrowRight') { e.preventDefault(); seek(time + (e.code === 'ArrowLeft' ? -5 : 5)); } else if (e.key === ',' || e.key === '.') { play(false); const i = index(time + .0005) + (e.key === ',' ? -1 : 1); seek(fr.t[Math.max(0, Math.min(fr.n - 1, i))] / 1000); } else if (/^[1-9]$/.test(e.key) && cars[e.key - 1]) camera(e.key - 1); else if (e.key === '0') camera('tv'); else if (e.key.toLowerCase() === 'f') q('full').click();
  };
  // A focused button would otherwise also "click" when Space is released.
  const swallow = e => { if (e.code === 'Space' && visible && e.target.closest?.('#view button')) e.preventDefault(); };
  const lift = e => held.delete(e.code), drop = () => held.clear();
  addEventListener('keydown', keys); addEventListener('keyup', swallow); addEventListener('keyup', lift); addEventListener('blur', drop);
  // Places on the small view of the Live page are kept apart from the full one.
  places = kept[inline ? 'small2' : 'spots'] ||= {}; panels = movable(box, { score: $('.hud', box), blue: $('.bars.lft', box), orange: $('.bars.r', box), threat: oddsBox, map: mapBox, gauge: card, ...menu.wins }, places, () => { q('msize').value = places.map_size || 132; save(); }, mapBox);
  q('bsize').oninput = () => { kept.ball = +q('bsize').value; q('bsizev').textContent = `${kept.ball}%`; save(); };
  q('tsize').oninput = () => { kept.tags = +q('tsize').value; q('tsizev').textContent = `${kept.tags}%`; save(); };
  q('msize').value = places.map_size || 132; q('msize').oninput = () => panels.size(+q('msize').value); q('home').onclick = () => { panels.reset(); Object.values(menu.wins).filter(w => !w.hidden).forEach(w => tiles(w.dataset.win, w)); };
  const ro = new ResizeObserver(size); ro.observe(box); const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; }); io.observe(box);
  size(); if (!inline && box.dataset.fit !== 's') for (const k of ['meters', 'camera']) if (kept.wins?.[k] ?? 1) menu.open(k, true);
  camera('tv'); seek(fr.t[Math.max(0, fr.live.indexOf(1))] / 1000); draw(0); detach(); // starts free, from the broadcast spot
  raf = requestAnimationFrame(frame);
  return { seek, camera, play, rate: v => { pace = v; }, option: k => q(k), actions: $('[data-actions]', box), menu: on => menu.flip(on ?? !menu.shown), panel: on => flip(on ?? panel.hidden), get time() { return time; }, get playing() { return playing; }, dispose() { gone = true; fill(false); cancelAnimationFrame(raf); audio?.close(); removeEventListener('keydown', keys); removeEventListener('keyup', swallow); removeEventListener('keyup', lift); removeEventListener('blur', drop); removeEventListener('pointerup', let_go); removeEventListener('pointercancel', let_go); ro.disconnect(); io.disconnect(); panels.stop(); orbit.dispose(); lights.dispose(); composer.dispose(); bloom.dispose(); scene.traverse(o => { o.geometry?.dispose(); for (const m of [o.material].flat()) if (m) { m.map !== softDot && m.map?.dispose(); m.bumpMap?.dispose(); m.normalMap?.dispose(); m.dispose(); } }); renderer.dispose(); renderer.forceContextLoss(); } };
}
