"""Buttons for choosing your MMR range and which queues can ping you.

Someone holds one range at a time: choosing another swaps it.
"""
import json
import logging

import discord

from .engine import QueueError
from .looks import INFO, icon

log = logging.getLogger("inhouse.medals")

# MMR range: (icon, colour for a new role, the 3v3 ranks it covers), best first
RANKS = {"1700 and up": ("supersoniclegend", "#ffffff", "GC III and SSL"),
         "1501-1700": ("grandchampion2", "#ff7a7a", "GC I to GC II"),
         "1301-1500": ("champion3", "#c79bff", "Champ III to GC I"),
         "0-1300": ("diamond3", "#8ab8ff", "Bronze to Champ II")}

POWERFUL = ("administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members", "kick_members",
            "moderate_members", "manage_messages", "manage_webhooks", "mention_everyone")


def staff_powers(guild, role):
    """Staff permissions this role would add. Ones that everyone in the server has already don't count."""
    return [p for p in POWERFUL if getattr(role.permissions, p) is True
            and getattr(guild.default_role.permissions, p) is not True]


def opens_channels(guild, role):
    """Whether losing this role would hide a channel, which makes it wrong for a button people press on and off."""
    return any(c.overwrites_for(role).view_channel is True for c in [*guild.text_channels, *guild.voice_channels])


def ping_roles(bot):
    """The queues' ping roles that people can safely pick up and drop."""
    ids = dict.fromkeys(int(r) for q in bot.engine.queues() if (r := json.loads(q["config"])["ping_role_id"]))
    return [role for r in ids if (role := bot.guild.get_role(r)) and not opens_channels(bot.guild, role)]


def pings_for(bot, role):
    """What a ping role is called on buttons: the queues that ping it."""
    return " + ".join(q["name"] for q in bot.engine.queues() if json.loads(q["config"])["ping_role_id"] == str(role.id)) or role.name


def panel(bot, state):
    emoji, pings = bot.rank_emoji, ping_roles(bot)[:5]
    text = "**Your MMR**\nClick your range. Click another to switch, or the same one to remove it.\n\n" + "\n".join(
        f"{emoji[icon]} **{name}** · {covers}" for name, (icon, _, covers) in RANKS.items())
    view = discord.ui.View(timeout=None)
    for name, (picture, *_) in RANKS.items():
        view.add_item(discord.ui.Button(label=name, emoji=emoji[picture], custom_id=f"iq:rank:{state['roles'][name]}", row=0))
    if pings:
        text += f"\n\n{icon('bell')} **Pings**\nGet pinged when a queue needs players. Click again to stop."
    for role in pings:
        view.add_item(discord.ui.Button(label=pings_for(bot, role)[:80], emoji="🔔", custom_id=f"iq:toggle:{role.id}",
                                        style=discord.ButtonStyle.primary, row=1))
    bot.engine.set_meta("pingroles", sorted({*bot.engine.get_meta("pingroles", []), *(r.id for r in pings)}))
    return {"embed": discord.Embed(title="Choose your roles", description=text, color=INFO), "view": view}


async def post(bot, channel):
    """Put the message in this channel, moving it if it was somewhere else."""
    guild, engine = bot.guild, bot.engine
    if any(icon not in bot.rank_emoji for icon, *_ in RANKS.values()):
        raise QueueError("The rank icons aren't on Discord yet. Restart the bot, then try again.")
    state = engine.get_meta("medals", {"roles": {}})
    for name, (_, color, _) in RANKS.items():
        if guild.get_role(state["roles"].get(name, 0)):
            continue
        role = next((r for r in guild.roles if r.name == name and not r.managed), None) or await guild.create_role(
            name=name, color=discord.Color.from_str(color), reason="Rank roles")
        state["roles"][name] = role.id
        engine.set_meta("medals", state)
    shown, old = panel(bot, state), guild.get_channel(state.get("channel", 0))
    if old and state.get("message"):
        message = old.get_partial_message(state["message"])
        try:
            if old.id == channel.id:
                return await message.edit(**shown)
            await message.delete()
        except discord.NotFound:
            pass
    message = await channel.send(**shown)
    state.update(channel=channel.id, message=message.id)
    engine.set_meta("medals", state)


async def refresh(bot):
    """At startup: post the message if it's still owed, or bring it up to date. One that was deleted stays gone."""
    state = bot.engine.get_meta("medals")
    channel = state and bot.guild.get_channel(state.get("channel", 0))
    if not channel:
        return
    if not state.get("message"):
        return await post(bot, channel)
    try:
        await channel.get_partial_message(state["message"]).edit(**panel(bot, state))
    except discord.NotFound:
        bot.engine.set_meta("medals", {**state, "channel": 0, "message": 0})


async def choose(bot, member, key):
    """Someone pressed an MMR range."""
    ours = list(bot.engine.get_meta("medals", {"roles": {}})["roles"].values())
    role = bot.guild.get_role(int(key)) if key.isdigit() and int(key) in ours else None
    if not role:
        return "That role isn't on offer any more."
    if staff_powers(bot.guild, role):
        return "That role has staff permissions now, so I can't hand it out."
    label = next(n for n, r in bot.engine.get_meta("medals")["roles"].items() if r == role.id)
    try:
        if any(r.id == role.id for r in member.roles):
            await member.remove_roles(role, reason="Chose to remove their MMR range")
            return f"Removed **{label}**."
        await member.add_roles(role, reason="Chose their MMR range")
        others = [r for r in member.roles if r.id in ours and r.id != role.id]
        if others:
            await member.remove_roles(*others, reason="Chose another MMR range")
    except discord.Forbidden:
        log.warning("Couldn't change %s. Move the bot's role above it in Server Settings > Roles.", role.name)
        return "I'm not allowed to change that role. Ask staff to move my role above it."
    return f"You're now in **{label}**."
