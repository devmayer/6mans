# 6mans

The code behind [6mans.com](https://6mans.com): a Discord bot for Rocket League queues, and the website that goes with it. Players queue in
Discord or the browser, get split into teams, vote on the result and climb a ladder. It runs for one server or many.

**What it does**

- **Queues** in Discord and on the website, with ready checks
- **Fair teams**, balanced by rating or picked by captains, then a map vote
- **Results** voted on by the players, with rating changes straight after
- **Leaderboard, player pages and match history** for each season
- **Staff tools** for corrections, penalties and settings

It also holds the website half of [Replay Copilot](#replay-copilot), an extra for watching replays in 3D. It has its own section further down.

## What it looks like

![The queues page, with a match waiting for players to ready up](docs/img/queue.webp)

Click a section to open it. Every player name in these pictures is made up. Ranks are plain badges here, and Rocket League's own on the live site.
The pictures are from before the new look in 1.5.0.

<details>
<summary><b>Queues and teams</b></summary>

Join from Discord or the browser. When a queue fills, everyone readies up.

Teams are balanced by rating, or picked by captains. Then everyone votes on the map.

![Two balanced teams and a map vote](docs/img/teams.webp)

</details>

<details>
<summary><b>Leaderboard and player pages</b></summary>

![The leaderboard, with ratings and the past 24 hours](docs/img/leaderboard.webp)

Every player has a page with their rank, rating over time and stats.

![A player's page, with rank progress and stats](docs/img/player.webp)

</details>

<details>
<summary><b>Match history</b></summary>

Every match by day. Click a block to open it.

![Match history, one block for each match](docs/img/history.webp)

</details>

## Replay Copilot

An extra part of the site: upload a replay and get a 3D view of the match, stats, habits to work on and shot maps. It's the same website and the
same code. The small Windows app that goes with it has its own repository: [devmayer/replay-copilot](https://github.com/devmayer/replay-copilot).

![A replay in 3D, seen from behind a player's car](docs/img/viewer.webp)

<details>
<summary><b>3D replays</b></summary>

Watch any replay in the browser. Move the camera freely, follow a player, or let it follow the play.

![The whole field in 3D, with the ball's path](docs/img/viewer-field.webp)

The menu opens windows you can drag: scoreboard, shot chart, boost pickups, kickoffs and more. Marks on the timeline jump to goals, shots, saves and mistakes.

![The menu open, with the scoreboard and shot chart windows](docs/img/viewer-menu.webp)

</details>

<details>
<summary><b>Match stats</b></summary>

Boost, positioning, movement and mechanics for every player, next to the 3D replay.

![Boost stats for each player](docs/img/match-boost.webp)

Where each player picked up boost. Redder means more.

![Boost pickup heatmaps for each player](docs/img/match-heatmaps.webp)

</details>

<details>
<summary><b>Your stats and what to work on</b></summary>

Your numbers next to your opponents', over all your games.

![My stats, with win rate, what goes well and what to work on](docs/img/stats.webp)

The mistakes you repeat most, how often they led to a goal, and what to do instead.

![Three habits to work on, with advice](docs/img/work-on.webp)

The plays that mattered most. Click one to watch it in 3D.

![Plays worth rewatching](docs/img/rewatch.webp)

</details>

<details>
<summary><b>Shot map</b></summary>

Every shot with its direction, speed, height and how likely it was to go in.

![A shot map next to a table of shots](docs/img/shots.webp)

</details>

<details>
<summary><b>Live match</b></summary>

Live stats while you play. This needs the [Windows app](https://github.com/devmayer/replay-copilot). The picture is a recorded match played back, with made-up names.

![The live match page, with possession, boost and shots](docs/img/live.webp)

</details>

## The code

<details>
<summary><b>What's in each folder</b></summary>

| Folder | What's in it |
|---|---|
| `inhouse/bot.py` | The Discord bot |
| `inhouse/engine.py` | Queues, matches, ratings and the database. Nothing in it knows about Discord |
| `inhouse/web.py` | The website's addresses |
| `inhouse/static` | The website's pages |
| `inhouse/lab`, `inhouse/static/lab` | Replay Copilot: reading replays, stats, and its pages |
| `inhouse/static/lab/viewer.js`, `viewmenu.js`, `scene.js`, `lights.js` | The 3D replay: the player, its menu, the stadium and cars, and the light |
| `inhouse/static/lab/shapes` | The stadium, car and ball models, with credits |
| `charts` | Source of the graphs and the Queues page, in React and TypeScript. `npm install`, then `npm run build` or `npm test` |
| `inhouse/pages` | The docs shown on the website |
| `tests` | The tests |

</details>

**What's different from the live site.** Rocket League's rank pictures belong to Psyonix, so ranks are plain badges here. The site's films are
left out for their size. The starter set for training the threat model is left out for its size. Everything else runs.

What changed is in [CHANGELOG.md](CHANGELOG.md). Working on the code with an AI agent? Its rules are in [CLAUDE.md](CLAUDE.md).

Licensed under [MIT](LICENSE). Code from others is listed in [THIRD-PARTY.md](THIRD-PARTY.md). Not made by or connected to Psyonix, Epic
Games or Discord.

## Try it without Discord

```powershell
.venv\Scripts\python -m inhouse --demo
```

Open http://localhost:8000, choose a player, join a queue and press **Fill with bots**.
The bots copy your winner vote. Voice channels are simulated. Delete `data/demo.db` to start the demo over.

## Set it up

<details>
<summary><b>Connect it to your server</b></summary>

1. Open https://discord.com/developers/applications and create an application.
2. **Bot** page: reset the token and copy it. No privileged intents are needed.
3. **OAuth2** page: copy the client ID and client secret. Add the redirect
   `http://localhost:8000/auth/callback`.
4. Copy `.env.example` to `.env` and fill in those values and your server's ID.
5. Invite the bot, putting your client ID in this address:
   `https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&scope=bot+applications.commands&permissions=420564048`
6. Start it: `.venv\Scripts\python -m inhouse`
7. In the channel you want, run `/setup` and choose a lobby voice channel and a general
   voice channel, plus a results channel if you want one. Use `/settings` to change a queue later. Maps, ranks and rating options
   are on the portal's **Staff** page.

If you limit who can join your lobby voice channels, let the bot's role see and connect to both.

For rank roles, pick a role per rank on the Staff page and drag the bot's own role
above them in Discord's server settings.

On a new computer, first install Python 3.12 or newer, then:
`python -m venv .venv` and `.venv\Scripts\python -m pip install -r requirements.txt`.

</details>

<details>
<summary><b>Testing alone</b></summary>

Run `/testfill` in a queue channel. Test players take the open spots, ready up, draft, and copy
your votes. They have no Discord account, so only you are moved between voice channels.
Run `/testclear` afterwards: it undoes those matches and everyone's rating changes from them.

</details>

<details>
<summary><b>Letting friends use the portal, and hosting it</b></summary>

The Discord side works for everyone as soon as the bot is running. The portal is only
on your computer until you give it a public address. Run it on an always-on machine,
put an HTTPS reverse proxy or tunnel in front of port 8000, set `PUBLIC_URL` to that
address (messages in Discord then gain portal links too), and add `<that address>/auth/callback` as a redirect in the developer portal.
Anyone can see the leaderboards, features and docs there. Everything else needs a sign-in and being a member of that server.

### Hosting it

The bot needs about 100 MB of memory, one small disk, and to run all the time as a single copy. Prices checked December 2026.

| Option | Monthly cost | Notes |
|---|---|---|
| **Fly.io, 512 MB with a 1 GB disk** | about $3.85 | Includes an https address. |
| A PC you leave on, with Tailscale Funnel | $0 plus power | Offline whenever that PC sleeps, restarts or loses internet |
| Google Cloud's free server | $0 plus its internet address | You set up and update the server yourself |

Run only one copy at a time:
two copies would both answer in Discord. The demo (`python -m inhouse --demo`) is fine, since it never connects to Discord.

- **Update it after changing the code:** `fly deploy --ha=false`. The bot is offline for a few seconds.
- **See what it's doing:** `fly logs`
- **Back up:** `fly ssh console -C "python -c \"import sqlite3; sqlite3.connect('/data/inhouse.db').backup(sqlite3.connect('/data/copy.db'))\""`,
  then `fly ssh sftp get /data/copy.db`. Fly.io also keeps five daily snapshots of the disk.
- **Stop it:** `fly scale count 0`

To set up another copy from scratch: `fly auth login`, `fly apps create NAME`, put that name in `fly.toml` in both places,
`fly volumes create data --size 1 --region iad`, send the `DISCORD_` values and `GUILD_ID` from `.env` with
`fly secrets import --stage`, add `https://NAME.fly.dev/auth/callback` as a redirect in the Discord developer portal,
`fly deploy --ha=false`, then `fly ips allocate-v4 --shared` and `fly ips allocate-v6`.

### More than one server

Turn **Public Bot** off in the developer portal to stop
anyone but you from adding it.

- `inhouse.db` is your own server, the one in `GUILD_ID`. Every other server gets its own file, `servers/SERVER_ID.db`, so one can't
  affect another. Files are kept when the bot is removed from a server, in case it comes back.
- Your server's pages are at the main address, and others are under `/s/SERVER_ID`.
- In code, `Bot` is the one connection to Discord and holds a `Server` for each. Slash commands and web routes are shared, and look up
  the current server each time (`inhouse/here.py`, and `PickServer` in `inhouse/web.py`).
- Scoreboard reading only works in your server, since you pay for each picture. Other servers' transcripts leave out pictures, to save disk.

Back up `inhouse.db` and the `servers` folder. When running on a PC they're in `data`; stop the bot before copying them.

</details>

<details>
<summary><b>Moving from NeatQueue</b></summary>

Export the leaderboard as a CSV, stop the bot, then run:

```powershell
.venv\Scripts\python -m inhouse.importer "C:\path\to\leaderboard.csv" --queue 6Mans --start 1000
```

Players are matched by Discord ID and keep their MMR, record, streaks and peak. `--start` sets
what new players begin at in every team queue, so they line up with the imported numbers.
Placement matches are turned off for that queue, so the board keeps its order.
You can import a newer export the same way until the queue has matches of its own.

A match history export can be brought in too, as long as no matches have finished here yet:

```powershell
.venv\Scripts\python -m inhouse.importer "C:\path\to\match_history.csv" --history --queue "6Mans=6Mans" --queue "4mans=4Mans"
```

Give each queue in the file a home here with `OLD=NEW`. A name that doesn't exist here is kept as an archived queue: its
matches are in the history, but it has no board. Matches keep their old numbers, times and MMR changes, and ratings end up
where the last match left them. Staff can correct imported matches like any other.

</details>

<details>
<summary><b>The bot's profile</b></summary>

Its status changes every 20 seconds between live queues and matches ("6Mans 4/6 · 1 match on"), each leader, matches played
and /help, with the website after each one.

</details>

<details>
<summary><b>Rank icons</b></summary>

Ranks are D, C, B, A, S and S+. Their pictures in `inhouse/static/ranks` were made for this bot, which uploads them once as its
own emoji, so they don't use your server's emoji slots. A rank with any other name shows a coloured diamond instead.

`/rankroles` posts buttons for people's real Rocket League MMR range, so it uses four of the game's rank icons (`diamond3`, `champion3`,
`grandchampion2` and `supersoniclegend`). Those are Psyonix's artwork.

</details>

<details>
<summary><b>Support form</b></summary>

Anyone can write to you at `/support`, and the bot sends it to you as a DM. Put your own Discord user ID in `PING_USER_ID`, or
messages have nobody to go to. Each person can send 3 an hour, and people who aren't signed in can send 10 an hour between them.

To make people who aren't signed in tick a box first, add a free Turnstile widget for your domain in Cloudflare. Then save its
keys as `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`. The box stays off unless both are set.

</details>

<details>
<summary><b>Reading replays</b></summary>

Replays are read by [rrrocket](https://github.com/nickbabcock/rrrocket). The server's image installs it by itself. To read them on your own computer, put `rrrocket.exe` in `tools/`, or its path in `RRROCKET`. Without it, everything else still works.

</details>

## How it works

<details>
<summary><b>How a match runs in Discord</b></summary>

1. Players press **Join Queue**. When it fills, everyone is pinged in a new match channel.
2. Everyone presses **Ready**. Set `ready_seconds` to 0 in `/settings` to skip this.
3. Players vote for **captains or random teams**, which closes once most agree or after 45 seconds. MMR is on unless
   most of the match presses **Disable MMR** during that vote. If someone asks but not enough have agreed, the vote
   stays open until its timer runs out. A 1v1 has no team vote, so MMR stays on. Tied teams are settled at random. With captains, two
   players chosen at random take turns picking. Use `mmr` and `teams` in `/settings` to fix either choice instead.
4. The bot waits until all players are in voice. Any voice channel in the server counts. After 10 minutes, or if
   most players vote to start, it goes ahead and moves latecomers when they connect. A 1v1 doesn't need voice: it starts right away and moves nobody.
5. The teams are **Blue Team** and **Orange Team**, and which side gets which colour is random. The bot makes a voice
   channel for each, like "Blue Team - #5" and moves the players in.
   The match channel also shows a game lobby name and password, and who makes the lobby. Turn that off with
   `lobby_details` in `/settings`.
   The join panel moves back to the bottom of its channel a few seconds after anything is posted there.
6. After the best of 3, players vote for the team that won. The first vote pings everyone and opens voting for
   5 minutes. The most votes wins, and it ends early once a majority agrees. If it's tied, or nobody has voted an
   hour after the match started, admins are pinged with buttons to settle it.
7. Everyone in the team channels goes back to the voice channel they came from (the general one if it no longer exists), the team channels
   are deleted, and the match channel follows 30 seconds later.

The result message has **Rematch** (same teams, once most players agree) and **Vote MVP**.
Discord only lets a bot move people who are already connected to a voice channel.

A best of 3 counts as one rated match, whatever the score. With MMR off, a match shows up in the history but
changes no ratings, records or streaks. A rematch keeps the same MMR choice.

Missing ready-up or pressing **Decline** counts as a dodge. The first two in a week get a
warning by DM; the third is a one-hour queue ban, and the count starts over. Change this with
`dodge_limit` and `dodge_ban_minutes` in `/settings`. Turning down a rematch doesn't count.
Players who block DMs from server members won't get the warning.

</details>

<details>
<summary><b>Corrections, MMR options, shared stats and roles</b></summary>

These are explained in the website's docs, which anyone can read. The files are in `inhouse/pages`, and the menu is `DOCS` in
`inhouse/web.py`.

</details>

<details>
<summary><b>Scoreboard screenshots</b></summary>

The bot can read a posted scoreboard with Claude and score the game once players agree. It's off until you:

1. Create an API key in the Claude Console (https://platform.claude.com) and add some credit.
2. Save it as a secret: on Fly.io, `fly secrets set ANTHROPIC_API_KEY=...`. On a PC, put it in `.env`.
3. Turn on **Message Content Intent** for the bot in Discord's developer portal, so it can see pictures posted in match
   channels. `/scoreboard` works without this.
4. Run `/outcome autoresolution setup` with an example screenshot.

It uses `claude-opus-5-6`. Set `SCOREBOARD_MODEL=claude-haiku-5-5` for a much cheaper model that may make more mistakes.
Opus 5.6 needs an API account with the normal 30-day data retention. If it declines a picture, another Claude model is tried.

</details>

<details>
<summary><b>Leaderboard</b></summary>

Click a column to sort, a stat to show or hide it, and a player to open their graph and full record.
**Past 24h** graphs each player's MMR over the last day. `/leaderboard` in Discord shows a small version.
An imported leaderboard has no graphs until its match history is imported as well.

</details>

<details>
<summary><b>Match history and transcripts</b></summary>

The portal's **Matches** page shows live and finished matches, with filters and a CSV export for signed-in people.

When a match channel closes, the bot first saves its last 500 messages and up to 20 images. Read them from the
**Transcript** button on the result, with `/transcript`, or on the portal. Anyone in the server can read them, so
don't treat a match channel as private. Matches played without their own channel have no transcript.

Discord hides what people type from bots until you allow it: in the developer portal open your app, then **Bot**, turn
on **Message Content Intent** and save. Until then transcripts show who wrote and when, plus the bot's own messages.

</details>

<details>
<summary><b>Parties</b></summary>

`/party invite` asks a friend to join you. When one of you joins a queue, everyone in the party does, and you're put
on the same team whenever the parties fit. Captains get their own party, and picking one friend brings the others. If a
captain's picks leave no room, a party can be split. In a 1v1 queue you join alone. A party holds up to 4 and ends
6 hours after it last changed or queued.

</details>

<details>
<summary><b>How ratings work</b></summary>

Modelled on Rocket League. Psyonix hasn't published its formula, so this copies the
behaviour, not the code.

| Part | Basis |
|---|---|
| Separate MMR per queue | Same as Rocket League's playlists |
| 22 ranks with four divisions, 10 placement matches | Same as Rocket League |
| Rank thresholds, with their own set for 1v1 | Community trackers; not official |
| New players start at 1000 (600 in 1v1) and move up to 30 a match, settling to 9 after about 40 | Skill plus uncertainty model; numbers are community figures or estimates |
| Beating a better team pays more | Described by Epic; the exact curve is an estimate |
| Team rating leans 25% towards the best player | Epic describes a weighted average for parties; 25% is an estimate |
| New season keeps MMR, repeats placements, bigger swings at first | Soft reset; the size is an estimate |
| Doing well in one queue can raise your start in another, never lower it | Described by Psyonix; simplified here |

Most of these can be changed per queue on the Staff page. If a result was wrong, fix it
from the match page and every later match that season is recalculated.

</details>

## Reference

<details>
<summary><b>Commands</b></summary>

| Everyone | Staff |
|---|---|
| `/join` `/leave` | `/setup` create a queue here |
| `/leaderboard` `/stats` | `/post` move or repost a join panel |
| `/portal` | `/settings` change a queue |
| `/party invite` `/party view` `/party leave` | `/lock` `/unlock` stop or allow joining |
| `/help` `/info` `/ping` `/serverstats` | `/forcestart` skip what a match is waiting for |
| `/ign` your in-game name, shown in matches | `/cancel` cancel or void a match |
| `/compare` two players | `/startfromvc` start a match with everyone in your voice channel |
| `/need` ask for more players | `/queueadd` `/queueremove` `/queueclear` |
| `/transcript` read a match channel afterwards | `/result` set, change or cancel a match |
| | `/setmmr` `/editstats` change stats |
| `/scoreboard` score a game from a screenshot | `/outcome` fix results, and set up scoreboards |
| `/mmr calculate` see what a match is worth | `/mmr` change how MMR works |
| `/rolerequirement list` | `/managestats` `/autoroles` `/ratinginname` `/rolerequirement` |
| | `/map add` `/map remove` `/map selection` |
| | `/banlist` `/logs` `/setign` |
| | `/newseason` `/endqueue` type the queue's name to confirm |
| | `/webhook` send a queue's events to a web address |
| | `/apitoken` read stats from your own programs |
| | `/staffrole` `/pingroles` choose staff roles, post ping role buttons |
| | `/rankroles` post buttons for people's Rocket League MMR range and queue pings |
| | `/verifyreminder on` `off` DM unverified members the steps to verify, every 2 weeks |
| | `/adminping` who to ping when a match has no votes or a tie |
| | `/testfill` `/testclear` play alone with test players |
| | `/sub` swap a player |
| | `/queueban` `/queueunban` |

Staff means anyone with Manage Channels, or any role added with `/staffrole`. Your own server (`GUILD_ID`) starts with the roles in
`STAFF_ROLE_ID` (IDs separated by commas, in `fly.toml` on Fly.io) until `/staffrole` is used there. If nobody chose a role with `/adminping`, the last one listed gets pinged when a match needs an admin.
Set `ping_role` and `ping_left` in `/settings` to ping a role when a queue is nearly full, at most every 15 minutes.
Use `/adminping` to choose who is pinged about unsettled matches. Until then it's the server owner.

</details>

<details>
<summary><b>Reading your data from other programs</b></summary>

`/apitoken` gives you a private token, once. Send it as `Authorization: Bearer YOUR_TOKEN`. Tokens can only read,
work while you're staff in the server, and allow 60 requests a minute. Like the portal, the API is only on the bot's
computer until it has a public address.

| Address | What you get |
|---|---|
| `/api/state` | Queues with who's in them, running matches, latest results |
| `/api/queues/1/leaderboard?season=1` | Leaderboard, with the past 24 hours |
| `/api/players` and `/api/players/ID` | Everyone, or one player's stats and MMR history |
| `/api/compare/ID/ID` | Two players' stats and record together |
| `/api/matches?queue=1&player=ID&since=TIME&until=TIME&page=0` | Match history. Times are Unix seconds |
| `/api/matches/12` and `/api/matches/12/transcript` | One match, and its transcript |

`/webhook` sends a queue's events to an https address as they happen: `JOIN_QUEUE`, `LEAVE_QUEUE`, `MATCH_STARTED`,
`TEAMS_CREATED`, `SUBSTITUTION`, `MATCH_COMPLETED`, `MATCH_CANCELLED` and `RESULT_CHANGED`. Each has the secret you were
given in its `Authorization` header. Events are sent once and not retried.

</details>

<details>
<summary><b>Tests</b></summary>

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

</details>
