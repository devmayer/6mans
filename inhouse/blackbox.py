"""What happened and when, kept on disk so it's still there after a crash or a restart."""
import asyncio
import ctypes
import json
import logging
import os
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler

log = logging.getLogger("inhouse.health")
EVERY = 10  # seconds between health readings
STUCK = 5  # seconds without a sign of life before it counts as stuck
LOW, FINE = 30, 50  # MB of free memory that sets off the warning, and that ends it
NOISE = ("voice will NOT be supported",)


def lasted(seconds):
    s = max(0, round(seconds))
    for size, name, small, less in ((86400, "d", 3600, "h"), (3600, "h", 60, "m"), (60, "m", 1, "s")):
        if s >= size:
            return f"{s // size}{name} {s % size // small}{less}"
    return f"{s}s"


def memory():
    """MB free on the server and MB used by the bot, or None where Linux isn't there to ask."""
    def field(path, name):
        try:
            with open(path) as f:
                return next(int(line.split()[1]) // 1024 for line in f if line.startswith(name))
        except (OSError, StopIteration, ValueError):
            return None
    return field("/proc/meminfo", "MemAvailable:"), field("/proc/self/status", "VmRSS:")


def give_back():
    """Hand memory that's no longer used back to the server. Python tends to keep it after something big."""
    if sys.platform == "linux":
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError):
            pass


@contextmanager
def costly(what):
    """Notes a memory-hungry job in the log before it starts, so a freeze partway through shows what it was."""
    began, before = time.monotonic(), memory()[0]
    log.info("%s: starting, %s MB of memory free.", what, "?" if before is None else before)
    try:
        yield
    finally:
        give_back()
        after = memory()[0]
        log.info("%s: finished in %.1f seconds, %s MB free.", what, time.monotonic() - began, "?" if after is None else after)


class BlackBox(logging.Handler):
    def __init__(self, folder, now=time.time, tick=time.monotonic, version=""):
        super().__init__(logging.INFO)
        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.now, self.tick, self.version = folder, now, tick, version
        keep = lambda name, files: RotatingFileHandler(folder / name, maxBytes=1_000_000, backupCount=files, encoding="utf-8")
        self.events, self.readings = keep("events.log", 4), keep("readings.log", 2)
        self.alive = folder / "alive.json"
        self.started, self.seen, self.worst = now(), tick(), 0
        self.stuck = self.low = False
        self.done = threading.Event()
        self.main = threading.main_thread().ident

    # ---------- writing ----------
    def emit(self, record):
        try:
            text = record.getMessage()
            if any(x in text for x in NOISE):
                return
            line = {"t": round(record.created, 3), "level": record.levelname, "from": record.name, "text": text[:2000]}
            if record.exc_info and record.exc_info[0]:
                if issubclass(record.exc_info[0], asyncio.CancelledError):
                    return  # a page that was open when the bot stopped
                line["more"] = "".join(traceback.format_exception(*record.exc_info))[-8000:]
            for key in ("more", "mark"):
                if hasattr(record, key):
                    line[key] = getattr(record, key)
            self.events.emit(logging.makeLogRecord({"msg": json.dumps(line)}))
        except Exception:
            self.handleError(record)

    def start(self):
        """Says how the last run ended, then watches this one."""
        try:
            last = json.loads(self.alive.read_text())
        except (OSError, ValueError):
            last = None
        if not last:
            log.info("Started. This is the first run with a log.")
        elif last.get("clean"):
            what = "Updated to a new version" if last.get("version") != self.version else "Restarted"
            log.info("%s. Offline for %s.", what, lasted(self.started - last["t"]))
        else:
            free = "" if last.get("free") is None else f" It had {last['free']} MB of memory free."
            log.error("Started after stopping without warning. Last sign of life: <t:%d>, %s before this start, after running for %s.%s",
                      last["t"], lasted(self.started - last["t"]), lasted(last["t"] - last["started"]), free, extra={"mark": "crash"})
        self.look()
        threading.Thread(target=self._watch, name="blackbox", daemon=True).start()

    def stop(self):
        self.done.set()
        log.info("Stopping, as asked, after running for %s.", lasted(self.now() - self.started))
        self._sign(clean=True)

    def beat(self):
        """Called every second by the bot's main loop."""
        now = self.tick()
        gap, self.seen = now - self.seen, now
        self.worst = max(self.worst, gap)
        if self.stuck:
            self.stuck = False
            log.warning("Responding again after being stuck for %s.", lasted(gap))

    def _watch(self):
        n = 0
        while not self.done.wait(1):
            n += 1
            try:
                self.check()
                if n % EVERY == 0:
                    self.look()
            except Exception:
                log.exception("the health check failed")

    def check(self):
        gap = self.tick() - self.seen
        if gap > STUCK and not self.stuck:
            self.stuck = True
            frame = sys._current_frames().get(self.main)
            log.warning("Stuck: nothing has moved for %s. The details show what it was doing.", lasted(gap),
                        extra={"more": "".join(traceback.format_stack(frame))[-8000:] if frame else ""})

    def look(self):
        """Take a reading."""
        free, used = memory()
        pause, self.worst = max(self.worst, self.tick() - self.seen), 0
        self.readings.emit(logging.makeLogRecord({"msg": json.dumps([round(self.now()), free, used, round(pause, 1)])}))
        if free is not None and free < LOW and not self.low:
            self.low = True
            log.warning("Low on memory: %s MB free, and the bot is using %s MB.", free, used)
        elif free is not None and free > FINE and self.low:
            self.low = False
            log.info("Memory is fine again: %s MB free.", free)
        self._sign(free=free)

    def _sign(self, **more):
        """Swapped in whole and pushed to the disk, so a crash can't leave half a file."""
        new = self.folder / "alive.new"
        with open(new, "w") as f:
            json.dump({"t": self.now(), "started": self.started, "version": self.version, **more}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, self.alive)
        for handler in (self.events, self.readings):
            if handler.stream:
                os.fsync(handler.stream.fileno())

    # ---------- reading ----------
    def _lines(self, handler):
        """Newest first."""
        for n in range(handler.backupCount + 1):
            try:
                with open(handler.baseFilename + (f".{n}" if n else ""), encoding="utf-8") as f:
                    lines = f.readlines()
            except OSError:
                continue
            for line in reversed(lines):
                try:
                    yield json.loads(line)
                except ValueError:
                    pass  # cut off by a crash

    def read(self, problems=False, find="", before=0, limit=100):
        found, find = [], find.lower()
        for x in self._lines(self.events):
            if before and x["t"] >= before or problems and x["level"] == "INFO" or find and find not in x["text"].lower():
                continue
            if len(found) == limit:
                return {"events": found, "more": True}
            found.append(x)
        return {"events": found, "more": False}

    def health(self):
        now, hours, crashes = self.now(), {}, 0
        for t, free, _, pause in self._lines(self.readings):
            if t < now - 86400:
                break
            low, long = hours.get(int(t // 3600), (None, 0))
            hours[int(t // 3600)] = (free if low is None or free is not None and free < low else low, max(long, pause))
        for x in self._lines(self.events):
            if x["t"] < now - 7 * 86400:
                break
            crashes += x.get("mark") == "crash"
        return {"started": self.started, "free": memory()[0], "crashes": crashes,
                "hours": [[h * 3600, *hours[h]] for h in sorted(hours)]}
