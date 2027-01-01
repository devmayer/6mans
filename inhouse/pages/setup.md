# Setting up your server

For staff. How to make queues and choose roles and pings.

## Make a queue

1. Go to the channel where people should queue.
2. Run `/setup`. Give it a name, a team size and a voice channel to meet in.

The join panel appears there and stays at the bottom of the channel. Results are posted in the same channel unless you choose another. Repeat this for each queue you want.

If the bot is missing a permission, `/setup` tells you which.

## Choose roles and pings

| What | How |
|---|---|
| Who can run queues | Anyone with **Manage Channels**, plus roles you add with `/staffrole add` |
| Who settles matches nobody voted on | `/adminping`. Until then it's the server's owner |
| Who's asked when players are needed | `/settings` with `ping_role`. Add `ping_channel` to ping somewhere other than the queue's channel, and `ping_left` to also ping when a queue is nearly full |
| Letting people pick up ping roles | `/pingroles` posts a message with a button for each one, except roles that let people see a channel |
| Reminding people to verify | `/verifyreminder on` with the role they get and the channel they verify in. Each unverified member gets a DM every 2 weeks |
| Roles for ranks, top players and more | See [Ranks and roles](/docs/ranks-and-roles) |

For any role the bot hands out, drag the bot's own role above it in **Server Settings > Roles**.

## Change a queue

Use `/settings`, or the **Staff** page on this website, which has every option. `/info` shows how a queue is set up now.

| Setting | What it changes |
|---|---|
| Team mode | Balanced, random, captains, or let players vote |
| MMR | On, off, or let players vote |
| Series | Best of 1, 3, 5 or 7 |
| Ready-up time | How long players get to press Ready. 0 skips it |

## Try it alone

`/testfill` fills the queue with test players who ready up, draft and copy your votes. `/testclear` afterwards undoes those matches and their MMR.

## Seasons

`/newseason` starts records over and keeps MMR. Old seasons stay on the leaderboard page.

When a new season starts, the bot posts how the last one ended in the results channel: the top 3, most improved, best duo and longest win streak. The leaderboard page shows the same for every past season. `/seasonpreview` shows you how it looks so far.

## Backups

`/backup on` posts a copy of the bot's data as a file every night at 5 AM Eastern, and keeps the last 14. The file holds everyone's data and match chats, so the bot only accepts a channel that nobody but staff can see.

To restore one, stop the bot, unzip the file, and put it in the data folder as `inhouse.db`.

## FAQ

? Where's my server's page?
Run `/portal`.

? Who can see my server's page?
Anyone with the link can see its leaderboards, with players' names and pictures. Matches, player pages and transcripts are only for members.
