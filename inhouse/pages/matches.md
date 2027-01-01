# Matches

What happens from a full queue to a result.

## The steps

1. **Ready-up.** Everyone presses **Ready**. Missing it, or pressing **Decline**, counts as a dodge, and [the next person in line takes the spot](/docs/penalties).
2. **Teams.** Players vote for captains or random teams. With captains, two players chosen at random take turns picking. Who goes first is random too.
3. **Voice.** Once everyone is in a voice channel, the bot makes one for each team and moves people in. 2Mans skips this: it starts right away, and everyone stays where they are.
4. **Play.** The match channel shows a lobby name and password, and who makes the lobby. The bot also DMs them to each player.
5. **Result.** Vote for the winner, or [post scoreboards](/docs/scoreboards) as you go.
6. **Afterwards.** Everyone goes back to the voice channel they came from, and the team channels are removed.

Staff can turn off or change most of these for each queue, so yours may skip a step.

## Voting for the winner

The first vote pings everyone and opens voting for 5 minutes. It ends early once most of the match agrees. When time runs out, the most votes wins. If it's tied, or nobody votes within an hour of the match starting, admins are pinged to settle it.

## Playing without MMR

During the team vote, press **Disable MMR**. If most of the match agrees, the match shows in the history but changes no MMR, records or streaks.

## Rematch and MVP

The result message has **Rematch**, which keeps the same teams once most players agree, and **Vote MVP**.

## Win streaks

Win 3 or more in a row and the bot says so in the results channel after each win. When someone finally beats you, it says who ended it. Nobody is pinged. Staff can turn this off for a queue with `/winstreaks`.

## Transcripts

When a match channel closes, the bot saves its last 500 messages and up to 20 images. Anyone in the server can read them with `/transcript` or on this website, so don't treat a match channel as private.
