// The Discord server's card in the footer of Replay Copilot on 6mans.com. The same card as the rest of the site has.
import { esc } from './util.js';

const box = document.querySelector('footer .invite');
fetch('/api/invite').then(r => r.ok ? r.json() : null).then(d => {
  if (!d || !box) return;
  box.querySelector('b').textContent = d.name;
  if (d.icon) box.querySelector('.mark').outerHTML = `<img src="${esc(d.icon)}" alt="" width="40" height="40">`;
  if (d.members) box.querySelector('small').innerHTML = `<span><i class="on"></i>${+d.online} online</span><span><i></i>${+d.members} members</span>`;
}).catch(() => {}); // the plain card still links there
