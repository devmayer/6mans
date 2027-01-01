"""DMs members who haven't verified, with the steps to do it, once every two weeks each until they have."""
import asyncio
import logging
from datetime import datetime

import discord

from .engine import QueueError

log = logging.getLogger("inhouse.nudge")
EVERY = 14 * 86400  # between two reminders to the same person
SETTLE = 86400  # how long someone new has before their first one
LOOK = 3600  # how often to check who is due
GAP = 15  # seconds between DMs, because Discord limits bots that open many at once
CLOSED = 50007  # Discord's code for someone who doesn't take DMs
STEPS = "Click the **Verify** button | Do what it asks, like typing the characters from a picture"


def message(guild, setup):
    steps = [f"Open <#{setup['channel']}>", *(s.strip() for s in (setup.get("steps") or STEPS).split("|") if s.strip())]
    return (f"👋 You haven't verified in **{discord.utils.escape_markdown(guild.name)}** yet. It only takes a minute, and makes sure "
            "you can see every channel and join the queues.\n\n" + "\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))
            + "\n\nI'll remind you every 2 weeks until you're verified.")


async def everyone(bot):
    """Every member, as Discord's own data."""
    found, after = [], None
    while True:
        page = await bot.client.http.get_members(bot.guild.id, 1000, after)
        found += page
        if len(page) < 1000:
            return found
        after = page[-1]["user"]["id"]


def due(members, role, sent, now):
    """IDs of members to remind now, longest wait first."""
    ids = [(sent.get(m["user"]["id"], 0), m["user"]["id"]) for m in members
           if not m["user"].get("bot") and str(role) not in m["roles"]
           and now - datetime.fromisoformat(m["joined_at"]).timestamp() >= SETTLE
           and now - sent.get(m["user"]["id"], 0) >= EVERY]
    return [uid for _, uid in sorted(ids)]


async def remind(bot):
    engine, guild = bot.engine, bot.guild
    setup = engine.get_meta("verify")
    if not setup or not guild:
        return
    if not guild.get_role(setup["role"]) or not guild.get_channel(setup["channel"]):
        return log.warning("No verification reminders in %s: the role or channel is gone.", guild.id)
    try:
        members = await everyone(bot)
    except discord.HTTPException as error:
        return log.warning("Couldn't list members for verification reminders: %s", error)
    here = {m["user"]["id"] for m in members}
    sent = {uid: at for uid, at in engine.get_meta("verify_sent", {}).items() if uid in here}
    told = closed = 0
    for uid in due(members, setup["role"], sent, engine.clock()):
        if engine.get_meta("verify") != setup:  # turned off or changed meanwhile
            break
        try:
            member = await guild.fetch_member(int(uid))
        except discord.NotFound:
            continue
        if any(r.id == setup["role"] for r in member.roles) or member.guild_permissions.administrator:
            continue
        before = sent.get(uid)
        sent[uid] = engine.clock()
        engine.set_meta("verify_sent", sent)  # first, so a restart can't send it twice
        try:
            await member.send(message(guild, setup))
            told += 1
        except discord.HTTPException as error:
            if error.code != CLOSED:  # Discord wants fewer DMs, or is having trouble: go on at the next check
                sent.pop(uid) if before is None else sent.update({uid: before})
                engine.set_meta("verify_sent", sent)
                log.warning("Verification reminders failed: %s", error)
                break
            closed += 1
        await asyncio.sleep(GAP)
    if told or closed:
        log.info("Verification reminders: %s sent, %s have DMs closed", told, closed)


async def turn_on(bot, role, channel, steps):
    try:
        await bot.client.http.get_members(bot.guild.id, 1, None)
    except discord.Forbidden:
        raise QueueError("Discord won't let me see the member list. The bot's owner has to turn on **Server Members Intent** "
                         "in the Discord Developer Portal.") from None
    setup = {"role": role.id, "channel": channel.id, "steps": steps}
    bot.engine.set_meta("verify", setup)
    bot.nudge_at = 0
    return message(bot.guild, setup)
