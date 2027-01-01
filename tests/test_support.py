"""The contact form: who can use it, what reaches the owner, and what happens when Discord is down."""
import base64
import json
from types import SimpleNamespace

import pytest

from inhouse import copilot, support
from inhouse.engine import Engine
from inhouse.web import create_app
from test_web import Bridge, FakeDemo, client, run, settings, signed_in

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 20).decode()
TOLD = {"area": "app", "what": "It shows nothing **at all** @everyone", "app": "1.5.0", "log": "one\ntwo", "pictures": [PNG]}


@pytest.fixture
def made(monkeypatch):
    monkeypatch.setattr(copilot, "MAYOR", 42)
    got, asked, state = [], [], SimpleNamespace(down=False, now=100000)

    async def send(**message):
        if state.down:
            raise OSError("no Discord")
        got.append(message)

    async def fetch_user(uid):
        asked.append(uid)
        return SimpleNamespace(send=send)

    engine = Engine(":memory:")
    desk = support.Support(SimpleNamespace(engine=engine, fetch_user=fetch_user), lambda: state.now)
    # Signing in needs the demo's shortcut, and the demo sends nothing, so the address is asked about without it.
    app = create_app(engine, Bridge(), settings(), FakeDemo(), desk=desk)
    return SimpleNamespace(desk=desk, got=got, asked=asked, state=state, engine=engine, app=app, real=create_app(engine, Bridge(), settings(), desk=desk))


def test_a_message_reaches_the_owner_with_everything_in_it(made):
    assert run(made.desk.take(support.SupportIn(**TOLD), "2", "Player")) == 1
    (sent,) = made.got
    fields = {f.name: f.value for f in sent["embed"].fields}
    assert made.asked == [42] and sent["embed"].title == "Support #1: The Replay Copilot app" and "\\*\\*at all" in sent["embed"].description
    assert "<@2>" in fields["From"] and fields["App version"] == "1.5.0" and "<t:186400:f>" in fields["Answer by"]
    assert [f.filename for f in sent["files"]] == ["picture-1.png", "app-log.txt"]
    assert sent["allowed_mentions"].everyone is False and sent["allowed_mentions"].users is False
    assert made.engine.get_meta("support_waiting") == [] and not made.desk.pictures      # nothing is kept once it's sent


def test_a_message_waits_when_discord_is_down(made):
    made.state.down = True
    assert run(made.desk.take(support.SupportIn(**TOLD), "2", "Player")) == 1 and not made.got
    assert len(made.engine.get_meta("support_waiting")) == 1
    made.state.down = False
    assert run(made.desk.deliver()) == 1 and len(made.got[0]["files"]) == 2
    assert run(made.desk.deliver()) == 0 and len(made.got) == 1                           # once only


def test_the_longest_message_still_fits_in_discord(made):
    full = {"what": "*" * 2000, "steps": "_" * 1000, "expected": "*" * 500, "error": "*" * 500, "when": "*" * 100, "link": "*" * 300,
            "contact": "*" * 60, "app": "*" * 20, "page": "*" * 200, "browser": "*" * 300, "window": "*" * 40, "often": "always", "area": "other"}
    run(made.desk.take(support.SupportIn(**full)))
    embed = made.got[0]["embed"]
    assert len(embed) <= 6000 and len(embed.description) <= 4096 and all(len(f.value) <= 1024 for f in embed.fields)
    (whole,) = made.got[0]["files"]
    assert whole.filename == "full-message.txt" and whole.fp.read().count(b"_") == 1000   # what didn't fit isn't lost


def test_people_who_cant_sign_in_can_ask_but_nobody_can_flood_it(made):
    async def go():
        async with client(made.real) as c:
            ask = lambda ip, **more: c.post("/api/support", json={"area": "signin", "what": "I can't sign in at all", **more}, headers={"fly-client-ip": ip})
            assert "Discord name" in (await ask("1.1.1.1")).json()["error"]
            assert [(await ask("1.1.1.1", contact="ann")).status_code for _ in range(4)] == [200, 200, 200, 409]
            codes = [(await ask(f"2.2.2.{n}", contact="ann")).status_code for n in range(9)]
            assert codes == [200] * 7 + [409] * 2                                        # ten an hour from guests, in total
            made.state.now += 3601
            assert (await ask("1.1.1.1", contact="ann")).status_code == 200
    run(go())
    assert len(made.got) == 11 and "isn't checked" in made.got[0]["embed"].fields[0].value


def test_bad_forms_are_refused(made):
    async def go():
        async with client(made.real) as c:
            ask = lambda **more: c.post("/api/support", json={"area": "bot", "what": "Something is wrong", "contact": "ann", **more})
            assert "Say a bit more" in (await ask(what="        hi      ")).json()["error"]
            assert (await ask(area="nope")).status_code == 422 and (await ask(what="x" * 2001)).status_code == 422
            assert (await ask(pictures=[base64.b64encode(b"MZ not a picture").decode()])).status_code == 409
            assert (await ask(pictures=["%%%"])).status_code == 409 and (await ask(pictures=[PNG] * 4)).status_code == 422
            assert (await c.post("/api/support", content=b"x" * (support.BIGGEST + 1))).status_code == 413
        async with client(made.real, header=False) as c:
            assert (await c.post("/api/support", content=json.dumps({"area": "bot"}))).status_code == 400
    run(go())
    assert not made.got


def test_the_demo_sends_nothing(made):
    async def go():
        c = await signed_in(made.app, "2")
        assert (await c.post("/api/support", json={"area": "bot", "what": "Something is wrong"})).json() == {"number": 1}
        await c.aclose()
    run(go())
    assert not made.got


def test_people_who_arent_signed_in_tick_a_box_when_its_on(made, monkeypatch):
    checked = []

    async def is_person(answer):
        checked.append(answer)
        return answer == "yes"

    async def go():
        async with client(made.real) as c:
            assert (await c.get("/api/state")).json().get("captcha") == "" and "cloudflare" not in (await c.get("/support")).headers["content-security-policy"]
            monkeypatch.setattr(support, "SITE_KEY", "site")
            assert support.captcha() == ""                                                # one key isn't enough
            monkeypatch.setattr(support, "SECRET_KEY", "hidden")
            page = await c.get("/support")
            assert "script-src 'self' https://challenges.cloudflare.com" in page.headers["content-security-policy"]
            state = await c.get("/api/state")
            assert state.json()["captcha"] == "site" and "hidden" not in state.text
            ask = lambda **more: c.post("/api/support", json={"area": "bot", "what": "Something is wrong", "contact": "ann", **more})
            assert "Tick the box" in (await ask()).json()["error"]                        # no answer: Cloudflare isn't even asked
            monkeypatch.setattr(support, "is_person", is_person)
            assert (await ask(human="no")).status_code == 409 and not made.got
            assert (await ask(human="yes")).status_code == 200 and checked == ["no", "yes"]
    run(go())
    assert len(made.got) == 1
