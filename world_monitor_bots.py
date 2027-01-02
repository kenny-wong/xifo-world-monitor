"""The Bots tab's Watch view and your team on the NMs tab (2.135.0): what the program works out from files it only reads.

  the bots' stories (bots_story.txt)     the newest ones, the boards of the last 24 hours of play, who grew while you were
                                         away, and one bot's own life (its level over time, knockouts, quests)
  log/bot_work.jsonl                     what bots caught and made (the server add-on's bot_watch.lua)
  log/map-server.log, .old.log           who joined your party ("[bots] Ally joins Kenny's party"); read on from where it was
  the NM log and nm_history.json         the NMs you beat, and which bots were with you (the log's "with", from 2.135.0)

What the map log said of your parties is kept in the kit's logs/bots/team.json: the server starts that log again at
every start, so it would be lost. Pictures: a monster's family picture, as on the NMs tab.
"""
import bisect
import hashlib
import json
import os
import re
import threading
import time
from collections import Counter, deque

import world_monitor_atlas as atlas_info
import world_monitor_nms as nms_info

DAY = 86400
AWAY_GAP_S = 1800           # the bots' stories stop this long: you were away
NEWS_SHOWN = 60
CRAFTS_SHOWN = 16
BAG_SHOWN = 6
WORK_KEPT = 6000
TEAM_NEAR_S = 6 * 3600      # an older kill: a bot that joined you this long before it is taken to have been there
JOINS_KEPT = 5000
GAME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atlas", "public", "game")

LEVEL = re.compile(r"^(?:hit|reached) level (\d+) on (\w+)")
AWAY = re.compile(r"^reached level (\d+) on (\w+) while you were away \(from (\d+)\)")
KILLED = re.compile(r"^got killed in (.+)$")


def plain(name):
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _json_file(path, empty):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return empty


# ---------------------------------------------------------------- the stories
class Story:
    """bots_story.txt, read on from where it was (the whole file again when it was made anew). rows: [(t, name, text)]
    oldest first; of: {name: its rows}."""

    def __init__(self, path, parse):
        self.path, self.parse = path, parse
        self.lock = threading.Lock()
        self.off, self.head, self.rows, self.of = 0, None, [], {}

    def read(self):
        with self.lock:
            try:
                with open(self.path, "rb") as f:
                    head = f.read(64)
                    f.seek(0, os.SEEK_END)
                    size = f.tell()
                    if size < self.off or self.head is None or not head.startswith(self.head[:len(head)]):
                        self.off, self.rows, self.of = 0, [], {}
                        self.head = head
                    f.seek(self.off)
                    data = f.read()
            except OSError:
                return self
            end = data.rfind(b"\n") + 1
            if end:
                self.off += end
                new = self.parse(data[:end].decode("utf-8", errors="replace"))
                self.rows = self.rows + new     # (a new list: another request may be reading the old one)
                for row in new:
                    self.of.setdefault(row[1], []).append((row[0], row[2]))
            return self


def news(rows, limit=NEWS_SHOWN):
    return [{"t": t, "n": n, "text": text} for t, n, text in reversed(rows[-limit:])]


def boards(rows):
    """The last 24 hours before the newest story: {"from", "to", "dead": [[area, knockouts], ...] most first,
    "deaths", "ko": {bot: knockouts}, "gain": {bot: levels gained}}."""
    if not rows:
        return {"from": None, "to": None, "dead": [], "deaths": 0, "ko": {}, "gain": {}}
    to = rows[-1][0]
    dead, ko, gain = Counter(), Counter(), Counter()
    for t, n, text in rows[bisect.bisect_left(rows, (to - DAY,)):]:
        m = KILLED.match(text)
        if m:
            dead[m.group(1)] += 1
            ko[n] += 1
            continue
        m = AWAY.match(text)
        if m:
            gain[n] += max(0, int(m.group(1)) - int(m.group(3)))
        elif text.startswith("hit level "):
            gain[n] += 1
    return {"from": to - DAY, "to": to, "dead": [[z, c] for z, c in dead.most_common(7)], "deaths": sum(dead.values()),
            "ko": dict(ko), "gain": dict(gain)}


def away(rows, most=8):
    """Who grew while you were away, the last time the bots came back: {"left", "back", "n": bots, "lv": levels, "top":
    [{"n", "j", "a", "b"}]} the biggest steps first; None when nobody did."""
    start = 0
    for k in range(len(rows) - 1, 0, -1):
        if rows[k][0] - rows[k - 1][0] >= AWAY_GAP_S:
            start = k
            break
    best = {}
    for t, n, text in rows[start:]:
        m = AWAY.match(text)
        if m:
            b, job, a = int(m.group(1)), m.group(2), int(m.group(3))
            if b > a and (n not in best or b - a > best[n]["b"] - best[n]["a"]):
                best[n] = {"n": n, "j": job, "a": a, "b": b}
    if not best:
        return None
    top = sorted(best.values(), key=lambda r: (-(r["b"] - r["a"]) - (6 if r["b"] >= 70 else 0), r["n"]))
    return {"left": rows[start - 1][0] if start else None, "back": rows[start][0], "n": len(best),
            "lv": sum(r["b"] - r["a"] for r in best.values()), "top": top[:most]}


def life(rows, job, to):
    """One bot: {"last": its newest stories, "curve": [[t, level], ...] on its job now, "ko", "quests", "up": levels
    while you were away}; the counts are of the 24 hours before `to`. rows: [(t, text)] oldest first."""
    curve, ko, quests, up = [], 0, 0, 0
    for t, text in rows:
        recent = to is not None and t >= to - DAY
        m = LEVEL.match(text)
        if m and m.group(2) == job:
            curve.append([t, int(m.group(1))])
        if not recent:
            continue
        ko += text.startswith("got killed")
        quests += text.startswith("finished the")
        m = AWAY.match(text)
        if m:
            up += max(0, int(m.group(1)) - int(m.group(3)))
    return {"last": [{"t": t, "text": text} for t, text in reversed(rows[-4:])], "curve": curve[-40:], "ko": ko, "quests": quests, "up": up}


# ---------------------------------------------------------------- what they catch and make
def read_log(path, st):
    """Every new line of an add-on's log (atlas read_new), its renamed file too the first time."""
    out = []
    if not st:
        old = {}
        while True:
            rows = atlas_info.read_new(path + ".1", old)
            if not rows:
                break
            out += rows
    while True:
        rows = atlas_info.read_new(path, st)
        if not rows:
            return out
        out += rows


class Work:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.st, self.catches, self.crafts, self.open = {}, deque(maxlen=WORK_KEPT), deque(maxlen=WORK_KEPT), {}

    def read(self):
        for ev in read_log(self.path, self.st):
            if ev["e"] == "fish":
                self.catches.append({k: ev.get(k) for k in ("t", "id", "n", "zone", "item", "c", "skill")})
            elif ev["e"] == "craft":
                row = {k: ev.get(k) for k in ("t", "id", "n", "zone", "craft", "skill", "need", "item", "q", "crystal", "left")}
                row["parts"] = [[i, n] for i, n in Counter(int(p) for p in str(ev.get("parts") or "").split(",") if p.isdigit()).items()]
                row["made"], row["last"] = 0, ev["t"]
                self.crafts.append(row)
                self.open[ev.get("id")] = row
            elif ev["e"] == "made":
                row = self.open.get(ev.get("id"))
                if row and row["t"] == ev.get("s"):
                    row["made"] += int(ev.get("k") or 0)
                    row["last"] = ev["t"]

    def report(self, now, busy=()):
        """{"fish": {bot id: [[t, item, caught so far], ...] newest first}, "crafts": what the bots that craft now (busy: their
        ids) started last, also with nothing made yet, then the newest that made something, "caught", "made": how many in the
        last 24 hours, "items": every item id named here}"""
        with self.lock:
            self.read()
            fish, items = {}, set()
            for c in reversed(self.catches):
                bag = fish.setdefault(str(c["id"]), [])
                if len(bag) < BAG_SHOWN and (not bag or c["c"] < bag[-1][2]):   # (one trip: its count only goes down here)
                    bag.append([c["t"], c["item"], c["c"]])
                    items.add(c["item"])
            done = sorted((r for r in self.crafts if r["made"]), key=lambda r: -r["last"])
            at_it = sorted((self.open[i] for i in set(busy) if i in self.open), key=lambda r: -r["t"])
            crafts = [dict(r) for r in at_it + [r for r in done if r not in at_it][:CRAFTS_SHOWN]]
            for r in crafts:
                items.update([r["item"], r["crystal"], *[i for i, _ in r["parts"]]])
            return {"fish": fish, "crafts": crafts, "caught": sum(1 for c in self.catches if c["t"] > now - DAY),
                    "made": sum(r["made"] for r in done if r["last"] > now - DAY),
                    "items": {i for i in items if isinstance(i, int) and 0 < i < 65535}}


# ---------------------------------------------------------------- the monsters
class Monsters:
    """A monster's name as it is written and its picture, by its area and its name on the server ("Forest_Hare")."""

    def __init__(self, nms=None, folder=GAME_DIR):
        self.nms, self.folder = nms, folder
        self.lock = threading.Lock()
        self.known, self.zones, self.any, self.photos = {}, None, {}, {}

    def _load(self):
        if self.zones is not None:
            return
        zones = {}
        for z, d in (_json_file(os.path.join(self.folder, "mobs.json"), {}).get("zones") or {}).items():
            rows = zones.setdefault(int(z), {})
            for r in d.get("m") or []:
                rows[plain(r[0])] = self.any[plain(r[0])] = (r[0], r[3])
        for nm in (self.nms._data().get("nms") or []) if self.nms is not None else []:
            zones.setdefault(int(nm["zone"]), {})[plain(nm["name"])] = self.any[plain(nm["name"])] = (nm["name"], nm.get("species"))
        self.photos = _json_file(os.path.join(self.folder, "pics.json"), {}).get("nm") or {}
        self.zones = zones

    def picture(self, name, species):
        if name in self.photos:
            return "/atlas/game/pics/" + self.photos[name][0]
        pic = nms_info.family_picture(name, species)
        return pic["src"] if pic else None

    def of(self, zone, raw):
        """(name, picture or None)"""
        with self.lock:
            key = (zone, raw)
            if key not in self.known:
                self._load()
                name, species = (self.zones.get(zone) or {}).get(plain(raw)) or self.any.get(plain(raw)) or (str(raw or "").replace("_", " "), None)
                self.known[key] = (name, self.picture(name, species))
            return self.known[key]

    def dress(self, rows):
        """Puts "name" and "pic" on each row's monster (the live file's "mob")."""
        for row in rows:
            mob = row.get("mob")
            if isinstance(mob, dict):
                name, pic = self.of(row.get("zone"), mob.get("name"))
                row["mob"] = dict(mob, name=name, pic=pic)
        return rows


# ---------------------------------------------------------------- your team
JOIN = re.compile(rb"^\[(\d\d)/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d)[^\]]*\].*?\[bots\] (\w+) joins (\w+)'s party", re.M)
CHUNK = 8 * 1024 * 1024


def read_joins(path, off, names):
    """([[t, player, bot], ...], the byte after the last whole line): the joins of a map log from byte off in which one of
    your characters (names) is the leader or the one who joins."""
    out = []
    try:
        with open(path, "rb") as f:
            while True:
                f.seek(off)
                data = f.read(CHUNK)
                end = data.rfind(b"\n") + 1
                if not end:
                    return out, off
                if b" joins " in data:
                    for m in JOIN.finditer(data, 0, end):
                        who, lead = m.group(7).decode(), m.group(8).decode()
                        if (who in names) == (lead in names):
                            continue
                        mo, d, y, h, mi, s = (int(x) for x in m.groups()[:6])
                        try:
                            t = int(time.mktime((2000 + y, mo, d, h, mi, s, 0, 0, -1)))
                        except (ValueError, OverflowError):
                            continue
                        out.append([t, lead, who] if lead in names else [t, who, lead])
                off += end
    except OSError:
        return out, off


def _head_of(path):
    try:
        with open(path, "rb") as f:
            line = f.readline(4096)
    except OSError:
        return None
    return hashlib.sha1(line).hexdigest()[:16] if line.endswith(b"\n") else None


def old_log(path):
    base, ext = os.path.splitext(path)
    return base + ".old" + ext


class Team:
    """Which bots were in your party, and the NMs you beat together."""

    def __init__(self, folder, map_log, nm_log, names, nms):
        self.file = os.path.join(folder, "team.json")
        self.map_log, self.nm_log, self.names, self.nms = map_log, nm_log, names, nms
        self.lock = threading.Lock()
        self.data, self.nm_st, self.ready = None, {}, False

    def _load(self):
        if self.data is None:
            d = _json_file(self.file, {})
            d = d if isinstance(d, dict) else {}
            self.data = {"off": d.get("off") or 0, "head": d.get("head"), "joins": d.get("joins") or [], "with": d.get("with") or {},
                         "since": d.get("since")}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.file), exist_ok=True)
            with open(self.file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.data, f, separators=(",", ":"))
            os.replace(self.file + ".tmp", self.file)
        except OSError:
            pass        # (the folder cannot be written: it is worked out again next time)

    def ingest(self):
        """Takes in what the map log and the NM log say since the last time."""
        with self.lock:
            self._load()
            d = self.data
            names = set(self.names() or [])
            if not names:
                return
            head = _head_of(self.map_log)
            joins, changed = [], False
            if head is not None and head != d["head"]:
                old = old_log(self.map_log)
                if d["head"] is None or _head_of(old) == d["head"]:     # the log started again: finish the one before it
                    joins += read_joins(old, d["off"], names)[0]
                d["head"], d["off"], changed = head, 0, True
            if head is not None:
                new, off = read_joins(self.map_log, d["off"], names)
                joins += new
                d["off"], changed = off, changed or bool(new)
            if joins:
                seen = {tuple(r) for r in d["joins"]}
                d["joins"] = sorted(d["joins"] + [r for r in joins if tuple(r) not in seen])[-JOINS_KEPT:]
            if d["since"] is None and d["joins"]:
                d["since"] = d["joins"][0][0]
            for ev in read_log(self.nm_log, self.nm_st):
                if ev["e"] == "death" and ev.get("mine") and ev.get("with"):
                    key = "%d:%s" % (ev["t"], ev.get("id"))
                    if key not in d["with"]:
                        d["with"][key], changed = str(ev["with"]).split(","), True
            if changed:
                self._save()
            self.ready = True

    def kills(self, history, keys, me):
        """The NMs you beat, newest first: [{"key": NM key, "t", "by": the bot with the last hit or None, "with": [bots],
        "sure": the log wrote down who was there}]. history: nm_history.json's {key: {"kills": [[t, by, who, mine]]}};
        keys: {NM key: its mob ids}."""
        joins = [(t, bot) for t, player, bot in self.data["joins"] if me is None or player == me]
        out = []
        for key, rec in (history or {}).items():
            for t, by, who, mine in (r[:4] for r in rec.get("kills") or []):
                if not mine:
                    continue
                last = by if who == "bot" else None
                team = next((self.data["with"][k] for k in ("%d:%s" % (t, i) for i in keys.get(key) or []) if k in self.data["with"]), None)
                with_ = team or sorted({b for at, b in joins if t - TEAM_NEAR_S < at <= t} | ({last} if last else set()))
                out.append({"key": key, "t": t, "by": last, "with": with_, "sure": team is not None})
        return sorted(out, key=lambda r: -r["t"])

    def report(self, history, keys, me, met=None):
        """{"me", "since": the first party known, "bots": [{"n", "joins", "last", "hits", "with", "met"}], "kills"}"""
        with self.lock:
            self._load()
            kills = self.kills(history, keys, me)
            joins = [(t, bot) for t, player, bot in self.data["joins"] if me is None or player == me]
            since = self.data["since"]
        count, last = Counter(b for _, b in joins), {b: t for t, b in joins}
        hits = Counter(k["by"] for k in kills if k["by"])
        with_ = Counter(b for k in kills for b in k["with"])
        met = met or {}
        bots = [{"n": n, "joins": count[n], "last": last.get(n), "hits": hits[n], "with": with_[n], "met": met.get(n, 0)}
                for n in sorted(set(count) | set(with_) | set(met))]
        bots.sort(key=lambda b: (-b["joins"], -b["with"], -b["met"], b["n"]))
        return {"me": me, "since": since, "bots": bots, "kills": kills}


# ---------------------------------------------------------------- all of it, for the monitor
class Bots:
    """paths: server_paths(); parse: the story lines' parser; item_name(id) -> {"en", "ja"}; names() -> your characters."""

    def __init__(self, server_paths, parse, query, nms, folder, item_name, names):
        log = os.path.join(server_paths["server"], "log")
        self.story = Story(server_paths["story"], parse)
        self.work = Work(os.path.join(log, "bot_work.jsonl"))
        self.monsters = Monsters(nms)
        self.nms, self.query, self.item_name = nms, query, item_name
        self.team = Team(folder, server_paths["map_log"], os.path.join(log, "nm_events.jsonl"), names, nms)
        self.reading = None
        self.reading_lock = threading.Lock()

    def side(self, favs=(), now=None, items=(), crafting=()):
        """GET /api/bots/side. favs: [(bot name, its job now)]; items: more item ids whose names the page needs; crafting: the
        ids of the bots that craft now."""
        story = self.story.read()
        rows = story.rows
        b = boards(rows)
        work = self.work.report(now or time.time(), crafting)
        wanted = work["items"] | {i for i in items if isinstance(i, int) and 0 < i < 65535}
        work["items"] = {str(i): self.item_name(i) for i in sorted(wanted)}
        return {"news": news(rows), "boards": b, "away": away(rows), "work": work,
                "favs": {n: life(story.of.get(n) or [], job, b["to"]) for n, job in favs}}

    def ingest_team(self):
        """Reads the logs in the background: the first time they can be over 100 MB."""
        with self.reading_lock:         # (2.138.1: two pages asking at the same moment: one got the other's, not yet started)
            if self.reading is None or not self.reading.is_alive():
                self.reading = threading.Thread(target=self._ingest, name="bot-team", daemon=True)
                self.reading.start()
            return self.reading

    def _ingest(self):
        try:
            self.team.ingest()
        except Exception as e:
            print("[world monitor] your team: %s" % e)

    def team_report(self, me):
        """GET /api/bots/team."""
        self.ingest_team().join(1.5)
        if not self.team.ready:
            return {"reading": True, "me": me, "since": None, "bots": [], "kills": [], "pics": {}}
        self.nms.sync_history()
        history = (self.nms.history or nms_info.load_history(self.nms.history_path) or {"nms": {}})["nms"]
        rows = {nms_info.nm_key(nm): (i, nm) for i, nm in enumerate(self.nms._data().get("nms") or [])}
        met = {}
        try:
            if me:
                met = {n: int(v) for n, v in self.query(
                    "SELECT c.charname, v.value FROM char_vars v JOIN chars c ON c.charid = v.charid WHERE v.varname = ? AND v.value > 0", ("[BotF]" + me,))}
        except Exception:
            pass        # (a server that keeps no such thing)
        out = self.team.report(history, {k: nm.get("ids") or [] for k, (_, nm) in rows.items()}, me, met)
        out["pics"] = {}
        for k in out["kills"]:
            i, nm = rows.get(k.pop("key"), (None, None))
            k["i"] = i
            if nm is not None and i not in out["pics"]:
                out["pics"][i] = self.monsters.picture(nm["name"], nm.get("species"))
        out["kills"] = [k for k in out["kills"] if k["i"] is not None]
        return out
