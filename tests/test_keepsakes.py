"""Season wrap-ups, nightly backups, and the icons in messages."""
import asyncio
import gzip
import random
import sqlite3
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord
import pytest

from inhouse import backup, looks
from inhouse.engine import Engine, QueueError
from test_bot import drain, make_bot, words, world  # noqa: F401
from test_engine import Clock, queue
from test_extras import e, play  # noqa: F401


def test_season_wrap(e):  # noqa: F811
    q = queue(e, team_size=2, placements=0)
    for i in range(6):
        play(e, q, "12", "34", winner=0 if i else 1)
        e.clock.now += 60
    assert e.champions(q) == [] and e.season_wrap(q, 2) is None
    before = e.season_wrap(q, 1)
    e.new_season(q, "1")
    w = e.season_wrap(q, 1)
    assert w == before  # starting a new one changes nothing about the old one
    assert w["matches"] == 6 and w["players"] == 4 and len(w["top"]) == 3
    assert [p["mmr"] for p in w["top"]] == sorted((p["mmr"] for p in w["top"]), reverse=True)
    assert {p["id"] for p in w["duo"]["players"]} == {"1", "2"} and (w["duo"]["wins"], w["duo"]["games"]) == (5, 6)
    assert w["streak"][0] == 5 and w["gained"][0] > 0
    assert [(c["season"], c["id"]) for c in e.champions(q)] == [(1, w["top"][0]["id"])]


def test_season_wrap_is_posted_once(world):  # noqa: F811
    async def go():
        eng, bot = make_bot(world, 2)
        q = eng.create_queue("Q", {"team_size": 1, "best_of": 1, "ready_seconds": 0, "placements": 0}, "1", world.home.id)
        eng.join(q, 1)
        eng.join(q, 2)
        eng.set_result(1, 0, "1")
        await drain(bot)
        assert "so far" in bot.season_message(q, 1)["embed"].title
        eng.new_season(q, "1")
        await drain(bot)
        posts = [m["embed"] for m in world.home.messages.values() if m.get("embed") and "final results" in (m["embed"].title or "")]
        assert len(posts) == 1 and "Season 1" in posts[0].title and "🥇 **P" in words(posts[0]) and "<@" not in words(posts[0]) and "Season 2 has started" in words(posts[0])
        eng.new_season(q, "1")  # nobody played season 2, so there's nothing to say
        await drain(bot)
        assert sum("final results" in (m["embed"].title or "") for m in world.home.messages.values() if m.get("embed")) == 1
    asyncio.run(go())


def test_a_backup_can_be_restored(tmp_path):
    eng = Engine(tmp_path / "live.db", clock=Clock())
    eng.upsert_user(1, "P1")
    (tmp_path / "back.db").write_bytes(gzip.decompress(backup.copy(eng.db)))
    db = sqlite3.connect(tmp_path / "back.db")
    count = lambda table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    assert count("users") == 1
    db.close()
    again = Engine(tmp_path / "back.db")  # and the bot can run from it
    assert again.user(1)["name"] == "P1"
    again.db.close()
    eng.db.close()


def test_backups_only_go_where_staff_can_see(world, monkeypatch):  # noqa: F811
    async def go():
        eng, bot = make_bot(world, 1)
        room, seen = world.home, {"everyone": False}
        player = MagicMock(spec=discord.Role, id=70, managed=False,
                           permissions=SimpleNamespace(administrator=False, manage_guild=False))
        player.name = "Player"
        world.roles[70] = player
        world.default_role.id = 1
        room.permissions_for.side_effect = lambda r: SimpleNamespace(view_channel=seen["everyone"] if r is world.default_role else seen.get("player", False))
        with pytest.raises(QueueError, match="Choose a channel"):
            await bot.back_up()
        now = [2_000_000_000.0]
        eng.clock = lambda: now[0]
        eng.set_meta("backup", {"channel": room.id, "next": now[0] + 100, "sent": []})
        for who in ("everyone", "player"):
            seen[who] = True
            with pytest.raises(QueueError, match="can be seen by"):
                await bot.back_up()
            seen[who] = False
        assert not room.messages
        monkeypatch.setattr(backup, "KEEP", 2)
        for _ in range(3):
            assert await bot.back_up() > 100
        assert len(room.messages) == 2 and all(m["file"].filename.endswith(".db.gz") for m in room.messages.values())
        bot.backup_tick()
        assert eng.get_meta("backup")["next"] == now[0] + 100
        now[0] += 200
        bot.backup_tick()
        assert eng.get_meta("backup")["next"] > now[0]
        await asyncio.gather(*bot.jobs)
        assert len(room.messages) == 2
    asyncio.run(go())


def test_every_icon_has_a_picture_and_a_stand_in():
    pictures = looks.pictures()
    assert {which for which, _ in pictures.values()} == set(looks.PLAIN)
    assert all(len(name) <= 32 and path.stat().st_size < 256_000 for name, (_, path) in pictures.items())
    assert looks.bar(2, 6) == "▰▰▱▱▱▱" and looks.trend(-3) == looks.icon("down")
    assert looks.badge(lambda p: "https://x.test/s/5", 3) == "https://x.test/static/modes/3.png"
    assert looks.badge(lambda p: None, 3) is None and looks.badge(lambda p: "https://x.test", 4) is None
