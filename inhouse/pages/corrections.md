# Fixing results and stats

For staff. Finished matches can always be corrected, and nothing is saved until you've seen what changes.

## Undo a match

Every result in Discord has a **Revert** button for staff. It takes back the match's MMR, wins and losses, after showing you what changes. The result then gets a **Restore result** button, in case it was a mistake. Reverting doesn't restart the match.

## Change a result

| Command | What it does |
|---|---|
| `/outcome selectwinner` | Set which team won |
| `/outcome tie` | Make it a tie |
| `/outcome cancel` | Void the match |

Leave out the match number inside a match's channel. You can also do this from the match's page on this website.

For a finished match, the bot first shows everyone's MMR and record, before and after. Press **Confirm** to save, or **Cancel**. In a match that's still running, the change happens right away.

## Later matches are worked out again

MMR depends on what everyone had at the time. When you fix an old match, every later match that season is recalculated in order, as if it had been right all along. People who didn't play in it can move by a point or two.

Matches brought over from the old bot can be fixed too. They keep the size of the old bot's MMR changes.

## Replace a player

If the wrong person is listed, `/outcome replaceplayer` gives the match to whoever really played. Both players' stats are corrected. For a match that's still running, use `/sub`.

## Edit stats

`/editstats` changes MMR, peak, wins, losses, ties, games, streaks or MVPs. Leave out the player to change everyone.

| Action | Example |
|---|---|
| Set | Set MMR to 1000 |
| Add or subtract | Add 50 MMR |
| Multiply | Multiply MMR by 0.9 |
| Reset | Go back to the start |

On this website, open a leaderboard and press **Edit stats**. Tick the players you want, or none for everyone.

## Edit in a spreadsheet

1. On the leaderboard, press **Edit stats**, then **Download to edit**.
2. Change the numbers in any spreadsheet app. Leave the ID and last columns alone.
3. Save it as a CSV and press **Import CSV**. You'll see every change before it's saved.

Anyone who has played since your download is skipped, so you can't undo a match by accident.

> `/logs` and the Staff page show who changed what.
