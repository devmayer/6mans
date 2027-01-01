"""Draws a finished match's report card as a picture."""
import hashlib
import io
import json
import threading
import unicodedata
from pathlib import Path

from .blackbox import costly, memory
from .rules import TEAMS, TIE

W = 1280  # wider when teams are bigger than three
DESIGN = 2  # goes up when the card looks different, so cards already posted are drawn again
BLUE, ORANGE = SIDES = ("#1f8fe0", "#f0641e")
BACK, PANEL, RULE, CHEVRON = "#11151a", "#0b0e12", "#05070a", "#191e24"
ROOMY = 70  # MB free before drawing at twice the size, which takes about 30
GOLD, TEXT, SOFT, GREY = "#ffc02e", "#ffffff", "#c9c9cf", "#8d9299"
STATS = (("SCORE", "score"), ("GOALS", "goals"), ("ASSISTS", "assists"), ("SHOTS", "shots"), ("SAVES", "saves"))
HERE = Path(__file__).parent / "static"
# The server's image has Montserrat, with wider fonts for names it can't write. Windows ones are for trying it at home.
FONTS = {"bold": ("Montserrat-Bold.otf", "Montserrat-Bold.ttf", "segoeuib.ttf"),
         "medium": ("Montserrat-Medium.otf", "Montserrat-Medium.ttf", "segoeui.ttf"),
         "italic": ("Montserrat-BoldItalic.otf", "Montserrat-BoldItalic.ttf", "segoeuiz.ttf")}
WIDER = ("DejaVuSans-Bold.ttf", "wqy-microhei.ttc", "msyhbd.ttc")
drawing = threading.Lock()  # one at a time: the server is small


def signature(m):
    """Changes whenever the card would look different."""
    seen = [DESIGN, m["queue"], m["winner"], m["best_of"], m["score"], m["mvp"], m["games"], [[p[k] for k in ("id", "name", "team", "mmr", "after", "game_stats")] for p in m["players"]]]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()[:12]


def clean(name):
    return "".join(c for c in unicodedata.normalize("NFKC", name) if c.isprintable()).strip()


class Pen:
    def __init__(self, width, height):
        from PIL import Image, ImageDraw, ImageFont  # only loaded for a card, since the server is small
        self.Image, self.ImageDraw, self.ImageFont, self.fonts = Image, ImageDraw, ImageFont, {}
        free = memory()[0]
        self.s = 2 if width * height <= 1_950_000 and (free is None or free >= ROOMY) else 1  # drawn at twice the size, then halved so edges are smooth, if there's memory for it
        self.image = Image.new("RGB", (width * self.s, height * self.s), BACK)
        self.draw = ImageDraw.Draw(self.image)

    def font(self, names, size):
        key = names, size
        if key not in self.fonts:
            for name in names:
                try:
                    self.fonts[key] = self.ImageFont.truetype(name, round(size * self.s))
                    break
                except OSError:
                    continue
            else:
                self.fonts[key] = None
        return self.fonts[key]

    def can_write(self, font, text):
        blank = bytes(font.getmask("\U0010fffe"))
        return all(c == " " or bytes(font.getmask(c)) != blank for c in set(text))

    def pick(self, text, style, size):
        """A font with every letter of the text, and what can be written of it."""
        first = self.font(FONTS[style], size) or self.ImageFont.load_default(size * self.s)
        options = [first, *(f for f in (self.font((n,), size) for n in WIDER) if f)]
        for font in options:
            if self.can_write(font, text):
                return font, text
        best = max(options, key=lambda f: sum(self.can_write(f, c) for c in text))
        return best, "".join(c for c in text if self.can_write(best, c)).strip()

    def text(self, x, y, text, size=18, style="bold", fill=TEXT, anchor="mm", room=None, spacing=0):
        font, text = self.pick(text, style, size)
        text = text or "Player"
        while room and font.getlength(text) > room * self.s and size > 11:
            size -= 1
            font, _ = self.pick(text, style, size)
        if room and font.getlength(text) > room * self.s:
            while len(text) > 1 and font.getlength(text + "…") > room * self.s:
                text = text[:-1]
            text += "…"
        if not spacing:
            return self.draw.text((x * self.s, y * self.s), text, font=font, fill=fill, anchor=anchor)
        width = sum(font.getlength(c) for c in text) + spacing * self.s * (len(text) - 1)
        left = x * self.s - {"l": 0, "m": width / 2, "r": width}[anchor[0]]
        for c in text:
            self.draw.text((left, y * self.s), c, font=font, fill=fill, anchor="l" + anchor[1])
            left += font.getlength(c) + spacing * self.s

    def box(self, x, y, w, h, fill, r=0, corners=None):
        at = [round(x * self.s), round(y * self.s), round((x + w) * self.s) - 1, round((y + h) * self.s) - 1]
        if at[2] >= at[0] and at[3] >= at[1]:
            self.draw.rounded_rectangle(at, r * self.s, fill=fill, corners=corners)

    def glow(self, x, y, w, h, color, left):
        """A colour that's strongest at the outside edge."""
        shade = self.Image.linear_gradient("L").rotate(270 if left else 90).resize((round(w * self.s), h * self.s))
        self.image.paste(color, (round(x * self.s), y * self.s), shade.point([int(v * .8) + 10 for v in range(256)]))

    def logo(self, x, y, size):
        n = size * self.s
        picture = self.Image.open(HERE / "apple-touch-icon.png").convert("RGB").resize((n, n))
        mask = self.Image.new("L", (n, n))
        self.ImageDraw.Draw(mask).ellipse([0, 0, n - 1, n - 1], fill=255)
        self.image.paste(picture, (round(x * self.s), round(y * self.s)), mask)

    def icon(self, path, x, y, size, dim=False):
        n = round(size * self.s)
        picture = self.Image.open(path).convert("RGBA").resize((n, n))
        shape = picture.getchannel("A")
        self.image.paste(picture.convert("RGB"), (round(x * self.s), round(y * self.s)), shape.point([v // 3 for v in range(256)]) if dim else shape)

    def save(self):
        out = io.BytesIO()
        (self.image.reduce(2) if self.s == 2 else self.image).save(out, "PNG")
        return out.getvalue()


def draw(m, where="", site=""):
    """PNG bytes for a finished match, given its view from the engine."""
    with drawing, costly(f"Report card for match #{m['id']}"):
        return _draw(m, where, site)


def headline(m):
    """What goes in each team's square, the line under them, and whether games are missing."""
    games, w = m["games"], m["winner"]
    won = [sum(g["winner"] == t for g in games) for t in (0, 1)]
    if w == TIE:
        return won, "IT'S A TIE", False
    said = f"{TEAMS[w]} wins".upper()
    if m["best_of"] == 1 and len(games) == 1:
        return games[0]["score"], said, False
    score = m["score"] or won
    if score[w] > m["best_of"] // 2 and score[w] > score[1 - w]:
        return score, f"{said} {score[w]}-{score[1 - w]}", sum(won) < sum(score)
    return ["W" if t == w else "L" for t in (0, 1)], said, True  # the replays don't add up to the series


def _draw(m, where, site):
    stat = lambda p, key: (p["game_stats"] or {}).get(key, 0)
    teams = [sorted((p for p in m["players"] if p["team"] == t), key=lambda p: -stat(p, "score")) for t in (0, 1)]
    games, count = m["games"], max(1, len(m["games"]))
    side = max(440, 124 * max(map(len, teams)))
    width, deep = 2 * side + 400, max(158, count * 25 + 26)
    height, mid, top, low, bar = 806 + deep, side + 200, 52, 226, 112
    pen = Pen(width, height)
    k = pen.s
    for x in range(75, mid + 200, 150):
        for turn in (1, -1):
            c = mid + turn * x
            pen.draw.line([(c * k, low * k), ((c + turn * 90) * k, (height / 2 + 90) * k), (c * k, (height - 50) * k)],
                          fill=CHEVRON, width=34 * k, joint="curve")

    # Header: who won, and each player's name over their column.
    squares, said, missing = headline(m)
    pen.box(0, 0, width, top - 4, PANEL)
    pen.text(mid, 24, "  |  ".join(x for x in (clean(where), clean(m["queue"]), f"Match #{m['id']}") if x).upper(), 17,
             fill="#a9c9ea", room=width - 80)
    for t in (0, 1):
        pen.glow(t * mid, top, mid, low - top, SIDES[t], t == 0)
        pen.box(t * mid, top - 4, mid, 4, SIDES[t])
        x = mid + 118 if t else mid - 190
        pen.box(x, top, 72, 80, SIDES[t])
        pen.text(x + 36, top + 40, str(squares[t]), 46, room=64)
        pen.text(x + 100 if t else x - 28, top + 42, TEAMS[t].upper(), 30, anchor="lm" if t else "rm")
    pen.box(mid - 118, top, 236, 80, PANEL)
    pen.text(mid, top + 28, "FINAL", 24)
    pen.text(mid, top + 56, f"BEST OF {m['best_of']}" if m["best_of"] > 1 else "SINGLE GAME", 14, fill=SOFT)
    pen.box(mid - 190, top + 88, 380, 32, PANEL, r=6)
    pen.text(mid, top + 104, said, 18, fill=GOLD, room=360)
    columns = []
    for t in (0, 1):
        wide = min(side / len(teams[t]), 190) if teams[t] else 190
        left = (mid + 150 if t else 50) + (side - wide * len(teams[t])) / 2
        pen.box(mid + 130 if t else 0, low - 4, mid - 130, 4, SIDES[t])
        for i, p in enumerate(teams[t]):
            x = left + wide * (i + .5)
            columns.append((t, p, x, wide))
            pen.text(x, low - 26, clean(p["name"]).upper() or "PLAYER", 19, room=wide - 14)
            if p["id"] == m["mvp"]:
                pen.box(x - 28, low - 67, 56, 22, GOLD, r=11)
                pen.text(x, low - 56, "MVP", 14, fill="#1b1b1c")

    # Everyone's totals, with a line in the middle split by each team's share.
    y = low + 44
    for label, key in STATS:
        for _, p, x, _ in columns:
            pen.text(x, y, str(p["game_stats"][key]) if p["game_stats"] else "–", 28)
        pen.text(mid, y - 4, label, 20, fill=GREY, spacing=1.5)
        pen.box(50, y + 27, side + 38, 2, RULE)
        pen.box(mid + bar, y + 27, side + 38, 2, RULE)
        both = [sum(stat(p, key) for p in team) for team in teams]
        if sum(both):
            cut = mid - bar + 2 * bar * both[0] / sum(both)
            for t, (a, b) in enumerate(((mid - bar, cut), (cut, mid + bar))):
                more = both[t] >= both[1 - t]
                pen.box(a, y + (26 if more else 27), b - a, 5 if more else 3, SIDES[t])
            pen.box(cut - 1.5, y + 21, 3, 15, TEXT)
        else:
            pen.box(mid - bar, y + 27, 2 * bar, 3, "#3a4048")
        y += 66
    pen.text(mid, y, "MMR", 20, fill=GREY, spacing=1.5)
    for _, p, x, _ in columns:
        if p["delta"] is None:
            pen.text(x, y, str(p["mmr"] if p["after"] is None else p["after"]), 24)
        else:
            pen.text(x, y - 10, str(p["after"]), 24)
            pen.text(x, y + 17, f"{p['delta']:+d}", 16, fill="#4fe39a" if p["delta"] > 0 else "#ff8590" if p["delta"] < 0 else SOFT)

    # Each player's points in every game, on one scale, around the games' scores.
    y += 62
    floor = y + deep - 2
    pen.box(50, y - 12, width - 100, 2, RULE)
    pen.text(mid, y + 14, "GAME BY GAME", 16, fill=GREY, spacing=1.5)
    pen.text(mid, y + 34, "Bars show each player's points", 12, "medium", GREY)
    points = [[(g.get("stats") or {}).get(p["id"], {}).get("score") for g in games] for _, p, *_ in columns]
    highest = max((v or 0 for row in points for v in row), default=0) or 1
    for (t, _, x, wide), row in zip(columns, points):
        slot = min((wide - 18) / count, 52)
        best = max((v or 0 for v in row), default=0)
        for n, v in enumerate(row):
            at, tall, thick = x + slot * (n + .5 - count / 2), (deep - 46) * (v or 0) / highest, min(30, slot * .62)
            pen.box(at - thick / 2, floor - tall, thick, tall, SIDES[t], r=min(4, tall / 2), corners=(True, True, False, False))
            if v is None or count <= 4 or v == best:
                top_one = v is not None and v == best
                pen.text(at, floor - tall - 11, "–" if v is None else str(v), 13, "bold" if top_one else "medium", TEXT if top_one else SOFT)
            pen.text(at, floor + 14, f"G{n + 1}" if slot >= 17 else str(n + 1), 11, "medium", GREY)
        pen.box(x - slot * count / 2, floor, slot * count, 1, "#77757a")
    step = min(30, (deep - 48) / count)
    for n, g in enumerate(games):
        at = y + 50 + (deep - 48 - step * count) / 2 + step * (n + .5)
        pen.text(mid - 78, at, f"G{n + 1}", 13, "medium", GREY)
        pen.text(mid, at, "-", 17, "medium", GREY)
        for t in (0, 1):
            won = g["winner"] == t
            pen.text(mid + 14 if t else mid - 14, at, str(g["score"][t]), 19, "bold" if won else "medium", TEXT if won else GREY, "lm" if t else "rm")
        if g["winner"] in (0, 1):
            pen.box(mid + 72, at - 6, 12, 12, SIDES[g["winner"]], r=6)

    if missing:
        pen.text(40, height - 50, "Some games have no replay, so these stats are only part of the match.", 14, "medium", SOFT, "lm", room=width - 420)
    pen.logo(width - 92, height - 76, 52)
    pen.text(width - 104, height - 50, clean(site), 16, "medium", SOFT, "rm", room=240) if clean(site) else None
    pen.box(0, height - 6, width, 6, GOLD)
    return pen.save()


UP, DOWN, TRACK = "#4fe39a", "#ff8590", "#2a3038"


def draw_stats(p, where="", site=""):
    """A picture of how someone is doing in one queue, for the My Stats button: a file ready to send. Looks like the report cards."""
    with drawing, costly("My Stats picture"):
        return io.BytesIO(_draw_stats(p, where, site))


def _draw_stats(p, where, site):
    c, width, side = p["climb"], 1000, 50
    height, top, low = 616 if c else 470, 52, 206
    pen, mid = Pen(width, height), width / 2
    k = pen.s
    for x in range(75, 700, 150):
        for turn in (1, -1):
            a = mid + turn * x
            pen.draw.line([(a * k, low * k), ((a + turn * 90) * k, (height / 2 + 90) * k), (a * k, (height - 50) * k)],
                          fill=CHEVRON, width=34 * k, joint="curve")
    icons = lambda rank: HERE / "ranks" / f"{rank['icon']}.png" if rank and rank["icon"] else None

    # Header: who it is on the blue side, their MMR on the orange one.
    pen.box(0, 0, width, top - 4, PANEL)
    pen.text(mid, 24, "  |  ".join(x for x in (clean(where), clean(p["queue"]), "Player stats") if x).upper(), 17, fill="#a9c9ea", room=width - 80)
    for t in (0, 1):
        pen.glow(int(t * mid), top, int(mid), low - top, SIDES[t], t == 0)
        pen.box(t * mid, top - 4, mid, 4, SIDES[t])
        pen.box(t * mid, low - 4, mid, 4, SIDES[t])
    at = side
    if icons(p["rank"]):
        pen.icon(icons(p["rank"]), side, top + 27, 98)
        at += 122
    pen.text(at, top + 56, clean(p["name"]).upper() or "PLAYER", 34, anchor="lm", room=670 - at)
    pen.text(at, top + 96, f"#{p['position']} OF {p['players']}", 20, fill=SOFT, anchor="lm")
    played, day = bool(p["day"]["points"]), p["day"]["change"]
    pen.box(width - side - 230, top + 22, 230, 106, PANEL)
    pen.text(width - side - 115, top + 62, str(p["mmr"]), 54, room=200)
    pen.text(width - side - 115, top + 108, f"MMR  ({day:+d} PAST 24H)" if played else "MMR", 14, fill=UP if played and day > 0 else DOWN if played and day < 0 else SOFT, room=214)

    y = low + 42
    if c:  # every rank along one line, filled up to where they are
        pen.text(mid, y, climb_line(c), 20, fill=GOLD, room=width - 2 * side)
        x0, x1, line = side + 34, width - side - 34, y + 62
        here, last = x0 + (x1 - x0) * c["at"], len(c["ranks"]) - 1
        pen.box(x0, line - 6, x1 - x0, 12, TRACK, r=6)
        pen.box(x0, line - 6, max(12, here - x0), 12, c["ranks"][c["level"]]["color"], r=6)
        for i, r in enumerate(c["ranks"]):
            x = x0 + (x1 - x0) * i / last
            if icons(r):
                pen.icon(icons(r), x - 22, line - 22, 44, dim=i > c["level"])
            else:
                pen.box(x - 11, line - 11, 22, 22, r["color"] if i <= c["level"] else TRACK, r=11)
            if i:
                pen.text(x, line + 40, str(r["from"]), 16, "bold" if i == c["level"] + 1 else "medium", TEXT if i == c["level"] + 1 else GREY)
        # A pointer above the line, so it never covers a rank.
        pen.draw.polygon([((here - 10) * k, (line - 40) * k), ((here + 10) * k, (line - 40) * k), (here * k, (line - 27) * k)], fill=TEXT)
        pen.box(side, line + 66, width - 2 * side, 2, RULE)
        y = line + 100
    streak = p["streak"]
    boxes = (("RECORD", f"{p['wins']}-{p['losses']}" + (f"-{p['ties']}" if p["ties"] else "")), ("WIN RATE", f"{p['win_rate']}%"),
             ("STREAK", f"{abs(streak)} {'WIN' if streak > 0 else 'LOSS'}{'' if abs(streak) == 1 else 'S' if streak > 0 else 'ES'}" if streak else "–"),
             ("PEAK MMR", str(p["peak"])))
    each = 430 / len(boxes)
    for i, (label, value) in enumerate(boxes):
        x = width - side - each * (len(boxes) - i - .5)
        pen.text(x, y, label, 14, fill=GREY, spacing=1)
        pen.text(x, y + 48, value, 24, room=each - 10)
    pen.text(side, y, "LAST MATCHES, NEWEST FIRST", 14, fill=GREY, anchor="lm", spacing=1)
    for i, m in enumerate(p["last"]):
        x, tone = side + i * 84, UP if m["won"] > 0 else DOWN if m["won"] < 0 else SOFT
        pen.box(x, y + 20, 76, 58, PANEL)
        pen.box(x, y + 74, 76, 4, tone)
        pen.text(x + 38, y + 36, "WIN" if m["won"] > 0 else "LOSS" if m["won"] < 0 else "TIE", 14, fill=tone)
        pen.text(x + 38, y + 57, f"{round(m['delta']):+d}", 18)
    pen.logo(width - 92, height - 72, 48)
    pen.text(width - 104, height - 48, clean(site), 16, "medium", SOFT, "rm", room=240) if clean(site) else None
    pen.box(0, height - 6, width, 6, GOLD)
    return pen.save()


def climb_line(c):
    """What's left to the next rank, in the card's capitals."""
    return f"{c['left']} MMR TO RANK {c['next']}, ABOUT {c['wins']} WIN{'' if c['wins'] == 1 else 'S'}".upper() if c["next"] else f"TOP RANK, {c['over']} MMR ABOVE WHERE {c['ranks'][-1]['name']} STARTS".upper()
