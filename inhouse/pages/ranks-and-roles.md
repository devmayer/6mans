# Ranks and roles

Show off your rank, and let the bot hand out roles.

## Ranks

Ranks show how you're doing in this server's matches. They're separate from your Rocket League rank.

| Rank | 6Mans MMR | 2Mans MMR (1v1) |
|---|---|---|
| S+ | 1100 and up | 700 and up |
| S | 1050 | 650 |
| A | 1025 | 625 |
| B | 970 | 570 |
| C | 900 | 500 |
| D | Below 900 | Below 500 |

Press **My Stats** on a queue message to see how far you are from the next rank. It's on player pages and the leaderboard too.

4Mans uses the same cutoffs as 6Mans.

Unless staff change it, players start at 1000 MMR, or 600 in 2Mans (1v1), which is a B. If the queue has placement matches, your rank shows after those.

Staff can rename ranks, change the cutoffs and give each one a role on the website's Staff page.

## MMR in names

`/ratinginname` adds MMR or rank to everyone's nickname, like `Nova [1042]`. In the `format`, `{mmr}` and `{rank}` are filled in, and `position` puts it before or after the name. Turning it off puts everyone's old name back.

The bot needs the **Manage Nicknames** permission. Discord doesn't let bots rename the server's owner or anyone ranked above them.

## Automatic roles

| Command | Who gets the role |
|---|---|
| `/autoroles inqueue` | Players waiting in a queue |
| `/autoroles ingame` | Players in a match |
| `/autoroles banned` | Players banned from queueing |
| `/autoroles top` | The top of a leaderboard, like the top 3 |
| `/autoroles mmr` | Players between two MMRs |

The bot takes a role away again when it no longer fits. `/autoroles list` shows what's set up, and `/autoroles remove` stops a role and takes it back.

The bot needs **Manage Roles**, and its own role has to sit above the ones it gives. It refuses roles with staff permissions.

## Roles people choose

`/rankroles` posts buttons for people to choose their MMR range, one at a time, and which queues can ping them. It uses your roles if they're named like the ranges (`0-1300`, `1301-1500`, `1501-1700`, `1700 and up`), and makes any that are missing. Run it again after changing a queue's ping role.

## Limiting who can join

`/rolerequirement add` makes a queue open only to people with a role. With several, any one of them is enough. In a party, everyone needs one. Staff can still add anyone with `/queueadd`.
