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
  thin/<YYYY-MM-DD>.json.gz   (2.42.1) the same day thinned (thin_day): a point every THIN_STEP_S at most, and only
                              the NM events near the time someone played; a long trail (everything kept, a replay of
                              it) reads these, so it never opens every point of 3,000 hours
  index.json                  play time per day (with each player's points there and in thin/, "n"), and the sessions
  heat.json.gz                seconds and visits per area, per spot of game ground and per spot of each area map,
                              kept for ever (the days are dropped oldest first past 3,000 hours of play); the time
                              between two points of one area is spread along the line between them, so the ways you
                              run show as well as the places you stay (heat.json before 2.42.1, moved at the next save)
  state.json                  how far each log has been read, and the newest second taken from each
  owner.lock                  held by the one monitor process that writes the store (any other only reads it)
(2.42.1) What comes in is kept in memory and the files are written at most every FLUSH_EVERY_S and when the program
ends (save): the heatmap is rewritten whole, which grows with the places you have been. Nothing is lost when the
program is killed in between: state.json is written with the rest, so the lines since are read from the logs again.
"""
import bisect
import gzip
import hashlib
import json
import math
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
LEVEL_NEAR_S = 900              # (2.84.0) levels_at: a travel point at most this long before (60 s after) a time
LEVEL_BACK_DAYS = 7             # (2.84.0) levels_at: days looked back for the level line before a time
OUT_LAG_S = 30                  # the add-on writes "out" this long after the player left
CELL_G = 8                      # game units: the heatmap's spots of ground (for the world map)
CELL_M = 4                      # pixels of the 512 x 512 area map: its spots there
HEAT_V = 2                      # heat.json's layout (1: 20-unit / 16-px spots, a point's time on its own spot only)
INDEX_V = 2                     # (2.68.1) index.json's layout: 2 = days checked for lines taken in twice (Store._repair)
SKIP_ALL = 1 << 30              # (2.68.1) "every line of that second was taken" (a read position made again)
OWN_RETRY_S = 30                # a monitor that does not write the store tries for its lock this often
READ_MOST = 4 * 1024 * 1024     # bytes read from a log at one go (a long backlog is read over several calls)
TRAIL_MOST = 20000              # points sent for one trail request at most (longer ranges are thinned)
FLUSH_EVERY_S = 60              # (2.42.1) the store's files are written at most this often (and when the program ends)
THIN_STEP_S = 30                # (2.42.1) thin/<day>: a point at least this often (moving, the add-on writes one every few seconds)
HEAT_FILE = "heat.json.gz"      # (2.42.1) was heat.json
FLOORS_V = 1                    # index.json "floors": the days' points have their floor from the whole walk
MEND_S = 2.0                    # seconds of one go at putting old days' floors right (a long history takes minutes)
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


def starts_over(path, st):
    """True when the next read_new(path, st) reads the log from its start while it may hold lines taken before: no
    fingerprint kept (state.json lost, or written by something else), a first line that is neither this file's nor the
    renamed one's, or a file now smaller than what was read."""
    if not st.get("head"):
        return True
    head = _head(path)
    if head is None:
        return False
    if head != st["head"]:
        return _head(path + ".1") != st["head"]
    try:
        return os.path.getsize(path) < st.get("off", 0)
    except OSError:
        return False


# ---------------------------------------------------------------- the store
def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _once(rows, size=None):
    """(2.68.1) The rows with every copy of an earlier one dropped, in their order. size: only the first that many
    items compared (a point taken twice can be put on another floor of its area's map the second time)."""
    seen, out = set(), []
    for r in rows:
        k = json.dumps(r[:size] if size else r, separators=(",", ":"))
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def _load_json(path, default):
    """A JSON file (gzipped when .gz), else default. (2.68.1) Windows refuses to open a file for a moment while another
    process replaces it (os.replace in _save_json): tried again for up to half a second before giving up, since a
    state.json taken for missing made the monitor read both logs again from their start."""
    for tries in range(6):
        try:
            if path.endswith(".gz"):
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    return json.load(f)
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except PermissionError:
            if tries == 5:
                return default
            time.sleep(0.1)
        except (OSError, ValueError, EOFError):
            return default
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


def thin_points(pts, outs=(), step=THIN_STEP_S):
    """One player's points of a day ([t, zone, x, y, z, map, cx, cy], as kept in days/) with a point at least every
    `step` seconds (2.42.1). Every point at an edge stays: the first and last, either side of a change of area or
    floor, of a gap longer than SESSION_GAP_S and of an out (outs: that player's out times), so a trail made from the
    thinned points splits into the same sessions and areas."""
    pts = sorted(pts, key=lambda p: p[0])
    outs = sorted(outs)
    keep, n = [], len(pts)

    def out_between(a, b):
        j = bisect.bisect_left(outs, a[0])
        return j < len(outs) and outs[j] < b[0]

    for i, p in enumerate(pts):
        prev = pts[i - 1] if i else None
        nxt = pts[i + 1] if i + 1 < n else None
        edge = (prev is None or nxt is None or prev[1] != p[1] or nxt[1] != p[1] or prev[5] != p[5]
                or nxt[5] != p[5] or p[0] - prev[0] > SESSION_GAP_S or nxt[0] - p[0] > SESSION_GAP_S
                or out_between(prev, p) or out_between(p, nxt))
        if edge or p[0] - keep[-1][0] >= step:
            keep.append(p)
    return keep


def thin_day(doc, before=None, step=THIN_STEP_S):
    """A day's document (days/) thinned for long trails (2.42.1): each player's points through thin_points, the
    knockouts and outs as they are, and only the NM events within SESSION_GAP_S of someone's play that day (or of
    `before`, the last point of the day before, for a session that ran past midnight). That is more than trail()
    keeps for a replay (a minute after the player's own last point), so it filters them the same way."""
    outs = {}
    for t, name in doc.get("out") or []:
        outs.setdefault(name, []).append(t)
    pts = {name: thin_points(p, outs.get(name, ()), step) for name, p in (doc.get("p") or {}).items()}
    times = sorted(p[0] for ps in (doc.get("p") or {}).values() for p in ps)
    if before is not None:
        times.insert(0, before)
    spans = []
    for t in times:
        if spans and t - spans[-1][1] <= SESSION_GAP_S:
            spans[-1][1] = t
        else:
            spans.append([t, t])
    starts = [a - SESSION_GAP_S for a, _ in spans]
    nm = [e for e in doc.get("nm") or []
          if (i := bisect.bisect_right(starts, e[0]) - 1) >= 0 and e[0] <= spans[i][1] + SESSION_GAP_S]
    return {"v": 1, "step": step, "p": pts, "ko": doc.get("ko") or [], "out": doc.get("out") or [], "nm": nm}


def _cell(p, size):
    return (int(math.floor(p[0] / size)), int(math.floor(p[1] / size)))


def cells_between(a, b, size):
    """The spots (cx, cy) of a size-wide grid a straight line from a to b goes through, in order, a's first and b's
    last (looked at every half spot, so none is skipped)."""
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (size / 2.0)))
    out = []
    for i in range(n + 1):
        f = i / float(n)
        c = _cell((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), size)
        if not out or out[-1] != c:
            out.append(c)
    return out


def _take_heat(h, d):
    """(2.68.0) Takes one player's heatmap d (what some points added) off h: seconds and visits, spots left with
    nothing dropped (sums made in another order leave crumbs of a second, so under 0.05 s counts as nothing)."""
    def minus(have, take):
        for k, (s, v) in take.items():
            cur = have.get(k)
            if cur is None:
                continue
            cur[0], cur[1] = max(0, cur[0] - s), max(0, cur[1] - v)
            if cur[0] < 0.05 and cur[1] <= 0:
                del have[k]
    h["play"] = max(0, h.get("play", 0) - d.get("play", 0))
    minus(h.setdefault("zones", {}), d.get("zones") or {})
    for kind in ("g", "m"):
        for z, cells in (d.get(kind) or {}).items():
            have = h.setdefault(kind, {}).get(z)
            if have is None:
                continue
            minus(have, cells)
            if not have:
                del h[kind][z]


class Store:
    """The travel history and the heatmap in the kit folder's logs/atlas/ (see the module's notes)."""

    def __init__(self, server, folder=None, maps=None, floors=None, nm_index=None, keep_s=KEEP_PLAY_S, day_of=local_day,
                 flush_every=FLUSH_EVERY_S):
        self.server = server or ""
        self.folder = folder or paths.kit_file("logs", "atlas")
        self.maps = maps                # world_monitor_maps.Maps, to put each point on its area's map
        self.floors = floors            # zone -> {map: [y, ...]} (Nms.floor_heights), for the floor
        self.walks = maps_info.Walks()  # the floor of each point from the walk it is part of
        self.mending = maps_info.Walks()    # the same for the old days being put right (_refloor)
        self.nm_index = nm_index        # mob id -> (NM index, NM name), for the NM events
        self.keep_s = keep_s
        self.day_of = day_of
        self.lock = threading.RLock()
        self.days = {}                  # day -> its document, while being written
        self.sig = None
        self.heat_rev = int(time.time())  # changes whenever the heatmap does (the page asks again only then)
        self.owner = None               # (2.39.2) the open owner.lock while this process writes the store
        self.own_tried = 0
        self.seen = {}                  # file -> mtime of the copy loaded, while another process writes the store
        self.flush_every = flush_every  # (2.42.1) seconds between two writes of the files (0: at every read)
        self.dirty = False              # taken in since the files were last written
        self.flushed = 0.0
        self._load()
        self._own()

    def _p(self, *parts):
        return os.path.join(self.folder, *parts)

    def _load(self):
        self.state = _load_json(self._p("state.json"), {}) or {}
        self.index = _load_json(self._p("index.json"), None) or {"v": INDEX_V, "days": {}, "sessions": []}
        self.heat = (_load_json(self._p(HEAT_FILE), None) or _load_json(self._p("heat.json"), None)
                     or {"v": HEAT_V, "names": {}})
        self.seen = {fn: self._mtime(fn) for fn in ("state.json", "index.json", HEAT_FILE)}
        self.heat_rev += 1

    def _mtime(self, fn):
        try:
            return os.stat(self._p(fn)).st_mtime_ns
        except OSError:
            return None

    def _own(self):
        """True while this process may write the store (2.39.2). One process at a time holds logs/atlas/owner.lock:
        two monitors on one kit (a test's real start beside the launcher's, or the old copy during a restart) each
        read the logs into it from their own place, so every line was kept twice. The others only read what the
        owner writes, and try for the lock again every OWN_RETRY_S."""
        if self.owner:
            return True
        now = time.time()
        if self.owner is False and now - self.own_tried < OWN_RETRY_S:
            return False
        self.own_tried = now
        f = None
        try:
            os.makedirs(self.folder, exist_ok=True)
            f = open(self._p("owner.lock"), "a+b")
            f.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if f is not None:
                f.close()
            self.owner = False
            return False
        self.owner = f
        self._follow()                  # (what the owner before wrote)
        if self.heat.get("v") != HEAT_V:
            self._rebuild_heat()
        self._thin_missing()
        if self.index.get("v", 1) < INDEX_V:
            self._repair()
        self._refloor()
        return True

    def release(self):
        """Lets another process write the store (tests, a restart; the lock also goes when the process ends). What was
        taken in and not written yet is written first."""
        with self.lock:
            self.save()
            if self.owner:
                self.owner.close()
            self.owner = None

    def save(self):
        """Writes what was taken in and not written yet (2.42.1: when the program ends or hands over)."""
        with self.lock:
            if self.owner and self.dirty:
                self._flush()

    def _flush_due(self):
        if self.dirty and time.time() - self.flushed >= self.flush_every:
            self._flush()

    def _follow(self):
        """While another process writes the store: its newest state, index and heatmap."""
        if any(self._mtime(fn) != t for fn, t in self.seen.items()):
            self._load()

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
            if not self._own():
                self._follow()
                return 0
            self._refloor()
            sig = self.signature()
            if sig == self.sig:
                self._flush_due()
                return 0
            total, read = 0, False
            while True:     # (a long backlog comes in READ_MOST pieces)
                logs = [("trail", "player_trail.jsonl"), ("nm", "nm_events.jsonl")]
                got = {}
                for kind, fn in logs:
                    st = self.state.setdefault(kind, {})
                    again = starts_over(self.log_path(fn), st)
                    got[kind] = (read_new(self.log_path(fn), st), again)
                if not got["trail"][0] and not got["nm"][0]:
                    break
                read = True
                trail = self._fresh("trail", *got["trail"])
                nm = self._fresh("nm", *got["nm"])
                self._take_trail(trail)
                self._take_nm(nm)
                total += len(trail) + len(nm)
            if total:
                self._prune()
            if read:
                self.dirty = True
                self.heat_rev += 1
                self._flush_due()
            self.sig = self.signature()
            return total

    def _fresh(self, kind, events, again):
        """The events of a log not taken before (2.39.2): each log is in time order, so the newest second taken and how
        many of its lines were taken are enough. A log read again from its start (again) skips that many lines of
        that second as well as every older line; reading on from where it stopped takes every line of that second."""
        hws = self.state.setdefault("hw", {})
        if kind not in hws:
            # (2.68.1) no read position (state.json lost or unreadable): go on from the newest second already kept, all
            # of its lines taken, so the log is not taken in a second time from its start
            newest = self._newest(kind)
            hws[kind] = {"t": newest, "n": SKIP_ALL, "skip": SKIP_ALL} if newest else {"t": 0, "n": 0, "skip": 0}
        hw = hws[kind]
        if again:
            hw["skip"] = hw["n"]
        out = []
        for ev in events:
            t = int(ev["t"])
            if t < hw["t"]:
                continue
            if t == hw["t"] and hw["skip"] > 0:
                hw["skip"] -= 1
                continue
            if t > hw["t"]:
                hw.update(t=t, n=0, skip=0)
            hw["n"] += 1
            out.append(ev)
        return out

    def _newest(self, kind):
        """(2.68.1) The newest second the store holds from a log ("trail": points, knockouts and outs; "nm": NM events),
        0 when it holds none."""
        for key in sorted(self.index["days"], reverse=True):
            doc = self._doc_of(key)
            if kind == "trail":
                times = [p[0] for ps in (doc.get("p") or {}).values() for p in ps]
                times += [k[0] for k in doc.get("ko") or []] + [o[0] for o in doc.get("out") or []]
            else:
                times = [e[0] for e in doc.get("nm") or []]
            if times:
                return max(times)
        return 0

    def _forgotten(self, name, t, after=0):
        """(2.68.1) True when the user forgot what `name` did at second t (Forget keeps its ranges, so a log read again
        cannot bring a forgotten session back). after: seconds past a range's end that count too (an "out")."""
        return any(f[0] == name and f[1] <= t <= f[2] + after for f in self.index.get("forgot") or [])

    def _day(self, t):
        return self._day_key(self.day_of(t))

    def _day_key(self, key):
        """A day's document by its key, held in memory to be written at the next flush."""
        doc = self.days.get(key)
        if doc is None:
            doc = _load_json(self._p("days", "%s.json.gz" % key), None) or {"v": 1, "p": {}, "ko": [], "out": [], "nm": []}
            self.days[key] = doc
            self.index["days"].setdefault(key, {"play": 0, "names": []})
        return key, doc

    def _place(self, rows, walks=None):
        """Each {zone, x, y, z} with its floor and spot on the area's map (map, c) when the client's maps are there."""
        maps = self.maps if self.maps is not None and self.maps.available() else None
        if maps is None:
            return rows
        return maps_info.place_players(rows, maps, self.floors, walks)

    def _refit(self, pts, floors):
        """Moves stored points ([t, zone, x, y, z, map, px, py]) to the floors their walk now gives them. floors:
        {(t, x, z): map} with x and z whole, as stored. Returns how many moved."""
        if not floors:
            return 0
        first, moved, of_zone = min(k[0] for k in floors), 0, {}
        for p in reversed(pts):
            if p[0] < first:
                break
            mp = floors.get((p[0], p[2], p[4]))
            if mp is None or mp == p[5]:
                continue
            if p[1] not in of_zone:
                of_zone[p[1]] = {m["map"]: m for m in self.maps.maps_of(p[1])}
            m = of_zone[p[1]].get(mp)
            if m is None:
                continue
            px, py = maps_info.to_pixel(m, p[2], p[4])
            on = 0 <= px < 512 and 0 <= py < 512
            p[5], p[6], p[7] = (mp, round(px, 1), round(py, 1)) if on else (None, None, None)
            moved += 1
        return moved

    def _refloor(self):
        """Once (FLOORS_V): the days kept have each point's floor found again from the whole walk (before, a walk
        could jump between floors, which broke its travel line), then the heatmap is made again from them. A long
        history takes minutes, so each go works for MEND_S and the next read takes up after the last day done
        (index "floors_to"): the program keeps answering meanwhile."""
        if self.index.get("floors", 0) >= FLOORS_V or self.maps is None or not self.maps.available():
            return
        if not self.index["days"]:  # (nothing kept: no write, so the first read is still written at once)
            self.index["floors"] = FLOORS_V
            return
        started = time.monotonic()
        for key in sorted(self.index["days"]):
            if key <= self.index.get("floors_to", ""):
                continue
            if time.monotonic() - started >= MEND_S:
                return
            held, moved = key in self.days, 0      # (held: being written, so the next flush writes it)
            doc = self._day_key(key)[1]
            for name, pts in (doc.get("p") or {}).items():
                floors = {}
                for p in pts:
                    row = self._place([{"n": name, "t": p[0], "zone": p[1], "x": p[2], "y": p[3], "z": p[4]}],
                                      self.mending)[0]
                    for t, x, z, mp in row.get("walk") or []:
                        floors[(t, int(x), int(z))] = mp
                moved += self._refit(pts, floors)
            if not held:                # (one day in memory at a time, however long the history)
                if moved:
                    _save_json(self._p("days", "%s.json.gz" % key), doc)
                    self._write_thin(key, doc)
                del self.days[key]
            self.index["floors_to"] = key
            self.index["floors_moved"] = self.index.get("floors_moved", 0) + moved
            self.dirty = True
            self.heat_rev += 1
        moved = self.index.pop("floors_moved", 0)
        self.index.pop("floors_to", None)
        # (the heatmap keeps days that were dropped: it is made again only while it holds nothing older than these)
        heat_play = sum(h.get("play", 0) for h in self.heat.get("names", {}).values())
        whole = heat_play <= sum(d.get("play", 0) for d in self.index["days"].values()) + STAY_CAP_S
        self.index["floors"] = FLOORS_V
        self._flush()
        if moved and whole:
            self._rebuild_heat()
        self.heat_rev += 1

    def _take_trail(self, events):
        pts = [ev for ev in events if ev["e"] in ("m", "ko") and isinstance(ev.get("n"), str)
               and _num(ev.get("zone")) is not None and _num(ev.get("x")) is not None and _num(ev.get("z")) is not None]
        usable = {id(ev) for ev in pts}
        lastpt = self.state.setdefault("last", {})
        open_s = self.state.setdefault("open", {})
        for ev in events:
            t, name = int(ev["t"]), ev.get("n")
            if not isinstance(name, str) or not name:
                continue
            if self._forgotten(name, t, SESSION_GAP_S if ev["e"] == "out" else 0):
                continue
            if ev["e"] == "out":
                if [t, name] in self._day(t)[1]["out"]:     # (2.68.1) taken before
                    continue
                self._stay(name, t - OUT_LAG_S, lastpt.pop(name, None))
                self._close(name)
                self._day(t)[1]["out"].append([t, name])
                continue
            if id(ev) not in usable:
                continue
            row = self._place([dict(ev)], self.walks)[0]    # (one by one: the walk grows point by point)
            c = row.get("c") or [None, None]
            on_map = c[0] is not None and 0 <= c[0] < 512 and 0 <= c[1] < 512
            if not on_map:
                c = [None, None]
            p = [t, int(ev["zone"]), int(ev["x"]), int(ev.get("y") or 0), int(ev["z"]), row.get("map") if on_map else None,
                 c[0], c[1]]
            key, doc = self._day(t)
            if ev["e"] == "ko":
                ko = [t, name] + p[1:] + [_num(ev.get("l")), ev.get("j") or "", ev.get("by") or ""]
                if ko in doc["ko"]:                         # (2.68.1) taken before
                    continue
                doc["ko"].append(ko)
                s = open_s.get(name)
                if s:
                    s["ko"] = s.get("ko", 0) + 1
                continue
            had = (doc.get("p") or {}).get(name)
            if had and (t < had[-1][0] or (t == had[-1][0] and had[-1][1:5] == p[1:5])):
                continue                                    # (2.68.1) taken before (the log is in time order)
            prev = lastpt.get(name)
            self._stay(name, t, prev, p)
            doc["p"].setdefault(name, []).append(p)
            if row.get("walk"):         # (earlier points of the walk may belong to another floor after all)
                self._refit(doc["p"][name], {(wt, int(wx), int(wz)): mp for wt, wx, wz, mp in row["walk"]})
            if _num(ev.get("l")) is not None:
                doc.setdefault("lv", {}).setdefault(name, []).append([t, int(ev["l"]), ev.get("j") or ""])
            lastpt[name] = p
            self._saw(name, p, _num(ev.get("l")), ev.get("j") or "")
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
        if s and not any(r[2] == name and r[0] == s["start"] for r in self.index["sessions"]):
            self.index["sessions"].append([s["start"], s["end"], name, s["play"], s["zones"], s.get("ko", 0)])

    def _stay(self, name, t, prev, now_pt=None, count_day=True, heat=None, days=None):
        """Counts the time from the point before (prev) to now: on prev's area, and on the spots of the line from prev
        to the new point (now_pt) when both are in one area close in time (else on prev's spot alone); a visit to the
        area when now_pt enters it, and to each spot the line enters. (2.68.0) heat / days: count into these in place
        of the store's own heatmap and days (forget works out what a session added that way)."""
        heat = self.heat if heat is None else heat
        days = self.index["days"] if days is None else days
        h = heat["names"].setdefault(name, {"play": 0, "zones": {}, "g": {}, "m": {}})
        away = prev is None or t - prev[0] > STAY_CAP_S
        moved = now_pt is not None and not away and prev[1] == now_pt[1]
        zone = str(prev[1] if prev is not None else now_pt[1])
        if now_pt is not None:
            zone = str(now_pt[1]) if not moved else zone
        g_line = m_line = None
        if moved:
            g_line = cells_between((prev[2], prev[4]), (now_pt[2], now_pt[4]), CELL_G)
            if prev[5] is not None and prev[6] is not None and now_pt[5] == prev[5] and now_pt[6] is not None:
                m_line = cells_between((prev[6], prev[7]), (now_pt[6], now_pt[7]), CELL_M)
        if prev is not None:
            gap = max(0, t - prev[0])
            stay = gap if gap <= STAY_CAP_S else STAY_LOST_S
            pz = str(prev[1])
            h["play"] += stay
            h["zones"].setdefault(pz, [0, 0])[0] += stay
            spots = g_line[:-1] if g_line and len(g_line) > 1 else [_cell((prev[2], prev[4]), CELL_G)]
            cells = h["g"].setdefault(pz, {})
            for c in spots:
                cells.setdefault("%d,%d" % c, [0, 0])[0] += stay / len(spots)
            if prev[5] is not None and prev[6] is not None:
                spots = m_line[:-1] if m_line and len(m_line) > 1 else [_cell((prev[6], prev[7]), CELL_M)]
                cells = h["m"].setdefault(pz, {})
                for c in spots:
                    cells.setdefault("%d,%d,%d" % ((prev[5],) + c), [0, 0])[0] += stay / len(spots)
            if count_day:
                day = days.setdefault(self.day_of(prev[0]), {"play": 0, "names": []})
                day["play"] += stay
                if name not in day["names"]:
                    day["names"].append(name)
        if now_pt is None:
            return
        zone = str(now_pt[1])
        if not moved:
            h["zones"].setdefault(zone, [0, 0])[1] += 1
        entered = g_line[1:] if moved else [_cell((now_pt[2], now_pt[4]), CELL_G)]
        cells = h["g"].setdefault(zone, {})
        for c in entered:
            cells.setdefault("%d,%d" % c, [0, 0])[1] += 1
        if now_pt[5] is not None and now_pt[6] is not None:
            entered = m_line[1:] if m_line else [_cell((now_pt[6], now_pt[7]), CELL_M)]
            cells = h["m"].setdefault(zone, {})
            for c in entered:
                cells.setdefault("%d,%d,%d" % ((now_pt[5],) + c), [0, 0])[1] += 1

    def _rebuild_heat(self):
        """Makes the heatmap again from the days kept (heat.json of an older layout): every player's points and outs
        in time order, counted as when they came in."""
        self.heat = {"v": HEAT_V, "names": {}}
        events = {}
        folder = self._p("days")
        for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            doc = _load_json(os.path.join(folder, fn), None) if fn.endswith(".json.gz") else None
            if not doc:
                continue
            for name, pts in (doc.get("p") or {}).items():
                events.setdefault(name, []).extend((p[0], 1, p) for p in pts)
            for t, name in doc.get("out") or []:
                events.setdefault(name, []).append((t, 0, None))
        for name, evs in events.items():
            prev = None
            for t, kind, p in sorted(evs, key=lambda e: (e[0], e[1])):
                if kind == 0:
                    self._stay(name, t - OUT_LAG_S, prev, count_day=False)
                    prev = None
                    continue
                self._stay(name, t, prev, p, count_day=False)
                prev = p
        self._save_heat()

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
            for sub in ("days", "thin"):
                try:
                    os.remove(self._p(sub, "%s.json.gz" % d))
                except OSError:
                    pass
        if days:
            first = days[0]
            self.index["sessions"] = [s for s in self.index["sessions"] if self.day_of(s[1]) >= first]
            self.index["forgot"] = [f for f in self.index.get("forgot") or [] if self.day_of(f[2]) >= first]

    def _flush(self):
        for key in sorted(self.days):           # (in order: a day's thinned copy reads the day before's last point)
            doc = self.days[key]
            _save_json(self._p("days", "%s.json.gz" % key), doc)
            self._write_thin(key, doc)
        self.days = {}
        _save_json(self._p("index.json"), self.index)
        self._save_heat()
        _save_json(self._p("state.json"), self.state)
        self.dirty = False
        self.flushed = time.time()

    def _save_heat(self):
        _save_json(self._p(HEAT_FILE), self.heat)
        try:
            os.remove(self._p("heat.json"))     # (before 2.42.1)
        except OSError:
            pass

    def _before(self, key):
        """The last point of the day before `key` that has any, or None."""
        earlier = [d for d in self.index["days"] if d < key and self.index["days"][d].get("last") is not None]
        return self.index["days"][max(earlier)]["last"] if earlier else None

    def _write_thin(self, key, doc):
        """thin/<key>.json.gz from the day's document, and the day's counts in the index: "n" {name: [points, thinned
        points]}, "last" (its last point)."""
        day = self.index["days"].setdefault(key, {"play": 0, "names": []})
        times = [p[0] for ps in (doc.get("p") or {}).values() for p in ps]
        day["last"] = max(times) if times else None
        small = thin_day(doc, self._before(key))
        _save_json(self._p("thin", "%s.json.gz" % key), small)
        day["n"] = {name: [len(p), len(small["p"].get(name, []))] for name, p in (doc.get("p") or {}).items()}

    def _thin_missing(self):
        """(2.42.1) Days kept before the thinned copies: made once, oldest first."""
        changed = False
        for key in sorted(self.index["days"]):
            if "n" in self.index["days"][key] and os.path.isfile(self._p("thin", "%s.json.gz" % key)):
                continue
            doc = _load_json(self._p("days", "%s.json.gz" % key), None)
            if doc is None:
                continue
            self._write_thin(key, doc)
            changed = True
        if changed:
            _save_json(self._p("index.json"), self.index)

    def _repair(self):
        """(2.68.1) Once (index v2): days holding lines taken in twice lose the copies, and then the sessions, each day's
        play and the heatmap are counted again from the days. A monitor that lost state.json read both logs again from
        their start, so every point, knockout, out, NM event and session from then on was kept twice (the sessions list
        twice as long, a forgotten session back, the heatmap and play doubled)."""
        twice = False
        for key in sorted(self.index["days"]):
            doc = self.days.get(key) or _load_json(self._p("days", "%s.json.gz" % key), None)
            if not doc:
                continue
            changed = False
            for name, pts in list((doc.get("p") or {}).items()):
                once = _once(sorted(pts, key=lambda p: p[0]), 5)
                changed |= len(once) != len(pts)
                doc["p"][name] = once
            for name, rows in list((doc.get("lv") or {}).items()):
                once = _once(rows)
                changed |= len(once) != len(rows)
                doc["lv"][name] = once
            for part in ("ko", "out", "nm"):
                once = _once(doc.get(part) or [])
                changed |= len(once) != len(doc.get(part) or [])
                doc[part] = once
            if changed:
                self.days[key] = doc
                twice = True
        if twice:
            self._recount()
        self.index["v"] = INDEX_V
        self._flush()
        self.heat_rev += 1

    def _recount(self):
        """(2.68.1) The sessions, each day's play and the heatmap counted again from the days kept, as the logs were
        taken in (_take_trail): a session ends at an "out" or a gap over SESSION_GAP_S. The session being played stays
        in state.json."""
        self.heat = {"v": HEAT_V, "names": {}}
        for day in self.index["days"].values():
            day["play"] = 0
        events = {}
        for key in sorted(self.index["days"]):
            doc = self._doc_of(key)
            for name, pts in (doc.get("p") or {}).items():
                events.setdefault(name, []).extend((p[0], 1, p) for p in pts)
            for t, name in doc.get("out") or []:
                events.setdefault(name, []).append((t, 0, None))
            for k in doc.get("ko") or []:
                events.setdefault(k[1], []).append((k[0], 2, None))
        sessions = []
        for name, evs in events.items():
            prev, s = None, None
            playing = (self.state.get("open") or {}).get(name)
            for t, kind, p in sorted(evs, key=lambda e: (e[0], e[1])):
                if kind == 2:
                    if s:
                        s["ko"] += 1
                    continue
                if kind == 0:
                    self._stay(name, t - OUT_LAG_S, prev)
                    prev = None
                    if s:
                        sessions.append([s["start"], s["end"], name, s["play"], s["zones"], s["ko"]])
                    s = None
                    continue
                self._stay(name, t, prev, p)
                if s and t - s["end"] > SESSION_GAP_S:
                    sessions.append([s["start"], s["end"], name, s["play"], s["zones"], s["ko"]])
                    s = None
                if s is None:
                    s = {"start": t, "end": t, "play": 0, "zones": [], "ko": 0}
                if prev is not None and t - prev[0] <= STAY_CAP_S:
                    s["play"] += t - prev[0]
                s["end"] = t
                if p[1] not in s["zones"]:
                    s["zones"].append(p[1])
                prev = p
            if s and not (playing and playing["start"] <= s["end"]):
                sessions.append([s["start"], s["end"], name, s["play"], s["zones"], s["ko"]])
        self.index["sessions"] = sorted(sessions, key=lambda r: r[0])

    def clear(self):
        """Forgets the history and the heatmap (what the logs hold now is not read again). False when another process
        writes the store."""
        with self.lock:
            if not self._own():
                return False
            for sub in ("days", "thin"):
                for name in os.listdir(self._p(sub)) if os.path.isdir(self._p(sub)) else []:
                    try:
                        os.remove(self._p(sub, name))
                    except OSError:
                        pass
            self.index = {"v": INDEX_V, "days": {}, "sessions": []}
            self.heat = {"v": HEAT_V, "names": {}}
            self.state["open"], self.state["last"] = {}, {}
            self.days = {}
            self._flush()
            self.heat_rev += 1
            return True

    def forget(self, name, t0, t1):
        """(2.68.0) Forgets what one player did from t0 to t1 (a session the user does not want kept, such as hours
        standing still): their points, knockouts, levels and outs there, the sessions inside the range, and the time
        and visits those points added to the heatmap and to each day's play. NM events stay (they are the world's).
        Returns how many points went; False when another process writes the store; ValueError while the range
        touches the session being played."""
        with self.lock:
            if not self._own():
                return False
            s = (self.state.get("open") or {}).get(name)
            last = (self.state.get("last") or {}).get(name)
            if (s and s["end"] >= t0 and s["start"] <= t1) or (last and t0 <= last[0] <= t1):
                raise ValueError("that time is still being played")
            keys = [d for d in sorted(self.index["days"]) if self.day_of(t0) <= d <= self.day_of(t1)]
            later = [d for d in sorted(self.index["days"]) if keys and d > keys[-1] and self.index["days"][d].get("last")]
            gone, outs, after = [], [], None
            for key in keys:
                doc = self._day_key(key)[1]
                pts = (doc.get("p") or {}).get(name, [])
                gone += [p for p in pts if t0 <= p[0] <= t1]
                if name in (doc.get("p") or {}):
                    doc["p"][name] = [p for p in pts if not t0 <= p[0] <= t1]
                    if not doc["p"][name]:
                        del doc["p"][name]
                doc["ko"] = [k for k in doc.get("ko") or [] if not (k[1] == name and t0 <= k[0] <= t1)]
                if name in (doc.get("lv") or {}):
                    doc["lv"][name] = [r for r in doc["lv"][name] if not t0 <= r[0] <= t1]
            for key in keys + later[:1]:
                pts = (self._day_key(key)[1].get("p") or {}).get(name, [])
                nxt = [p[0] for p in pts if p[0] > t1]
                if nxt:
                    after = min(nxt) if after is None else min(after, min(nxt))
            for key in keys:            # (an "out" comes OUT_LAG_S after the session's last point)
                doc = self._day_key(key)[1]
                mine = [o for o in doc.get("out") or [] if o[1] == name and t0 <= o[0] <= t1 + SESSION_GAP_S
                        and (after is None or o[0] < after)]
                outs += [o[0] for o in mine]
                doc["out"] = [o for o in doc.get("out") or [] if o not in mine]
            # what those points added: counted again on their own, then taken off
            delta, days = {"v": HEAT_V, "names": {}}, {}
            evs = sorted([(p[0], 1, p) for p in gone] + [(t, 0, None) for t in outs], key=lambda e: (e[0], e[1]))
            prev = None
            for t, kind, p in evs:
                if kind == 0:
                    self._stay(name, t - OUT_LAG_S, prev, heat=delta, days=days)
                    prev = None
                    continue
                self._stay(name, t, prev, p, heat=delta, days=days)
                prev = p
            if prev is not None and after is not None:      # (the few seconds the next point gives the last one)
                self._stay(name, after, prev, heat=delta, days=days)
            h = self.heat["names"].get(name)
            d = delta["names"].get(name)
            if h and d:
                _take_heat(h, d)
            for key, row in days.items():
                day = self.index["days"].get(key)
                if day:
                    day["play"] = max(0, day["play"] - row["play"])
            for key in keys:
                day = self.index["days"].get(key)
                if day and name in day.get("names", []) and not (self._day_key(key)[1].get("p") or {}).get(name):
                    day["names"].remove(name)
            for key in later[:1]:
                self._day_key(key)          # (its thinned copy starts from the day before's last point: written again)
            self.index["sessions"] = [r for r in self.index["sessions"] if not (r[2] == name and t0 <= r[0] and r[1] <= t1)]
            self.index.setdefault("forgot", []).append([name, t0, t1])     # (2.68.1) never taken in again
            seen = (self.state.get("seen") or {}).get(name)
            if seen and t0 <= seen["t"] <= t1:     # (2.83.0) found again from the days that are left
                del self.state["seen"][name]
            self._flush()
            self.heat_rev += 1
            return len(gone)

    def _saw(self, name, p, lvl=None, job=""):
        """(2.83.0) A player's newest point, kept after they log out ("out" drops them from "last"): state "seen"
        {name: {t, zone, x, y, z, lvl, job}}. Level and job carry over from the point before when this one has none."""
        seen = self.state.setdefault("seen", {})
        had = seen.get(name)
        if had and had["t"] > p[0]:
            return
        seen[name] = {"t": p[0], "zone": p[1], "x": p[2], "y": p[3], "z": p[4],
                      "lvl": int(lvl) if lvl is not None else (had or {}).get("lvl"),
                      "job": job or (had or {}).get("job") or ""}

    def _seen_from_days(self, name):
        """(2.83.0) A player's newest point read from the newest day that has one (history kept before 2.83.0)."""
        for key in sorted(self.index["days"], reverse=True):
            day = self.index["days"][key]
            if name not in (day.get("names") or []) and name not in (day.get("n") or {}):    # (names: those who played)
                continue
            doc = self._doc_of(key)
            pts = (doc.get("p") or {}).get(name) or []
            if not pts:
                continue
            lv = ((doc.get("lv") or {}).get(name) or [[0, None, ""]])[-1]
            self._saw(name, max(pts, key=lambda q: q[0]), lv[1], lv[2])
            return

    # ---- questions
    def last_seen(self, names=None):
        """(2.83.0, user 2026-12-21: "If I am logged out, show me the last on location") Where each player in the
        history was last seen, newest first: [{name, t, zone, x, y, z, lvl, job}]. names: only these."""
        with self.lock:
            want = list(names) if names is not None else self.names()
            seen = self.state.setdefault("seen", {})
            for n in want:
                if n not in seen:
                    self._seen_from_days(n)
            rows = [dict(seen[n], name=n) for n in want if n in seen]
        return sorted(rows, key=lambda r: -r["t"])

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

    def _doc_of(self, key):
        """A day's document: the one in memory while not written yet, else its file."""
        return self.days.get(key) or _load_json(self._p("days", "%s.json.gz" % key), None) or {}

    def _thin_of(self, key):
        """A day's thinned document: made from the one in memory while not written yet, else thin/ (made from days/
        when missing)."""
        if key in self.days:
            return thin_day(self.days[key], self._before(key))
        doc = _load_json(self._p("thin", "%s.json.gz" % key), None)
        if doc is None:
            full = _load_json(self._p("days", "%s.json.gz" % key), None)
            doc = thin_day(full, self._before(key)) if full else {}
        return doc

    def _days_between(self, t0, t1):
        lo, hi = self.day_of(t0), self.day_of(t1)
        return [d for d in sorted(self.index["days"]) if lo <= d <= hi]

    def trail(self, name, t0, t1, most=TRAIL_MOST, with_events=False, heights=False):
        """Where a player went between two times: {"segs": [[[t, zone, x, z, map, px, py], ...]], "ko": [...],
        "nm": [...] (with_events: only those while the player played, a segment's first point to a minute after its
        last, so a replay of everything kept gets no events from the time away)}. A segment ends at a gap of
        SESSION_GAP_S or an "out".
        (2.42.1) When the thinned copies (thin/) hold `most` points or more of the range, they are read in place of the
        days: a replay of 3,000 hours opens about a sixth of the points. The days are read in order and split into
        segments as they come; past 4 x most points, each segment is thinned as soon as it ends, so the points held
        stay near 4 x most.
        heights: each point has its height y at its end (2.99.0, for the ways around walls)."""
        with self.lock:
            days = self._days_between(t0, t1)
            counts = [self.index["days"].get(d, {}).get("n") for d in days]
            known = all(c is not None for c in counts)
            small = known and sum(c.get(name, [0, 0])[1] for c in counts) >= most
            total = sum(c.get(name, [0, 0])[1 if small else 0] for c in counts) if known else 0
            segs, spans, cur, kos, outs, nms, oi = [], [], [], [], [], [], 0

            def close(cur):
                if cur:
                    spans.append((cur[0][0], cur[-1][0] + 60))
                    segs.append(thin(cur, max(2, -(-len(cur) * 4 * most // total))) if total > 4 * most else cur)
                return []

            for d in days:          # (in time order: each day's outs come before the next day's points)
                doc = self._thin_of(d) if small else self._doc_of(d)
                kos += [k for k in doc.get("ko") or [] if k[1] == name and t0 <= k[0] <= t1]
                outs += sorted(o[0] for o in doc.get("out") or [] if o[1] == name and t0 <= o[0] <= t1)
                if with_events:
                    nms += [e for e in doc.get("nm") or [] if t0 <= e[0] <= t1]
                pts = sorted(([p[0], p[1], p[2], p[4], p[5], p[6], p[7]] + ([p[3]] if heights else [])
                              for p in (doc.get("p") or {}).get(name, [])
                              if t0 <= p[0] <= t1), key=lambda p: p[0])
                for p in pts:
                    ended = False
                    while oi < len(outs) and outs[oi] < p[0]:
                        ended = ended or bool(cur and cur[-1][0] <= outs[oi])
                        oi += 1
                    if cur and (ended or p[0] - cur[-1][0] > SESSION_GAP_S):
                        cur = close(cur)
                    cur.append(p)
            close(cur)
        if with_events:
            starts = [a for a, _ in spans]
            nms = [e for e in nms if (i := bisect.bisect_right(starts, e[0]) - 1) >= 0 and e[0] <= spans[i][1]]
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

    def levels_at(self, asks):
        """(2.84.0, user 2026-12-22: "For each NM, your deaths and kills should also log the job/subjob and my lv at
        that time") A player's level and main job at each time, for NM kills and deaths logged before the NM log
        carried them: asks [(name or None, t, death)] -> [{"name", "lvl", "job"} or None]. name None: the player with
        the travel point nearest before t (offline, that is you). death: the knockout line at that time wins (it
        has the level when you fell). None when the player had no travel point from LEVEL_NEAR_S before t to 60 s
        after, or no level line is kept (days dropped past KEEP_PLAY_S)."""
        out = []
        with self.lock:
            keys = sorted(self.index["days"])
            docs = {}

            def doc(key):
                if key not in docs:
                    docs[key] = self._doc_of(key)
                return docs[key]

            for name, t, death in asks:
                out.append(self._level_at(name, int(t), death, keys, doc))
        return out

    def _level_at(self, name, t, death, keys, doc):
        at = bisect.bisect_right(keys, self.day_of(t + 60))
        near = [k for k in keys[max(0, at - 2):at] if k >= self.day_of(t - LEVEL_NEAR_S)]
        best = None     # (point time, name)
        for key in near:
            for n, pts in (doc(key).get("p") or {}).items():
                if name is not None and n != name:
                    continue
                for p in pts:
                    if t - LEVEL_NEAR_S <= p[0] <= t + 60 and (best is None or abs(p[0] - t) < abs(best[0] - t)):
                        best = (p[0], n)
        if best is None:
            return None
        who = best[1]
        if death:
            for key in near:
                for k in doc(key).get("ko") or []:
                    if k[1] == who and abs(k[0] - t) <= 5 and k[9] is not None and k[10]:
                        return {"name": who, "lvl": int(k[9]), "job": k[10]}
        for key in reversed(keys[max(0, at - LEVEL_BACK_DAYS):at]):
            lines = [r for r in (doc(key).get("lv") or {}).get(who) or [] if r[0] < t]
            if lines:
                r = max(lines, key=lambda r: r[0])
                return {"name": who, "lvl": int(r[1]), "job": r[2] or ""} if r[2] else None
        return None

    def heat_of(self, name, zone=None):
        """Where a player stays: {"play", "zones": {zone: [s, visits]}, "g": {zone: [[cx, cz, s, visits]]}, "m": {zone:
        [[map, cx, cy, s, visits]]} (asked for one area, its spots of ground and of its maps only; else every area's spots
        of ground and no map spots), "cell_g", "cell_m", "rev"}. Seconds are
        rounded to tenths."""
        with self.lock:
            h = self.heat["names"].get(name) or {"play": 0, "zones": {}, "g": {}, "m": {}}
            def row(k, v):
                return [int(x) for x in k.split(",")] + [round(v[0], 1), v[1]]
            g = {z: [row(k, v) for k, v in cells.items()] for z, cells in h["g"].items() if zone is None or z == str(zone)}
            m = {}
            if zone is not None and str(zone) in h["m"]:
                m[str(zone)] = [row(k, v) for k, v in h["m"][str(zone)].items()]
            return {"name": name, "play": round(h["play"], 1), "zones": {z: [round(v[0], 1), v[1]] for z, v in h["zones"].items()},
                    "g": g, "m": m, "cell_g": CELL_G, "cell_m": CELL_M, "rev": self.heat_rev}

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
        for k in ("left", "src", "paused", "hpp", "x", "z", "lvl", "maxhp", "count", "hours", "closes"):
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
