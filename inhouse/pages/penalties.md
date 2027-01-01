# Dodges and bans

What happens when someone holds up a match.

## Dodging

Missing ready-up or pressing **Decline** counts as a dodge. The first two in a week get a warning by DM. The third is a one-hour ban from queueing, and the count starts over. Turning down a rematch doesn't count.

Staff can change the number of dodges and the length of the ban in `/settings`. People who block DMs from server members won't see the warning.

## Dodged by accident?

While the match is still looking for a sub, press **Join Queue** in the queue's channel to take your spot back. The dodge is cancelled, along with any ban it caused. You have up to 5 minutes, unless a sub gets there first, and it works once per match.

## Who takes their place

If enough people are waiting, the next person in line takes the spot and the ready timer starts again. The bot pings everyone in the match to say who dodged and who's in. Everyone who already pressed **Ready** stays ready.

If nobody is waiting, the bot holds the match for 5 minutes. Whoever dodged gets a minute to come back, then the bot pings the queue's notification role. The first person to join the queue takes the spot. If nobody does, the match is called off, and everyone who was ready goes back to the front of the queue.

Staff choose the role with `ping_role` in `/settings`, and where it's pinged with `ping_channel`. Without one, the bot still posts the message but pings nobody. A locked queue doesn't wait, since nobody could join.

After ready-up, staff can swap someone in with `/sub`.

## Banning someone

`/queueban` stops a player from queueing for as long as you choose, and `/queueunban` lifts it. `/banlist` shows who can't queue. They can still use the rest of the server.
