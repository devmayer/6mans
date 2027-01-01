"""A copy of the database every night, posted as a file in a staff channel, so the data also exists away from the host.

To restore one: unzip it with gzip, and put it in the data folder as inhouse.db while the bot is stopped.
"""
import asyncio
import gzip
import io
import logging
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import discord

from .engine import QueueError
from .looks import icon

log = logging.getLogger("inhouse.backup")
HOUR = 5  # Eastern, when nobody's playing
KEEP = 14  # older ones are deleted from the channel
BIGGEST = 9_500_000  # Discord takes 10 MB


def next_backup(now):
    from .extras import EASTERN
    here = datetime.fromtimestamp(now, EASTERN)
    when = here.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    return (when if when.timestamp() > now else when + timedelta(days=1)).timestamp()


def copy(db):
    """The whole database as a small file. If it's too big for Discord, without pictures too."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "copy.db"
        out = sqlite3.connect(path, isolation_level=None)
        try:
            db.backup(out)
            out.execute("PRAGMA journal_mode=DELETE")
            for extra in (None, "transcript_images"):
                if extra:
                    out.execute(f"DELETE FROM {extra}")
                out.execute("VACUUM")
                if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise QueueError("The copy didn't pass its check.")
                data = gzip.compress(path.read_bytes())
                if len(data) <= BIGGEST:
                    return data
        finally:
            out.close()
    raise QueueError("The backup is too big for Discord now.")


class Backups:
    """Part of bot.Server."""

    def outsiders(self, channel):
        """Roles that can see a channel without being staff, by name."""
        everyone = self.guild.default_role
        if channel.permissions_for(everyone).view_channel:
            return ["everyone"]
        return [r.name for r in self.guild.roles if r.id != everyone.id and not r.managed and r.id not in self.staff_roles
                and not r.permissions.administrator and not r.permissions.manage_guild and channel.permissions_for(r).view_channel]

    def check_backup_channel(self, channel):
        seen_by = self.outsiders(channel)
        if seen_by:
            raise QueueError(f"{channel.mention} can be seen by {', '.join(seen_by[:5])}. Backups hold everyone's data and match chats, "
                             "so choose a channel only staff can see.")

    def backup_tick(self):
        setup, now = self.engine.get_meta("backup"), self.engine.clock()
        if setup and self.guild and now >= setup["next"]:
            self.engine.set_meta("backup", {**setup, "next": next_backup(now)})
            self._spawn(self._nightly())

    async def _nightly(self):
        try:
            await self.back_up()
        except Exception as error:
            log.error("The nightly backup failed: %s", error)

    async def back_up(self):
        """Post a copy now, and delete the ones that are past keeping. Returns how big it was."""
        setup = self.engine.get_meta("backup")
        channel = setup and self._channel(setup["channel"])
        if not channel:
            raise QueueError("Choose a channel for backups first with /backup on.")
        self.check_backup_channel(channel)  # someone may have opened it up since
        data = await asyncio.to_thread(copy, self.engine.db)
        now = self.engine.clock()
        name = f"6mans-backup-{datetime.fromtimestamp(now):%Y-%m-%d-%H%M}.db.gz"
        sent = await channel.send(f"{icon('lock')} **Nightly backup** · <t:{int(now)}:f> · {len(data) / 1000:,.0f} KB",
                                  file=discord.File(io.BytesIO(data), name), silent=True, allowed_mentions=discord.AllowedMentions.none())
        setup = self.engine.get_meta("backup") or setup
        kept = [*setup.get("sent", []), [channel.id, sent.id]]
        for where, ident in kept[:-KEEP]:
            old = self._channel(where)
            try:
                if old:
                    await old.get_partial_message(ident).delete()
            except discord.HTTPException as error:
                log.info("Couldn't delete an old backup: %s", error)
        self.engine.set_meta("backup", {**setup, "sent": kept[-KEEP:]})
        log.info("Backed up %d KB", len(data) // 1000)
        return len(data)
