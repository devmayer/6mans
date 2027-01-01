// ---------- contact support ----------
// The form goes to the owner as a Discord DM from the bot. Everything that's sent along is listed on the page first.
const AREAS = [["signin", "Signing in"], ["queue", "Queues and matches"], ["stats", "MMR, stats or ranks"], ["bot", "The Discord bot"], ["copilot", "Replay Copilot on the website"], ["app", "The Replay Copilot app"], ["other", "Something else"]];
let cameFrom = "";   // the page they were on, which is often the one that's broken
const extraInfo = () => { let from = cameFrom; if (!from) try { from = new URL(document.referrer).pathname; } catch { /* they typed the address */ } return { page: from.slice(0, 200), browser: navigator.userAgent.slice(0, 300), window: `${innerWidth} x ${innerHeight}` }; };
function supportPage() {
  if (page.sent) return h`<h1>Message sent</h1><div class="sheet support sent" role="status"><b>mayor has your message and will reach out on Discord within 24 hours.</b><p>It's number ${page.sent}. Discord only lets people message you if you share a server and allow direct messages, so check that yours are on for the 6mans server.</p><div class="row"><a class="btn go" href="/">Back to 6mans</a></div></div>`;
  const app = (/[?&]app=([\d.]{1,12})/.exec(location.search) || [])[1], info = extraInfo(), me = S.me;
  return h`<h1>Contact support</h1><p class="muted">Tell me what's wrong and the bot sends it straight to me on Discord. I'll reach out within 24 hours. The more you fill in, the faster I can fix it. - mayor</p>
  <form class="sheet support" data-form="support">
    <label>What's it about?<select name="area">${options(AREAS, app ? "app" : "")}</select></label>
    ${me ? h`<p class="muted from">${avatar(me)}<span>I'll message you as <b>${me.name}</b> on Discord.</span></p>` : S.signed_in ? h`<p class="muted from">You're signed in with Discord, so I can find you.</p>` : h`<label>Your Discord name<input name="contact" maxlength="60" required minlength="2" placeholder="The one you sign in with" autocomplete="off"></label>`}
    <label class="whole-row">What went wrong?<textarea name="what" rows="5" maxlength="2000" required minlength="10" placeholder="What you saw, and where you saw it"></textarea></label>
    <label class="whole-row">What did you do just before it?<textarea name="steps" rows="3" maxlength="1000" placeholder="Step by step, so I can try the same"></textarea></label>
    <label>What should have happened?<input name="expected" maxlength="500"></label>
    <label>Error message, if there was one<input name="error" maxlength="500" placeholder="Copy it word for word"></label>
    <label>When did it happen?<input name="when" maxlength="100" placeholder="Like: today around 7 PM Eastern"></label>
    <label>How often?<select name="often">${options([["", "Not sure"], ["always", "Every time"], ["sometimes", "Sometimes"], ["once", "Just once"]], "")}</select></label>
    <label class="whole-row">Link to the match, replay or page<input name="link" maxlength="300" placeholder="https://6mans.com/match/..."></label>
    <label class="app-only">App version<input name="app" maxlength="20" value="${app || ""}" placeholder="It's at the bottom of Log in the app"></label>
    <label class="app-only whole-row">The app's log<textarea name="log" rows="3" maxlength="20000" placeholder="In the app, press Log, then Copy it, and paste it here"></textarea><small class="muted">It lists what the app did and any errors. Your keys and sign-ins are never in it, but read it over if you like.</small></label>
    <label class="whole-row">Screenshots, up to 3<input type="file" name="pictures" accept="image/*" multiple></label>
    <details class="whole-row"><summary>What's sent along with this</summary><ul><li>The page you came from: ${info.page || "not known"}</li><li>Your browser: ${info.browser}</li><li>Your window: ${info.window}</li>${me ? h`<li>Your Discord name and ID</li>` : ""}</ul></details>
    ${S.captcha && !S.signed_in ? h`<div class="whole-row" id="person"></div>` : ""}
    <div class="row whole-row"><button class="go">Send to mayor</button><span class="muted" role="status"></span></div>
  </form>`;
}
/** Cloudflare's box that checks you're a person. Only for people who aren't signed in, and only loaded on this page. */
async function askPerson() {
  const box = $("#person"); if (!box || box.childElementCount) return;
  if (!window.turnstile) await new Promise((done, fail) => { const s = document.createElement("script"); s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit"; s.onload = done; s.onerror = () => { s.remove(); fail(); }; document.head.append(s); }).catch(() => { box.textContent = "The check that you're a person couldn't load. Turn off your ad blocker for this page, or sign in first."; });
  if (window.turnstile && box.isConnected && !box.childElementCount) { box.textContent = ""; turnstile.render(box, { sitekey: S.captcha, theme: "dark" }); }
}
/** A screenshot as a JPEG small enough to send. Drawing it again also leaves out anything hidden in the file, such as where a photo was taken. */
async function smallPicture(file) {
  const pic = await createImageBitmap(file).catch(() => { throw new Error(`${file.name} isn't a picture I can read.`); });
  for (let most = 2200, q = .88; ; most *= .75, q = .8) {
    const k = Math.min(1, most / Math.max(pic.width, pic.height)), c = document.createElement("canvas"); c.width = Math.round(pic.width * k); c.height = Math.round(pic.height * k); c.getContext("2d").drawImage(pic, 0, 0, c.width, c.height);
    const data = c.toDataURL("image/jpeg", q).split(",")[1]; if (data.length < 2_500_000) return data;
  }
}
async function sendSupport(f, d) {
  const files = [...f.elements.pictures.files], b = f.querySelector("button.go"), say = f.querySelector("[role=status]");
  if (files.length > 3) throw new Error("Pick up to 3 screenshots.");
  b.disabled = true; say.textContent = "Sending...";
  try {
    const { pictures: _, "cf-turnstile-response": human = "", ...words } = d; if (words.area !== "app") { delete words.app; delete words.log; }
    page.sent = (await api("/api/support", "POST", { ...words, ...extraInfo(), human, pictures: await Promise.all(files.map(smallPicture)) })).number;
  } catch (e) { if (window.turnstile && $("#person")) turnstile.reset($("#person")); throw e; } finally { b.disabled = false; say.textContent = ""; }
  touched = false; await render(true);
}
