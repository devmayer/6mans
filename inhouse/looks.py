"""How the bot's messages look: the colors, icons and small pieces every embed shares."""
import zlib
from pathlib import Path

STATIC = Path(__file__).parent / "static"
# What an embed's color says: do something, a match is on, plain information, or it's over with nothing counted
ACT, LIVE, INFO, OFF = 0xFFC13B, 0x35C96B, 0xFF0000, 0x6B7280
# Each icon, and what stands in until Discord has the pictures
PLAIN = {"clock": "⏳", "check": "✅", "wait": "⬜", "cancel": "✖️", "lock": "🔒", "bell": "🔔", "crown": "👑", "dice": "🎲",
         "mmroff": "🚫", "live": "🔴", "pad": "🎮", "voice": "🔊", "pin": "📍", "film": "🎞️", "camera": "📸", "trophy": "🏆",
         "mvp": "⭐", "swords": "⚔️", "up": "📈", "down": "📉", "flat": "➖", "fire": "🔥", "ice": "🧊", "bolt": "😱",
         "chart": "📊", "people": "👥", "swap": "🔁", "warn": "⚠️", "cog": "⚙️"}
EMOJI = {}  # filled in once Discord has the pictures


def icon(name):
    return EMOJI.get(name) or PLAIN[name]


def pictures():
    """{emoji name: (icon, file)}. A redrawn icon gets a new name, so Discord picks it up."""
    found = {}
    for path in sorted((STATIC / "icons").glob("*.png")):
        found[f"ui_{path.stem}_{zlib.crc32(path.read_bytes()):08x}"] = path.stem, path
    return found


def bar(count, size):
    """How full something is, at a glance."""
    return "▰" * min(count, size) + "▱" * max(0, size - count) if size <= 12 else ""


def trend(change):
    return icon("up" if change > 0 else "down" if change < 0 else "flat")


def badge(link, team_size):
    """The address of the 3v3-style picture for a team size, or None if there isn't one or the site isn't public."""
    home = link("")
    if not home or not (STATIC / "modes" / f"{team_size}.png").exists():
        return None
    return f"{'/'.join(home.split('/')[:3])}/static/modes/{team_size}.png"
