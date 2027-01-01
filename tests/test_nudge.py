"""Reminders for members who haven't verified."""
import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from inhouse import nudge
from inhouse.engine import Engine, QueueError
from tests.test_bot import make_bot, response, world  # noqa: F401

DAY, NOW = 86400, 1_800_000_000


class Clock:
    now = NOW

    def __call__(self):
        return self.now


def setting(world, monkeypatch, people):
    """people: {id: (roles, days since joining)}"""
    monkeypatch.setattr("inhouse.nudge.asyncio.sleep", AsyncMock())
    clock = Clock()
    e, bot = make_bot(world, max(people), Engine(clock=clock))
    world.id = 1
    world.roles[77] = SimpleNamespace(id=77, name="Verified", mention="<@&77>", is_default=lambda: False)
    world.get_role = world.roles.get
    world.get_channel = world.channels.get
    for uid, (roles, _) in people.items():
        world.members[uid].roles = [SimpleNamespace(id=r) for r in roles]
        world.members[uid].guild_permissions = SimpleNamespace(administrator=False)

    async def fetch(uid):
        return world.members[uid]
    world.fetch_member = AsyncMock(side_effect=fetch)

    async def listing(guild, limit, after):
        return [{"user": {"id": str(u), "bot": u == 5}, "roles": [str(r.id) for r in world.members[u].roles],
                 "joined_at": datetime.fromtimestamp(NOW - days * DAY, UTC).isoformat()} for u, (_, days) in people.items()]
    bot.client = SimpleNamespace(http=SimpleNamespace(get_members=AsyncMock(side_effect=listing)))
    e.set_meta("verify", {"role": 77, "channel": world.home.id, "steps": "Click **Verify** | Click **Solve**"})
    return e, bot, clock, lambda: [world.members[u].send.await_count for u in people]


def test_each_unverified_member_is_told_every_two_weeks(world, monkeypatch):
    async def go():
        # verified, no roles, only another role, joined an hour ago, a bot, an admin
        e, bot, clock, count = setting(world, monkeypatch, {
            1: ([77], 9), 2: ([], 9), 3: ([8], 9), 4: ([], .04), 5: ([], 9), 6: ([], 9)})
        world.members[6].guild_permissions.administrator = True
        await nudge.remind(bot)
        assert count() == [0, 1, 1, 0, 0, 0]
        text = world.members[2].send.await_args.args[0]
        assert f"1. Open <#{world.home.id}>\n2. Click **Verify**\n3. Click **Solve**" in text and "**Test**" in text
        await nudge.remind(bot)
        clock.now += 13 * DAY
        await nudge.remind(bot)
        assert count() == [0, 1, 1, 1, 0, 0]  # the new one had a day to do it first
        world.members[3].roles = [SimpleNamespace(id=77)]
        clock.now += DAY
        await nudge.remind(bot)
        assert count() == [0, 2, 1, 1, 0, 0]
    asyncio.run(go())


def test_closed_dms_wait_and_other_trouble_is_retried(world, monkeypatch):
    async def go():
        e, bot, clock, count = setting(world, monkeypatch, {1: ([], 9), 2: ([], 9), 3: ([], 9)})
        world.members[1].send.side_effect = discord.Forbidden(response(403), {"code": 50007, "message": "no DMs"})
        world.members[2].send.side_effect = discord.HTTPException(response(400), {"code": 40003, "message": "too fast"})
        await nudge.remind(bot)
        assert count() == [1, 1, 0] and set(e.get_meta("verify_sent")) == {"1"}  # stopped, and 2 still counts as not told
        world.members[2].send.side_effect = None
        await nudge.remind(bot)
        assert count() == [1, 2, 1]
    asyncio.run(go())


def test_someone_who_verified_or_left_meanwhile_is_skipped(world, monkeypatch):
    async def go():
        e, bot, clock, count = setting(world, monkeypatch, {1: ([], 9), 2: ([], 9), 3: ([], 9)})

        async def fetch(uid):
            if uid == 1:
                raise discord.NotFound(response(404), "gone")
            if uid == 2:
                world.members[2].roles = [SimpleNamespace(id=77)]
            return world.members[uid]
        world.fetch_member.side_effect = fetch
        await nudge.remind(bot)
        assert count() == [0, 0, 1]
    asyncio.run(go())


def test_it_runs_hourly_only_when_on(world, monkeypatch):
    async def go():
        e, bot, clock, count = setting(world, monkeypatch, {1: ([], 9)})
        listed = bot.client.http.get_members
        bot.tick()
        assert not listed.await_count  # not right at the start
        clock.now += 61
        for _ in range(3):
            bot.tick()
            await asyncio.gather(*bot.jobs)
        assert listed.await_count == 1 and count() == [1]
        e.set_meta("verify", None)
        clock.now += 20 * DAY
        bot.tick()
        await asyncio.gather(*bot.jobs)
        assert listed.await_count == 1
    asyncio.run(go())


def test_turning_it_on(world, monkeypatch):
    async def go():
        e, bot, clock, count = setting(world, monkeypatch, {1: ([], 9)})
        e.set_meta("verify", None)
        text = await nudge.turn_on(bot, world.roles[77], world.home, "")
        assert "Click the **Verify** button" in text and e.get_meta("verify")["role"] == 77 and bot.nudge_at == 0
        bot.client.http.get_members.side_effect = discord.Forbidden(response(403), "no")
        with pytest.raises(QueueError, match="Server Members Intent"):
            await nudge.turn_on(bot, world.roles[77], world.home, "")
    asyncio.run(go())
