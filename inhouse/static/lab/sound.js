// The 3D replay's sounds, made here rather than recorded: soft thuds for hits, a low rumble for goals and demos, a hiss for boost.
// `ctx` can be an OfflineAudioContext, so a sound can be drawn and measured without playing it.
export function speaker(ctx) {
  const all = ctx.createGain(), squeeze = ctx.createDynamicsCompressor(); all.gain.value = .55; squeeze.threshold.value = -20; squeeze.ratio.value = 5; squeeze.attack.value = .004; squeeze.release.value = .18; all.connect(squeeze).connect(ctx.destination);
  const hiss = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate), d = hiss.getChannelData(0); let b0 = 0, b1 = 0, b2 = 0; // pink noise: white noise is harsh
  for (let i = 0; i < d.length; i++) { const w = Math.random() * 2 - 1; b0 = .99765 * b0 + w * .099; b1 = .963 * b1 + w * .2965; b2 = .57 * b2 + w * 1.0527; d[i] = (b0 + b1 + b2 + w * .1848) * .16; }
  const place = side => { const p = ctx.createStereoPanner(); p.pan.value = Math.max(-.7, Math.min(.7, side || 0)); p.connect(all); return p; };
  /** Rises in `up` seconds, then falls away to nothing. Never starts or stops at once, which would click. */
  const shape = (g, loud, up, len, t) => { g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(loud, t + up); g.gain.exponentialRampToValueAtTime(.0001, t + len); };
  const noise = (out, loud, from, to, up, len, t, type = 'lowpass') => { const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(); s.buffer = hiss; s.loop = true; f.type = type; f.Q.value = .5; f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(to, t + len); shape(g, loud, up, len, t); s.connect(f).connect(g).connect(out); s.start(t, Math.random()); s.stop(t + len + .05); };
  const tone = (out, loud, from, to, up, len, t) => { const o = ctx.createOscillator(), g = ctx.createGain(); o.type = 'sine'; o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + len); shape(g, loud, up, len, t); o.connect(g).connect(out); o.start(t); o.stop(t + len + .05); };
  let jet = null;
  return {
    /** hard and near go from 0 to 1. */
    hit(hard, near, side, t = ctx.currentTime) { const out = place(side), v = (.12 + .5 * hard) * (.15 + .85 * near); tone(out, v, 150 - 35 * hard, 62, .004, .14 + .14 * hard, t); tone(out, v * .28, 320, 190, .003, .07, t); noise(out, v * .9, 900 + 1500 * hard, 240, .002, .06 + .07 * hard, t); },
    goal(t = ctx.currentTime) { const out = place(0); tone(out, .55, 74, 34, .03, 1.7, t); noise(out, 1.1, 1100, 70, .02, 2.1, t); noise(out, .22, 2600, 500, .15, 1.5, t, 'bandpass'); },
    demo(near, side, t = ctx.currentTime) { const out = place(side), v = .25 + .75 * near; tone(out, .4 * v, 96, 42, .006, .5, t); noise(out, .8 * v, 1700, 130, .004, .6, t); },
    /** The followed car's boost: fades in and out, so tapping it doesn't stutter. */
    boost(on, t = ctx.currentTime) {
      if (!jet) { if (!on) return; const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(); s.buffer = hiss; s.loop = true; f.type = 'bandpass'; f.frequency.value = 620; f.Q.value = .45; g.gain.value = 0; s.connect(f).connect(g).connect(all); s.start(t); jet = g; }
      jet.gain.setTargetAtTime(on ? .2 : 0, t, on ? .05 : .09);
    },
  };
}
