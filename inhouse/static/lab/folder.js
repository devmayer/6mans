// Pick a folder of replays, see the 20 newest, and tick the ones to upload. Nothing leaves the PC until you press Upload.
import { esc } from './util.js';

const KEEP = 20, when = t => new Date(t).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
/* The browser can remember the folder, so next time is one click. It still asks before the site may read it again. */
const store = (mode, f) => new Promise((done, bad) => { const o = indexedDB.open('copilot', 1); o.onupgradeneeded = () => o.result.createObjectStore('kept'); o.onerror = () => bad(o.error); o.onsuccess = () => { const t = o.result.transaction('kept', mode), q = f(t.objectStore('kept')); t.oncomplete = () => { o.result.close(); done(q.result); }; t.onerror = () => bad(t.error); }; });
const sent = () => { try { return new Set(JSON.parse(localStorage.getItem('sentreplays')) || []); } catch { return new Set(); } };
/** Remembers that a file was uploaded from this browser, so the list can say so. */
export const markSent = name => { try { localStorage.setItem('sentreplays', JSON.stringify([...sent(), name].slice(-400))); } catch { /* storage is off */ } };

/** A few facts from the start of a replay file: score, team size and kind of match. */
export async function facts(f) {
  const size = new DataView(await f.slice(0, 4).arrayBuffer()).getUint32(0, true), b = new Uint8Array(await f.slice(0, Math.min(size + 8, 400000)).arrayBuffer()), v = new DataView(b.buffer), text = new TextDecoder('latin1').decode(b);
  if (!text.includes('TAGame.Replay')) throw new Error('not a replay');
  const at = (k, kind) => { const i = text.indexOf(`${k}\0`); if (i < 0) return -1; const j = i + k.length + 5; return text.startsWith(kind, j) ? j + kind.length + 9 : -1; };
  const num = k => { const i = at(k, 'IntProperty'); return i < 0 || i + 4 > b.length ? 0 : v.getInt32(i, true); };
  const word = k => { const i = at(k, 'NameProperty'); if (i < 0) return ''; const n = v.getInt32(i, true); return n > 0 && n < 99 ? text.slice(i + 4, i + 3 + n) : ''; };
  return { score: [num('Team0Score'), num('Team1Score')], size: num('TeamSize'), type: word('MatchType') };
}

async function newest(dir) {
  const all = [];
  for await (const h of dir.values()) if (h.kind === 'file' && /\.replay$/i.test(h.name)) all.push(h);
  const files = []; for (let i = 0; i < all.length; i += 50) files.push(...await Promise.all(all.slice(i, i + 50).map(h => h.getFile())));
  return files;
}

export function folderPicker(box, send) {
  let busy = false, list = [], dir = null, name = '', total = 0; const ticked = new Set(), can = 'showDirectoryPicker' in window;
  box.innerHTML = `<div class="row"><button type="button" data-folder>Pick from a folder</button><button type="button" data-again hidden></button></div><p class="muted" data-hint>Shows your ${KEEP} newest replays, and you tick which ones to upload.</p>${can ? '' : '<input type="file" webkitdirectory hidden>'}<div data-list aria-live="polite"></div>`;
  const q = k => box.querySelector(k), out = q('[data-list]'), say = t => { out.innerHTML = `<p class="bad" role="alert">${esc(t)}</p>`; };
  const again = () => { const b = q('[data-again]'); b.hidden = !dir; if (dir) b.textContent = list.length ? 'Refresh' : `Open ${dir.name} again`; q('[data-folder]').textContent = dir ? 'Pick another folder' : 'Pick from a folder'; };
  async function show(files) {
    total = files.length; ticked.clear(); list = files.sort((a, b) => b.lastModified - a.lastModified).slice(0, KEEP);
    if (!list.length) { say(`No replays in ${name || 'that folder'}. They're usually in Documents\\My Games\\Rocket League\\TAGame\\Demos.`); return again(); }
    const info = await Promise.all(list.map(f => facts(f).catch(() => null))), had = sent(); again();
    out.innerHTML = `<p><b>${total > KEEP ? `${KEEP} newest of ${total}` : total === 1 ? '1 replay' : `${total} replays`}</b> in ${esc(name)}. Tick the ones to upload.</p><div class="files">${list.map((f, i) => { const d = info[i], n = d?.size; return `<label><input type="checkbox" value="${i}"><b>${when(f.lastModified)}</b><span>${n ? `${n}v${n}` : ''} ${d?.type === 'Online' ? '' : esc(d?.type || '')}</span><span class="num">${d ? `<i class="blue">${d.score[0]}</i> - <i class="orange">${d.score[1]}</i>` : 'Can\'t read it'}</span><span class="muted">${had.has(f.name) ? 'Uploaded' : ''}</span></label>`; }).join('')}</div>
      <div class="row"><button type="button" class="main" data-send disabled>Upload</button><button type="button" data-all>Tick all</button></div>`;
    const go = q('[data-send]'), all = q('[data-all]'), boxes = [...out.querySelectorAll('[type=checkbox]')];
    const count = () => { const n = boxes.filter(x => x.checked).length; go.disabled = !n; go.textContent = n ? `Upload ${n} ${n === 1 ? 'replay' : 'replays'}` : 'Upload'; all.textContent = n === boxes.length ? 'Untick all' : 'Tick all'; };
    boxes.forEach(x => x.onchange = count); all.onclick = () => { const on = all.textContent === 'Tick all'; boxes.forEach(x => x.checked = on); count(); };
    go.onclick = async () => { if (busy) return; busy = true; const files = boxes.filter(x => x.checked).map(x => list[x.value]); boxes.forEach(x => x.disabled = true); go.disabled = all.disabled = true; try { await send(files); } finally { busy = false; if (box.isConnected) await show(list.concat()).catch(() => {}); } };
  }
  async function open(d) {
    if (busy) return; busy = true; out.innerHTML = '<p>Looking through the folder.</p><progress></progress>';
    try { dir = d; name = d.name; await show(await newest(d)); store('readwrite', x => x.put(d, 'folder')).catch(() => {}); }
    catch { list = []; say("Your browser couldn't read that folder. Pick it again."); again(); }
    busy = false;
  }
  q('[data-folder]').onclick = async () => {
    if (busy) return; if (!can) return q('[webkitdirectory]').click();
    let d; try { d = await showDirectoryPicker({ id: 'replays', mode: 'read', startIn: 'documents' }); } catch (x) { if (x.name !== 'AbortError') say("Your browser couldn't open that folder."); return; } await open(d);
  };
  q('[data-again]').onclick = async () => { if (busy || !dir) return; try { if (await dir.requestPermission({ mode: 'read' }) !== 'granted') return say('Your browser needs your OK to read the folder again.'); } catch { /* it asks by itself when reading */ } await open(dir); };
  const input = q('[webkitdirectory]'); if (input) input.onchange = async () => { const files = [...input.files].filter(f => /\.replay$/i.test(f.name)); name = input.files[0]?.webkitRelativePath.split('/')[0] || 'that folder'; await show(files); input.value = ''; };
  if (can) store('readonly', x => x.get('folder')).then(d => { if (d && !dir) { dir = d; again(); } }).catch(() => {});
}
