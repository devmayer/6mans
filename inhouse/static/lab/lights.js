// Light in the 3D replay: floodlights, a glow from each team's end, sharp shadows, and light from boost and goals.
import * as THREE from './vendor/three.module.js';
import { TEAM, softDot } from './scene.js';

/** What shiny parts reflect: this stadium at night, not a plain room. */
function surroundings(renderer) {
  const s = new THREE.Scene(), box = (w, h, d, x, y, z, color, k) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  const sky = new THREE.Mesh(new THREE.SphereGeometry(40, 24, 16), new THREE.ShaderMaterial({ side: THREE.BackSide, vertexShader: 'varying float h; void main() { h = normalize(position).y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: 'varying float h; void main() { vec3 up = mix(vec3(.30, .38, .55), vec3(.05, .08, .17), smoothstep(0., .8, h)); gl_FragColor = vec4(mix(vec3(.10, .15, .08), up, smoothstep(-.06, .06, h)), 1.); }' })); s.add(sky);
  for (const x of [-1, 1]) for (const z of [-1, 1]) box(7, 4.5, .1, x * 17, 15, z * 19, 0xf4f8ff, 16);
  box(5, 5, .1, 0, 24, 0, 0xffffff, 5);
  for (const z of [-1, 1]) box(26, 1.3, .1, 0, 5, z * 24, TEAM[z < 0 ? 0 : 1], 5);
  const pm = new THREE.PMREMGenerator(renderer), env = pm.fromScene(s, .015); pm.dispose(); s.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); return env;
}

/** Fine grain on the grass, so it stays crisp up close. It fades out with distance, where it would only flicker. */
function grain(material) {
  material.onBeforeCompile = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = (modelMatrix * vec4(position, 1.)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
varying vec3 vSpot;
float dot1(vec2 p) { p = fract(p * vec2(.1031, .1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float soft(vec2 p) { vec2 i = floor(p), f = fract(p); f *= f * (3. - 2. * f); return mix(mix(dot1(i), dot1(i + vec2(1, 0)), f.x), mix(dot1(i + vec2(0, 1)), dot1(i + vec2(1, 1)), f.x), f.y); }`)
      .replace('#include <map_fragment>', `#include <map_fragment>
{ float away = distance(vSpot, cameraPosition), wide = max(length(dFdx(vSpot.xz)), length(dFdy(vSpot.xz)));
  float blades = soft(vSpot.xz * vec2(.55, .16)) * .6 + soft(vSpot.zx * vec2(.9, .3) + 40.) * .4, patch1 = soft(vSpot.xz * .012) * .6 + soft(vSpot.xz * .04) * .4;
  diffuseColor.rgb *= 1. + (blades - .5) * .6 * (1. - smoothstep(.5, 2.6, wide)) * (1. - smoothstep(900., 2600., away)) + (patch1 - .5) * .22; }`);
  };
  material.customProgramCacheKey = () => 'grain';
}

const pool = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
const flat = (color, opacity, blending, order) => { const m = new THREE.Mesh(pool, new THREE.MeshBasicMaterial({ map: softDot, color, transparent: true, opacity, blending, depthWrite: false })); m.visible = false; m.renderOrder = order; return m; };

export function addLights(scene, renderer, f, cars, ball) {
  const env = surroundings(renderer); scene.environment = env.texture; scene.environmentIntensity = .7;
  scene.add(new THREE.HemisphereLight(0xc4d6ff, 0x34452a, .75));
  const sun = new THREE.DirectionalLight(0xfff3e0, 2.7), from = new THREE.Vector3(-3800, 9000, 2600).normalize(); sun.castShadow = true; sun.shadow.mapSize.setScalar(Math.min(4096, renderer.capabilities.maxTextureSize)); sun.shadow.normalBias = 2; sun.shadow.bias = -.0004; sun.shadow.radius = 1.6; Object.assign(sun.shadow.camera, { near: 1000, far: 18000 }); scene.add(sun, sun.target);
  for (const z of [-1, 1]) { const l = new THREE.DirectionalLight(TEAM[z < 0 ? 0 : 1], .75); l.position.set(0, 2600, z * 6000); scene.add(l); } // each end in its team's color
  const flash = new THREE.PointLight(0xffffff, 0, 9000, 1); scene.add(flash); // goals and demos. Always in the scene, as adding a light later would stop the picture for a moment

  scene.traverse(o => { if (o.isMesh && o.material.name === 'Herbe') grain(o.material); });

  // A soft dark patch right under each car and the ball, and the light a boost throws on the ground.
  const under = [...cars.map(c => [c, flat(0x000000, .6, THREE.NormalBlending, 2), flat(0xffa257, .5, THREE.AdditiveBlending, 3)]), [null, flat(0x000000, .5, THREE.NormalBlending, 2)]]; for (const u of under) scene.add(...u.slice(1));
  const ahead = new THREE.Vector3(), right = new THREE.Vector3(1, 0, 0).cross(from).normalize(), up = new THREE.Vector3().crossVectors(from, right), mid = new THREE.Vector3(); let span = 0;

  /** Shadows are only drawn where the play is, so they get all of the detail. Moved in whole dots, or their edges would crawl. */
  function aim() {
    let a = 1e9, b = -1e9, c = 1e9, d = -1e9; const take = p => { const x = p.dot(right), y = p.dot(up); a = Math.min(a, x); b = Math.max(b, x); c = Math.min(c, y); d = Math.max(d, y); };
    for (const k of cars) if (k.g.visible) take(k.g.position); if (ball.visible) take(ball.position); if (a > b) return;
    const need = Math.max(b - a, d - c) + 900; if (need > span || need < span - 1600) { span = Math.ceil(need / 800) * 800; const s = sun.shadow.camera; s.left = s.bottom = -span / 2; s.right = s.top = span / 2; s.updateProjectionMatrix(); }
    const dot = span / sun.shadow.mapSize.x, x = Math.round((a + b) / 2 / dot) * dot, y = Math.round((c + d) / 2 / dot) * dot; mid.set(0, 0, 0).addScaledVector(right, x).addScaledVector(up, y);
    sun.target.position.copy(mid); sun.position.copy(mid).addScaledVector(from, 10000);
  }
  return {
    /** boosting: which cars are boosting. boom: { at, color, power } of a goal or demo that just happened, or null. */
    update(boosting, boom) {
      aim();
      under.forEach(([c, dark, lit], n) => {
        const o = c ? c.g : ball, k = c ? c.model.group.scale.x : 1, h = Math.max(0, o.position.y - (c ? 17 * k : 93)), on = o.visible && h < 420 && Math.abs(o.position.x) < f.x - 120 && Math.abs(o.position.z) < f.y - 120; // on the flat ground only
        dark.visible = on; if (on) { ahead.set(1, 0, 0).applyQuaternion(o.quaternion); const wide = 1 + h / 300; dark.position.set(o.position.x, 3.2, o.position.z); dark.rotation.y = c ? Math.atan2(-ahead.z, ahead.x) : 0; dark.scale.set((c ? 205 * k : 190) * wide, 1, (c ? 150 * k : 190) * wide); dark.material.opacity = .7 * (1 - h / 420) ** 2; }
        if (lit) { lit.visible = on && boosting[n]; if (lit.visible) { lit.position.set(o.position.x - ahead.x * 130 * k, 3.6, o.position.z - ahead.z * 130 * k); lit.scale.set(760, 1, 760); lit.material.opacity = .2 * (1 - h / 420); } }
      });
      flash.intensity = boom ? boom.power : 0; if (boom) { flash.position.copy(boom.at); flash.position.y = Math.max(260, boom.at.y); flash.color.set(boom.color); }
    },
    quality(hq) { sun.castShadow = hq; },
    dispose() { env.dispose(); sun.shadow.map?.dispose(); },
  };
}
