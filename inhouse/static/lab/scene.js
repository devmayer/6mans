// Everything visible in the 3D replay: arena, stadium, cars, ball. Models come from ./shapes (see CREDITS.txt there);
// whatever has no model, or does not load, is drawn here instead.
// Axes: three.js x = game x, y = height, z = game y (blue goal at negative z).
import * as THREE from './vendor/three.module.js';
import { GLTFLoader } from './vendor/GLTFLoader.js';

export const TEAM = [0x2f86ff, 0xff7a1f];
const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); return c; };
const texture = (c, repeat) => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16; if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };
const std = o => new THREE.MeshStandardMaterial(o);
const glow = (color, k = 2) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k) });
export const softDot = texture(canvas(64, 64, x => { const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, '#fff'); g.addColorStop(.35, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); }));

const FILES = new URL('./shapes/', import.meta.url).href, ready = new Map(), asked = new Map();
const fetchModel = name => {
  if (!asked.has(name)) asked.set(name, new GLTFLoader().loadAsync(`${FILES}${name}.glb`).then(g => { ready.set(name, g.scene); }, e => { asked.delete(name); console.warn(`Could not load the ${name} model:`, e); }));
  return asked.get(name);
};
const NAMED = { 'octane zsr': 'octane', 'dominus gt': 'dominus', 'breakout type-s': 'breakout', 'x-devil mk2': 'x-devil' }, MODELS = ['octane', 'fennec', 'dominus', 'breakout', 'merc', 'mantis', 'x-devil'];
const HITBOX = { Octane: 'octane', Dominus: 'dominus', Breakout: 'breakout', Plank: 'mantis', Hybrid: 'x-devil', Merc: 'merc' };
/** The closest model for a car: its own, or the one that shares its hitbox. */
const modelFor = (car, hitbox) => { const c = (car || '').toLowerCase(); return NAMED[c] || (MODELS.includes(c) ? c : HITBOX[(hitbox || '').split(/\s/)[0]] || 'octane'); };
/** Fetches only what this match needs. Gives up waiting after a while; the drawn versions are used then. */
export function loadModels(players, f, step) {
  const names = [...new Set(['ball', 'wheel', ...(f.c ? ['stadium'] : []), ...players.map(p => modelFor(p.car, p.hitbox))])]; let done = 0;
  return Promise.race([Promise.all(names.map(n => fetchModel(n).then(() => step(++done / names.length)))), new Promise(r => setTimeout(r, 20000))]);
}

/** Rounded outline of the arena: points with inward normals, starting and ending at the same spot. */
function outline({ x: X, y: Y, c: C, gw, gd }) {
  const raw = C ? [[-X, -Y + C], [-X, Y - C], [-X + C, Y], [X - C, Y], [X, Y - C], [X, -Y + C], [X - C, -Y], [-X + C, -Y]] : [[-X, -Y], [-X, Y], [X, Y], [X, -Y]];
  const pts = [], n = raw.length, r = C ? 260 : 500;
  const toward = (a, b, d) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]); return [a[0] + (b[0] - a[0]) * d / l, a[1] + (b[1] - a[1]) * d / l]; };
  for (let i = 0; i < n; i++) {
    const v = raw[i], a = toward(v, raw[(i + n - 1) % n], r), b = toward(v, raw[(i + 1) % n], r);
    for (let k = 0; k <= 8; k++) { const t = k / 8, u = 1 - t; pts.push([u * u * a[0] + 2 * u * t * v[0] + t * t * b[0], u * u * a[1] + 2 * u * t * v[1] + t * t * b[1]]); }
    const e = toward(raw[(i + 1) % n], v, r), stops = [];
    for (let k = 1; k < 8; k++) stops.push([b[0] + (e[0] - b[0]) * k / 8, b[1] + (e[1] - b[1]) * k / 8]);
    // End walls need exact edges at the goal posts so the opening is clean.
    if (gd && Math.abs(b[1]) === Y && Math.abs(e[1]) === Y) stops.push([-gw, b[1]], [gw, b[1]]);
    stops.sort((p, q) => Math.hypot(p[0] - b[0], p[1] - b[1]) - Math.hypot(q[0] - b[0], q[1] - b[1])); pts.push(...stops);
  }
  pts.push(pts[0]);
  let run = 0;
  return pts.map((p, i) => {
    const a = pts[i ? i - 1 : pts.length - 2], b = pts[i < pts.length - 1 ? i + 1 : 1], tx = b[0] - a[0], tz = b[1] - a[1], l = Math.hypot(tx, tz) || 1;
    let nx = tz / l, nz = -tx / l; if (nx * p[0] + nz * p[1] > 0) { nx = -nx; nz = -nz; }
    if (i) run += Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]);
    return { x: p[0], z: p[1], nx, nz, run };
  });
}
/** Sweep a height profile [[inset, height], ...] round the outline. */
function sweep(path, profile, { color, skip, scale = 520 } = {}) {
  const pos = [], uv = [], col = [], idx = [], m = profile.length, c = new THREE.Color(); let dist = 0;
  const lens = profile.map((p, j) => dist += j ? Math.hypot(p[0] - profile[j - 1][0], p[1] - profile[j - 1][1]) : 0);
  for (const p of path) profile.forEach(([d, h], j) => { pos.push(p.x + p.nx * d, h, p.z + p.nz * d); uv.push(p.run / scale, lens[j] / scale); if (color) { color(c, p, h); col.push(c.r, c.g, c.b); } });
  for (let i = 0; i < path.length - 1; i++) for (let j = 0; j < m - 1; j++) {
    if (skip?.(path[i], path[i + 1], profile[j], profile[j + 1])) continue;
    const a = i * m + j, b = a + m; idx.push(a, a + 1, b, b, a + 1, b + 1);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); if (color) g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx); g.computeVertexNormals();
  // Faces must point into the arena, so walls between the camera and the field disappear.
  const q = Math.floor(m / 2), nrm = g.attributes.normal, k = q + m * 12, p = path[12];
  if (nrm.getX(k) * p.nx + nrm.getZ(k) * p.nz < 0) { for (let i = 0; i < idx.length; i += 3) [idx[i], idx[i + 1]] = [idx[i + 1], idx[i]]; g.setIndex(idx); g.computeVertexNormals(); }
  return g;
}

function turf({ x: X, y: Y, gw, gd }) {
  return texture(canvas(1024, Math.round(1024 * Y / X), (x, W, H) => {
    const s = W / (2 * X), cx = W / 2, cy = H / 2;
    x.fillStyle = '#2f5a2c'; x.fillRect(0, 0, W, H);
    const bands = 16; for (let i = 0; i < bands; i++) if (i % 2) { x.fillStyle = 'rgba(150,210,120,.17)'; x.fillRect(0, i * H / bands, W, H / bands); }
    for (let i = 0; i < 12; i++) if (i % 2) { x.fillStyle = 'rgba(0,20,0,.10)'; x.fillRect(i * W / 12, 0, W / 12, H); }
    for (let i = 0; i < 26000; i++) { x.fillStyle = Math.random() < .5 ? 'rgba(0,0,0,.10)' : 'rgba(210,255,170,.07)'; x.fillRect(Math.random() * W, Math.random() * H, 2, 3); }
    // Canvas top is the orange end.
    for (const [from, to, rgb] of [[0, cy, '255,110,20'], [H, cy, '40,120,255']]) { const g = x.createLinearGradient(0, from, 0, to); g.addColorStop(0, `rgba(${rgb},.42)`); g.addColorStop(1, `rgba(${rgb},.12)`); x.fillStyle = g; x.fillRect(0, Math.min(from, to), W, cy); }
    x.strokeStyle = 'rgba(235,245,255,.62)'; x.lineWidth = 5;
    x.beginPath(); x.moveTo(0, cy); x.lineTo(W, cy); x.stroke(); x.beginPath(); x.arc(cx, cy, 920 * s, 0, 7); x.stroke(); x.beginPath(); x.arc(cx, cy, 130 * s, 0, 7); x.stroke();
    if (gd) for (const e of [0, H]) { const d = e ? -1 : 1, w = (gw + 700) * s; x.strokeRect(cx - w, e, 2 * w, d * 1000 * s); x.beginPath(); x.arc(cx, e + d * 1000 * s, 520 * s, d > 0 ? 0 : Math.PI, d > 0 ? Math.PI : 0); x.stroke(); }
  }));
}
const hexes = () => texture(canvas(192, 111, (x, W, H) => {
  const a = W / 3; x.strokeStyle = 'rgba(255,255,255,.9)'; x.lineWidth = 3; x.fillStyle = 'rgba(255,255,255,.28)'; x.fillRect(0, 0, W, H);
  for (const [cx, cy] of [[0, 0], [W, 0], [0, H], [W, H], [W / 2, H / 2]]) { x.beginPath(); for (let i = 0; i < 6; i++) x.lineTo(cx + a * Math.cos(i * Math.PI / 3), cy + a * Math.sin(i * Math.PI / 3)); x.closePath(); x.stroke(); }
}), true);
const net = () => texture(canvas(64, 64, x => { x.strokeStyle = 'rgba(255,255,255,.9)'; x.lineWidth = 4; x.strokeRect(0, 0, 64, 64); x.fillStyle = 'rgba(255,255,255,.16)'; x.fillRect(0, 0, 64, 64); }), true);

export function buildArena(scene, f, pads) {
  const path = outline(f);
  if (f.c && ready.has('stadium')) scene.add(f.big ? widen(stadiumModel()) : stadiumModel()); else drawField(scene, f, path);
  space(scene);

  const dark = std({ color: 0x20262f, roughness: .4, metalness: .7 }), orb = glow(0xffab1f, 1.9), disc = glow(0xffa31a, 1.25);
  const bigBase = new THREE.CylinderGeometry(130, 150, 14, 28), smallBase = new THREE.CylinderGeometry(52, 60, 6, 18), ring = new THREE.TorusGeometry(120, 7, 8, 32), sphere = new THREE.IcosahedronGeometry(52, 3), flat = new THREE.CylinderGeometry(34, 34, 8, 18);
  return pads.map(([x, z, big]) => {
    const base = new THREE.Mesh(big ? bigBase : smallBase, dark); base.position.set(x, big ? 7 : 3, z); base.receiveShadow = true; scene.add(base);
    const live = new THREE.Group(); live.position.set(x, 0, z); scene.add(live);
    if (big) { const o = new THREE.Mesh(sphere, orb), r = new THREE.Mesh(ring, orb); o.position.y = 115; r.rotation.x = Math.PI / 2; r.position.y = 15; live.add(o, r); live.userData.orb = o; } else { const d = new THREE.Mesh(flat, disc); d.position.y = 7; live.add(d); }
    return { live, base };
  });
}

/** The same stadium for the bigger 4v4 arenas. Walls stretch between the goal and the corners, so those keep their shape.
 *  The floor stays as it is up to the outermost normal pads, because those pads are in the same spots there: only the strip along the walls gets wider. */
function widen(g) {
  const pull = (v, from, to, add) => { const a = Math.abs(v); return v + Math.sign(v) * add * Math.max(0, Math.min(1, (a - from) / (to - from))); }, v = new THREE.Vector3(), out = new THREE.Group(); g.updateMatrixWorld(true);
  g.traverse(m => {
    if (!m.isMesh) return; const geo = m.geometry.clone().applyMatrix4(m.matrixWorld), src = geo.attributes.position, pos = new Float32Array(src.count * 3);
    for (let i = 0; i < src.count; i++) { v.fromBufferAttribute(src, i); const x = pull(v.x, 1000, 2900, 640), z = pull(v.z, 1000, 3900, 768), a = Math.abs(v.x), b = Math.abs(v.z), out = Math.max(a / 4096, b / 5120, (a + b) / 8064), k = v.y > 100 ? 1 : Math.max(0, Math.min(1, (out - .905) / .032)); pos.set([v.x + (x - v.x) * k, v.y, v.z + (z - v.z) * k], i * 3); }
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    if (m.matrixWorld.determinant() < 0) { const at = geo.index ? Array.from(geo.index.array) : Array.from({ length: src.count }, (_, i) => i); for (let i = 0; i < at.length; i += 3) [at[i], at[i + 1]] = [at[i + 1], at[i]]; geo.setIndex(at); } // the blue half is the orange one mirrored: turned the right way out again
    geo.computeBoundingSphere(); geo.computeBoundingBox();
    const n = new THREE.Mesh(geo, m.material); Object.assign(n, { visible: m.visible, renderOrder: m.renderOrder, receiveShadow: m.receiveShadow, castShadow: m.castShadow, frustumCulled: m.frustumCulled }); out.add(n);
  });
  return out;
}

/** The stadium model, with the parts that would hide the play toned down. */
function stadiumModel() {
  const g = ready.get('stadium').clone(true);
  g.traverse(m => {
    if (!m.isMesh) return;
    const k = m.material.name, a = m.material = m.material.clone(); m.receiveShadow = true; if (a.map) a.map.anisotropy = 16;
    if (k.startsWith('banni')) m.visible = false; // a strip with an advert on it
    if (/^Hexagone_T/.test(k)) { Object.assign(a, { transparent: true, opacity: .06, depthWrite: false, roughness: 1, metalness: 0 }); m.renderOrder = 1; }
    if (/^(d\u00e9grad|Vitre|grid_trans)/i.test(k)) Object.assign(a, { roughness: 1, metalness: 0, envMapIntensity: .2 }); // big flat sheets: a shine on them reads as a stray streak in the air
    if (k === 'Sol_Hexagone') { a.color.setScalar(.35); a.metalness = 0; a.roughness = 1; }
    // Pure blue turns purple once it glows, so the blue side uses the team's blue.
    if (/_T0/.test(k)) { a.color.set(0x0f62ff); if (a.emissive.b) { const e = a.emissive.b; a.emissive.set(0x0f62ff).multiplyScalar(e); } }
    // The floor's own lights are kept low, so the ball and cars stand out.
    if (/^(Couleur_T|Sol_T\d)/.test(k)) { a.color.multiplyScalar(.4); a.emissive.multiplyScalar(.12); }
    if (k === 'Cage_T1') a.emissiveIntensity *= .4; // orange looks far brighter than blue at the same strength
    if (k === 'Blanc') { a.color.setScalar(.5); a.metalness = 0; a.emissive.setScalar(.06); }
    if (/^Sol_Trait/.test(k)) { a.opacity = .45; a.emissive.multiplyScalar(.3); }
    // Thin layers lying on the floor or the glass: drawn after what is behind them.
    if (/^(Sol_Trait|Detail_Milieu|cage_T|grid_trans|d\u00e9grad)/i.test(k)) { a.side = THREE.DoubleSide; a.depthWrite = false; m.renderOrder = 1; m.frustumCulled = false; }
  });
  return g;
}

function drawField(scene, f, path) {
  const { x: X, y: Y, gw, gd } = f, H = 2044;
  const tint = (c, p) => c.set(TEAM[p.z < 0 ? 0 : 1]);

  const shape = new THREE.Shape(path.slice(0, -1).map(p => new THREE.Vector2(p.x, p.z))), fg = new THREE.ShapeGeometry(shape);
  fg.rotateX(Math.PI / 2); const ix = [...fg.index.array]; for (let i = 0; i < ix.length; i += 3) [ix[i], ix[i + 1]] = [ix[i + 1], ix[i]]; fg.setIndex(ix);
  fg.attributes.normal.array.forEach((_, i, a) => { a[i] = i % 3 === 1 ? 1 : 0; });
  const uv = fg.attributes.uv, ps = fg.attributes.position; for (let i = 0; i < uv.count; i++) uv.setXY(i, (ps.getX(i) + X) / (2 * X), (ps.getZ(i) + Y) / (2 * Y));
  const floor = new THREE.Mesh(fg, std({ map: turf(f), roughness: .95, envMapIntensity: .25 })); floor.receiveShadow = true; scene.add(floor);

  // Curved lower ramp, wall and upper curve.
  const arc = (n, fn) => Array.from({ length: n + 1 }, (_, i) => fn(i / n * Math.PI / 2)), low = arc(6, a => [256 * (1 - Math.sin(a)), 256 * (1 - Math.cos(a)) + 1]);
  const top = arc(5, a => [420 * (1 - Math.cos(a)), H - 420 + 420 * Math.sin(a)]);
  const mouth = (a, b, p, q) => gd && Math.abs(a.z) > Y - 1 && Math.abs(b.z) > Y - 1 && Math.max(Math.abs(a.x), Math.abs(b.x)) <= gw + 1 && q[1] <= 644;
  const ramp = new THREE.Mesh(sweep(path, low, { color: (c, p) => tint(c, p).lerp(new THREE.Color(0x141b26), .72), skip: mouth }), std({ vertexColors: true, roughness: .5, metalness: .25, envMapIntensity: .5 })); ramp.receiveShadow = true; scene.add(ramp);
  const wall = new THREE.Mesh(sweep(path, [low.at(-1), [0, 643], [0, 1100], ...top], { color: tint, skip: mouth, scale: 360 }), new THREE.MeshBasicMaterial({ map: hexes(), vertexColors: true, transparent: true, opacity: .2, depthWrite: false, blending: THREE.AdditiveBlending })); scene.add(wall);
  const strip = (d, h, w, k) => { const m = new THREE.Mesh(sweep(path, [[d, h], [d, h + w]], { color: (c, p) => tint(c, p).multiplyScalar(k), skip: h < 643 ? mouth : null }), new THREE.MeshBasicMaterial({ vertexColors: true })); scene.add(m); };
  strip(2, 262, 14, 1.7); strip(424, H - 4, 14, 1.4);

  for (const s of [-1, 1]) {
    const color = TEAM[s < 0 ? 0 : 1], bar = glow(color, 2.2);
    if (gd) {
      const mat = () => { const t = net(); return new THREE.MeshBasicMaterial({ map: t, color, transparent: true, opacity: .42, side: THREE.DoubleSide, depthWrite: false }); };
      const panel = (w, h, px, py, pz, rx, ry) => { const m = mat(); m.map.repeat.set(w / 90, h / 90); const p = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m); p.position.set(px, py, pz); p.rotation.set(rx, ry, 0); scene.add(p); };
      const zc = s * (Y + gd / 2); panel(gw * 2, 643, 0, 321, s * (Y + gd), 0, 0); panel(gd, 643, -gw, 321, zc, 0, Math.PI / 2); panel(gd, 643, gw, 321, zc, 0, Math.PI / 2); panel(gw * 2, gd, 0, 643, zc, Math.PI / 2, 0);
      const base = new THREE.Mesh(new THREE.PlaneGeometry(gw * 2, gd), std({ color: new THREE.Color(color).multiplyScalar(.35), roughness: .8 })); base.rotation.x = -Math.PI / 2; base.position.set(0, .5, zc); base.receiveShadow = true; scene.add(base);
      const tube = (a, b) => { const v = new THREE.Vector3().subVectors(b, a), t = new THREE.Mesh(new THREE.CylinderGeometry(20, 20, v.length(), 12), bar); t.position.copy(a).addScaledVector(v, .5); t.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.normalize()); scene.add(t); const e = new THREE.Mesh(new THREE.SphereGeometry(20, 12, 8), bar); e.position.copy(b); scene.add(e); };
      const P = (x, y, z = Y) => new THREE.Vector3(x, y, s * z); tube(P(-gw, 0), P(-gw, 643)); tube(P(-gw, 643), P(gw, 643)); tube(P(gw, 643), P(gw, 0));
    } else {
      const rim = new THREE.Mesh(new THREE.TorusGeometry(716, 28, 10, 56), bar); rim.rotation.x = Math.PI / 2; rim.position.set(0, 365, s * 2816); scene.add(rim);
      const m = new THREE.MeshBasicMaterial({ map: net(), color, transparent: true, opacity: .4, side: THREE.DoubleSide, depthWrite: false }); m.map.repeat.set(40, 4);
      const basket = new THREE.Mesh(new THREE.CylinderGeometry(716, 640, 330, 48, 1, true), m); basket.position.set(0, 198, s * 2816); scene.add(basket);
    }
  }
}

/** Around the field: near black, with faint stars far away and bright specks that float past. */
function space(scene) {
  const sky = texture(canvas(4, 256, (x, W, H) => { const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, '#010205'); g.addColorStop(.42, '#04060c'); g.addColorStop(.5, '#090e18'); g.addColorStop(.58, '#04060c'); g.addColorStop(1, '#010205'); x.fillStyle = g; x.fillRect(0, 0, W, H); }));
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(42000, 24, 24), new THREE.MeshBasicMaterial({ map: sky, side: THREE.BackSide, fog: false })));
  const specks = (n, size, near, far, low, high, opacity) => {
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const a = Math.random() * 2 * Math.PI, d = Math.sqrt(near * near + Math.random() * (far * far - near * near)), k = .25 + .75 * Math.random() ** 2; pos.set([Math.cos(a) * d, low + Math.random() * (high - low), Math.sin(a) * d], i * 3); col.set([k, k, k * 1.05], i * 3); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    return new THREE.Points(g, new THREE.PointsMaterial({ size, map: softDot, vertexColors: true, transparent: true, opacity, depthWrite: false, fog: false }));
  };
  const dust = new THREE.Group(); dust.name = 'dust'; dust.add(specks(1100, 95, 7600, 21000, -5000, 11000, .8), specks(1500, 130, 22000, 38000, -16000, 24000, .55)); scene.add(dust);
}

export function buildBall() {
  if (ready.has('ball')) {
    const g = new THREE.Group(), o = ready.get('ball').clone(true), b = new THREE.Box3().setFromObject(o), s = b.getSize(new THREE.Vector3()), k = 190.5 / Math.max(s.x, s.y, s.z); // its panels stand out a little: this makes the body itself the game's size, 92.75 from the middle
    o.traverse(m => { if (m.isMesh) { m.material = m.material.clone(); m.castShadow = true; } });
    const h = new THREE.Group(); o.position.sub(b.getCenter(new THREE.Vector3())); h.add(o); h.scale.setScalar(k); g.add(h); return g;
  }
  // A panelled ball: every point takes the nearest of 32 panel centres, with grooves where two are equally near.
  const phi = (1 + Math.sqrt(5)) / 2, inv = 1 / phi, v = [];
  for (const a of [-1, 1]) for (const b of [-1, 1]) { v.push([0, a, b * phi, 1], [a, b * phi, 0, 1], [b * phi, 0, a, 1], [0, a * inv, b * phi, 0], [a * inv, b * phi, 0, 0], [b * phi, 0, a * inv, 0]); for (const c of [-1, 1]) v.push([a, b, c, 0]); }
  const dirs = v.map(([x, y, z, p]) => { const l = Math.hypot(x, y, z); return [x / l, y / l, z / l, p]; });
  const W = 768, H = 384, bump = canvas(W, H, () => {}), bx = bump.getContext('2d'), bi = bx.createImageData(W, H);
  const map = canvas(W, H, x => {
    const img = x.createImageData(W, H);
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
      const th = j / H * Math.PI, ph = i / W * 2 * Math.PI, X = -Math.cos(ph) * Math.sin(th), Y = Math.cos(th), Z = Math.sin(ph) * Math.sin(th); let a = -2, b = -2, pent = 0;
      for (const d of dirs) { const q = d[0] * X + d[1] * Y + d[2] * Z; if (q > a) { b = a; a = q; pent = d[3]; } else if (q > b) b = q; }
      const e = a - b, groove = Math.min(1, e / .022), ring = pent && a > .982 && a < .988, s = ring ? 90 : (pent ? 128 : 205) * (.32 + .68 * groove), o = (j * W + i) * 4;
      img.data.set([s, s * 1.01, s * 1.04, 255], o); const u = 255 * Math.min(1, e / .05); bi.data.set([u, u, u, 255], o);
    }
    x.putImageData(img, 0, 0);
  });
  bx.putImageData(bi, 0, 0);
  const m = new THREE.Mesh(new THREE.SphereGeometry(92.75, 48, 32), std({ map: texture(map), bumpMap: new THREE.CanvasTexture(bump), bumpScale: 4, roughness: .38, metalness: .25, envMapIntensity: .9 })); m.castShadow = true; return m;
}

// Side views in car space: x forward, y up, origin at the car's centre of rotation (17 units above ground).
const BODIES = {
  Octane: { len: 118, body: [[-44, -4], [-46, 10], [-40, 20], [-14, 22], [34, 17], [66, 7], [72, -2], [68, -7], [-40, -8]], cab: [[-32, 19], [-22, 40], [6, 41], [34, 17]], w: 58, cw: 48, wheel: [17, 15], axles: [-32, 50], wing: 1 },
  Fennec: { len: 118, body: [[-45, -6], [-46, 20], [-40, 24], [18, 23], [62, 18], [70, 13], [71, -4], [66, -8], [-40, -8]], cab: [[-43, 22], [-36, 42], [10, 42], [28, 22]], w: 66, cw: 60, wheel: [16, 16], axles: [-32, 50], wing: 2 },
  Dominus: { len: 128, body: [[-50, -5], [-53, 12], [-44, 18], [6, 17], [56, 12], [76, 6], [78, -4], [72, -8], [-46, -8]], cab: [[-36, 16], [-20, 31], [4, 31], [26, 15]], w: 64, cw: 52, wheel: [16, 16], axles: [-34, 52], wing: 0 },
  Plank: { len: 129, body: [[-50, -5], [-54, 8], [-46, 16], [0, 17], [50, 9], [78, 0], [76, -7], [-46, -8]], cab: [[-30, 15], [-12, 27], [12, 26], [36, 11]], w: 66, cw: 46, wheel: [16, 16], axles: [-34, 52], wing: 1 },
  Breakout: { len: 131, body: [[-50, -5], [-55, 13], [-46, 19], [2, 17], [52, 8], [80, -1], [77, -7], [-46, -8]], cab: [[-34, 17], [-14, 29], [8, 28], [34, 12]], w: 62, cw: 46, wheel: [16, 16], axles: [-34, 52], wing: 1 },
  Hybrid: { len: 127, body: [[-48, -5], [-50, 14], [-42, 20], [4, 20], [52, 13], [74, 5], [74, -5], [68, -8], [-44, -8]], cab: [[-36, 18], [-20, 35], [6, 35], [30, 17]], w: 62, cw: 50, wheel: [16, 16], axles: [-33, 51], wing: 0 },
  Merc: { len: 120, body: [[-46, -5], [-47, 24], [-40, 28], [22, 27], [60, 22], [70, 14], [71, -4], [66, -8], [-42, -8]], cab: [[-44, 26], [-40, 47], [14, 47], [28, 25]], w: 60, cw: 56, wheel: [18, 16], axles: [-31, 49], wing: 0 },
};
function extrude(points, width, bevel) {
  const s = new THREE.Shape(points.map(p => new THREE.Vector2(...p))), g = new THREE.ExtrudeGeometry(s, { depth: width - bevel * 2, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel * .6, bevelSegments: 3, steps: 1 }); g.translate(0, 0, -(width - bevel * 2) / 2); return g;
}
/** A car model in its team's paint, with a wheel at each of the four marked places. */
function carModel(name, team) {
  const o = ready.get(name).clone(true), b = new THREE.Box3().setFromObject(o), g = new THREE.Group(), wheels = [];
  o.traverse(m => { if (!m.isMesh) return; const a = m.material = m.material.clone(); m.castShadow = m.receiveShadow = true; if (/body/i.test(a.name)) { a.color.set(team ? 0xff6a10 : 0x1a6dff); a.metalness = .35; a.roughness = .38; a.envMapIntensity = 1.5; } });
  for (const at of ['Wheel_FR', 'Wheel_FL', 'Wheel_BR', 'Wheel_BL']) {
    const spot = o.getObjectByName(at); if (!spot) continue;
    // Left wheels are marked turned round, so their axle is turned back: then every wheel rolls the same way.
    const way = at.endsWith('L') ? -1 : 1, axle = new THREE.Group(), spin = new THREE.Group(), w = ready.get('wheel').clone(true);
    axle.rotation.x = way * Math.PI / 2; w.rotation.x = -way * Math.PI / 2; w.traverse(m => { if (m.isMesh) { m.material = m.material.clone(); m.castShadow = true; } });
    spin.add(w); axle.add(spin); spot.add(axle); wheels.push(spin);
  }
  o.scale.setScalar(100); g.add(o); return { group: g, wheels, tailX: b.min.x * 100 };
}
export function buildCar(team, car, hitbox) {
  const own = modelFor(car, hitbox); if (ready.has(own) && ready.has('wheel')) return carModel(own, team);
  const b = BODIES[car] || BODIES[(hitbox || '').split(/\s/)[0]] || BODIES.Octane, g = new THREE.Group();
  const paint = new THREE.MeshPhysicalMaterial({ color: team ? 0xf0600c : 0x1465f0, roughness: .32, metalness: .35, clearcoat: 1, clearcoatRoughness: .12, envMapIntensity: 1.1 });
  const trim = std({ color: 0x14181f, roughness: .55, metalness: .5 }), glass = std({ color: 0x0a1018, roughness: .08, metalness: .9, envMapIntensity: 1.5 }), rubber = std({ color: 0x111214, roughness: .9 }), alloy = std({ color: 0xc9d0da, roughness: .25, metalness: .95 });
  const add = (geo, mat, x = 0, y = 0, z = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; g.add(m); return m; };
  add(extrude(b.body, b.w, 5), paint);
  add(extrude(b.cab, b.cw, 5), glass);
  const [, p1, p2] = b.cab; add(new THREE.BoxGeometry(p2[0] - p1[0] + 4, 4, b.cw - 6), paint, (p1[0] + p2[0]) / 2, p1[1] + 3.5, 0);
  const front = Math.max(...b.body.map(p => p[0])), rear = Math.min(...b.body.map(p => p[0]));
  add(new THREE.BoxGeometry(front - rear - 18, 6, b.w + 8), trim, (front + rear) / 2, -7, 0);
  add(new THREE.BoxGeometry(8, 8, b.w + 4), trim, front - 1, -4, 0);
  const stripe = glow(team ? 0xffb27a : 0x8cc4ff, .9); for (const s of [-1, 1]) add(new THREE.BoxGeometry(front - rear - 46, 2, 1.5), stripe, (front + rear) / 2, 3, s * (b.w / 2 + .6)).castShadow = false;
  const lamp = glow(0xeaf4ff, 2.2), tail = glow(0xff2418, 2);
  for (const s of [-1, 1]) { add(new THREE.BoxGeometry(4, 5, 13), lamp, front - 1, 5, s * (b.w / 2 - 11)); add(new THREE.BoxGeometry(3, 5, 14), tail, rear - 2, 11, s * (b.w / 2 - 11)); const ex = add(new THREE.CylinderGeometry(5, 6, 12, 14), alloy, rear - 4, 1, s * 9); ex.rotation.z = Math.PI / 2; }
  if (b.wing) { const y = b.wing === 2 ? 48 : 34, x = rear + (b.wing === 2 ? 6 : 2); add(new THREE.BoxGeometry(16, 3, b.w + 4), paint, x, y, 0); for (const s of [-1, 1]) add(new THREE.BoxGeometry(7, 15, 3), trim, x + 3, y - 8, s * (b.w / 2 - 12)); }
  const wheels = [];
  b.axles.forEach((x, i) => {
    const r = b.wheel[i ? 1 : 0], tyre = new THREE.CylinderGeometry(r, r, 15, 24), rim = new THREE.CylinderGeometry(r * .64, r * .64, 16, 20), spoke = new THREE.BoxGeometry(r * 1.2, 16.6, 3);
    const arch = new THREE.Shape(); arch.absarc(0, 0, r + 8, 0, Math.PI); arch.absarc(0, 0, r + 3, Math.PI, 0, true);
    for (const s of [-1, 1]) {
      const w = new THREE.Group(); w.position.set(x, r - 17, s * 36); w.rotation.x = Math.PI / 2;
      const spin = new THREE.Group(); spin.add(new THREE.Mesh(tyre, rubber), new THREE.Mesh(rim, trim)); for (let k = 0; k < 3; k++) { const m = new THREE.Mesh(spoke, alloy); m.rotation.y = k * Math.PI / 3; spin.add(m); }
      spin.children.forEach(m => { m.castShadow = true; }); w.add(spin); g.add(w); wheels.push(spin);
      add(new THREE.ExtrudeGeometry(arch, { depth: 18, bevelEnabled: true, bevelSize: 1, bevelThickness: 1, bevelSegments: 2 }), paint, x, r - 17, s * 36 - 9);
    }
  });
  return { group: g, wheels, tailX: rear - 10 };
}

const SIZE = { Octane: 118, Dominus: 128, Plank: 129, Breakout: 131, Hybrid: 127, Merc: 120 };
let models;
/** Models the user put in data/models, scaled to the game's real sizes: ball.glb, or a car or hitbox name such as fennec.glb. */
export async function customModel(names, hitbox) {
  models ||= document.body.dataset.api ? Promise.resolve([]) : fetch('/api/models').then(r => r.json()).catch(() => []);
  const have = await models, name = names.filter(Boolean).map(n => n.toLowerCase()).find(n => have.includes(n)); if (!name) return null;
  const o = (await new GLTFLoader().loadAsync(`/models/${encodeURIComponent(name)}.glb`)).scene, b = new THREE.Box3().setFromObject(o), s = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3()), g = new THREE.Group();
  o.position.sub(c); g.add(o); o.traverse(m => { if (m.isMesh) m.castShadow = true; });
  if (names[0] === 'ball') { g.scale.setScalar(185.5 / Math.max(s.x, s.y, s.z)); return g; }
  if (s.z > s.x) g.rotation.y = Math.PI / 2; // lay the longest side along the driving direction
  const k = (SIZE[hitbox] || 118) / Math.max(s.x, s.z); g.scale.setScalar(k); g.position.set(14, s.y * k / 2 - 17, 0);
  const holder = new THREE.Group(); holder.add(g); return holder;
}

/** Camera-facing ribbon that fades towards its tail. */
export function ribbon(color, width, max = 160, least = 0) { // least: how much of it stays close to the camera, 0 to 1
  const g = new THREE.BufferGeometry(), pos = new Float32Array(max * 6), col = new Float32Array(max * 6), idx = []; for (let i = 0; i < max - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 2, a + 1, a + 3); }
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.setIndex(idx);
  const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide })), c = new THREE.Color(color), a = new THREE.Vector3(), b = new THREE.Vector3(); mesh.frustumCulled = false; mesh.visible = false;
  return { mesh, max, set(points, n, eye) {
    mesh.visible = n > 1; if (n < 2) return;
    for (let i = 0; i < n; i++) {
      const p = points[i], q = points[Math.min(i + 1, n - 1)], o = points[Math.max(i - 1, 0)], f = 1 - i / (n - 1);
      a.subVectors(q, o); b.subVectors(eye, p); const away = b.length(), near = Math.max(least, Math.min(1, away / 2600)); b.cross(a).normalize().multiplyScalar(width * (.2 + .8 * f) * Math.max(.12, near)); // thinner close to the camera, where it would fill the picture
      pos.set([p.x + b.x, p.y + b.y, p.z + b.z, p.x - b.x, p.y - b.y, p.z - b.z], i * 6); const k = f ** (least ? .6 : 1) * (least ? 1.25 : .7) * Math.min(1, Math.max(least, (away - 120) / 900)); col.set([c.r * k, c.g * k, c.b * k, c.r * k, c.g * k, c.b * k], i * 6);
    }
    g.attributes.position.needsUpdate = g.attributes.color.needsUpdate = true; g.setDrawRange(0, (n - 1) * 6);
  } };
}
