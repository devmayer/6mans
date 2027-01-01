"""What the queue message's extra buttons do, and the weekly recap post."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import discord

from . import card
from .engine import QueueError
from .insights import climb_text
from .looks import ACT, INFO, icon

log = logging.getLogger("inhouse.extras")
ALERT_LASTS = 12 * 3600
RECAP_DAY, RECAP_HOUR = 6, 18  # Sunday at 6 PM Eastern
WEEK = 7 * 86400
try:
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo("America/New_York")
except Exception:  # Windows doesn't come with time zones, and that's only used for trying it at home
    EASTERN = timezone(timedelta(hours=-5))


def next_recap(now):
    """The first Sunday at 6 PM Eastern after this moment."""
    here = datetime.fromtimestamp(now, EASTERN)
    when = (here + timedelta(days=(RECAP_DAY - here.weekday()) % 7)).replace(hour=RECAP_HOUR, minute=0, second=0, microsecond=0)
    return (when if when.timestamp() > now else when + timedelta(days=7)).timestamp()


def close_at(size):
    """An alert goes out when this many spots or fewer are left. In 1v1, that's someone waiting for an opponent."""
    return min(2, size // 2)


class Extras:
    # ---------- my stats ----------
    def stats_of(self, qid, uid):
        """What the My Stats picture shows, or None before their first match."""
        spot = next((p for p in self.engine.leaderboard(qid) if p["id"] == str(uid)), None)
        if not spot:
            return None
        q = self.engine.queue(qid)
        return {**spot, "queue": q["name"], "players": len(self.engine.leaderboard(qid)),
                "climb": self.engine.climb(qid, self.engine.mmr(qid, uid), uid) if spot["rank"] else None,
                "last": self.engine.last_results(qid, uid)}

    async def my_stats(self, interaction, qid):
        """Privately, how someone is doing in a queue."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            p = self.stats_of(qid, interaction.user.id)
            if not p:
                name = discord.utils.escape_markdown(self.engine.queue(qid)["name"])
                return await interaction.followup.send(f"You haven't finished a match in **{name}** this season yet. Your stats show up here after your first one.", ephemeral=True)
            to_go = p["placement"][1] - p["placement"][0] if p["placement"] else 0
            text = f"{to_go} more match{'' if to_go == 1 else 'es'} until you get a rank" if to_go else climb_text(p["climb"])
            view = discord.ui.View(timeout=None)
            if self.link():
                view.add_item(discord.ui.Button(label="All my stats", url=self.link(f"/player/{p['id']}"), emoji="📊"))
            site = (self.link() or "").split("://")[-1].split("/")[0]
            picture = await asyncio.to_thread(card.draw_stats, p, self.guild.name, site)
            await interaction.followup.send(f"**{text}**" if text else None, ephemeral=True, view=view,
                                            file=discord.File(picture, "my-stats.png", description=(
                                                f"{p['queue']}: {p['mmr']} MMR, number {p['position']} of {p['players']}, "
                                                f"{p['wins']} wins and {p['losses']} losses. {text}")))
        except QueueError as error:
            await interaction.followup.send(str(error), ephemeral=True)
        except Exception:
            log.exception("couldn't show someone their stats")
            await interaction.followup.send("Something went wrong. Try again.", ephemeral=True)

    # ---------- almost full alerts ----------
    def alert(self, qid, uid):
        """Turn a one-time alert for this queue on, or off if it's on already. Returns what to tell them."""
        uid, alerts = str(uid), self._alerts()
        q = self.engine.queue_view(self.engine.queue(qid))
        name, mine = discord.utils.escape_markdown(q["name"]), alerts.setdefault(str(qid), {})
        if uid in mine:
            del mine[uid]
            self.engine.set_meta("alerts", alerts)
            return f"Alert off. You won't get a DM about **{name}**."
        if uid in [p["id"] for p in q["players"]]:
            raise QueueError("You're already in this queue. You'll be pinged when a match is found.")
        left, few = q["size"] - len(q["players"]), close_at(q["size"])
        if left <= few:
            raise QueueError(f"It's almost full right now: **{left} more** needed. Press **Join Queue**.")
        mine[uid] = self.engine.clock()
        self.engine.set_meta("alerts", alerts)
        return (f"{icon('bell')} Alert on. You'll get one DM when **{name}** needs {few if few == 1 else f'{few} or fewer'} more, then it turns itself off. "
                "It also ends after 12 hours. Press the button again to cancel.")

    def _alerts(self):
        old = self.engine.clock() - ALERT_LASTS
        return {q: fresh for q, people in self.engine.get_meta("alerts", {}).items()
                if (fresh := {u: t for u, t in people.items() if t > old})}

    def alert_people(self, q):
        """A queue changed: DM whoever asked to hear when it's almost full."""
        left, here = q["size"] - len(q["players"]), {p["id"] for p in q["players"]}
        alerts = self._alerts()
        mine = alerts.get(str(q["id"]), {})
        joined = [u for u in mine if u in here]  # they came by themselves
        due = [u for u in mine if u not in here and not self.engine.active_match_of(u)] \
            if 0 < left <= close_at(q["size"]) and not q["config"]["locked"] else []
        if not joined and not due:
            return
        for u in (*joined, *due):
            del mine[u]
        self.engine.set_meta("alerts", alerts)  # first, so nobody hears twice
        if due:
            self._spawn(self._send_alerts(due, q, left))

    async def _send_alerts(self, people, q, left):
        text = (f"{icon('bell')} **The {discord.utils.escape_markdown(q['name'])} queue is almost full!**\n"
                f"{len(q['players'])} of {q['size']} spots are taken, so it needs **{left} more player{'' if left == 1 else 's'}**.\n"
                f"👉 Join here: <#{q['channel_id']}>\n\n"
                "You got this because you pressed **Almost Full Alert**. It's off now, so press it again if you want another DM next time.")
        for member in await self._lookup([{"id": u} for u in people]):
            try:
                await member.send(text)
            except discord.HTTPException as error:
                log.info("Couldn't DM %s their queue alert: %s", member, error)

    # ---------- "do you still want to queue?" ----------
    def _timer_line(self, q):
        """What the queue message says about its timer."""
        check = q["check"]
        if check and check["waiting"]:
            names = {p["id"]: discord.utils.escape_markdown(p["name"]) for p in q["players"]}
            return (f"{icon('warn')} **Still want to play?** Press **Keep My Spot** or you'll be taken out <t:{int(check['until'])}:R>.\n"
                    f"Waiting for: {', '.join(names[u] for u in check['waiting'] if u in names)}")
        return f"{icon('clock')} If nobody else joins, I'll ask who still wants to queue <t:{int(q['resets_at'])}:R>."

    async def _ask_still(self, qid):
        """DM everyone who's been waiting a while. The queue message and the website ask too, for people who don't take DMs."""
        q = self.engine.queue_view(self.engine.queue(qid))
        if not q["check"]:
            return
        ends = int(q["check"]["until"])
        where = f" in <#{q['channel_id']}>" if q["channel_id"] else ""
        text = (f"{icon('clock')} **Still want to play {discord.utils.escape_markdown(q['name'])}?**\n"
                f"You're in the queue{where} ({len(q['players'])}/{q['size']}), and nobody has joined or left in a while.\n\n"
                f"Press **Keep My Spot** to stay in. If you don't answer, you'll be taken out <t:{ends}:R>.")
        for member in await self._lookup([{"id": u} for u in q["check"]["waiting"]]):
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Button(label="Keep My Spot", emoji="✋", custom_id=f"iq:stay:{qid}:yes:{self.guild_id}", style=discord.ButtonStyle.success))
            view.add_item(discord.ui.Button(label="Leave Queue", emoji="🚪", custom_id=f"iq:stay:{qid}:no:{self.guild_id}", style=discord.ButtonStyle.danger))
            try:
                await member.send(text, view=view)
            except discord.HTTPException as error:
                log.info("Couldn't ask %s by DM if they still want to queue: %s", member, error)

    async def answer_check(self, interaction, qid, stay):
        """Someone pressed Keep My Spot, or Leave Queue in the DM."""
        uid = str(interaction.user.id)
        try:
            if stay:
                self.engine.stay(qid, uid)
                q = self.engine.queue_view(self.engine.queue(qid))
                reply = f"{icon('check')} You're still in the **{discord.utils.escape_markdown(q['name'])}** queue ({len(q['players'])}/{q['size']}). You'll be pinged when a match is found."
            else:
                self.engine.leave(qid, uid)
                reply = "You left the queue."
        except QueueError as error:
            reply = str(error)
        if interaction.guild_id is None:  # the DM is done with, so its buttons go
            await interaction.response.edit_message(content=reply, view=None)
        else:
            await interaction.response.send_message(reply, ephemeral=True, delete_after=15)

    # ---------- weekly recap ----------
    def recap_tick(self):
        """About once a minute: post the recap if it's time."""
        now = self.engine.clock()
        if now < self.recap_look:
            return
        self.recap_look = now + 60
        setup = self.engine.get_meta("recap")
        if not setup or not self.guild:
            return
        if not setup.get("next"):
            return self.engine.set_meta("recap", {**setup, "next": next_recap(now)})
        if now >= setup["next"]:
            self.engine.set_meta("recap", {**setup, "next": next_recap(now)})  # first, so a restart can't post it twice
            if now - setup["next"] < 86400:  # after a longer outage, wait for the next one
                self._spawn(self._post_recap(setup["channel"], setup["next"]))

    async def _post_recap(self, channel_id, until):
        channel, shown = self._channel(channel_id), self.recap_message(until)
        if not channel:
            return log.warning("The weekly recap's channel is gone. Staff: choose another with /recap on.")
        if not shown:
            return log.info("No weekly recap, because nobody played this week.")
        try:
            await channel.send(**shown, silent=True, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as error:
            log.warning("Couldn't post the weekly recap: %s", error)

    def recap_message(self, until):
        r = self.engine.recap(until - WEEK, until)
        if not r:
            return None
        # Names, not mentions: phones show a mention in an embed as a bare ID number unless they know the person
        name = lambda u: discord.utils.escape_markdown(self.engine.user_view(u)["name"])
        both = lambda people: " and ".join([", ".join(people[:-1]), people[-1]] if len(people) > 1 else people)
        day = lambda t: f"{datetime.fromtimestamp(t, EASTERN):%b} {datetime.fromtimestamp(t, EASTERN).day}"
        many = len(r["names"]) > 1
        place = lambda q: f" in {discord.utils.escape_markdown(r['names'][q])}" if many else ""
        each = lambda keys: both([f"{name(u)}{place(q)}" for q, u in keys])
        n = lambda count, word: f"{count} {word if count == 1 else word + ('es' if word.endswith('ch') else 's')}"
        fields = []
        if r["gained"]:
            fields.append((f"{icon('up')} Most MMR gained", f"**+{r['gained'][0]}** · {each(r['gained'][1])}"))
        fields.append((f"{icon('pad')} Most matches", f"**{r['played'][0]}{' each' if len(r['played'][1]) > 1 else ''}** · {both([name(u) for u in r['played'][1]])}"))
        if r["streak"]:
            fields.append((f"{icon('fire')} Longest win streak", f"**{r['streak'][0]} in a row** · {each(r['streak'][1])}"))
        if r["upset"]:
            u = r["upset"]
            match = f"match #{u['match']}"
            fields.append((f"{icon('bolt')} Biggest upset", f"{both([name(x) for x in u['players']])} won {f'[{match}]({self.link(chr(47) + "match/" + str(u["match"]))})' if self.link() else match}"
                                               f"{place(u['queue'])} with a **{round(100 * u['chance'])}% chance**"))
        if r["duo"]:
            d = r["duo"]
            fields.append((f"{icon('people')} Best duo", f"**Won {d['wins']} of {d['games']}** · {both([name(x) for x in d['players']])}"))
        embed = discord.Embed(title=f"{icon('trophy')} Weekly recap", color=INFO,
                              description=f"{day(until - WEEK)} to {day(until)}\n**{n(r['matches'], 'match')}** played by **{n(r['players'], 'player')}**")
        for name, value in fields:
            embed.add_field(name=name, value=value, inline=False)
        found = {"embed": embed}
        if self.link():
            found["view"] = discord.ui.View(timeout=None)
            found["view"].add_item(discord.ui.Button(label="Leaderboard", url=self.link("/leaderboard"), emoji="🏆"))
            found["view"].add_item(discord.ui.Button(label="All matches", url=self.link("/matches"), emoji="📜"))
        return found

    # ---------- season wrap-up ----------
    def season_channel(self, qid):
        q = self.engine.queue_view(self.engine.queue(qid))
        return q["config"]["results_channel_id"] or q["channel_id"]

    async def _post_season(self, which):
        """A new season started: say how the last one ended."""
        qid, season = map(int, which.split(":"))
        channel, shown = self._channel(self.season_channel(qid)), self.season_message(qid, season)
        if channel and shown:
            await channel.send(**shown, silent=True, allowed_mentions=discord.AllowedMentions.none())

    def season_message(self, qid, season):
        w = self.engine.season_wrap(qid, season)
        if not w:
            return None
        esc = discord.utils.escape_markdown
        tag = lambda p: f"**{esc(p['name'])}**"  # not a mention, see recap_message
        each = lambda people: ", ".join(map(tag, people))
        many = lambda n, word: f"**{n}** {word}{'' if n == 1 else 'es' if word.endswith('ch') else 's'}"
        q = self.engine.queue(qid)
        over = q["season"] > season
        embed = discord.Embed(title=f"{icon('trophy')} {esc(q['name'])} · Season {season} {'final results' if over else 'so far'}", color=ACT,
                              description=f"{many(w['matches'], 'match')} played by {many(w['players'], 'player')}")
        if w["top"]:
            embed.add_field(name="Top 3", inline=False, value="\n".join(
                f"{medal} {tag(p)} {p['mmr']} MMR · {p['wins']}-{p['losses']}" for medal, p in zip("🥇🥈🥉", w["top"])))
            if w["top"][0]["avatar"]:
                embed.set_thumbnail(url=w["top"][0]["avatar"])
        if w["gained"]:
            embed.add_field(name=f"{icon('up')} Most improved", value=f"{each(w['gained'][1])}\n**+{w['gained'][0]} MMR**")
        if w["duo"]:
            embed.add_field(name=f"{icon('people')} Best duo", value=f"{' and '.join(map(tag, w['duo']['players']))}\n"
                                                                     f"won **{w['duo']['wins']} of {w['duo']['games']}** together")
        if w["streak"]:
            embed.add_field(name=f"{icon('fire')} Longest win streak", value=f"{each(w['streak'][1])}\n**{w['streak'][0]} in a row**")
        if over:
            embed.add_field(name=f"Season {q['season']} has started", inline=False,
                            value="Everyone keeps their MMR, and wins and losses start over. MMR moves faster at first.")
        found = {"embed": embed}
        if self.link():
            found["view"] = discord.ui.View(timeout=None)
            found["view"].add_item(discord.ui.Button(label="Leaderboard", url=self.link(f"/leaderboard/{qid}"), emoji="🏆"))
        return found
