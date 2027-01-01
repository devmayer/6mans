// A placeholder: the 3D replay viewer isn't part of this repository. To add your own, draw into `box` and return
// { seek(seconds, play), camera(who), play(on), option(name), panel(on), time, playing, dispose() }. The match page does the rest.
// r is the game's summary, fr its positions (see loadFrames in replay.js), f the field's size, me the player's own id.
export const loadModels = async () => {};
export function createViewer(box, r, fr, f, me) {
  box.innerHTML = '<div class="empty"><p><b>The 3D replay goes here</b></p><p>The viewer isn\'t included in this copy of the code. All the stats for this game still work.</p></div>';
  return null;
}
