"""The files browsers download: the page itself, its script, its styles and its icons.

The script is written as small files in static/js, joined here in this order, so browsers still download just one.
Each file's address includes a fingerprint of what's in it, like /static/app.js?v=1a2b3c4d5e. Browsers can then
keep it for a year without asking again, and an update gets a new address, so nobody is left with an old copy.
"""
import gzip
import hashlib
import mimetypes
import re
from pathlib import Path

STATIC = Path(__file__).parent / "static"
SCRIPTS = ("core", "pieces", "queues", "pcards", "leaderboard", "player", "transcripts", "matches", "log", "staff", "landing", "features", "support", "icons", "sidemenu", "plot", "roll", "motion", "drawing", "actions",
           "background")
KINDS = {"app.js": "text/javascript", "style.css": "text/css", "favicon.png": "image/png",
         "apple-touch-icon.png": "image/png", "favicon.ico": "image/x-icon", "lab.svg": "image/svg+xml"}
_kept = {}  # name: (when its files last changed, content, fingerprint)


def load(name):
    """A file's content and fingerprint. Reads it again only if it changed, so edits show up without a restart."""
    paths = [STATIC / "js" / f"{n}.js" for n in SCRIPTS] if name == "app.js" else [STATIC / name]
    changed = [p.stat().st_mtime_ns for p in paths]
    if name not in _kept or _kept[name][0] != changed:
        content = b"".join(p.read_bytes() for p in paths)
        _kept[name] = changed, content, hashlib.sha256(content).hexdigest()[:10]
    return _kept[name][1:]


def index():
    """The page, with each file's address pointing at its latest version."""
    return re.sub(r'(?<=")(?:/static)?/([\w.-]+)(?=")', lambda m: f"{m[0]}?v={load(m[1])[1]}" if m[1] in KINDS else m[0],
                  (STATIC / "index.html").read_text(encoding="utf-8")).replace("{CHARTS}", f"/lab-files/{lab_version()}/charts.js")  # both halves share the graphs


def version():
    """Changes whenever the script or styles do, so open tabs know to load the new ones."""
    return load("app.js")[1] + load("style.css")[1]


# ---------- Replay Copilot: its own small site under /lab ----------
LAB = STATIC / "lab"
def lab_version():
    """Part of every lab file's address, so browsers keep the files until an update. port.py writes it."""
    mark = LAB / "version"
    return mark.read_text() if mark.exists() else f"dev{max(int(f.stat().st_mtime) for f in LAB.iterdir())}"  # not packed yet: follows your edits


def lab_film(name):
    """Where a picture or film is. These are streamed from the disk, because a film is too big to hold in memory for everyone watching."""
    path = (LAB / name).resolve()
    return path if path.suffix in (".webp", ".webm") and path.is_relative_to(LAB.resolve()) and path.is_file() else None


def lab_file(name, accepts="gzip"):
    """(content, type, encoding). port.py packs every file ahead of time, so the server only has to send them."""
    path = (LAB / name).resolve()
    if not path.is_relative_to(LAB.resolve()) or not path.is_file() or path.suffix not in (".js", ".css", ".svg", ".glb"):
        return None
    how, end = ("zstd", ".zst") if "zstd" in accepts else ("gzip", ".gz")
    kind = {".js": "text/javascript", ".glb": "model/gltf-binary"}.get(path.suffix) or mimetypes.guess_type(name)[0]
    packed = path.with_name(path.name + end)
    return (packed.read_bytes(), kind, how) if packed.exists() else (gzip.compress(path.read_bytes(), 6, mtime=0), kind, "gzip")  # not packed yet, like in a fresh copy of the code


def lab_page():
    return (LAB / "lab.html").read_text(encoding="utf-8").replace("{FILES}", f"/lab-files/{lab_version()}")
