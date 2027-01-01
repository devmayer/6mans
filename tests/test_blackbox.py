import asyncio
import json
import logging
import threading
import time

import pytest

from inhouse import blackbox
from inhouse.blackbox import BlackBox, lasted
from inhouse.engine import Engine
from inhouse.web import create_app
from tests.test_web import Bridge, FakeDemo, client, run, settings, signed_in

log = logging.getLogger("inhouse.test")


class Time:
    def __init__(self, now=None):
        self.now = now or time.time()

    def __call__(self):
        return self.now


@pytest.fixture
def boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(BlackBox, "_watch", lambda self: None)  # the tests call check and look themselves
    monkeypatch.setattr(blackbox, "memory", lambda: (100, 80))
    root, made = logging.getLogger(), []
    before = root.level
    root.setLevel(logging.INFO)

    def make(clock, version="1"):
        for old in made:
            root.removeHandler(old)
        made.append(BlackBox(tmp_path / "logs", now=clock, tick=clock, version=version))
        root.addHandler(made[-1])
        made[-1].start()
        return made[-1]
    yield make
    for box in made:
        root.removeHandler(box)
        box.events.close(), box.readings.close()
    root.setLevel(before)


texts = lambda box, **how: [x["text"] for x in box.read(**how)["events"]]


def test_durations():
    assert [lasted(x) for x in (0, 59, 200, 7260, 90000)] == ["0s", "59s", "3m 20s", "2h 1m", "1d 1h"]


def test_a_crash_is_noticed_on_the_next_start(boxes):
    clock = Time()
    first = boxes(clock)
    assert "first run" in texts(first)[0]
    clock.now += 3600
    first.look()
    clock.now += 200  # no stop(): it froze or lost power
    second = boxes(clock)
    (crash,) = second.read(problems=True)["events"]
    assert crash["mark"] == "crash" and "3m 20s before this start, after running for 1h 0m" in crash["text"]
    assert "100 MB of memory free" in crash["text"] and second.health()["crashes"] == 1


def test_a_normal_restart_or_update_isnt_a_crash(boxes):
    clock = Time()
    boxes(clock).stop()
    clock.now += 7
    again = boxes(clock)
    assert texts(again)[0] == "Restarted. Offline for 7s." and again.health()["crashes"] == 0
    again.stop()
    clock.now += 5
    assert texts(boxes(clock, "2"))[0] == "Updated to a new version. Offline for 5s."


def test_getting_stuck_shows_where(boxes):
    clock = Time()
    box = boxes(clock)
    clock.now += 4
    box.check()
    assert not texts(box, problems=True)
    clock.now += 4
    box.check(), box.check()
    (stuck,) = box.read(problems=True)["events"]  # said once
    assert "nothing has moved for 8s" in stuck["text"] and "test_getting_stuck_shows_where" in stuck["more"]
    clock.now += 2
    box.beat()
    assert texts(box)[0] == "Responding again after being stuck for 10s."
    box.look()
    assert box.health()["hours"][-1][2] == 10


def test_low_memory_is_said_once(boxes, monkeypatch):
    box = boxes(Time())
    for free in (20, 15, 40, 60, 10):
        monkeypatch.setattr(blackbox, "memory", lambda: (free, 90))
        box.look()
    assert [t.split(":")[0] for t in texts(box)[:3]] == ["Low on memory", "Memory is fine again", "Low on memory"]
    assert box.health()["hours"][-1][1] == 10


def test_errors_keep_their_details_and_noise_is_dropped(boxes):
    box = boxes(Time())
    for error in (ValueError("100% broken"), asyncio.CancelledError()):
        try:
            raise error
        except BaseException:
            log.exception("it went %s", "wrong")
    logging.getLogger("discord.client").warning("PyNaCl is not installed, voice will NOT be supported")
    (seen,) = box.read(problems=True)["events"]
    assert seen["text"] == "it went wrong" and "ValueError: 100% broken" in seen["more"]


def test_reading_search_pages_rotation_and_cut_off_lines(boxes):
    box = boxes(Time())
    for i in range(250):
        log.info("Match #%s %s", i, "x" * 1900)
    box.events.maxBytes = 100_000
    log.info("the last one")
    box.events.stream.write('{"t": 5, "te')  # a crash mid-line
    box.events.flush()
    page = box.read(limit=100)
    assert page["more"] and page["events"][0]["text"] == "the last one" and page["events"][1]["text"].startswith("Match #249 ")
    assert len(texts(box, find="MATCH #24")) == 11
    older = box.read(before=page["events"][-1]["t"], limit=5)["events"]
    assert len(older) == 5 and older[0]["t"] < page["events"][-1]["t"]


def test_only_the_owners_staff_can_read_it(boxes):
    async def go():
        box = boxes(Time())
        app = create_app(Engine(), Bridge(), settings(), demo=FakeDemo(), box=box)
        c = await signed_in(app, "1")
        got = (await c.get("/api/admin/log")).json()
        assert got["events"] and got["free"] == 100 and got["crashes"] == 0
        assert (await c.post("/api/queues/99/join")).status_code != 200
        assert any("Staffer sent POST /api/queues/99/join, answered" in t for t in texts(box))
        assert (await (await signed_in(app, "2")).get("/api/admin/log")).status_code == 403
        assert (await client(app).get("/api/admin/log")).status_code == 403
        monkey = type("Other", (Bridge,), {"about": lambda self: {"id": "2", "name": "Other", "home": False}})()
        from types import SimpleNamespace as N
        elsewhere = create_app(Engine(), monkey, settings(), demo=FakeDemo(), box=box,
                               servers=N(find=lambda x: None, is_ready=lambda: True))
        assert (await (await signed_in(elsewhere, "1")).get("/api/admin/log")).status_code == 403
    run(go())


def test_costly_jobs_are_logged_before_and_after_even_if_they_fail(boxes):
    box = boxes(Time())
    with pytest.raises(ValueError), blackbox.costly("Reading a 2.7 MB replay"):
        assert texts(box)[0] == "Reading a 2.7 MB replay: starting, 100 MB of memory free."
        raise ValueError
    assert texts(box)[0].startswith("Reading a 2.7 MB replay: finished in 0.0 seconds, 100 MB")


@pytest.mark.parametrize("free, scale", [(None, 2), (200, 2), (40, 1)])
def test_cards_are_drawn_smaller_when_memory_is_short(monkeypatch, free, scale):
    from inhouse import card
    monkeypatch.setattr(card, "memory", lambda: (free, 80))
    assert card.Pen(1280, 964).s == scale


def test_the_real_watcher_runs(tmp_path):
    box = BlackBox(tmp_path / "logs")
    box.start()
    assert any(t.name == "blackbox" for t in threading.enumerate())
    box.stop()
    assert json.loads(box.alive.read_text())["clean"]
    box.events.close(), box.readings.close()
