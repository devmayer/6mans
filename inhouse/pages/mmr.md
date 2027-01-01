# MMR

How the numbers work, and what staff can change.

## The basics

Each queue has its own MMR. You gain some for a win and lose some for a loss. How much depends on two things:

- **Who you played.** Beating a better team pays more. Losing to a worse one costs more.
- **How well the bot knows you.** New players move fast, then settle after about 40 matches.

One match never moves anyone by more than 30, however big the upset.

A series counts as one match, whatever the score. The [calculator](/calculator) shows what a match would be worth, and so does `/mmr calculate`.

## Sigma

Sigma is how unsure the bot is of someone's MMR, in MMR points. Everyone starts at 167, and it drops towards 50 as they play. The higher it is, the more each match moves them.

Match pages show everyone's MMR change with their sigma (σ) from before the match, and the average of each. A high one means newer players, so expect bigger swings. Player pages, the leaderboard and `/stats` show your own.

> This copies how Rocket League's MMR behaves. Psyonix hasn't published its formula, so the exact numbers are our own.

## Starting MMR

New players begin at 1000, or 600 in 2Mans. `/mmr start` changes that for a queue. Changing it doesn't move anyone who has already played.

Doing well in one queue can raise your start in another. It never lowers it.

## MMR change

`/mmr change` sets what a settled player gets for beating an equal team. The most one match can move anyone goes up and down with it: 30 at the usual 9, 60 at 18. Turn on its `static` option to make every win and loss worth exactly that much, for everyone.

## Variance

Variance is how much the gap between two teams matters. A lower number means favourites gain less and upsets pay more.

| Variance | A team 100 MMR ahead should win |
|---|---|
| 1600 | About 54% of the time |
| 800 | About 57% |
| 400 | About 64% |

`/mmr variance` sets it. 0 is the default, where the bot works it out from how sure it is of everyone, like Rocket League. Static MMR ignores variance.

## Minimum MMR

`/mmr minimum` sets how low a loss can take someone. It's 0 unless staff change it.

## Changing someone's MMR

`/setmmr` sets one player's MMR. `/editstats` can change any stat for one player or everyone. See [fixing results and stats](/docs/corrections).

## Seasons

`/newseason` starts records over, and posts how the last season ended. Everyone keeps their MMR, but moves faster for a while so the ladder can re-sort itself.
