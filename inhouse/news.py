"""Posts what's new on the changelog page to the owner's own server, in its changelog channel.

Only entries that start with a bold title are posted, from the newest day on the page. Each title is posted once,
so rewording an entry doesn't post it again. Nothing is posted unless the setting news_on is true.
"""
import logging
import re
from pathlib import Path

import discord

from .looks import INFO

log = logging.getLogger("inhouse.news")
PAGE = Path(__file__).parent / "pages" / "changelog.md"


def newest(text):
    """The newest day's heading, and its entries as (title, the rest)."""
    parts = re.split(r"^## ", text, flags=re.M)
    if len(parts) < 2:
        return "", []
    heading, _, body = parts[1].partition("\n")
    return heading.strip(), re.findall(r"^- \*\*(.+?)\*\*[ ]*(.*)$", body, flags=re.M)


def is_changelog(channel):
    """change-log, changelog, and the same with an emoji in front."""
    return re.sub(r"[^a-z]", "", channel.name.lower()) == "changelog"


async def post(server, text=None):
    """Post the entries this server hasn't had yet. Returns how many."""
    if not server.engine.get_meta("news_on"):  # off until the owner says go
        return 0
    heading, entries = newest(PAGE.read_text(encoding="utf-8") if text is None else text)
    told = server.engine.get_meta("news_told", [])
    fresh = [(title, rest) for title, rest in entries if title not in told]
    if not fresh or not server.guild or not server.link("/changelog"):
        return 0
    channel = next((c for c in server.guild.text_channels if is_changelog(c)), None)
    if not channel:
        log.warning("There's no changelog channel, so what's new wasn't posted.")
        return 0
    full = lambda t: re.sub(r"\]\((/[^)]*)\)", lambda m: f"]({server.link(m[1])})", t)
    lines, size = [], 0
    for title, rest in fresh:
        line = full(f"**{title}** {rest}".strip())
        if size + len(line) > 3500:  # Discord takes 4096 characters
            lines.append("There's more on the website.")
            break
        lines.append(line)
        size += len(line) + 2
    embed = discord.Embed(title=f"What's new: {heading.partition(': ')[2] or heading}", description="\n\n".join(lines), color=INFO)
    embed.add_field(name="Read more", value=f"[Full changelog]({server.link('/changelog')}) · [FAQ]({server.link('/docs/faq')})")
    server.engine.set_meta("news_told", [*told, *(title for title, _ in fresh)][-200:])  # first, so it's never posted twice
    try:
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as e:
        server.engine.set_meta("news_told", told)
        log.warning("Couldn't post what's new in #%s: %s", channel.name, e)
        return 0
    log.info("Posted %s changelog entries in #%s", len(fresh), channel.name)
    return len(fresh)
