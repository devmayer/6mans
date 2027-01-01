"""Staff commands for fixing results and stats, MMR settings, automatic roles, shared stats and scoreboards."""
import json
from functools import partial
import logging

import discord
from discord import app_commands

from . import nudge
from .backup import next_backup
from .extras import next_recap
from .medals import ping_roles, pings_for, staff_powers
from .corrections import ACTIONS, STATS
from .engine import ACTIVE, TEAMS, QueueError
from .looks import ACT, icon
from .autoroles import KINDS
from .here import HERE
from .ladders import BLENDS

log = logging.getLogger("inhouse.staff")
RED, GREY = 0xFF0000, 0x6B7280
NO_PINGS = discord.AllowedMentions.none()
SHOWN = 15  # players listed in a preview


class Ask(discord.ui.View):
    """Confirm or Cancel, for the person who ran the command. Nothing is saved until they confirm."""

    def __init__(self, bot, interaction, embed, act):
        super().__init__(timeout=120)
        self.bot, self.asked, self.embed, self.act = bot, interaction, embed, act
        self.server = HERE.get()

    async def interaction_check(self, interaction):
        HERE.set(self.server)  # a click is new work, so it has to be told its server again
        return interaction.user.id == self.asked.user.id

    async def close(self, text, color=GREY):
        self.stop()
        self.embed.color, self.embed.description = color, (self.embed.description or "")[:3500] + f"\n\n**{text}**"

    @discord.ui.button(label="Confirm", emoji="✅", style=discord.ButtonStyle.success)
    async def confirm(self, interaction, _):
        if not self.bot.is_staff(interaction.user):
            return await interaction.response.send_message("Only staff can do that.", ephemeral=True)
        try:
            text = self.act()
        except QueueError as error:
            await self.close(f"Nothing changed. {error}")
        else:
            await self.close(text, RED)
        await interaction.response.edit_message(embed=self.embed, view=None)

    @discord.ui.button(label="Cancel", emoji="✖️", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, _):
        await self.close("Cancelled. Nothing changed.")
        await interaction.response.edit_message(embed=self.embed, view=None)

    async def on_timeout(self):
        await self.close("Timed out. Nothing changed.")
        try:
            await self.asked.edit_original_response(embed=self.embed, view=None)
        except discord.HTTPException:
            pass


def change_list(named, p):
    """A preview as text: who changes, from what to what."""
    record = lambda r: "-".join(map(str, r if r[2] else r[:2]))
    lines = [f"{named(x)} {x['mmr'][0]} → **{x['mmr'][1]}** ({x['mmr'][1] - x['mmr'][0]:+d})"
             + (f" · {record(x['record'][0])} → {record(x['record'][1])}" if x["record"][0] != x["record"][1] else "")
             for x in p["players"][:SHOWN]]
    if len(p["players"]) > SHOWN:
        lines.append(f"…and {len(p['players']) - SHOWN} more")
    if not lines:
        return "Nobody's MMR or record changes."
    n = p["matches"]
    return "\n".join(lines) + (f"\n\nThis recalculates {n} match{'' if n == 1 else 'es'}." if n else "")


def add_staff_commands(tree, bot, e, named, esc, queue_names, pick_queue, duration):
    staff = app_commands.check(lambda i: bot.is_staff(i.user))
    Choice, Range = app_commands.Choice, app_commands.Range

    def group(name, about, parent=None):
        made = app_commands.Group(name=name, description=about, parent=parent)
        if not parent:
            tree.add_command(made)
        return made

    async def say(interaction, text=None, embed=None):
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send(text, ephemeral=True, allowed_mentions=NO_PINGS, **({"embed": embed} if embed else {}))

    async def ask(interaction, title, text, act):
        embed = discord.Embed(title=title, description=text[:3900], color=ACT)
        view = Ask(bot, interaction, embed, act)
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send(embed=embed, view=view, ephemeral=True, allowed_mentions=NO_PINGS)

    changes = partial(change_list, named)

    # ---------- results ----------
    def which(interaction, match):
        """The match given, or the one whose channel this is."""
        m = e.match(match) if match is not None else e.match_here(interaction.channel_id)
        if not m:
            raise QueueError("Give the match number, or use this in the match's channel.")
        return m

    async def set_result(interaction, match, winner):
        """Running matches change at once. Finished ones show what would change first."""
        bot.remember(interaction.user)
        m, uid = which(interaction, match), interaction.user.id
        mid = m["id"]
        if winner is None and m["phase"] == "cancelled":
            raise QueueError("That match is already cancelled.")
        act = lambda: e.set_result(mid, winner, uid)
        if m["phase"] in ACTIVE:
            act()
            return await say(interaction, f"Match #{mid} {'cancelled' if winner is None else 'updated'}.")
        outcome = "cancelled" if winner is None else "a tie" if winner == -1 else f"{TEAMS[winner]} won"
        preview = e.preview(act)

        def save():
            act()
            return "Saved."
        await ask(interaction, f"Change match #{mid} to: {outcome}?", changes(preview), save)

    outcome = group("outcome", "Fix match results")
    here = "Match number. Leave out inside the match's channel"

    @outcome.command(name="selectwinner", description="Staff: set or change which team won a match")
    @staff
    @app_commands.describe(match=here)
    @app_commands.choices(winner=[Choice(name=t, value=i) for i, t in enumerate(TEAMS)])
    async def selectwinner(interaction: discord.Interaction, winner: int, match: int | None = None):
        await set_result(interaction, match, winner)

    @outcome.command(name="tie", description="Staff: make a match a tie")
    @staff
    @app_commands.describe(match=here)
    async def tie(interaction: discord.Interaction, match: int | None = None):
        await set_result(interaction, match, -1)

    @outcome.command(name="cancel", description="Staff: cancel a match, or void a finished one")
    @staff
    @app_commands.describe(match=here)
    async def outcome_cancel(interaction: discord.Interaction, match: int | None = None):
        await set_result(interaction, match, None)

    @outcome.command(name="replaceplayer", description="Staff: give a finished match's result to who really played")
    @staff
    @app_commands.describe(match="Match number", old="Who's listed in the match", new="Who really played")
    async def replaceplayer(interaction: discord.Interaction, match: int, old: discord.User, new: discord.Member):
        if new.bot:
            raise QueueError("Bots can't play.")
        bot.remember(interaction.user)
        bot.remember(new)
        act = lambda: e.replace_player(match, old.id, new.id, interaction.user.id)
        preview = e.preview(act)

        def save():
            act()
            return "Saved."
        await ask(interaction, f"Replace a player in match #{match}?", f"{esc(old.display_name)} → {esc(new.display_name)}\n\n{changes(preview)}", save)

    @outcome.command(name="undogame", description="Staff: take back the last game counted from a scoreboard")
    @staff
    @app_commands.describe(match=here)
    async def undogame(interaction: discord.Interaction, match: int | None = None):
        bot.remember(interaction.user)
        m = which(interaction, match)
        e.undo_game(m["id"], interaction.user.id)
        await say(interaction, f"Took back the last game of match #{m['id']}.")

    # ---------- scoreboards ----------
    auto = group("autoresolution", "Score games from scoreboard screenshots", outcome)

    def tune(interaction, queue, **config):
        bot.remember(interaction.user)
        q = pick_queue(interaction, queue)
        e.update_queue(q["id"], interaction.user.id, config=config)
        return esc(q["name"])

    def need_key():
        if not bot.reader.ready:
            raise QueueError("Reading scoreboards needs a Claude API key first. The bot's owner adds it as the "
                             "ANTHROPIC_API_KEY secret. The docs explain how.")

    @auto.command(name="setup", description="Staff: test an example scoreboard, then turn screenshots on")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(example="A screenshot of a finished game's scoreboard")
    async def auto_setup(interaction: discord.Interaction, example: discord.Attachment, queue: int | None = None):
        need_key()
        bot.remember(interaction.user)
        q = pick_queue(interaction, queue)
        await interaction.response.defer(ephemeral=True, thinking=True)
        reading = await bot.reader.read(await bot.reader.fetch(example), [], json.loads(q["config"])["scoreboard_hint"])
        won = "I couldn't tell who won." if reading["winner"] is None else f"{TEAMS[reading['winner']]} won."
        from .scoreboard import table

        def save():
            tune(interaction, q["id"], scoreboards=True)
            return f"Scoreboards are on for {esc(q['name'])}. Players can post one in the match channel after each game."
        await ask(interaction, "Did I read this right?", f"{won}\n```\n{table(reading).replace('?', ' ')}\n```\nIf something is off, cancel "
                  "and explain it with `/outcome autoresolution guidance`, then try again.", save)

    @auto.command(name="guidance", description="Staff: explain anything unusual about your scoreboards")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def auto_guidance(interaction: discord.Interaction, text: Range[str, 1, 1500], queue: int | None = None):
        await say(interaction, f"Saved for {tune(interaction, queue, scoreboard_hint=text)}.")

    @auto.command(name="clearguidance", description="Staff: remove those notes")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def auto_clear(interaction: discord.Interaction, queue: int | None = None):
        await say(interaction, f"Notes removed for {tune(interaction, queue, scoreboard_hint='')}.")

    @auto.command(name="toggle", description="Staff: turn scoreboard screenshots on or off")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def auto_toggle(interaction: discord.Interaction, on: bool, queue: int | None = None):
        if on:
            need_key()
        await say(interaction, f"Scoreboard screenshots are {'on' if on else 'off'} for {tune(interaction, queue, scoreboards=on)}.")

    @auto.command(name="replays", description="Staff: let players add replays, which fill in the report card")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def auto_replays(interaction: discord.Interaction, on: bool, queue: int | None = None):
        await say(interaction, f"Replays are {'on' if on else 'off'} for {tune(interaction, queue, replays=on)}.")

    @auto.command(name="votes", description="Staff: how many players must agree with a scoreboard. 0 means most of the match")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def auto_votes(interaction: discord.Interaction, votes: Range[int, 0, 16], queue: int | None = None):
        name = tune(interaction, queue, scoreboard_votes=votes)
        await say(interaction, f"{name}: {votes or 'most'} player{'s' if votes != 1 else ''} must agree.")

    @tree.command(name="scoreboard", description="Score a game in your match from a screenshot of its scoreboard")
    async def scoreboard_command(interaction: discord.Interaction, image: discord.Attachment):
        bot.remember(interaction.user)
        m = e.match_here(interaction.channel_id) or e.active_match_of(interaction.user.id)
        if not m:
            raise QueueError("Use this in your match's channel.")
        e.can_offer(m, interaction.user.id, bot.is_staff(interaction.user))
        await interaction.response.defer(thinking=True)
        await interaction.followup.send(**await bot.read_game(m["id"], interaction.user, image))

    def played(interaction, match):
        """The match someone means: the one given, the one this channel is for, or their latest."""
        if match:
            return e.match(match)
        m = e.match_here(interaction.channel_id) or e.active_match_of(interaction.user.id)
        m = m or next(iter(e.history(uid=interaction.user.id, limit=1)), None)
        if not m:
            raise QueueError("Give a match number.")
        return m

    @tree.command(name="replay", description="Add replays of your match, to score it and save everyone's stats")
    @app_commands.describe(match="Match number. Leave out for your latest")
    async def replay_command(interaction: discord.Interaction, match: int | None = None):
        bot.remember(interaction.user)
        await interaction.response.send_modal(bot.replay_form(played(interaction, match)["id"], interaction.user))

    @tree.command(name="winstreaks", description="Staff: post win streaks of 3 or more with the results, or stop")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def winstreaks(interaction: discord.Interaction, on: bool, queue: int | None = None):
        await say(interaction, f"Win streak posts are {'on' if on else 'off'} for {tune(interaction, queue, streaks=on)}.")

    @tree.command(name="reportcard", description="Show a finished match's report card")
    @app_commands.describe(match="Match number. Leave out for your latest")
    async def report_card_command(interaction: discord.Interaction, match: int | None = None):
        bot.remember(interaction.user)
        m = e.match_view(played(interaction, match) if match else next(
            (x for x in e.history(uid=interaction.user.id, limit=20) if e.match_view(x)["card"]), None) or played(interaction, None))
        if not m["card"]:
            raise QueueError(f"Match #{m['id']} has no stats yet. Add its replays with /replay.")
        await interaction.response.defer(thinking=True)
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Button(label="Revert", emoji="↩️", custom_id=f"iq:revert:{m['id']}"))
        await interaction.followup.send(file=await bot.report_card(m), view=view)

    # ---------- stats ----------
    @tree.command(name="editstats", description="Staff: change a player's stats, or everyone's")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.choices(stat=[Choice(name=v, value=k) for k, v in STATS.items()],
                          action=[Choice(name=a.capitalize(), value=a) for a in ACTIONS])
    @app_commands.describe(amount="Not needed for Reset", player="Leave out to change everyone on the leaderboard")
    async def editstats(interaction: discord.Interaction, stat: str, action: str, amount: float | None = None,
                        player: discord.User | None = None, queue: int | None = None):
        if amount is None and action != "reset":
            raise QueueError("Give an amount.")
        bot.remember(interaction.user)
        q = pick_queue(interaction, queue)
        if player:
            bot.remember(player)
        ids = [str(player.id)] if player else [p["id"] for p in e.leaderboard(q["id"])]
        board = e.board(q["id"])
        plan = e.plan_edits(board, ids, {stat: (action, amount or 0)})
        if not plan:
            raise QueueError("That wouldn't change anything.")
        lines = [f"**{esc(x['name'])}**: " + ", ".join(f"{STATS[k]} {x['before'][k]} → **{x['after'][k]}**"
                 for k in STATS if x["before"][k] != x["after"][k]) for x in plan[:SHOWN]]
        if len(plan) > SHOWN:
            lines.append(f"…and {len(plan) - SHOWN} more")

        def save():
            skipped = e.apply_edits(board, plan, interaction.user.id, "command")
            return "Saved." + (f" Skipped because their stats changed in the meantime: {', '.join(map(esc, skipped))[:500]}" if skipped else "")
        await ask(interaction, f"Edit {q['name']} stats for {len(plan)} player{'' if len(plan) == 1 else 's'}?", "\n".join(lines), save)

    # ---------- MMR ----------
    mmr = group("mmr", "How MMR works in a queue")

    @mmr.command(name="change", description="Staff: how much MMR an even win is worth")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(amount="What a settled player gets for beating an equal team",
                           static="On: everyone wins or loses exactly this much, whoever they face")
    async def mmr_change(interaction: discord.Interaction, amount: Range[int, 1, 200], static: bool | None = None,
                         queue: int | None = None):
        extra = {} if static is None else {"mmr_static": static}
        name = tune(interaction, queue, mmr_change=amount, **extra)
        fixed = json.loads(pick_queue(interaction, queue)["config"])["mmr_static"]
        await say(interaction, f"{name}: " + (f"every win is +{amount} and every loss is -{amount}." if fixed
                                              else f"an even match is worth about {amount}, and new players move faster."))

    @mmr.command(name="variance", description="Staff: how much an MMR gap matters. 0 works it out like Rocket League")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(value="Lower means favourites gain less and upsets pay more. 1600 is gentle, 400 is strong")
    async def mmr_variance(interaction: discord.Interaction, value: Range[int, 0, 100000], queue: int | None = None):
        name = tune(interaction, queue, mmr_variance=value)
        await say(interaction, f"{name}: variance is {value or 'automatic'}. Try it with `/mmr calculate`.")

    @mmr.command(name="start", description="Staff: the MMR new players start with")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def mmr_start(interaction: discord.Interaction, value: Range[int, -100000, 100000], queue: int | None = None):
        await say(interaction, f"{tune(interaction, queue, start_mmr=value)}: new players start at {value}. Nobody else changes.")

    @mmr.command(name="minimum", description="Staff: the lowest MMR a loss can take someone to")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def mmr_minimum(interaction: discord.Interaction, value: Range[int, -100000, 100000], queue: int | None = None):
        await say(interaction, f"{tune(interaction, queue, mmr_floor=value)}: losses stop at {value}.")

    @mmr.command(name="calculate", description="Work out what a match would do to everyone's MMR")
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(blue="Blue Team's MMRs, separated by commas", orange="Orange Team's MMRs, separated by commas")
    async def mmr_calculate(interaction: discord.Interaction, blue: str, orange: str, queue: int | None = None):
        q = pick_queue(interaction, queue)
        r = e.calculate(q["id"], blue, orange)
        embed = discord.Embed(title=f"{icon('chart')} {q['name']}: what a match is worth", color=RED,
                              description="For settled players. New ones move further.")
        for name, sides in r["outcomes"]:
            embed.add_field(name=name, value="\n".join(
                f"{TEAMS[t].split()[0]}: " + ", ".join(f"{was} **{d:+d}**" for was, d in side) for t, side in enumerate(sides)), inline=False)
        await say(interaction, embed=embed)

    @tree.command(name="ratinginname", description="Staff: show everyone's MMR or rank in their nickname")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(on="Off puts everyone's old name back", format="{mmr} and {rank} are filled in. Like [{mmr}]",
                           position="Where it goes", queue="Which queue's MMR to show")
    @app_commands.choices(position=[Choice(name="After the name", value="after"), Choice(name="Before the name", value="before")])
    async def ratinginname(interaction: discord.Interaction, on: bool, format: str = "[{mmr}]", position: str = "after",
                           queue: int | None = None):
        bot.remember(interaction.user)
        if on and not bot.guild.me.guild_permissions.manage_nicknames:
            raise QueueError("I need the Manage Nicknames permission first: Server Settings > Roles > my role.")
        e.set_name_format(pick_queue(interaction, queue)["id"] if on else None, format, position == "before", interaction.user.id)
        await say(interaction, "Updating names. It can take a few minutes. Discord doesn't let bots rename the server's owner "
                  "or anyone ranked above them." if on else "Putting everyone's name back. It can take a few minutes.")

    # ---------- roles ----------
    def usable(interaction, role, gives):
        """Keep staff from handing out a role they couldn't give themselves."""
        if role.is_default() or role.managed:
            raise QueueError("Choose a normal role.")
        if not gives:
            return
        if role >= bot.guild.me.top_role or not bot.guild.me.guild_permissions.manage_roles:
            raise QueueError("I can't hand out that role. I need Manage Roles, and my role has to be above it in Server Settings > Roles.")
        if staff_powers(bot.guild, role):
            raise QueueError("That role has staff permissions, so I won't hand it out automatically.")
        if interaction.user.id != bot.guild.owner_id and role >= interaction.user.top_role:
            raise QueueError("That role is above yours, so you can't set it up.")

    roles = group("autoroles", "Roles the bot gives and takes away by itself")

    async def add_role(interaction, kind, role, queue, first=0, last=0):
        usable(interaction, role, True)
        bot.remember(interaction.user)
        e.add_auto_role(kind, role.id, queue, first, last, role.name, interaction.user.id)
        await say(interaction, f"{role.mention} now goes to players {KINDS[kind]}. The bot also takes it away again, so don't "
                  "give it out by hand.")

    @roles.command(name="inqueue", description="Staff: a role for players waiting in a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def role_inqueue(interaction: discord.Interaction, role: discord.Role, queue: int | None = None):
        await add_role(interaction, "inqueue", role, queue)

    @roles.command(name="ingame", description="Staff: a role for players in a match")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def role_ingame(interaction: discord.Interaction, role: discord.Role, queue: int | None = None):
        await add_role(interaction, "ingame", role, queue)

    @roles.command(name="banned", description="Staff: a role for players who are banned from queueing")
    @staff
    async def role_banned(interaction: discord.Interaction, role: discord.Role):
        await add_role(interaction, "banned", role, None)

    @roles.command(name="top", description="Staff: a role for the top of a leaderboard")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(last="The last place that gets it, like 3 for the top 3", first="The first place that gets it")
    async def role_top(interaction: discord.Interaction, role: discord.Role, last: Range[int, 1, 1000], queue: int,
                       first: Range[int, 1, 1000] = 1):
        await add_role(interaction, "top", role, queue, first, last)

    @roles.command(name="mmr", description="Staff: a role for players within an MMR range")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def role_mmr(interaction: discord.Interaction, role: discord.Role, lowest: Range[int, -100000, 100000], queue: int,
                       highest: Range[int, -100000, 100000] = 100000):
        await add_role(interaction, "mmr", role, queue, lowest, highest)

    @roles.command(name="remove", description="Staff: stop handing out a role and take it back")
    @staff
    async def role_remove(interaction: discord.Interaction, role: discord.Role):
        bot.remember(interaction.user)
        e.remove_auto_role(role.id, role.name, interaction.user.id)
        await say(interaction, f"I'll take {role.mention} back from everyone I gave it to.")

    @roles.command(name="list", description="Staff: see which roles are automatic")
    @staff
    async def role_list(interaction: discord.Interaction):
        names = {q["id"]: q["name"] for q in e.queues()}
        lines = [f"<@&{r['role_id']}>: {KINDS[r['kind']]}" + (f", {r['first']} to {r['last']}" if r["kind"] in ("top", "mmr") else "")
                 + (f" · {esc(names.get(r['queue_id'], 'deleted queue'))}" if r["queue_id"] else "") for r in e.auto_roles()]
        await say(interaction, "\n".join(lines)[:1900] or "None yet. Rank roles are set on the website's Staff page.")

    needs = group("rolerequirement", "Limit a queue to certain roles")

    def required(q):
        return json.loads(q["config"])["required_roles"]

    @needs.command(name="add", description="Staff: only let people with this role join. With several, any one is enough")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def need_add(interaction: discord.Interaction, role: discord.Role, queue: int | None = None):
        usable(interaction, role, False)
        q = pick_queue(interaction, queue)
        name = tune(interaction, q["id"], required_roles=[*required(q), role.id])
        await say(interaction, f"Joining {name} now needs {role.mention}{' or another of its roles' if required(q) else ''}.")

    @needs.command(name="remove", description="Staff: stop needing a role to join")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def need_remove(interaction: discord.Interaction, role: discord.Role, queue: int | None = None):
        q = pick_queue(interaction, queue)
        if str(role.id) not in required(q):
            raise QueueError("That queue doesn't need that role.")
        name = tune(interaction, q["id"], required_roles=[r for r in required(q) if r != str(role.id)])
        await say(interaction, f"{name} no longer needs {role.mention}.")

    @needs.command(name="list", description="See which roles a queue needs")
    @app_commands.autocomplete(queue=queue_names)
    async def need_list(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        await say(interaction, f"{esc(q['name'])}: " + (" or ".join(f"<@&{r}>" for r in required(q)) or "anyone can join") + ".")

    # ---------- shared stats ----------
    pools = group("managestats", "Share, move or merge leaderboards")

    async def pool_names(_, current):
        return [Choice(name=p["name"][:100], value=p["name"][:100]) for p in e.ladders() if current.lower() in p["name"].lower()][:25]

    @pools.command(name="list", description="Staff: see which stats each queue uses")
    @staff
    async def pool_list(interaction: discord.Interaction):
        lines = [f"**{esc(p['name'])}** · {p['players']} players · " + (", ".join(map(esc, p["queues"])) or "not used by a queue")
                 for p in e.ladders()]
        await say(interaction, ("Server-wide stats are on.\n" if e.get_meta("serverwide") else "") + "\n".join(lines)[:1800] or "No stats yet.")

    async def relink(interaction, queue, name):
        bot.remember(interaction.user)
        q = pick_queue(interaction, queue)
        act = lambda: e.link_stats(q["id"], name, interaction.user.id)
        found = next((p for p in e.ladders() if name and p["name"].lower() == name.strip().lower()), None)
        what = "its own stats" if not name else f"**{esc(name)}**, which has {found['players']} players" if found else \
            f"**{esc(name)}**, a new leaderboard that starts empty"

        def save():
            return f"{esc(q['name'])} now uses the {esc(act())} stats."
        await ask(interaction, f"Change which stats {q['name']} uses?", f"It would use {what}.\n\nIts current stats are kept, and you can "
                  "switch back. Nothing is combined: use `/managestats merge` for that.", save)

    @pools.command(name="link", description="Staff: make a queue use another leaderboard, or share one")
    @staff
    @app_commands.autocomplete(queue=queue_names, name=pool_names)
    @app_commands.describe(name="A queue's name or a stats name. A new name starts an empty leaderboard")
    async def pool_link(interaction: discord.Interaction, name: Range[str, 1, 50], queue: int | None = None):
        await relink(interaction, queue, name)

    @pools.command(name="unlink", description="Staff: give a queue its own leaderboard back")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def pool_unlink(interaction: discord.Interaction, queue: int | None = None):
        await relink(interaction, queue, None)

    @pools.command(name="serverwide", description="Staff: put every queue on one leaderboard. Leave the name out to turn it off")
    @staff
    @app_commands.autocomplete(name=pool_names)
    async def pool_serverwide(interaction: discord.Interaction, name: Range[str, 1, 50] | None = None):
        bot.remember(interaction.user)

        def save():
            e.serverwide_stats(name, interaction.user.id)
            return "Saved."
        await ask(interaction, "Turn on server-wide stats?" if name else "Turn off server-wide stats?",
                  f"Every queue, including new ones, would use **{esc(name)}**. Each queue's own stats are kept for later."
                  if name else "Every queue goes back to the stats it used before.", save)

    async def carry(interaction, source, target, how, blend="average"):
        bot.remember(interaction.user)
        a, b = e.find_ladder(source), e.find_ladder(target)
        plans = e.plan_transfer(a, b, how, blend)
        people = plans[0][1]
        lines = [f"**{esc(x['name'])}**: {x['before']['mmr']} → **{x['after']['mmr']}** · {x['before']['wins']}-{x['before']['losses']} → "
                 f"{x['after']['wins']}-{x['after']['losses']}" for x in people[:SHOWN]]
        if len(people) > SHOWN:
            lines.append(f"…and {len(people) - SHOWN} more")
        note = {"copy": f"Replaces these players' stats in {target}. {source} stays as it is.",
                "move": f"Replaces these players' stats in {target}, and empties {source}.",
                "merge": f"Adds {source} to {target}. {source} stays as it is."}[how]

        def save():
            e.transfer(a, b, how, blend, interaction.user.id)
            return "Done."
        await ask(interaction, f"{how.capitalize()} {source} to {target}?", "\n".join(lines) + f"\n\n{esc(note)} This can't be undone.", save)

    names = dict(source=pool_names, target=pool_names)

    @pools.command(name="copy", description="Staff: copy one leaderboard's current season over another's")
    @staff
    @app_commands.autocomplete(**names)
    async def pool_copy(interaction: discord.Interaction, source: str, target: str):
        await carry(interaction, source, target, "copy")

    @pools.command(name="move", description="Staff: move one leaderboard's current season to another")
    @staff
    @app_commands.autocomplete(**names)
    async def pool_move(interaction: discord.Interaction, source: str, target: str):
        await carry(interaction, source, target, "move")

    @pools.command(name="merge", description="Staff: add one leaderboard's current season to another's")
    @staff
    @app_commands.autocomplete(**names)
    @app_commands.choices(mmr=[Choice(name={"average": "Average", "highest": "Highest", "lowest": "Lowest", "sum": "Add together",
                                            "keep": "Keep the target's"}[b], value=b) for b in BLENDS])
    @app_commands.describe(mmr="How to combine the MMR of players who are in both")
    async def pool_merge(interaction: discord.Interaction, source: str, target: str, mmr: str = "average"):
        await carry(interaction, source, target, "merge", mmr)

    # ---------- setting up a server ----------
    def admin(command):
        return app_commands.checks.has_permissions(manage_guild=True)(command)

    crew = app_commands.Group(name="staffrole", description="Roles that can run queues",
                              default_permissions=discord.Permissions(manage_guild=True))
    tree.add_command(crew)

    @crew.command(name="add", description="Staff: let a role run queues and use staff commands")
    @admin
    async def crew_add(interaction: discord.Interaction, role: discord.Role):
        if role.is_default() or role.managed:
            raise QueueError("Choose a normal role.")
        if role.id in bot.staff_roles:
            raise QueueError("That's already a staff role.")
        bot.remember(interaction.user)
        e.set_meta("staff_roles", [*bot.staff_roles, role.id])
        e.audit(interaction.user.id, f"made {role.name} a staff role")
        await say(interaction, f"{role.mention} can now use staff commands and the website's Staff page.")

    @crew.command(name="remove", description="Staff: stop a role from running queues")
    @admin
    async def crew_remove(interaction: discord.Interaction, role: discord.Role):
        if role.id not in bot.staff_roles:
            raise QueueError("That isn't a staff role.")
        bot.remember(interaction.user)
        e.set_meta("staff_roles", [r for r in bot.staff_roles if r != role.id])
        e.audit(interaction.user.id, f"removed {role.name} from the staff roles")
        await say(interaction, f"{role.mention} is no longer a staff role. Anyone with Manage Channels still counts as staff.")

    @crew.command(name="list", description="Staff: see which roles can run queues")
    @admin
    async def crew_list(interaction: discord.Interaction):
        await say(interaction, "Staff: anyone with Manage Channels" + "".join(f", <@&{r}>" for r in bot.staff_roles) + ".")

    @tree.command(name="pingroles", description="Staff: post buttons here for people to pick up your queues' ping roles")
    @admin
    @app_commands.default_permissions(manage_guild=True)
    async def pingroles(interaction: discord.Interaction):
        found = ping_roles(bot)[:25]
        if not found:
            raise QueueError("There's no ping role to offer. Choose one with /settings ping_role. Roles that let people see a "
                             "channel don't get a button, because dropping the role would hide that channel.")
        for role in found:
            usable(interaction, role, True)
        bot.remember(interaction.user)
        view = discord.ui.View(timeout=None)
        for role in found:
            view.add_item(discord.ui.Button(label=pings_for(bot, role)[:80], emoji="🔔", custom_id=f"iq:toggle:{role.id}", style=discord.ButtonStyle.primary))
        await interaction.channel.send(view=view, embed=discord.Embed(title=f"{icon('bell')} Queue pings", color=RED, description=(
            "Click a button to be pinged when that queue needs players. Click it again to stop.")))
        e.set_meta("pingroles", sorted({*e.get_meta("pingroles", []), *(r.id for r in found)}))
        e.audit(interaction.user.id, "posted the ping role buttons")
        await say(interaction, "Posted.")

    verify = app_commands.Group(name="verifyreminder", description="DM members who haven't verified, every 2 weeks",
                                default_permissions=discord.Permissions(manage_guild=True))
    tree.add_command(verify)

    @verify.command(name="on", description="Staff: DM unverified members the steps to verify, every 2 weeks until they do")
    @admin
    @app_commands.describe(role="The role people get by verifying", channel="Where they verify",
                           steps="What to do there. Put | between steps")
    async def verify_on(interaction: discord.Interaction, role: discord.Role, channel: discord.TextChannel,
                        steps: Range[str, 1, 600] | None = None):
        if role.is_default():
            raise QueueError("Choose the role people get by verifying.")
        text = await nudge.turn_on(bot, role, channel, steps or "")
        bot.remember(interaction.user)
        e.audit(interaction.user.id, f"turned on verification reminders for members without {role.name}")
        await say(interaction, f"On. Members without {role.mention} get this DM every 2 weeks, starting a day after they join:\n\n{text}")

    @verify.command(name="off", description="Staff: stop reminding members to verify")
    @admin
    async def verify_off(interaction: discord.Interaction):
        if not e.get_meta("verify"):
            raise QueueError("Verification reminders are already off.")
        bot.remember(interaction.user)
        e.set_meta("verify", None)
        e.audit(interaction.user.id, "turned off verification reminders")
        await say(interaction, "Off. Nobody else will be reminded.")

    recap = app_commands.Group(name="recap", description="Post the week's highlights every Sunday",
                               default_permissions=discord.Permissions(manage_guild=True))
    tree.add_command(recap)

    @recap.command(name="on", description="Staff: post a weekly recap in a channel every Sunday at 6 PM Eastern")
    @admin
    @app_commands.describe(channel="Where to post it")
    async def recap_on(interaction: discord.Interaction, channel: discord.TextChannel):
        when = next_recap(e.clock())
        e.set_meta("recap", {"channel": channel.id, "next": when})
        bot.remember(interaction.user)
        e.audit(interaction.user.id, f"turned on the weekly recap in #{channel.name}")
        await say(interaction, f"On. The recap goes in {channel.mention} every Sunday, next <t:{int(when)}:F>. It pings nobody.")

    @recap.command(name="off", description="Staff: stop posting the weekly recap")
    @admin
    async def recap_off(interaction: discord.Interaction):
        if not e.get_meta("recap"):
            raise QueueError("The weekly recap is already off.")
        bot.remember(interaction.user)
        e.set_meta("recap", None)
        e.audit(interaction.user.id, "turned off the weekly recap")
        await say(interaction, "Off. No more weekly recaps.")

    @recap.command(name="preview", description="Staff: see the recap of the last 7 days, just for you")
    @admin
    async def recap_preview(interaction: discord.Interaction):
        shown = bot.recap_message(e.clock())
        if not shown:
            raise QueueError("Nobody has played in the last 7 days.")
        await say(interaction, embed=shown["embed"])

    backup = app_commands.Group(name="backup", description="A copy of the bot's data every night, in a staff channel",
                                default_permissions=discord.Permissions(manage_guild=True))
    tree.add_command(backup)

    @backup.command(name="on", description="Staff: post a copy of the bot's data in a staff channel every night")
    @admin
    @app_commands.describe(channel="A channel only staff can see. The file holds everyone's data")
    async def backup_on(interaction: discord.Interaction, channel: discord.TextChannel):
        bot.check_backup_channel(channel)
        await interaction.response.defer(ephemeral=True)
        e.set_meta("backup", {"sent": [], **(e.get_meta("backup") or {}), "channel": channel.id, "next": next_backup(e.clock())})
        bot.remember(interaction.user)
        e.audit(interaction.user.id, f"turned on nightly backups in #{channel.name}")
        size = await bot.back_up()
        await say(interaction, f"On. The first one, {size / 1000:,.0f} KB, is in {channel.mention}. "
                  f"The next is <t:{int(next_backup(e.clock()))}:F>, and the last 14 are kept.")

    @backup.command(name="off", description="Staff: stop the nightly backups. Ones already posted stay")
    @admin
    async def backup_off(interaction: discord.Interaction):
        if not e.get_meta("backup"):
            raise QueueError("Nightly backups are already off.")
        bot.remember(interaction.user)
        e.set_meta("backup", None)
        e.audit(interaction.user.id, "turned off nightly backups")
        await say(interaction, "Off. No more nightly backups.")

    @backup.command(name="now", description="Staff: post a backup right now")
    @admin
    async def backup_now(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        size = await bot.back_up()
        await say(interaction, f"Done, {size / 1000:,.0f} KB.")

    return set_result
