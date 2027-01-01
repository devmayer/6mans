"""Keeps a copy of a match channel before it's deleted."""
import logging
import re
from datetime import UTC, datetime

import discord

log = logging.getLogger("inhouse.transcript")
KEEP = 500          # newest messages per match
MAX_IMAGE = 5_000_000
MAX_IMAGES = 20
KINDS = (discord.MessageType.default, discord.MessageType.reply, discord.MessageType.chat_input_command)


def image_type(data):
    """What an image really is, going by its contents rather than what it's called."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def readable(text, name_of):
    """Turn <@123> and friends into names, since they mean nothing outside Discord."""
    return re.sub(r"<(@!?|@&|#)(\d+)>", lambda m: name_of(m[1].rstrip("!"), m[2]), text or "")


async def capture(channel, name_of, most=MAX_IMAGES):
    """(messages, images) for a channel, oldest first. Images are {id: (type, bytes)}."""
    messages, images = [], {}
    found = [m async for m in channel.history(limit=KEEP)]
    for m in reversed(found):
        if m.type not in KINDS:
            continue
        text = readable(m.content, name_of)
        embeds = [{"title": readable(e.title, name_of), "text": readable(e.description, name_of),
                   "color": e.color.value if e.color else None, "footer": e.footer.text or "",
                   "fields": [[readable(f.name, name_of), readable(f.value, name_of), f.inline] for f in e.fields]}
                  for e in m.embeds]
        files = []
        for a in m.attachments:
            files.append({"id": str(a.id), "name": a.filename, "image": False})
            if (a.content_type or "").startswith("image/") and a.size <= MAX_IMAGE and len(images) < most:
                try:
                    data = await a.read()
                except discord.HTTPException:
                    continue
                if kind := image_type(data):
                    images[str(a.id)] = kind, data
                    files[-1]["image"] = True
        text += "".join(f"\n[sticker: {s.name}]" for s in m.stickers)
        messages.append({
            "id": str(m.author.id), "name": m.author.display_name, "bot": m.author.bot,
            "avatar": m.author.display_avatar.with_size(128).url, "at": m.created_at.timestamp(),
            "edited": bool(m.edited_at), "text": text.strip(), "embeds": embeds, "files": files,
            # Discord blanks a message's text unless Message Content Intent is on.
            "hidden": not (text.strip() or embeds or files or m.author.bot)})
    return messages, images


def as_text(match, messages):
    """A plain text version, for people reading it in Discord."""
    time = lambda t: datetime.fromtimestamp(t, UTC)
    plain = lambda s: re.sub(r"\\([*_`~|\\>])", r"\1", re.sub(r"\*\*|__", "", re.sub(
        r"<t:(\d+)(?::\w)?>", lambda m: f"{time(int(m[1])):%H:%M}", s)))
    lines = [f"{match['queue']} match #{match['id']}. Times are UTC.", ""]
    for m in messages:
        lines.append(f"[{time(m['at']):%Y-%m-%d %H:%M}] {m['name']}{' (bot)' if m['bot'] else ''}")
        body = [m["text"]] if m["text"] else []
        for e in m["embeds"]:
            body += [e["title"], e["text"], *(f"{n}: {v}" if "\n" not in v else f"{n}:\n{v}" for n, v, _ in e["fields"]),
                     e["footer"]]
        body += [f"[file: {f['name']}]" for f in m["files"]]
        if m["hidden"]:
            body.append("[text hidden from the bot by Discord]")
        lines += ["    " + line for part in body if part.strip() for line in plain(part).split("\n")] + [""]
    return "\n".join(lines)
