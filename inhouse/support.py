"""The contact form on the site. Each message goes to the owner as a DM from the bot.

A message is saved only until the DM has gone out, so a restart or a Discord outage can't lose it.
"""
import asyncio
import base64
import io
import logging
import os
import time
from typing import Annotated, Literal

import discord
import httpx
from pydantic import BaseModel, Field, field_validator

from . import copilot
from .engine import QueueError
from .looks import INFO

log = logging.getLogger("inhouse.support")
AREAS = {"signin": "Signing in", "queue": "Queues and matches", "stats": "MMR, stats or ranks", "bot": "The Discord bot",
         "copilot": "Replay Copilot on the website", "app": "The Replay Copilot app", "other": "Something else"}
OFTEN = {"always": "Every time", "sometimes": "Sometimes", "once": "Just once", "": ""}
HOUR, EACH, GUESTS = 3600, 3, 10  # messages an hour: from one person, and from everyone who isn't signed in
RETRY = 300       # seconds until a DM that didn't go out is tried again
WAITING = 50      # most messages kept while Discord is down
PICTURE = 2_000_000
BIGGEST = 9_000_000  # the whole request, with its pictures
# Cloudflare's "are you a person" box, for people who aren't signed in. Off until both keys are set. The secret only belongs in Fly's secrets.
SITE_KEY, SECRET_KEY = os.environ.get("TURNSTILE_SITE_KEY", ""), os.environ.get("TURNSTILE_SECRET_KEY", "")
CLOUDFLARE = "https://challenges.cloudflare.com"
KINDS = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg"}


def line(most):
    return Annotated[str, Field(max_length=most)]


class SupportIn(BaseModel):
    area: Literal["signin", "queue", "stats", "bot", "copilot", "app", "other"]
    what: line(2000)
    steps: line(1000) = ""
    expected: line(500) = ""
    error: line(500) = ""
    when: line(100) = ""
    often: Literal["always", "sometimes", "once", ""] = ""
    link: line(300) = ""
    contact: line(60) = ""  # a Discord name, when they aren't signed in
    app: line(20) = ""      # the app's version
    log: line(20000) = ""   # the app's log, if they pasted it
    page: line(200) = ""
    browser: line(300) = ""
    window: line(40) = ""
    human: line(2100) = ""  # Cloudflare's answer
    pictures: Annotated[list[str], Field(max_length=3)] = []

    @field_validator("what")
    @classmethod
    def enough(cls, text):
        if len(text.strip()) < 10:
            raise ValueError("too short")
        return text


def captcha():
    """The key the page needs to show the box, or nothing when it's off."""
    return SITE_KEY if SITE_KEY and SECRET_KEY else ""


async def is_person(answer):
    """Ask Cloudflare whether the box was really ticked. Their address isn't sent along."""
    if not answer:
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as web:
            return (await web.post(f"{CLOUDFLARE}/turnstile/v0/siteverify", data={"secret": SECRET_KEY, "response": answer})).json().get("success") is True
    except (httpx.HTTPError, ValueError) as e:
        log.warning("Cloudflare couldn't check a support message: %s", type(e).__name__)
        raise QueueError("The check that you're a person isn't working right now. Sign in first, or try again in a few minutes.") from None


def opened(pictures):
    """The pictures as bytes. Anything that isn't a PNG or JPEG is refused."""
    found = []
    for text in pictures:
        try:
            data = base64.b64decode(text, validate=True)
        except ValueError:
            raise QueueError("One of the pictures can't be read.") from None
        kind = next((k for start, k in KINDS.items() if data.startswith(start)), None)
        if not kind or len(data) > PICTURE:
            raise QueueError("Pictures need to be PNG or JPEG, and up to 2 MB each.")
        found.append((f"picture-{len(found) + 1}.{kind}", data))
    return found


def safe(text, most=1024):
    text = discord.utils.escape_markdown(text.strip())
    return text if len(text) <= most else text[:most - 1] + "…"


class Support:
    def __init__(self, server, clock=time.time):
        self.server, self.clock = server, clock
        self.sent = {}      # who wrote, and when
        self.pictures = {}  # by message number. Only in memory, so a restart sends the words without them
        self.lock = asyncio.Lock()

    def allow(self, who, guest):
        now = self.clock()
        self.sent = {k: kept for k, times in self.sent.items() if (kept := [t for t in times if now - t < HOUR])}
        if len(self.sent.get(who, [])) >= EACH:
            raise QueueError("You've sent 3 messages in the past hour. They all arrived, and mayor will reach out within 24 hours.")
        if guest and len(self.sent.get("guests", [])) >= GUESTS:
            raise QueueError("Too many messages from people who aren't signed in. Sign in first, or try again in an hour.")
        for key in (who, "guests") if guest else (who,):
            self.sent.setdefault(key, []).append(now)

    async def take(self, body, uid="", name="", address=""):
        """Save a message and send it. uid is their Discord ID when they're signed in. Returns its number."""
        pictures = opened(body.pictures)
        if not uid and len(body.contact.strip()) < 2:
            raise QueueError("Add your Discord name, so mayor can reach you.")
        engine = self.server.engine
        waiting = engine.get_meta("support_waiting", [])
        if len(waiting) >= WAITING:
            raise QueueError("The bot can't reach Discord right now. Try again in a few minutes.")
        self.allow(uid or f"address {address}", not uid)
        number = engine.get_meta("support_number", 0) + 1
        engine.set_meta("support_number", number)
        engine.set_meta("support_waiting", [*waiting, {**body.model_dump(exclude={"pictures", "human"}), "number": number, "uid": uid, "name": name, "at": int(self.clock())}])
        self.pictures[number] = pictures
        await self.deliver()
        return number

    async def deliver(self):
        """Send everything that's waiting, oldest first. Returns how many went out."""
        engine, count = self.server.engine, 0
        async with self.lock:
            for m in engine.get_meta("support_waiting", []):
                try:
                    owner = await self.server.fetch_user(copilot.MAYOR)
                    await asyncio.wait_for(owner.send(**self.message(m)), 20)
                except Exception as e:  # kept, and tried again by run()
                    log.warning("Support message #%s couldn't be sent yet: %s", m["number"], type(e).__name__)
                    break
                self.pictures.pop(m["number"], None)
                engine.set_meta("support_waiting", [x for x in engine.get_meta("support_waiting", []) if x["number"] != m["number"]])
                log.info("Support message #%s was sent", m["number"])
                count += 1
        return count

    def message(self, m):
        who = f"<@{m['uid']}> ({safe(m['name'] or m['contact'] or 'not in the server', 100)})" if m["uid"] else f"{safe(m['contact'], 100)} (not signed in, so this name isn't checked)"
        embed = discord.Embed(title=f"Support #{m['number']}: {AREAS[m['area']]}", description=safe(m["what"], 2200), color=INFO)
        whole = [m["what"].strip()]
        embed.add_field(name="From", value=who, inline=False)
        for name, text, inline in (("What they did before it", m["steps"], False), ("What they expected", m["expected"], False), ("Error message", m["error"], False),
                                   ("When", m["when"], True), ("How often", OFTEN[m["often"]], True), ("App version", m["app"], True), ("Link", m["link"], False),
                                   ("Came from", m["page"], True), ("Window", m["window"], True), ("Browser", m["browser"], False)):
            if text.strip():
                whole.append(f"{name}:\n{text.strip()}")
                embed.add_field(name=name, value=safe(text, 200 if inline else 480), inline=inline)
        embed.add_field(name="Answer by", value=f"<t:{m['at'] + 86400}:f> (<t:{m['at'] + 86400}:R>)", inline=False)
        files = [discord.File(io.BytesIO(data), name) for name, data in self.pictures.get(m["number"], [])]
        if any(str(text).endswith("…") for text in (embed.description, *(f.value for f in embed.fields))):  # Discord takes 6000 characters
            files.append(discord.File(io.BytesIO("\n\n".join(whole).encode()), "full-message.txt"))
        if m["log"].strip():
            files.append(discord.File(io.BytesIO(m["log"].encode()), "app-log.txt"))
        return {"embed": embed, "files": files, "allowed_mentions": discord.AllowedMentions.none()}

    async def run(self):
        """Try again when a DM didn't go out, such as after a restart."""
        await self.server.wait_until_ready()
        while True:
            try:
                await self.deliver()
            except Exception:
                log.exception("Support messages couldn't be sent")
            await asyncio.sleep(RETRY)
