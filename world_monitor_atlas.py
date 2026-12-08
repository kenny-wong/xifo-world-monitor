"""The Vana'diel Atlas inside the World monitor (the World map tab), and the live data it shows (tested by
tests/test_world_monitor_atlas.py).

The atlas (atlas/ in this repo, its page in atlas/public) is the same page as vanadiel-map.pages.dev. Served by the
monitor at /atlas/, it finds the monitor's /api/atlas/ routes and turns its live layers on: you on the map, the NMs
that are up and their timers, the NMs killed, where to camp for your level, your travel lines, where you were knocked
out, the heatmap of where you go and stay, and the replay of a session.

The area maps and the item icons are not files in this repo: the monitor answers atlas/game/maps/<zone>-<map>.webp and
atlas/game/items/<id>.png from the game client (the HD map pack the game shows, when there is one), so the download
stays small and nothing of the game is copied into it.

Travel history: the server add-on's player_trail.lua appends where each real player goes to log/player_trail.jsonl
(a move line every few seconds while you move, one a minute while you stand still, "out" when you log out, "ko" when
you are knocked out). The monitor copies the new lines, with the NM log's spawns, kills and drops, into its own store
in the kit folder, logs/atlas/:
  days/<YYYY-MM-DD>.json.gz   that day's points (each placed on its area's map: floor and spot), knockouts, NM events
  index.json                  play time per day, and the play sessions
  heat.json                   seconds and visits per area, per spot of game ground and per spot of each area map,
                              kept for ever (the days are dropped oldest first past 3,000 hours of play)
  state.json                  how far each log has been read
"""
import gzip
import hashlib
import json
import os
import threading
import time

import world_monitor_maps as maps_info
import world_monitor_paths as paths

ATLAS_DIR = os.path.join(paths.HERE, "atlas", "public")
KEEP_PLAY_S = 3000 * 3600       # play time kept in days/ (the user, 2026-12-08: "keep the hours of play for 3000 hrs")
STAY_CAP_S = 90                 # the add-on writes a line at least every minute: a longer gap is time away
STAY_LOST_S = 5                 # what a point counts for when the next one is that far away
SESSION_GAP_S = 300             # a gap this long (or an "out") ends a play session
OUT_LAG_S = 30                  # the add-on writes "out" this long after the player left
CELL_G = 20                     # game units: the heatmap's spots of ground (for the world map)
CELL_M = 16                     # pixels of the 512 x 512 area map: its spots there
READ_MOST = 4 * 1024 * 1024     # bytes read from a log at one go (a long backlog is read over several calls)
TRAIL_MOST = 20000              # points sent for one trail request at most (longer ranges are thinned)
LIVE_EVENTS = 200
FAR_T = 4102444800              # 2100-01-01: "up to now" for a range that has no end
NM_EVENT_KINDS = ("spawn", "death", "despawn", "drop", "slain")
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8",
                ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".ico": "image/x-icon",
                ".txt": "text/plain; charset=utf-8"}
MAP_SIZE = 1024                 # the area maps the atlas shows are this big at most (as on the public site)


def local_day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


# ---------------------------------------------------------------- the atlas's files
def atlas_path(rel, root=ATLAS_DIR):
    """The file under atlas/public for a request path after /atlas/ ("" is index.html), or None for one outside it
    or not there."""
    rel = (rel or "").split("?")[0].lstrip("/") or "index.html"
    path = os.path.normpath(os.path.join(root, rel))
    if not path.startswith(os.path.normpath(root) + os.sep) or not os.path.isfile(path):
        return None
    return path


def map_request(rel):
    """"game/maps/<zone>-<map>.webp" -> (zone, map), else None."""
    if not rel.startswith("game/maps/") or not rel.endswith(".webp"):
        return None
    try:
        zone, idx = rel[len("game/maps/"):-len(".webp")].split("-")
        return int(zone), int(idx)
    except ValueError:
        return None


def icon_request(rel):
    """"game/items/<id>.png" -> id, else None."""
    if not rel.startswith("game/items/") or not rel.endswith(".png"):
        return None
    try:
        item = int(rel[len("game/items/"):-len(".png")])
    except ValueError:
        return None
    return item if 0 < item < 65536 else None


def area_map_png(maps, zone, idx):
    """PNG bytes of an area's map (its floor idx) as the game shows it, at most MAP_SIZE across, or None."""
    if maps is None or not maps.available():
        return None
    m = next((mm for mm in maps.maps_of(zone) if mm["map"] == idx), None)
    return maps.shown_png(m["file"], MAP_SIZE) if m else None


# ---------------------------------------------------------------- reading a growing log
def _head(path):
    """A fingerprint of a file's first line (None when there is no file or no full line yet)."""
    try:
        with open(path, "rb") as f:
            line = f.readline(4096)
    except OSError:
        return None
    return hashlib.sha1(line).hexdigest()[:16] if line.endswith(b"\n") else None


def _read_from(path, off, most=READ_MOST):
    """(complete lines from byte off, the byte after the last one read)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            if f.tell() < off:
                off = 0                     # (the file was made again, smaller)
            f.seek(off)
            data = f.read(most)
    except OSError:
        return [], off
    end = data.rfind(b"\n")
    if end < 0:
        return [], off
    return data[:end + 1].decode("utf-8", errors="replace").splitlines(), off + end + 1


def read_new(path, st):
    """New complete lines of a log that the server renames to <path>.1 at a size limit, parsed as JSON (bad lines
    skipped). st: {"off", "head"}, kept between calls and updated."""
    head = _head(path)
    rows = []
    off = st.get("off", 0)
    if st.get("head") and head != st.get("head"):
        if _head(path + ".1") == st["head"]:            # renamed: finish the old file first
            lines, _ = _read_from(path + ".1", off, READ_MOST * 8)
            rows += lines
        off = 0
    lines, off = _read_from(path, off)
    rows += lines
    st["off"], st["head"] = off, head
    out = []
    for line in rows:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and isinstance(ev.get("t"), (int, float)) and isinstance(ev.get("e"), str):
            out.append(ev)
    return out


# ---------------------------------------------------------------- the store
def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _load_json(path, default):
    try:
        if path.endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as f:
                return json.load(f)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, EOFError):
        return default


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    if path.endswith(".gz"):
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
            json.dump(data, f, separators=(",", ":"))
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, path)


def thin(points, most=TRAIL_MOST):
    """A trail with at most `most` points: points closer than a distance to the last one kept in the same area are
    dropped (the first and last of each run in an area always stay), the distance growing until it fits.
    points: [[t, zone, x, z, ...]]."""
    if len(points) <= most:
        return points
    for gap in (10, 25, 50, 100, 200, 400, 800):
        out = []
        for i, p in enumerate(points):
            q = out[-1] if out else None
            last = i == len(points) - 1 or points[i + 1][1] != p[1]
            if q is None or q[1] != p[1] or last or (p[2] - q[2]) ** 2 + (p[3] - q[3]) ** 2 >= gap * gap:
                out.append(p)
        if len(out) <= most:
            return out
    step = max(1, len(out) // most + 1)
    return out[::step]


class Store:
    """The travel history and the heatmap in the kit folder's logs/atlas/ (see the module's notes)."""

    def __init__(self, server, folder=None, maps=None, floors=None, nm_index=None, keep_s=KEEP_PLAY_S, day_of=local_day):
        self.server = server or ""
        self.folder = folder or paths.kit_file("logs", "atlas")
        self.maps = maps                # world_monitor_maps.Maps, to put each point on its area's map
        self.floors = floors            # zone -> {map: [y, ...]} (Nms.floor_heights), for the floor
        self.nm_index = nm_index        # mob id -> (NM index, NM name), for the NM events
        self.keep_s = keep_s
        self.day_of = day_of
        self.lock = threading.RLock()
        self.state = _load_json(self._p("state.json"), {}) or {}
        self.index = _load_json(self._p("index.json"), None) or {"v": 1, "days": {}, "sessions": []}
        self.heat = _load_json(self._p("heat.json"), None) or {"v": 1, "names": {}}
        self.days = {}                  # day -> its document, while being written
        self.sig = None

    def _p(self, *parts):
        return os.path.join(self.folder, *parts)

    def log_path(self, name):
        return os.path.join(self.server, "log", name)

    # ---- reading the logs in
    def signature(self):
        sig = []
        for name in ("player_trail.jsonl", "player_trail.jsonl.1", "nm_events.jsonl", "nm_events.jsonl.1"):
            try:
                st = os.stat(self.log_path(name))
                sig.append((st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append(None)
        return tuple(sig)

    def ingest(self):
        """Reads what the logs gained since the last call into the store. Cheap when they have not changed. Returns
        how many lines were taken in."""
        with self.lock:
            sig = self.signature()
            if sig == self.sig:
                return 0
            total = 0
            while True:     # (a long backlog comes in READ_MOST pieces)
                trail = read_new(self.log_path("player_trail.jsonl"), self.state.setdefault("trail", {}))
                nm = read_new(self.log_path("nm_events.jsonl"), self.state.setdefault("nm", {}))
                if not trail and not nm:
                    break
                self._take_trail(trail)
                self._take_nm(nm)
                total += len(trail) + len(nm)
            if total:
                self._prune()
                self._flush()
            self.sig = self.signature()
            return total

    def _day(self, t):
        key = self.day_of(t)
        doc = self.days.get(key)
        if doc is None:
            doc = _load_json(self._p("days", "%s.json.gz" % key), None) or {"v": 1, "p": {}, "ko": [], "out": [], "nm": []}
            self.days[key] = doc
        return key, doc

    def _place(self, rows):
        """Each {zone, x, y, z} with its floor and spot on the area's map (map, c) when the client's maps are there."""
        maps = self.maps if self.maps is not None and self.maps.available() else None
        if maps is None:
            return rows
        return maps_info.place_players(rows, maps, self.floors)

    def _take_trail(self, events):
        pts = [ev for ev in events if ev["e"] in ("m", "ko") and isinstance(ev.get("n"), str)
               and _num(ev.get("zone")) is not None and _num(ev.get("x")) is not None and _num(ev.get("z")) is not None]
        placed = {id(ev): row for ev, row in zip(pts, self._place([dict(ev) for ev in pts]))}
        lastpt = self.state.setdefault("last", {})
        open_s = self.state.setdefault("open", {})
        for ev in events:
            t, name = int(ev["t"]), ev.get("n")
            if not isinstance(name, str) or not name:
                continue
            if ev["e"] == "out":
                self._stay(name, t - OUT_LAG_S, lastpt.pop(name, None))
                self._close(name)
                self._day(t)[1]["out"].append([t, name])
                continue
            if id(ev) not in placed:
                continue
            row = placed[id(ev)]
            c = row.get("c") or [None, None]
            on_map = c[0] is not None and 0 <= c[0] < 512 and 0 <= c[1] < 512
            if not on_map:
                c = [None, None]
            p = [t, int(ev["zone"]), int(ev["x"]), int(ev.get("y") or 0), int(ev["z"]), row.get("map") if on_map else None,
                 c[0], c[1]]
            key, doc = self._day(t)
            if ev["e"] == "ko":
                doc["ko"].append([t, name] + p[1:] + [_num(ev.get("l")), ev.get("j") or "", ev.get("by") or ""])
                s = open_s.get(name)
                if s:
                    s["ko"] = s.get("ko", 0) + 1
                continue
            prev = lastpt.get(name)
            self._stay(name, t, prev, p)
            doc["p"].setdefault(name, []).append(p)
            if _num(ev.get("l")) is not None:
                doc.setdefault("lv", {}).setdefault(name, []).append([t, int(ev["l"]), ev.get("j") or ""])
            lastpt[name] = p
            s = open_s.get(name)
            if s and t - s["end"] > SESSION_GAP_S:
                self._close(name)
                s = None
            if s is None:
                s = open_s[name] = {"start": t, "end": t, "play": 0, "zones": [], "ko": 0}
            if prev is not None and t - prev[0] <= STAY_CAP_S:
                s["play"] += t - prev[0]
            s["end"] = t
            if p[1] not in s["zones"]:
                s["zones"].append(p[1])

    def _close(self, name):
        s = self.state.setdefault("open", {}).pop(name, None)
        if s:
            self.index["sessions"].append([s["start"], s["end"], name, s["play"], s["zones"], s.get("ko", 0)])

    def _stay(self, name, t, prev, now_pt=None):
        """Counts the time from the point before (prev) to now on prev's area and spots, and a visit when the new
        point (now_pt) enters an area or a spot."""
        h = self.heat["names"].setdefault(name, {"play": 0, "zones": {}, "g": {}, "m": {}})
        if prev is not None:
            gap = max(0, t - prev[0])
            stay = gap if gap <= STAY_CAP_S else STAY_LOST_S
            zone = str(prev[1])
            h["play"] += stay
            z = h["zones"].setdefault(zone, [0, 0])
            z[0] += stay
            g = h["g"].setdefault(zone, {}).setdefault("%d,%d" % (prev[2] // CELL_G, prev[4] // CELL_G), [0, 0])
            g[0] += stay
            if prev[5] is not None and prev[6] is not None:
                m = h["m"].setdefault(zone, {}).setdefault(
                    "%d,%d,%d" % (prev[5], int(prev[6] // CELL_M), int(prev[7] // CELL_M)), [0, 0])
                m[0] += stay
            day = self.index["days"].setdefault(self.day_of(prev[0]), {"play": 0, "names": []})
            day["play"] += stay
            if name not in day["names"]:
                day["names"].append(name)
        if now_pt is None:
            return
        away = prev is None or t - prev[0] > STAY_CAP_S
        zone = str(now_pt[1])
        if away or prev[1] != now_pt[1]:
            h["zones"].setdefault(zone, [0, 0])[1] += 1
        gk = "%d,%d" % (now_pt[2] // CELL_G, now_pt[4] // CELL_G)
        if away or prev[1] != now_pt[1] or gk != "%d,%d" % (prev[2] // CELL_G, prev[4] // CELL_G):
            h["g"].setdefault(zone, {}).setdefault(gk, [0, 0])[1] += 1
        if now_pt[5] is not None and now_pt[6] is not None:
            mk = "%d,%d,%d" % (now_pt[5], int(now_pt[6] // CELL_M), int(now_pt[7] // CELL_M))
            pk = None if away or prev[5] is None or prev[6] is None or prev[1] != now_pt[1] else \
                "%d,%d,%d" % (prev[5], int(prev[6] // CELL_M), int(prev[7] // CELL_M))
            if mk != pk:
                h["m"].setdefault(zone, {}).setdefault(mk, [0, 0])[1] += 1

    def _take_nm(self, events):
        index = self.nm_index() if callable(self.nm_index) else (self.nm_index or {})
        for ev in events:
            if ev["e"] not in NM_EVENT_KINDS or _num(ev.get("zone")) is None:
                continue
            t = int(ev["t"])
            known = index.get(int(ev["id"])) if _num(ev.get("id")) is not None else None
            name = known[1] if known else str(ev.get("name") or "?").replace("_", " ")
            row = [t, ev["e"], int(ev["zone"]), name, _num(ev.get("x")), _num(ev.get("z")), ev.get("by") or ev.get("to") or "",
                   ev.get("who") or "", 1 if ev.get("mine") else 0, _num(ev.get("item")), known[0] if known else None]
            self._day(t)[1]["nm"].append(row)

    def _prune(self):
        """Drops the oldest days while more than keep_s of play is kept (the heatmap keeps them)."""
        days = sorted(self.index["days"])
        total = sum(self.index["days"][d]["play"] for d in days)
        while days and total > self.keep_s:
            d = days.pop(0)
            total -= self.index["days"].pop(d)["play"]
            self.days.pop(d, None)
            try:
                os.remove(self._p("days", "%s.json.gz" % d))
            except OSError:
                pass
        if days:
            first = days[0]
            self.index["sessions"] = [s for s in self.index["sessions"] if self.day_of(s[1]) >= first]

    def _flush(self):
        for key, doc in self.days.items():
            _save_json(self._p("days", "%s.json.gz" % key), doc)
            self.index["days"].setdefault(key, {"play": 0, "names": []})
        self.days = {}
        _save_json(self._p("index.json"), self.index)
        _save_json(self._p("heat.json"), self.heat)
        _save_json(self._p("state.json"), self.state)

    def clear(self):
        """Forgets the history and the heatmap (what the logs hold now is not read again)."""
        with self.lock:
            for name in os.listdir(self._p("days")) if os.path.isdir(self._p("days")) else []:
                try:
                    os.remove(self._p("days", name))
                except OSError:
                    pass
            self.index = {"v": 1, "days": {}, "sessions": []}
            self.heat = {"v": 1, "names": {}}
            self.state["open"], self.state["last"] = {}, {}
            self.days = {}
            self._flush()

    # ---- questions
    def names(self):
        """The players in the history, the one seen last first."""
        last = {}
        for d in self.index["days"].values():
            for n in d.get("names") or []:
                last.setdefault(n, 0)
        for n, p in (self.state.get("last") or {}).items():
            last[n] = max(last.get(n, 0), p[0])
        for s in self.index["sessions"]:
            last[s[2]] = max(last.get(s[2], 0), s[1])
        return sorted(last, key=lambda n: -last[n])

    def sessions(self, name=None):
        """Play sessions, newest first: [{start, end, name, play, zones, ko, open}]."""
        with self.lock:
            rows = [{"start": s[0], "end": s[1], "name": s[2], "play": s[3], "zones": s[4], "ko": s[5], "open": False}
                    for s in self.index["sessions"]]
            rows += [{"start": s["start"], "end": s["end"], "name": n, "play": s["play"], "zones": s["zones"],
                      "ko": s.get("ko", 0), "open": True} for n, s in (self.state.get("open") or {}).items()]
        rows = [r for r in rows if name is None or r["name"] == name]
        return sorted(rows, key=lambda r: -r["start"])

    def _days_between(self, t0, t1):
        lo, hi = self.day_of(t0), self.day_of(t1)
        return [d for d in sorted(self.index["days"]) if lo <= d <= hi]

    def trail(self, name, t0, t1, most=TRAIL_MOST, with_events=False):
        """Where a player went between two times: {"segs": [[[t, zone, x, z, map, px, py], ...]], "ko": [...],
        "nm": [...] (with_events)}. A segment ends at a gap of SESSION_GAP_S or an "out"."""
        with self.lock:
            pts, kos, outs, nms = [], [], [], []
            for d in self._days_between(t0, t1):
                doc = _load_json(self._p("days", "%s.json.gz" % d), None) or {}
                pts += [p for p in (doc.get("p") or {}).get(name, []) if t0 <= p[0] <= t1]
                kos += [k for k in doc.get("ko") or [] if k[1] == name and t0 <= k[0] <= t1]
                outs += [o[0] for o in doc.get("out") or [] if o[1] == name and t0 <= o[0] <= t1]
                if with_events:
                    nms += [e for e in doc.get("nm") or [] if t0 <= e[0] <= t1]
        pts.sort(key=lambda p: p[0])
        outs.sort()
        segs, cur, oi = [], [], 0
        for p in pts:
            ended = False
            while oi < len(outs) and outs[oi] < p[0]:
                ended = ended or bool(cur and cur[-1][0] <= outs[oi])
                oi += 1
            if cur and (ended or p[0] - cur[-1][0] > SESSION_GAP_S):
                segs.append(cur)
                cur = []
            cur.append([p[0], p[1], p[2], p[4], p[5], p[6], p[7]])
        if cur:
            segs.append(cur)
        n = sum(len(s) for s in segs)
        if n > most:
            segs = [thin(s, max(2, most * len(s) // n)) for s in segs]
        out = {"name": name, "from": t0, "to": t1, "segs": segs,
               "ko": [{"t": k[0], "zone": k[2], "x": k[3], "y": k[4], "z": k[5], "map": k[6], "c": [k[7], k[8]] if k[7] is not None else None,
                       "lvl": k[9], "job": k[10], "by": str(k[11]).replace("_", " ")} for k in sorted(kos)]}
        if with_events:
            out["nm"] = [{"t": e[0], "e": e[1], "zone": e[2], "name": e[3], "x": e[4], "z": e[5], "by": e[6], "who": e[7],
                          "mine": bool(e[8]), "item": e[9], "i": e[10]} for e in sorted(nms, key=lambda e: e[0])]
        return out

    def deaths(self, name, t0=0, t1=None):
        t1 = FAR_T if t1 is None else t1
        return self.trail(name, t0, t1, most=1)["ko"]

    def heat_of(self, name):
        """Where a player stays: {"play", "zones": {zone: [s, visits]}, "g": {zone: [[cx, cz, s, visits]]},
        "m": {zone: [[map, cx, cy, s, visits]]}, "cell_g", "cell_m"}."""
        with self.lock:
            h = self.heat["names"].get(name) or {"play": 0, "zones": {}, "g": {}, "m": {}}
            g = {z: [[int(k.split(",")[0]), int(k.split(",")[1])] + v for k, v in cells.items()] for z, cells in h["g"].items()}
            m = {z: [[int(x) for x in k.split(",")] + v for k, v in cells.items()] for z, cells in h["m"].items()}
            return {"name": name, "play": h["play"], "zones": dict(h["zones"]), "g": g, "m": m, "cell_g": CELL_G, "cell_m": CELL_M}

    def kept(self):
        """How much is kept: play time in days/, the first day, the limit."""
        with self.lock:
            days = sorted(self.index["days"])
            return {"play": sum(self.index["days"][d]["play"] for d in days), "first": days[0] if days else None,
                    "days": len(days), "limit": self.keep_s}


# ---------------------------------------------------------------- the live answer
def nm_rows(nms_list, states):
    """The NM states for the atlas: [{i, zone, name, s, left, src, paused, hpp, x, z, lvl, maxhp, count}] (states that
    say nothing left out)."""
    out = []
    for i, st in states.items():
        i = int(i)
        if not 0 <= i < len(nms_list):
            continue
        nm = nms_list[i]
        row = {"i": i, "zone": nm["zone"], "name": nm["name"], "kind": nm.get("kind"), "s": st["s"]}
        for k in ("left", "src", "paused", "hpp", "x", "z", "lvl", "maxhp", "count"):
            if st.get(k) is not None:
                row[k] = st[k]
        out.append(row)
    return out


def last_kills(history, by_key):
    """{"<zone>:<name>": {t, by, who, mine, kills}} the newest kill of each NM in the NM history (kept for ever)."""
    out = {}
    for key, rec in (history or {}).get("nms", {}).items():
        kills = rec.get("kills") or []
        if not kills or key not in by_key:
            continue
        t, by, who, mine = max(kills, key=lambda r: r[0])
        out[key] = {"t": t, "by": by, "who": who, "mine": bool(mine), "kills": len(kills),
                    "mine_kills": sum(1 for r in kills if r[3])}
    return out
