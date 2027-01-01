# Report cards and replays

After a match, everyone's stats go on one picture, with Blue on the left and Orange on the right: points, goals, assists, shots, saves and MMR for every player, how the teams compare, and each player's points game by game. The voted MVP gets a badge.

If some games have no replay, the card says so and shows who won without a series score.

It's posted with the result in Discord and shown on the match's page here. If replays are added after the match, the card gets its own post in the results channel. `/reportcard` shows it again at any time.

## Where the stats come from

A report card needs at least one game's stats. There are two ways to add them, and you can mix them:

| Way | What you do |
|---|---|
| Replays | Add the game's `.replay` file. Free, exact, and works in every server |
| [Screenshots](/docs/scoreboards) | Post a picture of the scoreboard, if staff have turned that on |

A match settled only by voting has no report card until someone adds its replays.

## Adding replays

1. Save the replay in Rocket League after each game. One player doing it is enough.
2. In Discord, press **Add replays** on the match, or use `/replay`. You can also drop the files in the match's channel, or add them on the match's page here.
3. Pick the files. They're in `Documents\My Games\Rocket League\TAGame\Demos`, newest last. You can add a whole series at once, in any order.

**During a match,** each replay scores its game, and the match finishes once a team has won enough. If the bot doesn't recognise every player, or the game ended early, it asks the players to confirm first.

**After a match,** replays fill in the stats for up to a week. They never change who won.

## FAQ

? Why wasn't my replay counted?
The bot says why. It only takes games played during the match, between the players in it, and each game once.

? It didn't recognise someone. What now?
Set their exact in-game name with `/ign`, then add the replay again. If only one player on a team is unknown, the bot works out who it is.

? A game that shouldn't count was added.
Staff can take back the last game with `/outcome undogame`. If the match is already over, that removes the stats but not the result. Use `/result` for that.

? Can it show boost or demolitions?
Not on report cards. Replay Copilot has them, along with a 3D view of each game. It's an optional beta in the bot's home server, and staff decide who can join.

? How do staff turn replays off?
`/outcome autoresolution replays`, or the queue's settings on the Staff page. They're on by default.
