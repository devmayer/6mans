# Rules for working on this code

For AI agents, and useful to people too. Each rule has its reason, so you can tell when it applies.

## Never

- **Never commit or print a key, token, `.env`, `secret.key` or a database.** This repository is public, and history keeps what was deleted.
  If one gets in, it has to be replaced, not just removed.
- **Never put real players' data in tests, examples or screenshots.** Names, IDs and replays belong to people. Use made-up ones.
- **Never fake a number or a result.** If something can't be known, show a dash or say so. If it's simulated, the page says "simulated".
- **Never add game files** (rank pictures, sounds). They belong to Psyonix. The code must keep working without them.
- **Never remove or shrink the 3D models, or their credits.** The stadium, cars and ball in `inhouse/static/lab/shapes` are made by others, who
  allow it as long as they're named in `CREDITS.txt` and `THIRD-PARTY.md`. Smaller versions were tried and looked bad.

## Every change

- Add it to `CHANGELOG.md`, and update the page in `inhouse/pages` that describes it. Wrong docs are worse than none.
- News for players goes in `inhouse/sixmans.md` (the queues, ladder and site) or `inhouse/copilot.md` (Replay Copilot). Each `## ` heading is
  posted to Discord once when the bot starts, so write it once and keep it under 3,900 characters. **Nothing about Replay Copilot goes in
  `sixmans.md`:** the two have different readers.
- Run the tests: `python -m pytest`. Add one for anything that broke.
- Look at the page in a browser, wide and narrow. Passing tests don't show a button that's cut off.

## Ratings and replays

- Only 6mans matches change 6mans MMR. Other replays people upload are for their own stats and must never touch it.
- A replay is private unless its owner chose otherwise. "Unlisted" means only people with the link can see it, so never list or announce it.
- Correcting a match recalculates every later one in that season. Change `engine.py` with that in mind.

## The server is small

It runs on 512 MB with a slow disk. Read big things one at a time, don't keep films or frames in memory, and never rewrite a whole table at
startup. Anything heavy runs in a worker with a low priority, so the bot always answers.

## Words and looks

- Plain, short sentences. No jargon, no hype.
- One look for both halves of the site. The shared part is marked in `inhouse/static/style.css`.
- No dead space, and nothing cut off. Pages fit the window at any size.
- Animations respect "reduce motion".
