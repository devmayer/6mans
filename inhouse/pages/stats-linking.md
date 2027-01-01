# Sharing stats between queues

For staff. Every queue has its own leaderboard, but they don't have to.

## Link a queue

`/managestats link` makes a queue use another leaderboard. Give it a queue's name to share that queue's stats, or a new name to start an empty leaderboard. Queues with the same stats share one MMR, record and leaderboard.

Linking doesn't combine anything. The queue's old stats are kept, and `/managestats unlink` brings them back. If you want both histories together, merge them first.

## One leaderboard for the whole server

`/managestats serverwide` puts every queue on one leaderboard, including queues you make later. Run it without a name to turn it off, and each queue goes back to what it used before.

## Copy, move or merge

| Command | What happens |
|---|---|
| `/managestats copy` | Replaces the target's stats for those players. The source stays |
| `/managestats move` | The same, then empties the source |
| `/managestats merge` | Adds the source's stats to the target's. The source stays |

When merging, you choose what happens to the MMR of players who are in both: average, highest, lowest, added together, or the target's own.

These only affect the current season. You'll see what changes first, but **they can't be undone** once you confirm.

`/managestats list` shows which stats each queue uses. All of this is on the website's Staff page as well.
