"""Several Discord servers at once: none of them may see or change another's data."""
import asyncio
import contextvars
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlparse

import discord
import httpx
import pytest

from inhouse.bot import Bot
from inhouse.engine import Engine, QueueError
from inhouse.here import HERE, Current
from inhouse.web import create_app
from tests.test_bot import Guild, command, drain, interaction


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def bot(tmp_path, monkeypatch):
    """A bot in servers 1 (the owner's) and 2, with the same three people in both."""
    guilds = {1: Guild(), 2: Guild()}
    for gid, g in guilds.items():
        g.id, g.name, g.icon, g.member_count, g.system_channel = gid, f"G{gid}", None, 5, g.home
        g.home.permissions_for.return_value = discord.Permissions.all()
        for kind, make in ((discord.TextChannel, "text"), (discord.VoiceChannel, "voice")):
            async def create(name, kind=kind, g=g, **_):
                return g.add(kind, name)
            setattr(g, f"create_{make}_channel", create)
        for uid in (1, 2, 3):
            m = g.members[uid] = MagicMock(spec=discord.Member)
            m.id, m.roles, m.guild, m.bot, m.display_name = uid, [], g, False, f"P{uid}"
            m.guild_permissions = SimpleNamespace(manage_channels=uid == gid)  # 1 runs server 1, 2 runs server 2
            m.display_avatar.with_size.return_value.url = ""
            m.add_roles, m.remove_roles = AsyncMock(), AsyncMock()
    monkeypatch.setattr(Bot, "get_guild", lambda self, gid: guilds.get(gid))

    async def never(self):  # the tests do the workers' jobs themselves, with drain()
        await asyncio.Event().wait()
    monkeypatch.setattr(Bot, "wait_until_ready", never)
    settings = SimpleNamespace(guild_id=1, staff_roles=[70], public_url="https://q.example.com", data_dir=tmp_path, client_id="5",
                               app_name="T", secret="s" * 40, public_view=False, client_secret="x")
    made = Bot(Engine(tmp_path / "inhouse.db"), settings)
    made.worlds = guilds
    return made


def asked(bot, gid, uid):
    i = interaction(bot.worlds[gid], uid)
    i.guild_id, i.type, i.channel = gid, discord.InteractionType.application_command, bot.worlds[gid].home
    return i


async def use(bot, gid, uid, name, *args, **kw):
    """Run a command the way Discord would, with its server check first."""
    async def go():
        i = asked(bot, gid, uid)
        assert await bot.tree.interaction_check(i)
        await asyncio.sleep(0)  # let the other servers' commands run in between
        c = command(bot, name.split()[0])
        for part in name.split()[1:]:
            c = c.get_command(part)
        for check in c.checks:
            if not check(i):
                raise QueueError("not staff")
        await c.callback(i, *args, **kw)
        return i
    return await asyncio.create_task(go())


async def opened(bot, *gids):
    for gid in gids:
        bot.open(gid)
    return [bot.servers[g] for g in (1, *gids)]


def test_the_same_command_in_two_servers(bot, tmp_path):
    async def go():
        one, two = await opened(bot, 2)
        lobby = {g: bot.worlds[g].add(discord.VoiceChannel, "Lobby") for g in (1, 2)}
        await asyncio.gather(use(bot, 1, 1, "setup", "Ones", 1, lobby[1]), use(bot, 2, 2, "setup", "Twos", 1, lobby[2]))
        assert [q["name"] for q in one.engine.queues()] == ["Ones"] and [q["name"] for q in two.engine.queues()] == ["Twos"]
        assert (tmp_path / "servers" / "2.db").exists() and one.engine.db is not two.engine.db
        # Both queues are number 1. The same person can wait in both, and nobody is matched across them.
        await asyncio.gather(use(bot, 1, 1, "join"), use(bot, 2, 1, "join"), use(bot, 2, 3, "join"))
        assert [len(s.engine.entries(1)) for s in (one, two)] == [1, 0]
        assert not one.engine.open_matches() and two.engine.open_matches() == [1]
        for s in (one, two):
            await drain(s)
        assert "Ones" in str(next(iter(bot.worlds[1].home.messages.values()))["embed"].title)
        assert not any(c.name == "match-1" for c in bot.worlds[1].channels.values())
        assert any(c.name == "match-1" for c in bot.worlds[2].channels.values())
        # Staff in one server are ordinary players in the other.
        for gid, uid in ((1, 2), (2, 1)):
            with pytest.raises(QueueError):
                await use(bot, gid, uid, "lock")
        await use(bot, 2, 2, "lock")
        assert not one.engine.queue_view(one.engine.queues()[0])["config"]["locked"]
        await two.stop()
    run(go())


def test_buttons_go_to_their_own_server(bot):
    async def go():
        one, two = await opened(bot, 2)
        for s in (one, two):
            s.engine.create_queue("Q", {"team_size": 2}, "1", s.guild.home.id)
        i = asked(bot, 2, 1)
        i.type, i.data = discord.InteractionType.component, {"custom_id": "iq:join:1"}
        await bot.on_interaction(i)
        assert not one.engine.entries(1) and len(two.engine.entries(1)) == 1
        i.guild_id = 3  # a server the bot isn't in, and a private message
        await bot.on_interaction(i)
        i.guild_id = None
        await bot.on_interaction(i)
        await two.stop()
    run(go())


def test_commands_need_a_server(bot):
    async def go():
        for gid, says in ((3, "getting ready"), (None, "Use this in a server")):
            i = MagicMock()
            i.guild_id, i.type, i.response.send_message = gid, discord.InteractionType.application_command, AsyncMock()
            assert not await bot.tree.interaction_check(i)
            assert says in i.response.send_message.await_args.args[0]
    run(go())
    # Work that was never told its server fails instead of falling back to one.
    with pytest.raises(LookupError):
        contextvars.Context().run(lambda: Current(HERE.get).engine)  # empty, whatever earlier tests left behind


def test_confirming_later_still_uses_the_right_server(bot):
    async def go():
        one, two = await opened(bot, 2)
        for s in (one, two):
            q = s.engine.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1", s.guild.home.id)
            s.engine.upsert_user(1, "A"), s.engine.upsert_user(3, "C")
            s.engine.join(q, 1), s.engine.join(q, 3)
            s.engine.set_result(1, 0, "1")
        i = await use(bot, 2, 2, "result", 1, "1")
        view = i.response.send_message.call_args.kwargs["view"]
        click = asked(bot, 2, 2)
        click.response.edit_message = AsyncMock()

        async def press():
            click.user = i.user
            assert await view.interaction_check(click)
            await next(c for c in view.children if c.label == "Confirm").callback(click)
        await asyncio.create_task(press())
        assert [s.engine.match(1)["winner"] for s in (one, two)] == [0, 1]
        await two.stop()
    run(go())


def test_staff_roles_and_ping_roles(bot):
    async def go():
        one, two = await opened(bot, 2)
        person = SimpleNamespace(guild_permissions=SimpleNamespace(manage_channels=False), roles=[SimpleNamespace(id=70)])
        assert one.is_staff(person) and not two.is_staff(person)  # the owner's settings are only for their server
        role = MagicMock(spec=discord.Role)
        role.id, role.name, role.managed, role.is_default = 80, "Mods", False, lambda: False
        i = asked(bot, 2, 2)
        HERE.set(two)
        await command(bot, "staffrole").get_command("add").callback(i, role)
        person.roles = [SimpleNamespace(id=80)]
        assert two.is_staff(person) and not one.is_staff(person)
        await command(bot, "staffrole").get_command("remove").callback(i, role)
        assert not two.is_staff(person)

        ping = MagicMock(spec=discord.Role)
        ping.id, ping.name, ping.permissions = 90, "Ping", discord.Permissions.none()
        two.guild.roles[90] = ping
        me = two.guild.members[1]
        assert "isn't on offer" in await two.toggle_role(me, "90")  # only roles an admin posted buttons for
        two.engine.set_meta("pingroles", [90])
        assert "now have" in await two.toggle_role(me, "90")
        me.roles = [ping]
        assert "Removed" in await two.toggle_role(me, "90")
        ping.permissions = discord.Permissions(manage_guild=True)
        assert "staff permissions" in await two.toggle_role(me, "90")
        # Buttons on the message from the old server template keep working.
        one.engine.set_meta("layout", {"6mans:role": 91})
        one.guild.roles[91] = SimpleNamespace(id=91, name="6Mans ping", permissions=discord.Permissions.none())
        assert "now have" in await one.toggle_role(one.guild.members[1], "6mans")
        await two.stop()
    run(go())


def test_joining_leaving_and_coming_back(bot):
    async def go():
        bot._connection.user = SimpleNamespace(id=999)
        guild = bot.worlds[2]
        await bot.on_guild_join(guild)
        two = bot.servers[2]
        (hello,) = guild.home.messages.values()
        assert "/setup" in hello["embed"].description and hello["view"].children[0].url == "https://q.example.com/s/2"
        two.engine.create_queue("Kept", {"team_size": 1}, "2", guild.home.id)
        await bot.on_guild_remove(guild)
        assert 2 not in bot.servers and not two.jobs
        await bot.on_guild_remove(bot.worlds[1])  # the owner's server stays
        assert 1 in bot.servers
        bot.tick()
        await bot._arrive(guild)
        assert [q["name"] for q in bot.servers[2].engine.queues()] == ["Kept"]
        # One server breaking doesn't stop the others' clocks.
        bot.home.tick, bot.servers[2].tick = MagicMock(side_effect=RuntimeError), MagicMock()
        bot.tick()
        bot.servers[2].tick.assert_called_once()
        lines = bot.status_lines()
        assert not any("leads" in x for x in lines) and "🎮 Running queues in 2 servers" in lines
        await bot.servers[2].stop()
    run(go())


def test_the_invite_asks_for_the_right_things(bot):
    url = parse_qs(urlparse(bot.invite()).query)
    assert url["client_id"] == ["5"] and set(url["scope"][0].split()) == {"bot", "applications.commands"}
    p = discord.Permissions(int(url["permissions"][0]))
    assert p.manage_channels and p.manage_roles and p.move_members and p.manage_nicknames and not p.administrator


# ---------- website ----------
def test_website_keeps_servers_apart(bot, monkeypatch):
    real, who = httpx.AsyncClient, {"id": "2", "in": ["1", "2", "77"]}

    def fake(request):
        path = request.url.path
        return httpx.Response(200, json={"access_token": "t"} if path.endswith("token") else
                              [{"id": g} for g in who["in"]] if path.endswith("guilds") else {"id": who["id"]})

    async def go():
        one, two = await opened(bot, 2)
        for s, name in ((one, "Ones"), (two, "Twos")):
            s.engine.create_queue(name, {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1", s.guild.home.id)
        app = create_app(one.engine, one, bot.settings, None, bot)
        make = lambda: real(transport=httpx.ASGITransport(app), base_url="https://q.example.com", headers={"x-portal": "1"})
        monkeypatch.setattr("inhouse.web.httpx.AsyncClient", lambda **k: real(transport=httpx.MockTransport(fake)))

        async def sign_in(c, server=""):
            url = (await c.get("/auth/login", params={"server": server})).headers["location"]
            state = parse_qs(urlparse(url).query)["state"][0]
            return (await c.get("/auth/callback", params={"code": "x", "state": state})).headers["location"]
        c = make()
        # Strangers see the leaderboards of whichever server they were linked to, and no list of who uses the bot.
        for path, name, gid in (("/api", "Ones", "1"), ("/api/s/2", "Twos", "2"), ("/api/s/1", "Ones", "1")):
            seen = (await c.get(path + "/state")).json()
            assert [b["name"] for b in seen["boards"]] == [name] and seen["server"]["id"] == gid
            assert (await c.get(path + "/queues/1/leaderboard")).json()["queue"]["name"] == name
            assert (await c.get(path + "/matches")).status_code == 401
        assert (await c.get("/api/servers")).status_code == 404  # nobody can ask who uses the bot
        assert (await c.get("/api/s/3/state")).status_code == 503  # still connecting, so it can't tell yet
        monkeypatch.setattr(bot, "is_ready", lambda: True)
        for bad in ("3", "x", "%32%2e", "-1", ""):
            assert (await c.get(f"/api/s/{bad}/state")).status_code == 404

        assert await sign_in(c, "2") == "/s/2"
        # Player 2 runs server 2 only.
        assert not (await c.get("/api/state")).json()["me"]["staff"]
        assert (await c.get("/api/s/2/state")).json()["me"]["staff"]
        assert (await c.get("/api/admin")).status_code == 403 and (await c.get("/api/s/2/admin")).status_code == 200
        assert (await c.post("/api/admin/queues/1/lock")).status_code == 403
        assert (await c.post("/api/s/2/queues/1/join")).status_code == 200
        assert len(two.engine.entries(1)) == 1 and not one.engine.entries(1)

        # Leaving a server closes its pages at once, whatever the cookie says.
        del two.guild.members[2]
        two.members.clear()
        assert (await c.get("/api/s/2/matches")).status_code == 401
        assert (await c.post("/api/s/2/queues/1/leave")).status_code == 401
        who.update({"id": "50", "in": ["77"]})  # in no server with the bot
        assert await sign_in(make()) == "/"
        await two.stop()
    run(go())
