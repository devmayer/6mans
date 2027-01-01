"""Fixing what has already happened: results, substitutes and player stats. Mixed into Engine."""
import csv
import hashlib
import io
import json
import logging

from .rating import settled
from .rules import ACTIVE, TEAMS, TIE, QueueError

log = logging.getLogger("inhouse.corrections")
REPLAY_WINDOW = 7 * 86400  # how long after a match its replays can be added
MOST_REPLAYED = 1000  # later matches one correction may recalculate
STATS = {"mmr": "MMR", "peak": "Peak MMR", "wins": "Wins", "losses": "Losses", "ties": "Ties", "games": "Games",
         "streak": "Streak", "best_streak": "Best win streak", "mvps": "MVPs"}
ACTIONS = ("set", "add", "subtract", "multiply", "reset")
SHEET = ("player_id", "name", *STATS, "check")


class _Undo(Exception):
    pass


class Corrections:
    # ---------- trying a change without keeping it ----------
    def _all_records(self):
        return {(r["queue_id"], r["season"], r["user_id"]): (round(r["mmr"]), r["wins"], r["losses"], r["ties"])
                for r in self._all("SELECT * FROM ratings")}

    def _all_changes(self):
        found = {}
        for r in self._all("SELECT m.id, m.phase, m.winner, p.user_id, p.before, p.after FROM matches m "
                           "JOIN match_players p ON p.match_id=m.id WHERE m.phase IN ('done','cancelled')"):
            found.setdefault(r["id"], []).append(tuple(r))
        return found

    def preview(self, change):
        """What change() would do to matches and players. Nothing is kept."""
        if self._depth:
            raise RuntimeError("a preview can't run inside another change")
        old, matches = self._all_records(), self._all_changes()
        try:
            with self.tx():
                change()
                new, after = self._all_records(), self._all_changes()
                raise _Undo
        except _Undo:
            pass
        players = []
        for key in new.keys() | old.keys():
            was, now = old.get(key), new.get(key)
            if was == now:
                continue
            was = was or (now[0], 0, 0, 0)
            now = now or was
            players.append({**self.user_view(key[2]), "mmr": [was[0], now[0]], "record": [list(was[1:]), list(now[1:])]})
        players.sort(key=lambda p: (-abs(p["mmr"][1] - p["mmr"][0]), p["name"].lower()))
        return {"matches": sum(matches.get(mid) != rows for mid, rows in after.items()), "players": players}

    # ---------- finished matches ----------
    def replace_player(self, mid, out, new, actor):
        """Give a finished match's result to the person who really played, then replay what came after."""
        out, new = str(out), str(new)
        with self.tx():
            m = self.match(mid)
            if m["phase"] in ACTIVE:
                raise QueueError("That match is still on. Use /sub to swap a player.")
            if m["phase"] != "done":
                raise QueueError("That match was cancelled, so there's no result to move.")
            ids = self._ids(mid)
            if out not in ids:
                raise QueueError("The player to replace isn't in that match.")
            if new in ids:
                raise QueueError(f"{self.user(new)['name']} already played in that match.")
            self.user(new)
            data = json.loads(m["data"])
            if data.get("old"):
                data["old"]["change"] = {new if u == out else u: v for u, v in data["old"]["change"].items()}
            if "captains" in data:
                data["captains"] = [new if c == out else c for c in data["captains"]]
            start = self._rating_at(m, new)
            self._set(mid, data=data)
            self._run("UPDATE match_players SET user_id=? WHERE match_id=? AND user_id=?", new, mid, out)
            self._run("UPDATE game_stats SET user_id=? WHERE match_id=? AND user_id=?", new, mid, out)
            self._run("DELETE FROM votes WHERE match_id=? AND user_id=?", mid, out)
            self._run("UPDATE votes SET choice=? WHERE match_id=? AND kind='mvp' AND choice=? AND user_id<>?",
                      new, mid, out, new)
            self._correct(self.match(mid), m["winner"], swap=(out, new, start))
            self._emit("user", out)
            self.audit(actor, f"match #{mid}: moved the result from {self.user(out)['name']} to {self.user(new)['name']}")

    def revert(self, mid, actor):
        """Undo a finished match: its MMR and record changes go, and it can be restored."""
        with self.tx():
            m = self.match(mid)
            data = json.loads(m["data"])
            if m["phase"] != "done":
                raise QueueError("That match has already been reverted." if m["phase"] == "cancelled" else "That match isn't finished.")
            if data.get("imported"):
                raise QueueError("That match came from the old bot, so it can't be reverted.")
            kept = {"winner": m["winner"], "score": data.get("score")}
            self.set_result(mid, None, actor)
            self._set(mid, data={**json.loads(self.match(mid)["data"]), "reverted": kept, "reason": "Reverted by staff"})

    def restore(self, mid, actor):
        """Bring back the result of a match that was reverted."""
        with self.tx():
            m = self.match(mid)
            kept = json.loads(m["data"]).get("reverted")
            if m["phase"] != "cancelled" or not kept:
                raise QueueError("That match isn't reverted.")
            self.set_result(mid, kept["winner"], actor)
            if kept["score"]:
                self._set(mid, data={**json.loads(self.match(mid)["data"]), "score": kept["score"]})

    def _rating_at(self, m, uid):
        """Someone's rating when a match was played, going by the matches either side of it."""
        for column, sign, order in (("after", "<", "DESC"), ("before", ">", "ASC")):
            row = self._one(f"SELECT p.{column} mmr, p.sigma_{column} sigma, m.finished_at FROM matches m JOIN match_players p "
                            f"ON p.match_id=m.id WHERE m.ladder=? AND m.season=? AND m.phase='done' AND p.user_id=? "
                            f"AND p.after IS NOT NULL AND (m.finished_at, m.id){sign}(?,?) "
                            f"ORDER BY m.finished_at {order}, m.id {order} LIMIT 1",
                            m["ladder"], m["season"], uid, m["finished_at"], m["id"])
            if row:
                return row["mmr"], row["sigma"]
        return self.rating(m["queue_id"], uid, m["season"], m["ladder"])

    def _rerate(self, match, result, before):
        """A match's ratings again. Matches from another bot keep the size of the change that bot gave."""
        data = json.loads(match["data"])
        if not data.get("imported"):
            return self._rate(match, result, before)
        rows = {p["user_id"]: p for p in self.players(match["id"])}
        old = data.get("old")
        if not old:
            old = {"winner": match["winner"], "change": {u: p["after"] - p["before"] for u, p in rows.items()}}
            if result != match["winner"]:
                self._set(match["id"], data={**data, "old": old})
        if old["winner"] == TIE and result != TIE:
            return self._rate(match, result, before)
        sign = 0 if result == TIE and old["winner"] != TIE else 1 if result == old["winner"] else -1
        floor = json.loads(match["config"])["mmr_floor"]
        return {u: (max(min(floor, before[u][0]), before[u][0] + sign * old["change"][u]), p["sigma_after"])
                for u, p in rows.items()}

    def _correct(self, m, winner, swap=None):
        """Re-score or void a match, then replay the season's later matches on top.

        Ratings staff set by hand in between are kept as they were set.
        """
        if not json.loads(m["data"]).get("ranked", True):
            if winner is None:
                self._cancel(m["id"], "Voided by staff")
            else:
                self._set(m["id"], winner=winner)
            return
        qid, season, lid = m["queue_id"], m["season"], m["ladder"]
        later = [r for r in self._all(
            "SELECT * FROM matches WHERE ladder=? AND season=? AND phase='done' AND (finished_at>? OR "
            "(finished_at=? AND id>=?)) ORDER BY finished_at, id",
            lid, season, m["finished_at"], m["finished_at"], m["id"]) if json.loads(r["data"]).get("ranked", True)]
        if len(later) - 1 > MOST_REPLAYED:
            raise QueueError(f"{len(later) - 1} later matches would need recalculating, and {MOST_REPLAYED} is the most "
                             "I'll do at once. Nothing was changed.")
        now, was = {}, {}  # each player's replayed and originally stored rating so far

        def carry(uid, stored):
            """The replayed rating, if nothing else touched the stored one since their last match."""
            if uid not in now:
                return stored
            if abs(was[uid][0] - stored[0]) > 1e-6 or abs(was[uid][1] - stored[1]) > 1e-9:
                return stored
            return now[uid]

        for match in later:
            mid, rows, first = match["id"], self.players(match["id"]), match["id"] == m["id"]
            before = {}
            for p in rows:
                uid = p["user_id"]
                if first and swap and uid == swap[1]:
                    before[uid] = was[uid] = swap[2]
                    was[swap[0]], now[swap[0]] = (p["after"], p["sigma_after"]), (p["before"], p["sigma_before"])
                else:
                    before[uid] = carry(uid, (p["before"], p["sigma_before"]))
                    was[uid] = (p["after"], p["sigma_after"])
            if first and winner is None:
                self._cancel(mid, "Voided by staff")
                for uid in before:
                    self._save_change(mid, uid, (None, None), (None, None))
                now.update(before)
                continue
            result = winner if first else match["winner"]
            after = self._rerate(match, result, before)
            self._set(mid, winner=result)
            for uid in before:
                self._save_change(mid, uid, before[uid], after[uid])
            now.update(after)
        for uid in now:
            stored = self.rating(qid, uid, season, lid)
            fresh = carry(uid, stored)
            if fresh != stored or (swap and uid == swap[1]):
                self._put_rating(lid, season, uid, *fresh)
            self._recount(lid, season, uid)

    def cap_past_matches(self):
        """Once: work out the matches this bot has already rated again, now that one match can only move someone so far.

        Matches from another bot keep the changes that bot gave, and ratings staff set by hand stay as they were set.
        """
        if self.get_meta("capped"):
            return
        with self.tx():
            first = {}
            for r in self._all("SELECT * FROM matches WHERE phase='done' ORDER BY finished_at, id"):
                data = json.loads(r["data"])
                if data.get("ranked", True) and not data.get("imported"):
                    first.setdefault((r["ladder"], r["season"]), r)
            for m in first.values():
                try:
                    self._correct(m, m["winner"])
                except QueueError as error:  # too many to do at once
                    log.warning("Kept old MMR changes: %s", error)
            if first:
                self.set_meta("result_buttons", 0)  # show the new numbers on the results already posted
                self.audit("system", "limited how much MMR past matches moved people")
            self.set_meta("capped", 1)

    # ---------- editing stats by hand ----------
    def _hand_edits(self, lid, season, uid):
        row = self._one("SELECT data FROM edits WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
        return json.loads(row["data"]) if row else {}

    def board(self, qid):
        """What stat edits work on: a stats pool, its season, its starting MMR and a name for the log."""
        q = self.queue(qid)
        return q["ladder"], q["season"], json.loads(q["config"])["start_mmr"], q["name"]

    def _numbers(self, board, uid):
        """A player's current stats, as the staff tools show and edit them."""
        lid, season, start, _ = board
        r = self._one("SELECT * FROM ratings WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
        if not r:
            old = self._one("SELECT mmr FROM ratings WHERE queue_id=? AND user_id=? AND season<? ORDER BY season DESC LIMIT 1",
                            lid, uid, season)
            mmr = round(old["mmr"]) if old else start
            return {**dict.fromkeys(STATS, 0), "mmr": mmr, "peak": mmr}
        return {"mmr": round(r["mmr"]), "peak": round(r["peak"]), "wins": r["wins"], "losses": r["losses"],
                "ties": r["ties"], "games": r["wins"] + r["losses"] + r["ties"], "streak": r["streak"],
                "best_streak": r["best_streak"], "mvps": self.mvps(lid, season, uid)}

    def mvps(self, lid, season, uid):
        won = sum(self.mvp(r["match_id"]) == uid for r in self._all(
            "SELECT DISTINCT v.match_id FROM votes v JOIN matches m ON m.id=v.match_id WHERE v.kind='mvp' AND v.choice=? "
            "AND m.phase='done' AND m.ladder=? AND m.season=?", uid, lid, season))
        return max(0, won + self._hand_edits(lid, season, uid).get("mvps", 0))

    def plan_edits(self, board, uids, changes):
        """[{id, name, before, after}] for changes like {"wins": ("add", 2)}. Checked, but not saved."""
        plan = []
        for stat, (action, value) in changes.items():
            if stat not in STATS or action not in ACTIONS:
                raise QueueError("Pick a stat and what to do with it.")
            if action != "reset" and not (isinstance(value, (int, float)) and abs(value) <= 1e6):
                raise QueueError(f"Enter a sensible number for {STATS[stat]}.")
        if not changes or not uids:
            raise QueueError("Pick at least one player and one stat.")
        for uid in dict.fromkeys(map(str, uids)):
            name, before = self.user(uid)["name"], self._numbers(board, uid)
            after = dict(before)
            for stat, (action, value) in changes.items():
                start = board[2] if stat == "mmr" else None if stat == "peak" else 0
                after[stat] = {"set": lambda: value, "add": lambda: before[stat] + value,
                               "subtract": lambda: before[stat] - value, "multiply": lambda: before[stat] * value,
                               "reset": lambda: start}[action]()
            if after["peak"] is None:
                after["peak"] = after["mmr"]
            after = {k: round(v) for k, v in after.items()}
            if "mmr" in changes and "peak" not in changes:
                after["peak"] = max(after["peak"], after["mmr"])
            played = after["wins"] + after["losses"]
            if "games" in changes and "ties" not in changes:
                after["ties"] = after["games"] - played
            if "games" not in changes:
                after["games"] = played + after["ties"]
            if "streak" in changes and "best_streak" not in changes:
                after["best_streak"] = max(after["best_streak"], after["streak"])
            wrong = (f"{after['wins']} wins, {after['losses']} losses and {after['ties']} ties don't add up to "
                     f"{after['games']} games." if after["games"] != played + after["ties"] else
                     "Wins, losses, ties, peak streak and MVPs can't go below zero."
                     if min(after[k] for k in ("wins", "losses", "ties", "best_streak", "mvps")) < 0 else
                     "Peak MMR can't be lower than MMR." if after["peak"] < after["mmr"] else
                     "Best win streak can't be lower than the streak." if after["best_streak"] < after["streak"] else
                     "MMR is out of range." if max(abs(after["mmr"]), abs(after["peak"])) > 100000 else "")
            if wrong:
                raise QueueError(f"{name}: {wrong}")
            if after != before:
                plan.append({"id": uid, "name": name, "before": before, "after": after})
        return plan

    def apply_edits(self, board, plan, actor, source):
        """Save a plan. Someone whose stats have moved since it was made is left alone and returned."""
        skipped, saved, (lid, season, _, name) = [], [], board
        with self.tx():
            for row in plan:
                uid, old, new = row["id"], row["before"], row["after"]
                if self._numbers(board, uid) != old:
                    skipped.append(row["name"])
                    continue
                r = self._one("SELECT mmr, sigma FROM ratings WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
                mmr, sigma = tuple(r) if r else (float(old["mmr"]), settled(new["games"]))
                if new["mmr"] != old["mmr"]:
                    mmr = float(new["mmr"])
                self._put_rating(lid, season, uid, mmr, sigma)
                data = self._hand_edits(lid, season, uid)
                for k in ("wins", "losses", "ties", "mvps"):
                    data[k] = data.get(k, 0) + new[k] - old[k]
                for k in ("streak", "best_streak", "peak"):
                    if new[k] != old[k]:
                        data[k] = [new[k], self.clock()]
                self._run("INSERT OR REPLACE INTO edits VALUES(?,?,?,?)", lid, season, uid, json.dumps(data))
                self._recount(lid, season, uid)
                saved.append(f"{row['name']}: " + ", ".join(
                    f"{STATS[k]} {old[k]} to {new[k]}" for k in STATS if old[k] != new[k]))
            for line in saved:
                self.audit(actor, f"edited {name} stats ({source}), {line}")
            for q in self._all("SELECT id FROM queues WHERE ladder=? AND archived=0", lid):
                self._emit("queue", q["id"])
        return skipped

    @staticmethod
    def _seal(lid, season, uid, numbers):
        text = json.dumps([lid, season, uid, [numbers[k] for k in STATS]])
        return "c" + hashlib.sha256(text.encode()).hexdigest()[:12]

    def stats_sheet(self, qid):
        """The leaderboard as a CSV to edit. The last column records what each row was when it was downloaded."""
        board, out = self.board(qid), io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(SHEET)
        for p in self.leaderboard(qid, limit=5000):
            n = self._numbers(board, p["id"])
            name = "'" + p["name"] if p["name"][:1] in "=+-@\t\r" else p["name"]
            # Spreadsheets round long numbers, so the ID gets a letter in front.
            sheet.writerow([f"u{p['id']}", name, *(n[k] for k in STATS), self._seal(*board[:2], p["id"], n)])
        return "\ufeff" + out.getvalue()

    def read_sheet(self, qid, text):
        """(plan, names skipped because they've played or been edited since the download)."""
        board, plan, skipped, seen = self.board(qid), [], [], set()
        text = text.lstrip("\ufeff")
        head = text.split("\n", 1)[0]
        sheet = csv.DictReader(io.StringIO(text), delimiter=";" if head.count(";") > head.count(",") else ",")
        if not sheet.fieldnames or set(SHEET) - {str(f).strip() for f in sheet.fieldnames}:
            raise QueueError("That isn't the file from \"Download to edit\". Its columns have to stay as they are.")
        for line, row in enumerate(sheet, 2):
            row = {str(k).strip(): str(v or "").strip() for k, v in row.items()}
            if not any(row.values()):
                continue
            uid = row["player_id"].removeprefix("u")
            if uid in seen:
                raise QueueError(f"Row {line}: that player is in the file twice.")
            seen.add(uid)
            name, now = self.user(uid)["name"], self._numbers(board, uid)
            if row["check"] != self._seal(*board[:2], uid, now):
                skipped.append(name)
                continue
            try:
                wanted = {k: float(row[k]) for k in STATS}
                if any(v != v or abs(v) > 1e6 for v in wanted.values()):
                    raise ValueError
            except ValueError:
                raise QueueError(f"Row {line} ({name}): every stat must be a number.") from None
            changes = {k: ("set", v) for k, v in wanted.items() if v != now[k]}
            if changes:
                plan += self.plan_edits(board, [uid], changes)
        return plan, skipped


class Games:
    """Single games of a series, scored from a scoreboard screenshot or a replay."""
    COUNTS = ("score", "goals", "assists", "saves", "shots")

    def offer_game(self, mid, uid, reading, staff=False):
        """Hold what a screenshot said until it's agreed. reading: {score: [blue, orange], winner, stats, picture}."""
        with self.tx():
            m = self.match(mid)
            self.can_offer(m, uid, staff, "replays" if reading.get("replay") else "scoreboards")
            data = json.loads(m["data"])
            if reading["winner"] not in (0, 1):
                raise QueueError("I couldn't tell who won that game. Post a clearer picture, or vote for the winner.")
            self._check_new(m, data, reading)
            self._run("DELETE FROM votes WHERE match_id=? AND kind='scoreboard'", mid)
            count = data.get("offers", 0) + 1
            self._set(mid, data={**data, "offers": count, "reading": {
                **reading, "id": count, "by": str(uid), "staff": bool(staff)}})
            return count

    @staticmethod
    def _same_game(a, b):
        """Whether two readings are of one game, even if one of them missed a player."""
        if a["picture"].startswith("replay:") and b["picture"].startswith("replay:"):
            return a["picture"] == b["picture"]
        both = a["stats"].keys() & b["stats"].keys()
        return a["picture"] == b["picture"] or bool(
            both and list(a["score"]) == list(b["score"]) and all(a["stats"][u] == b["stats"][u] for u in both))

    def _check_new(self, m, data, reading):
        for i, g in enumerate(data.get("games", []), 1):
            if self._same_game(reading, g):
                raise QueueError(f"That's game {i}, which is already counted.")
        if reading.get("replay"):
            other = self._one("SELECT id FROM matches WHERE id!=? AND instr(data, ?)", m["id"], json.dumps(reading["picture"]))
            if other:
                raise QueueError(f"That replay already counted for match #{other['id']}.")

    # ---------- replays ----------
    def wants_replays(self, m, data=None):
        """Whether replays can still be added: during the match, or for a week after if games are missing."""
        data = data or json.loads(m["data"])
        cfg = json.loads(self._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])
        if not cfg["replays"] or data.get("imported"):
            return False
        if m["phase"] == "live":
            return True
        if m["phase"] != "done" or m["winner"] == TIE or m["finished_at"] + REPLAY_WINDOW < self.clock():
            return False
        # The winner having enough games doesn't mean they're all in: the one they lost may come last.
        return len(data.get("games", [])) < json.loads(m["config"])["best_of"]

    def awaiting_replays(self, uid):
        """This player's matches that still take replays, newest first."""
        rows = self._all("SELECT m.* FROM matches m JOIN match_players p ON p.match_id=m.id WHERE p.user_id=? AND "
                         "(m.phase='live' OR (m.phase='done' AND m.finished_at>?)) ORDER BY m.id DESC", str(uid), self.clock() - REPLAY_WINDOW)
        return [{"id": m["id"], "from": m["created_at"], "to": m["finished_at"],
                 "name": f"{self._one('SELECT name FROM queues WHERE id=?', m['queue_id'])['name']} #{m['id']}"} for m in rows if self.wants_replays(m)]

    def can_replay(self, mid, uid, staff=False):
        m = self.match(mid)
        if m["phase"] == "live":
            self.can_offer(m, uid, staff, "replays")
            return m
        if not staff:
            self._in_match(m, str(uid))
        if not self.wants_replays(m):
            on = json.loads(self._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])["replays"]
            raise QueueError("Replays are off for this queue." if not on else "Every game of that match is already in."
                             if m["phase"] == "done" and json.loads(m["data"]).get("games")
                             and m["finished_at"] + REPLAY_WINDOW >= self.clock() else
                             "Replays can be added while a match is being played, and for a week after.")
        return m

    def add_replay(self, mid, uid, reading, staff=False):
        """Count a game from a replay. Returns "counted", or "ask" if the players should confirm it first.

        After a match is over, replays only add stats. They never change who won it.
        """
        with self.tx():
            m = self.can_replay(mid, uid, staff)
            data = json.loads(m["data"])
            self._check_new(m, data, reading)
            count, at, done = len(self.players(mid)), reading["at"], m["phase"] == "done"
            if at and (at < m["created_at"] - 60 or (done and at > m["finished_at"] + 3600)):
                raise QueueError(f"That game wasn't played during match #{mid}. It might be from another match.")
            if reading["fits"] * 2 <= count:
                raise QueueError(f"Only {reading['fits']} of the {count} players in that replay fit match #{mid}. If it's the right "
                                 "game, set your in-game names with /ign and try again. If not, it might be from another match.")
            if reading["winner"] not in (0, 1):
                raise QueueError("That replay ends with the score tied. Save it once the game is over.")
            if not done and not reading["sure"]:
                return "ask"
            if done:
                need = json.loads(m["config"])["best_of"] // 2 + 1
                won = [g["winner"] for g in data.get("games", [])] + [reading["winner"]]
                if won.count(1 - m["winner"]) >= need:
                    raise QueueError("That doesn't fit the result: the other team won this match. Staff can change it with /result.")
                if won.count(m["winner"]) > need:
                    raise QueueError(f"All {need} games that {TEAMS[m['winner']]} won are already in.")
                times = [g.get("at") for g in data.get("games", [])]
                if won.count(m["winner"]) == need and reading["winner"] != m["winner"] and at and all(times) and at > max(times):
                    raise QueueError("That game was played after the match was already won.")
            if data.get("reading") and self._same_game(data["reading"], reading):
                del data["reading"]
                self._run("DELETE FROM votes WHERE match_id=? AND kind='scoreboard'", mid)
            self._count_game(m, data, reading)
            if staff:
                self.audit(uid, f"added a replay to match #{mid}")
            return "counted"

    def can_offer(self, m, uid, staff=False, kind="scoreboards"):
        cfg = json.loads(m["config"])
        live_cfg = json.loads(self._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])
        if kind == "replays" and not live_cfg["replays"]:
            raise QueueError("Replays are off for this queue.")
        if kind == "scoreboards" and not live_cfg["scoreboards"]:
            raise QueueError("Scoreboard screenshots are off for this queue. Staff can turn them on with /outcome autoresolution setup.")
        if m["phase"] != "live":
            raise QueueError("Games only count while the match is being played.")
        if not staff:
            self._in_match(m, str(uid))
            if cfg["report_mode"] == "staff":
                raise QueueError("Only staff can report results in this queue.")

    def scoreboard_votes(self, m):
        wanted = json.loads(self._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])["scoreboard_votes"]
        return min(wanted or self.needed(m["id"]), len(self.players(m["id"])))

    def vote_game(self, mid, uid, offer, yes, staff=False):
        """Agree or disagree with a reading. Returns what happened: counted, rejected, removed or voted."""
        uid = str(uid)
        with self.tx():
            m = self.match(mid)
            data = json.loads(m["data"])
            reading = data.get("reading")
            if m["phase"] != "live" or not reading or reading["id"] != int(offer):
                raise QueueError("That scoreboard isn't being voted on any more.")
            if not staff:
                self._in_match(m, uid)
                if reading["staff"]:
                    raise QueueError("Staff posted this one, so staff decide on it.")
                choice = "yes" if yes else "no"
                old = self._one("SELECT choice FROM votes WHERE match_id=? AND kind='scoreboard' AND user_id=?", mid, uid)
                self._run("DELETE FROM votes WHERE match_id=? AND kind='scoreboard' AND user_id=?", mid, uid)
                if not old or old["choice"] != choice:
                    self._run("INSERT INTO votes VALUES(?,'scoreboard',?,?)", mid, uid, choice)
                self._emit("match", mid)
                tally, need = self.tally(mid, "scoreboard"), self.scoreboard_votes(m)
                if tally.get("yes", 0) < need and tally.get("no", 0) <= len(self.players(mid)) - need:
                    return "removed" if old and old["choice"] == choice else "voted"
                yes = tally.get("yes", 0) >= need
            del data["reading"]
            self._run("DELETE FROM votes WHERE match_id=? AND kind='scoreboard'", mid)
            if not yes:
                self._set(mid, data=data)
                return "rejected"
            self._count_game(m, data, reading)
            if staff:
                self.audit(uid, f"scored a game of match #{mid} from a scoreboard")
            return "counted"

    def _count_game(self, m, data, reading):
        mid, games = m["id"], data.get("games", [])
        games.append({k: reading.get(k) for k in ("winner", "score", "stats", "picture", "at")})
        for uid, row in reading["stats"].items():
            if uid in self._ids(mid):
                self._run("INSERT OR REPLACE INTO game_stats VALUES(?,?,?,?,?,?,?,?)", mid, len(games), uid,
                          *(row[k] for k in self.COUNTS))
        won = [sum(g["winner"] == t for g in games) for t in (0, 1)]
        data["games"] = self._in_order(mid, games)
        ahead, need = max(won), json.loads(m["config"])["best_of"] // 2 + 1
        if ahead >= need:
            data["score"] = won
        self._set(mid, data=data)
        if ahead >= need and m["phase"] == "live":
            self._finish(mid, won.index(ahead))

    def _in_order(self, mid, games):
        """Replays can arrive in any order, so put the games in the order they were played."""
        if not all(g.get("at") for g in games):
            return games
        order = sorted(range(len(games)), key=lambda i: games[i]["at"])
        for new, old in enumerate(order, 1):  # negative first, so none overwrite each other
            self._run("UPDATE game_stats SET game=? WHERE match_id=? AND game=?", -new, mid, old + 1)
        self._run("UPDATE game_stats SET game=-game WHERE match_id=? AND game<0", mid)
        return [games[i] for i in order]

    def undo_game(self, mid, actor):
        """Staff: take back the last game that was counted from a scoreboard."""
        with self.tx():
            m = self.match(mid)
            data = json.loads(m["data"])
            if m["phase"] not in ("live", "done") or not data.get("games"):
                raise QueueError("There's no counted game to take back in that match.")
            self._run("DELETE FROM game_stats WHERE match_id=? AND game=?", mid, len(data["games"]))
            data["games"].pop()
            self._set(mid, data=data)
            self.audit(actor, f"took back a game of match #{mid}")

    def match_games(self, mid):
        """{user id: totals over the match's games}"""
        return {r["user_id"]: {k: r[k] for k in ("games", *self.COUNTS)} for r in self._all(
            f"SELECT user_id, count(*) games, {', '.join(f'sum({k}) {k}' for k in self.COUNTS)} "
            "FROM game_stats WHERE match_id=? GROUP BY user_id", mid)}

    def season_games(self, lid, season):
        """{user id: totals over the season's scoreboards}"""
        return {r["user_id"]: {k: r[k] for k in ("games", *self.COUNTS)} for r in self._all(
            f"SELECT g.user_id, count(*) games, {', '.join(f'sum(g.{k}) {k}' for k in self.COUNTS)} FROM game_stats g "
            "JOIN matches m ON m.id=g.match_id WHERE m.phase='done' AND m.ladder=? AND m.season=? GROUP BY g.user_id",
            lid, season)}
