# Changelog

> What's new is on GitHub now: [open the changelog](https://github.com/devmayer/replay-copilot/blob/main/CHANGELOG.md).

This page keeps the older updates, newest first.

## January 1, 2027: Replay Copilot

- **Wins to your next rank.** Queues, player pages and My Stats say about how many wins you are from the next rank, for each 6mans queue and each Rocket League rank we've seen. It's an estimate, and losses add to it.
- **Share your other games.** When you add a replay in Replay Copilot, pick public or unlisted. Public games are listed in Everyone's games. Games you added before stay private until you change them. You can pick the same for ranked matches the app sends, on the Live match page.
- **Compare any two players.** On Stat leaders, click one player, then another.
- **A calmer Replay Copilot.** One menu instead of three, and a much shorter Live match page.
- **Don't miss a queue.** Replay Copilot's menu shows when a 6mans queue is filling up, and when your match is found.
- **See what Replay Copilot does.** A short film, recorded from the real pages, with a **Sound on** button. It's under My stats, How this works.
- **Live stats from your match.** While you're in a match, its page has a button that opens the app's live stats.
- **Side bars.** On wide windows, Replay Copilot sits in a bar on the left and the top players in one on the right. On smaller ones, Replay Copilot is a banner across the top.
- **A Windows app that does the work for you.** It opens in its own window and can send your ranked matches here too, not only private ones. Get it from the Live match page.
- **The same look all over.** Replay Copilot has 6mans' footer and moving background now.
- **More room for the 3D replay.** Close a game's stats and they tuck into a strip on the right edge. Click it to bring them back.
- **Overtime goals stand out.** They're marked in a game's list of goals, and clicking a goal's time plays it in 3D.
- **A new front page.** If you aren't signed in, you pick 6mans or Replay Copilot and see what each one is. There's also an [FAQ](/docs/faq).
- **A cleaner menu.** Replay Copilot has its own button under the logo, and a highlight slides to the page you're on. Features moved to the bottom of the page once you're signed in.
- **Clearer ranks on player pages.** Each Rocket League and 6mans rank has its own card with a bigger icon.
- **Big replay uploads don't slow the site down.** Players take turns, and 6mans matches are always read first. A big batch of your own games can take up to an hour.
- Replay Copilot is an optional beta. Anyone signed in can look around it with example games: real matches with invented names. Everyone in the server can join, and leave at any time.
- Watch your games in 3D, and see stats, who had the ball, psychos scored, playstyle changes to try, and how close each moment was to a goal. It takes replays of any game: 6mans, ranked, casual, tournament or private. Games that aren't 6mans matches are only for you, and never change results, MMR or Stat leaders.
- It comes with an optional Windows app. The app shows a live page while you play, with the roster, possession and your boost in cards you can move around. It can also send the replays you save to the right match.
- Your 6mans rank and record show in Replay Copilot, and your profile here shows what Replay Copilot found in your 6mans games, like speed and time on the ball. Your Rocket League rank is always named separately.
- If the app is running on your PC, the Live match page opens it for you instead of offering the download. Your browser may ask first.
- The [privacy page](/docs/privacy) lists what it keeps.
- Your Rocket League rank can show next to your rank here, wherever players are listed. It's the last one seen, so it can be out of date, and not everyone has one yet.
- Every page now shares the same fonts, sizes and colors, with text that's easier to read and small animations. If your device is set to reduce motion, the animations are off.

## December 30, 2026: queues that go on for over an hour

- Queues no longer empty themselves after an hour. Players get a DM asking if they still want to play, and have 10 minutes to press **Keep My Spot**. Whoever does stays in, and the hour starts over.

## December 28, 2026: names on phones

- Messages in Discord show players' names on phones, where some used to show as long numbers.
- The weekly recap is shorter and puts the number first.
- Click anywhere on the red match banner to open that match.
- Match history says why only some matches show a score: it comes from replays.
- Matches in play are listed at the top of the Queues page, with both teams and how long they've been going.

## December 27, 2026: clearer messages and season results

- Every bot message in Discord has a new layout, with icons, the queue's size as a picture, and a bar that shows how full the queue is.
- When a new season starts, the bot posts how the last one ended: the top 3, most improved, best duo and longest win streak. The [leaderboard](/leaderboard) keeps the results of every past season.
- On match pages, the report card and the text around it line up with the teams.
- Staff can turn on a nightly backup of the bot's data.
- API tokens, webhooks and MMR decay are gone, since nobody used them.

## December 27, 2026: rank progress, alerts and rivals

- **My Stats** on the queue message shows your rank, MMR, last 5 matches and how far the next rank is. Only you see it.
- **Almost Full Alert** on the queue message sends you one DM when that queue needs 2 or fewer more players, then turns itself off.
- The **Almost Full Alert** DM is easier to follow: how many spots are taken, where to join, and why you got it.
- **Run It Back** after a match puts you straight back in the queue.
- A weekly recap every Sunday: most MMR gained, most matches, longest win streak, biggest upset and best duo.
- Player pages and the [leaderboard](/leaderboard) show a bar with every rank and how far the next one is. Your own is on each queue on the [Queues page](/).
- Player pages show rivals: who someone beats the most, loses to the most, and their closest rival. Each one opens those matches.
- The [Queues page](/) shows the best times to queue, by weekday and hour in your timezone.
- Staff can see whether teams are fair, why matches get called off and how long queues take to fill on the Activity page.

## December 25, 2026: report cards and replays

- [Match history](/matches) has a graph of every match, and anyone can see it without signing in. It shows who won each one, the busiest times, and totals for each queue. Pick a player, queue or dates to change it, or click a match to open it. Click a square under **Busiest times** to see the matches from then. Signed-out visitors don't see who played.
- Match pages show each player's sigma (σ) next to their MMR change, plus the match averages. Sigma is how unsure the bot is of someone's MMR. It's also on the leaderboard, player pages, match history totals, `/stats` and results in Discord. Hover over it for a quick explanation, or tap it on a phone. [More on sigma](/docs/mmr)
- Click the numbers on player pages and the leaderboard to see the matches behind them: wins, losses, streaks, peak MMR, best day, goals per game and more. Click a row under **Matchup analysis** for your matches with that player.
- On [match history](/matches), click **Blue wins**, **Orange wins**, **Higher MMR team won** or a queue to see only those matches.
- [Match history](/matches) lists matches for signed-out visitors too, without who played. Clicking a square or a number there used to show only the graph.
- Spacing is tidier: the Captain badge sits next to the name, ranks are never cut off, and match cards fit small phones.
- Downloading a CSV needs you to be signed in, on the leaderboard as well as in match history.
- The [Features](/features) page is new: an example match that plays itself, everything the bot does, sliders for the real MMR math, and how it's made.
- When a queue pops, everyone on the website sees a red banner with a timer for how long the match has been in play. You can close it if you're not in that match. Queues show how long the first player has been waiting.
- On match pages, the buttons for who won are blue and orange like the teams, and **Cancel match** is red.
- Pings for players or a sub link to the queue's channel.
- Pings for players or a sub are deleted 30 minutes after they're posted.
- If Discord drops for a moment while the bot updates its status, it tries again once it's back.
- The W is green and the L is red, with more space around them, under Past 24h on the [leaderboard](/leaderboard) and player pages.
- The frame graph on the [features page](/features) glides instead of jumping, and it's sharper.
- The frame counter on the [features page](/features) says what it measures: how fast your browser draws, which can be faster than the monitor you're looking at.
- A Join our Discord button for people who aren't in the server yet.
- Click anywhere on a match card in [match history](/matches) to open it. Names and the Transcript button still go to their own pages.
- Click a player on the [leaderboard](/leaderboard) and you'll see their graph, then their past 24 hours, then their stats.
- The sign-in buttons have Discord's logo and color.
- Click any match in [match history](/matches) to open it, even when you're signed out. After you sign in, you go straight to that match.
- Restarts close open tabs' live connections cleanly instead of cutting them off. Tabs reconnect by themselves.
- Open tabs refresh themselves after the website is updated, and keep your place on the page. They wait while you're in a match, using the page or filling something in.
- The MMR sliders on the [features page](/features) match real games now. They assumed everyone had played 100 matches, so the numbers came out much smaller. You can set how many matches everyone has played.
- The glow that follows your mouse on the [features page](/features) is much softer.
- Each section of the [features page](/features) has one heading instead of two that said the same thing.
- Two lines on the [features page](/features) are reworded to describe how the site is made more accurately.
- The logo glows blue and orange when you hover over it.
- The busiest hour on the [features page](/features) now says it's in your time.
- Match pages deal out a card for each player while a match is on: what they're known for, their win rate and streak, and a consistency rating. Consistency is how close their games stay to their own average score, and it needs 3 games with replays.
- Buttons and match messages in Discord are easier to read. **Captains** has a 👑 and **Random teams** has a 🎲, Join is green, **Cancel match** sits on its own row, and results say which team won in that team's color.
- The code size on the [features page](/features) is now the same for everyone. It used to change with your browser.
- Small animations show what changed: players slide into their spots, leaderboard rows glide to their new place, votes and ready lights react, and MMR counts to its new value when a match ends. Turn on **reduce motion** on your device to switch them off.
- Match details slide open and closed instead of popping in.
- Only staff can use `/apitoken` and webhooks now, or see the docs about them.
- Click a point on an MMR graph to see that match right there: who played, everyone's MMR change and sigma, and their goals and saves if replays were added.
- Dropdowns, date boxes and text boxes are all the same height and line up.
- Stat names say what they mean: **Scoreboards** is now **Games with stats**, **Avg swing** is **Avg MMR change**, and **Peak streak** is **Best win streak**.
- Tabs you leave open switch to the newest version of the website by themselves when you click to another page.
- The website loads faster, most of all when you come back to it.
- The bot's status shows how many matches were played in the past 24 hours, next to the total.
- The website no longer has **Add to Discord** buttons.
- The Servers page and the public server list are gone, along with `/directory` and `/hideserver`.
- The rank table says which MMR is for 6Mans and which is for 2Mans (1v1).
- Text is easier to read on every page: small text is bigger, gray text is brighter, and menus, buttons, labels and numbers use one clear font.
- Past 24h on player pages shows your MMR change with wins and losses instead of a tiny graph.
- Leaderboard text is easier to read: bigger, brighter column headers, filter buttons and numbers. MMR fits on phone screens without scrolling sideways.
- The docs say 2Mans instead of 1v1.
- The match graph says when a win rate covers all queues, and names the queue when it covers just one.
- Matches from before the reset are no longer listed in match history or on player pages, or counted in the graphs.
- The Activity page shows the number of matches on each bar, and **Matches per day** skips the empty days before the first match.
- Match history filters apply as soon as you pick one, so the **Show matches** button is gone. Live updates no longer clear what you picked.
- Leaderboards have pages, so you can see every player, here and with `/leaderboard`. It used to stop at 15 in Discord.
- Fixed: long names were cut short on the website.
- Points, goals, assists, saves and shots are off the leaderboard, because only some matches have replays. They're still on report cards and player pages.
- Win streak posts now say they're about a win streak, both when one is going and when it ends.
- The bot's status shows the new number of matches played as soon as one ends, and a busy queue no longer keeps that line from showing.
- Match history shows each team, and who won, in blue or orange.
- Adding a replay from the wrong match now says so, instead of asking you to fix your in-game name.
- When a match ends, the bot reminds its players that they can add replays for a report card.
- The bot calls out win streaks of 3 or more in the results channel, and posts again when someone ends one. Staff can turn it off for a queue.
- Captains are now chosen at random, and so is who picks first. Before, they were the two highest rated players.
- One match can now move your MMR by 30 at most. Matches this bot had already scored were worked out again with the limit. Ones from the old bot weren't changed.
- The bot keeps a log of what it did and when, including crashes. Staff of its home server can read it from the Staff page.
- On the website, clicking one of the latest results opens match history at that match.
- Fixed: the website could say you were signed out for a few seconds after the bot restarted. It now waits and loads the page.
- Captains now take turns picking. Before, the second captain got two picks in a row.
- Report cards have a new look: teams side by side, a line showing who had more of each stat, the MVP, and everyone's points game by game.
- If everyone in the server can see the lobby voice channel, they can see match voice channels too. Only the match's players and staff can join those.
- `/verifyreminder` DMs members who haven't verified the steps to do it, every 2 weeks until they have.
- When captains pick teams, the match channel names both captains and who picks first.
- Fixed: a series' last replay could be refused if the games were added out of order.
- Queue messages have a **Ping for Players** button. Anyone in the queue can use it, once every 15 minutes per queue.
- Adding replays after a match posts its report card in the results channel.
- The **Add replays** window keeps working if the bot restarts while it's open.
- Dodged by accident? Press **Join Queue** while the match looks for a sub to take your spot back and cancel the dodge.
- The bot waits a minute before pinging for a sub, and staff can choose the channel it pings in.
- `/rankroles` now uses buttons, and offers queue pings too.
- 1v1 matches no longer need voice. They start right after ready-up, and nobody is moved.
- The bot DMs each player the lobby name and password when their match starts.
- Queue messages, match messages and DMs show how much time is left.
- Finished matches get a [report card](/docs/report-cards): one picture with every game's score and everyone's stats.
- Add replays with the **Add replays** button, `/replay`, or on the match's page. They score games as you play, or fill in the stats for a week after.
- `/reportcard` shows a match's card again.
- Staff can undo a finished match with the **Revert** button on its result, and bring it back with **Restore result**.

## December 25, 2026: letter ranks

- Ranks are now D, C, B, A, S and S+, so nobody mixes them up with Rocket League ranks. MMR and records didn't change.
- Servers that set their own ranks keep them.
- The bot's icon is next to the title on this website.

## December 25, 2026: any server

- The bot now works in any Discord server.
- Every server has its own queues, leaderboards, MMR, staff and pages on this website.
- A new Servers page shows the ones you're in, and lists servers that want new players.
- Admins choose staff roles with `/staffrole` and post ping role buttons with `/pingroles`.
- `/setup` can set a ping role, and says if the bot is missing a permission.
- Links at the bottom of every page, and a new [Privacy](/docs/privacy) page.
- Removed `/buildserver`. Channels it made are still there.

## December 25, 2026: corrections, scoreboards and docs

- Post a scoreboard screenshot to score a game, once staff turn it on. It saves goals, assists, saves and shots too.
- Player pages show best and worst teammates, easiest and toughest opponents, clutch factor, best time of day and best session.
- Staff can fix any finished match, or swap in who really played, and see what changes first.
- Staff can edit stats in bulk, or in a spreadsheet.
- New MMR options: fixed amounts, variance and decay. There's a [calculator](/calculator) as well.
- Queues can share a leaderboard, and stats can be copied, moved or merged.
- Automatic roles, MMR in nicknames, and queues limited to certain roles.
- Players from the old bot now show their Discord pictures.
- When someone dodges, the next person in line takes their spot, and the match is pinged. If nobody's waiting, the bot pings the queue's notification role and holds the match for 5 minutes.
- The leaderboard fills wide screens. Its 24-hour graph shows every match, with details when you hover over a point.
- The website is now called 6Mans, at [6mans.com](https://6mans.com). Old links still work.
- The bot is now called 6Mans too. Its status rotates between live queues, the leaders and this website.
- The bot has a new profile picture.
- Added [docs](/guide) for every feature.

## December 25, 2026: open to everyone

- The leaderboards are now on the front page, with no sign-in needed.
- Match history from the old bot is here, back to December 20.
- Added a [features page](/features) and an animated background.
- Added this changelog and a [guide to how it works](/guide).
- The bot and website now run online around the clock.
- The bot has a new icon and banner, and its status shows who's queueing.

## December 25, 2026: matches and stats

- Teams are now **Blue Team** and **Orange Team**, with random sides and the match number.
- MMR is on unless most of the match votes to disable it.
- Every match channel is saved as a transcript.
- Added match history with filters, and detailed player stats.
- Added parties, `/compare`, `/need`, `/ign` and more commands.
- Added Rocket League rank icons, and rank roles you pick with a reaction.
- The queue message always stays at the bottom of its channel.

## December 25, 2026: voting and leaderboards

- Players vote for captains or random teams, and for the team that won.
- The leaderboard graphs each player's past 24 hours.
- Ratings from the old bot were brought over.

## December 25, 2026: first version

- 6Mans, 4Mans and 2Mans queues, with a match channel for each game.
- Players are moved into team voice channels, then back again afterwards.
- Best of 3, 5 or 7, with Rocket League style MMR and ranks.
- Dodging a third time in a week is a one-hour queue ban, with DM warnings first.
