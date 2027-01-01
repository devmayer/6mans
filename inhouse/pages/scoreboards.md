# Scoreboard screenshots

Post a picture of the final scoreboard and the bot scores the game for you.

## Using it

1. When a game ends, take a screenshot of the scoreboard.
2. Post it in your match's channel, or use `/scoreboard` there.
3. The bot shows what it read. Check it, then press **Correct** or **Wrong**.
4. Once enough players agree, the game counts. When a team has won enough games, the match finishes by itself.

Post one picture after every game of the series. When it's over, the stats go on a [report card](/docs/report-cards). [Replays](/docs/report-cards) do the same job, more exactly. You can still vote for the winner the usual way at any time.

## What gets saved

Points, goals, assists, saves and shots go on the report card and each player's page. The bot matches the names in the picture to Discord names and in-game names. If someone shows up as **?**, their stats for that game aren't saved. Setting `/ign` to their exact in-game name fixes that next time.

If your team played as the other colour in game, the bot notices and gives the win to the right team.

## Taking a good screenshot

- Use a real screenshot, not a photo of the screen.
- Wait for the final scoreboard, with every player and both scores showing.
- PNG, JPG and WebP all work.

> The bot reads up to 20 pictures in one match. After that, vote for the winner instead.

## Setting it up

Staff only.

1. The bot's owner adds a Claude API key to the bot as `ANTHROPIC_API_KEY`. Each picture costs them a small amount.
2. Run `/outcome autoresolution setup` with an example screenshot. Check the reading and press **Confirm** to turn it on for that queue.
3. To let the bot see pictures posted in a channel, its owner turns on **Message Content Intent** in Discord's developer portal, under **Bot**. Without it, `/scoreboard` still works.

| Command | What it does |
|---|---|
| `/outcome autoresolution guidance` | Explain anything unusual, like clan tags in names |
| `/outcome autoresolution clearguidance` | Remove those notes |
| `/outcome autoresolution votes` | How many players must agree. 0 means most of the match |
| `/outcome autoresolution toggle` | Turn screenshots on or off |
| `/outcome undogame` | Take back the last game that was counted |

When staff post a picture, only staff need to confirm it. Pictures are sent to Anthropic, which makes Claude, to be read.
