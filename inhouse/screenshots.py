"""Scoreboard screenshots and replays: read, shown to the players, and counted. Report cards too. Mixed into Server."""
import asyncio
import io
import json
import logging

import discord

from . import card, replay, scoreboard
from .looks import ACT, INFO, icon
from .rules import TEAMS, QueueError

log = logging.getLogger("inhouse.screenshots")
MOST_READS = 20  # per match, since each one costs a little


class Screenshots:
    def _start_screenshots(self):
        self.reader = scoreboard.Reader(
            getattr(self.settings, "claude_key", "") if self.home else "",  # the owner pays for each picture
            getattr(self.settings, "claude_model", ""))
        self.reads: dict[int, int] = {}
        self.reading: set[int] = set()

    def scoreboards_on(self, qid):
        row = self.engine._one("SELECT config FROM queues WHERE id=?", qid)
        return self.reader.ready and json.loads(row["config"])["scoreboards"]

    def replays_on(self, m):
        return bool(replay.parser()) and self.engine.wants_replays(m)

    async def _files_posted(self, message):
        """A message in a match channel. If it has replays or a picture of a scoreboard, read them."""
        m = self.engine.match_here(message.channel.id)
        if not m or m["phase"] != "live":
            return
        staff = self.is_staff(message.author)
        shots, replays = self.scoreboards_on(m["queue_id"]), self.replays_on(m)
        if not shots and not replays:
            return
        try:
            self.engine.can_offer(m, message.author.id, staff, "scoreboards" if shots else "replays")
        except QueueError:
            return  # someone who isn't playing, sharing a picture
        try:
            # Discord leaves pictures out of live messages for bots without Message Content access, so ask for it.
            message = await message.channel.fetch_message(message.id)
        except discord.HTTPException:
            return
        files = [a for a in message.attachments if a.filename.lower().endswith(".replay")]
        if files and replays:
            return await message.reply(**await self.add_replays(m["id"], message.author, files), mention_author=False)
        pictures = [a for a in message.attachments if (a.content_type or "").startswith("image/")]
        if not pictures or not shots:
            return
        try:
            reply = await self.read_game(m["id"], message.author, pictures[0])
        except QueueError as error:
            reply = {"content": str(error), "delete_after": 60}
        except Exception:
            log.exception("couldn't read a scoreboard for match %s", m["id"])
            reply = {"content": "Something went wrong reading that. Vote for the winner instead.", "delete_after": 60}
        await message.reply(**reply, mention_author=False)

    async def read_game(self, mid, user, attachment):
        """Read a picture and hold it for the players to agree on. Returns the message to show them."""
        e, staff = self.engine, self.is_staff(user)
        m = e.match(mid)
        e.can_offer(m, user.id, staff)
        if not self.reader.ready:
            raise QueueError("Reading scoreboards isn't set up yet: the bot needs a Claude API key.")
        if mid in self.reading:
            raise QueueError("I'm still reading the last one. Post them one at a time.")
        if self.reads.get(mid, 0) >= MOST_READS:
            raise QueueError(f"That's {MOST_READS} pictures for this match, which is the most I read. Vote for the winner instead.")
        self.reading.add(mid)
        try:
            data = await self.reader.fetch(attachment)
            self.reads[mid] = self.reads.get(mid, 0) + 1
            config = json.loads(e._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])
            reading = await self.reader.read(data, e.match_view(m)["players"], config["scoreboard_hint"])
        finally:
            self.reading.discard(mid)
        e.offer_game(mid, user.id, reading, staff)
        return self.game_message(mid)

    # ---------- replays ----------
    async def add_replays(self, mid, user, files):
        """Read replays, oldest game first, and count each one. Returns the message to show."""
        with replay.job():
            return await self._add_replays(mid, user, files)

    async def _add_replays(self, mid, user, files):
        e, staff = self.engine, self.is_staff(user)
        m = e.can_replay(mid, user.id, staff)
        before = m["phase"]
        players, readings, notes = e.match_view(m)["players"], [], []
        for f in files[:replay.MOST]:
            try:
                if not f.filename.lower().endswith(".replay"):
                    raise QueueError("That isn't a .replay file.")
                if f.size > replay.BIGGEST:
                    raise QueueError("That file is too big to be a replay.")
                readings.append((f.filename, await asyncio.to_thread(replay.read, await f.read(), players, self.home)))
            except QueueError as error:
                notes.append(f"{icon('cancel')} `{f.filename[:60]}`: {error}")
            except discord.HTTPException:
                notes.append(f"{icon('cancel')} `{f.filename[:60]}`: Discord wouldn't let me download it. Try again.")
        readings.sort(key=lambda r: r[1]["at"] or 0)
        counted, offer = [], None
        for i, (name, r) in enumerate(readings):
            try:
                if e.add_replay(mid, user.id, r, staff) == "ask":
                    e.offer_game(mid, user.id, r, staff)
                    offer = self.game_message(mid)
                    if i + 1 < len(readings):
                        notes.append("Post the rest again once this one is decided.")
                    break
                counted.append(r)
            except QueueError as error:
                notes.append(f"{icon('cancel')} `{name[:60]}`: {error}")
        lines = [f"{icon('check')} {TEAMS[r['winner']]} won {max(r['score'])}-{min(r['score'])}" for r in counted]
        if any(not row["id"] for r in counted for row in r["rows"]):
            lines.append("I didn't recognise everyone, so some stats are missing. `/ign` with their in-game name fixes that next time.")
        text = "\n".join(lines + notes)[:1900]
        if offer:
            return {"content": text or None, **offer}
        if counted and before == "live" and e.match(mid)["phase"] == "live":
            games = [g["winner"] for g in json.loads(e.match(mid)["data"])["games"]]
            text += f"\n**Series:** Blue {games.count(0)} - {games.count(1)} Orange"
        elif counted:
            text += f"\nThe report card for match #{mid} is in the results channel."
        return {"content": text or "There weren't any replays in that."}

    def replay_form(self, mid, user):
        """The window that asks for replay files."""
        if not replay.parser():
            raise QueueError("Reading replays isn't set up on this bot.")
        m = self.engine.can_replay(mid, user.id, self.is_staff(user))
        return ReplayForm(mid, json.loads(m["config"])["best_of"])

    async def _replays_sent(self, interaction, mid):
        """Someone submitted a ReplayForm."""
        await interaction.response.defer(thinking=True)
        try:
            files = [discord.Attachment(data=x, state=interaction._state)
                     for x in interaction.data.get("resolved", {}).get("attachments", {}).values()]
            reply = await self.add_replays(mid, interaction.user, files)
        except QueueError as error:
            reply = {"content": str(error)}
        except Exception:
            log.exception("couldn't read replays for match %s", mid)
            reply = {"content": "Something went wrong reading those. Try again."}
        await interaction.followup.send(**reply)

    # ---------- undoing a result ----------
    async def ask_revert(self, interaction, mid, back=False):
        """Staff pressed Revert or Restore: show what would change, and wait for them to confirm."""
        from .bot import named
        from .staff_commands import Ask, change_list
        e, uid = self.engine, interaction.user.id
        if not self.is_staff(interaction.user):
            raise QueueError("Only staff can revert a match.")
        act = (lambda: e.restore(mid, uid)) if back else (lambda: e.revert(mid, uid))
        preview = e.preview(act)

        def save():
            act()
            return "Result restored." if back else "Reverted. Press Restore on the result to bring it back."
        embed = discord.Embed(title=f"{'Restore' if back else 'Revert'} match #{mid}?", color=ACT,
                              description=("Its result counts again." if back else "Its result won't count any more.")
                              + "\n\n" + change_list(named, preview)[:3800])
        await interaction.response.send_message(embed=embed, view=Ask(self, interaction, embed, save), ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())

    # ---------- report cards ----------
    async def report_card(self, m):
        """The finished match's report card as a file, or None if it has no stats."""
        if not m["card"]:
            return None
        site = self.link() or ""
        picture = await asyncio.to_thread(card.draw, m, self.guild.name, site.split("://")[-1].split("/")[0])
        return discord.File(io.BytesIO(picture), f"report-card-{m['id']}.png")

    def reading_embed(self, reading, title):
        text = f"```\n{scoreboard.table(reading)}\n```"
        if any(not r["id"] for r in reading["rows"]):
            text += "\n**?** isn't matched to a player, so those stats won't be saved. `/ign` with their in-game name fixes that."
        if reading["swapped"]:
            text += "\nThe colours were the other way round in game, so I switched them to match your teams."
        return discord.Embed(title=title, description=text, color=ACT if title.endswith('?') else INFO)

    def game_message(self, mid):
        """The reading being voted on, with its buttons."""
        e = self.engine
        m = e.match(mid)
        reading, view = json.loads(m["data"])["reading"], discord.ui.View(timeout=None)
        embed = self.reading_embed(reading, f"{TEAMS[reading['winner']]} won {max(reading['score'])}-{min(reading['score'])}?"
                                   if reading["score"][0] != reading["score"][1] else f"{TEAMS[reading['winner']]} won?")
        votes, need = e.tally(mid, "scoreboard"), e.scoreboard_votes(m)
        if reading["staff"]:
            embed.set_footer(text="Posted by staff, so staff confirm it.")
            labels = "Count it", "Don't count it"
        else:
            embed.set_footer(text="Check the numbers, then vote. It counts once enough players agree.")
            labels = f"Correct ({votes.get('yes', 0)}/{need})", f"Wrong ({votes.get('no', 0)})"
        for label, choice, style in zip(labels, ("yes", "no"), (discord.ButtonStyle.success, discord.ButtonStyle.danger)):
            view.add_item(discord.ui.Button(label=label, style=style, custom_id=f"iq:game:{mid}:{reading['id']}:{choice}"))
        return {"embed": embed, "view": view}

    async def _vote_game(self, interaction, mid, offer, choice):
        e, uid = self.engine, str(interaction.user.id)
        m = e.match(mid)
        reading = json.loads(m["data"]).get("reading")
        playing = uid in [p["user_id"] for p in e.players(mid)]
        # Staff who are playing vote like everyone else, unless staff posted it.
        staff = self.is_staff(interaction.user) and (not playing or bool(reading and reading["staff"]))
        done = e.vote_game(mid, uid, offer, choice == "yes", staff)
        if done in ("voted", "removed"):
            return await interaction.response.edit_message(**self.game_message(mid))
        embed = self.reading_embed(reading, "Not counted" if done == "rejected" else f"{TEAMS[reading['winner']]} won this game")
        if done == "counted":
            games = [g["winner"] for g in json.loads(e.match(mid)["data"])["games"]]
            embed.set_footer(text=f"Series: Blue {games.count(0)} - {games.count(1)} Orange")
        else:
            embed.set_footer(text="Post another picture, or vote for the winner.")
        await interaction.response.edit_message(embed=embed, view=None)


class ReplayForm(discord.ui.Modal):
    """Asks for replay files. Server.pressed handles what's sent, so a window opened before a restart still works."""
    def __init__(self, mid, best_of):
        super().__init__(title=f"Replays for match #{mid}", timeout=900, custom_id=f"iq:sent:{mid}")
        self.files = discord.ui.FileUpload(min_values=1, max_values=min(best_of, replay.MOST))
        self.add_item(discord.ui.Label(
            text="Replay files", component=self.files,
            description=r"Look in Documents\My Games\Rocket League\TAGame\Demos"))
