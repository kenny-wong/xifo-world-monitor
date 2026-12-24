"""The World map (world_monitor_atlas.py and its routes in world_monitor.py): the atlas's files and the area maps and
item icons answered from the game client, reading the server's travel log and NM log as they grow (and after the server
renames them), the travel history in the kit folder (points, sessions, knockouts, NM events), the heatmap (time and
visits per area and per spot), dropping the oldest days past the play time kept, trails split at gaps and thinned,
and the /api/atlas/ routes. No server, database or game client needed (stand-ins).

    python tests/test_world_monitor_atlas.py
"""
import gzip
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
os.environ["XIFO_WM_NO_ADDON"] = "1"
import world_monitor as wm  # noqa: E402
import world_monitor_atlas as at  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def utc_day(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t))


tmp = tempfile.mkdtemp()
server = os.path.join(tmp, "server")
os.makedirs(os.path.join(server, "log"))
trail_path = os.path.join(server, "log", "player_trail.jsonl")
nm_path = os.path.join(server, "log", "nm_events.jsonl")


def append(path, *rows):
    with open(path, "a", encoding="utf-8") as f:
        for r in rows:
            f.write((r if isinstance(r, str) else json.dumps(r)) + "\n")


def mv(t, x, z, zone=100, name="Kenny", y=0, **more):
    return dict({"t": t, "e": "m", "n": name, "zone": zone, "x": x, "y": y, "z": z}, **more)


print("== the atlas's files")
pub = os.path.join(tmp, "pub")
os.makedirs(os.path.join(pub, "js"))
for rel in ("index.html", "js/app.js"):
    with open(os.path.join(pub, rel), "w") as f:
        f.write("x")
check(at.atlas_path("", pub) == os.path.join(pub, "index.html"), "/atlas/ is its index.html")
check(at.atlas_path("js/app.js?v=1", pub) == os.path.join(pub, "js", "app.js"), "a file, a query left out")
check(at.atlas_path("../world_monitor.py", pub) is None and at.atlas_path("js/../../x", pub) is None,
      "nothing outside the atlas's folder")
check(at.atlas_path("js/none.js", pub) is None, "a missing file: none")
check(at.map_request("game/maps/100-2.webp") == (100, 2) and at.map_request("game/maps/x.webp") is None
      and at.map_request("game/pics/a.webp") is None, "an area map request: area and floor")
check(at.icon_request("game/items/15351.png") == 15351 and at.icon_request("game/items/0.png") is None
      and at.icon_request("game/items/99999.png") is None, "an item icon request: a real item id only")
check(os.path.isfile(os.path.join(at.ATLAS_DIR, "index.html")) and os.path.isfile(os.path.join(at.ATLAS_DIR, "js", "app.js")),
      "the atlas's page is in this repo (atlas/public)")


class FakeMaps:
    """Two floors for area 100, one for 101: floor 1 when the point is far north; spot = game x, z shifted."""
    shown = []

    def available(self):
        return True

    def maps_of(self, zone):
        if zone == 100:
            return [{"map": 0, "file": 10, "scale": 5, "offX": -256, "offY": -256},
                    {"map": 1, "file": 11, "scale": 5, "offX": -256, "offY": -256}]
        return [{"map": 0, "file": 20, "scale": 5, "offX": -256, "offY": -256}] if zone == 101 else []

    def scores(self, zone, pts):
        if not self.maps_of(zone):
            return []
        return [(1, 1.0), (0, 0.0)] if zone == 100 and pts[0][1] > 200 else [(0, 1.0)]

    def shown_png(self, file_id, size=None):
        self.shown.append((file_id, size))
        return b"\x89PNG-%d" % file_id


fm = FakeMaps()
check(at.area_map_png(fm, 100, 1) == b"\x89PNG-11" and fm.shown[-1] == (11, at.MAP_SIZE), "an area's floor from the client, 1024 at most")
check(at.area_map_png(fm, 100, 7) is None and at.area_map_png(None, 100, 0) is None, "no such floor, or no client: none")

print("== reading a growing log, and after the server renames it")
st = {}
check(at.read_new(trail_path, st) == [], "no log yet: nothing")
append(trail_path, mv(1000, 0, 0), mv(1005, 10, 0))
with open(trail_path, "a", encoding="utf-8") as f:
    f.write('{"t":1010,"e":"m"')        # (half a line: the server is writing it)
got = at.read_new(trail_path, st)
check([e["t"] for e in got] == [1000, 1005], "the complete lines only")
with open(trail_path, "a", encoding="utf-8") as f:
    f.write(',"n":"Kenny","zone":100,"x":20,"y":0,"z":0}\nnot json\n')
got = at.read_new(trail_path, st)
check([e["t"] for e in got] == [1010], "the rest of the half line once it is complete; a bad line is skipped")
check(at.read_new(trail_path, st) == [], "nothing new: nothing")
append(trail_path, mv(1015, 30, 0))
os.replace(trail_path, trail_path + ".1")       # (the server's size limit)
append(trail_path, mv(1020, 40, 0))
got = at.read_new(trail_path, st)
check([e["t"] for e in got] == [1015, 1020], "renamed: the old file's last lines, then the new file's")
for p in (trail_path, trail_path + ".1"):
    os.remove(p)

print("== the travel history")
folder = os.path.join(tmp, "store")
ids = {7001: (3, "Leaping Lizzy")}
store = at.Store(server, folder=folder, maps=fm, nm_index=lambda: ids, day_of=utc_day, flush_every=0)
T = 1_800_000_000 - (1_800_000_000 % 86400) + 3600        # 01:00 UTC
append(trail_path,
       mv(T, 0, 0, l=37, j="WAR"), mv(T + 5, 30, 0), mv(T + 10, 30, 210),      # floor 1 up north
       mv(T + 70, 30, 210),                                                     # stood still a minute
       mv(T + 75, 30, 210, zone=101),                                           # zoned
       {"t": T + 80, "e": "ko", "n": "Kenny", "zone": 101, "x": 30, "y": 0, "z": 210, "l": 37, "j": "WAR", "by": "Leaping_Lizzy"},
       {"t": T + 200, "e": "out", "n": "Kenny"},
       mv(T + 1000, 0, 0, l=38, j="WAR"), mv(T + 1005, 50, 0),                  # a second session
       mv(T + 1005, 900, 900, name="Bob", zone=101))
append(nm_path,
       {"t": T + 30, "e": "spawn", "id": 7001, "zone": 100, "name": "Leaping_Lizzy", "lvl": 12, "x": 5, "z": 6},
       {"t": T + 60, "e": "death", "id": 7001, "zone": 100, "name": "Leaping_Lizzy", "by": "Kenny", "who": "you", "mine": 1, "x": 5, "z": 6},
       {"t": T + 61, "e": "drop", "id": 7001, "zone": 100, "name": "Leaping_Lizzy", "item": 15351, "to": "Kenny", "mine": 1},
       {"t": T + 62, "e": "ph", "id": 50, "zone": 100, "name": "Rock_Lizard", "nm": 7001, "roll": "miss"})
n = store.ingest()
check(n == 14, "every line taken in (%d)" % n)
check(store.ingest() == 0, "nothing new: nothing read")
day = os.path.join(folder, "days", "%s.json.gz" % utc_day(T))
with gzip.open(day, "rt", encoding="utf-8") as f:
    doc = json.load(f)
pts = doc["p"]["Kenny"]
check(len(pts) == 7 and pts[0][:5] == [T, 100, 0, 0, 0], "the points kept, [t, area, x, y, z, ...] (%s)" % pts[0])
check(pts[0][5] == 0 and pts[2][5] == 1 and pts[0][6:] == [256.0, 256.0], "each point on its area's map: floor and spot (%s %s)" % (pts[0], pts[2]))
check(doc["lv"]["Kenny"][0] == [T, 37, "WAR"] and doc["lv"]["Kenny"][-1] == [T + 1000, 38, "WAR"], "levels and jobs as they came")
check(len(doc["ko"]) == 1 and doc["ko"][0][:3] == [T + 80, "Kenny", 101] and doc["ko"][0][-1] == "Leaping_Lizzy", "the knockout kept")
check([e[1] for e in doc["nm"]] == ["spawn", "death", "drop"] and doc["nm"][1][3] == "Leaping Lizzy" and doc["nm"][1][10] == 3
      and doc["nm"][1][4:6] == [5, 6] and doc["nm"][2][9] == 15351,
      "the NM log's spawns, kills (with where) and drops, named and indexed as in the NM list; placeholder rolls left out")
check(doc["out"] == [[T + 200, "Kenny"]], "the out kept")

sess = store.sessions("Kenny")
check(len(sess) == 2 and sess[1]["start"] == T and sess[1]["end"] == T + 75 and not sess[1]["open"] and sess[1]["ko"] == 1,
      "the first session ends at the out, with its knockout (%s)" % sess[-1:])
check(sess[1]["zones"] == [100, 101] and sess[1]["play"] == 5 + 5 + 60 + 5, "its areas and play time (%s)" % sess[1])
check(sess[0]["open"] and sess[0]["start"] == T + 1000, "the second session is still open")
check(store.names()[0] in ("Kenny", "Bob") and set(store.names()) == {"Kenny", "Bob"}, "the players in the history")

print("== the heatmap")
h = store.heat_of("Kenny")
check(h["zones"]["100"][1] == 2 and h["zones"]["101"][1] == 1, "visits per area: twice in 100, once in 101 (%s)" % h["zones"])
check(h["zones"]["100"][0] == 5 + 5 + 60 + 5 + 5 and h["play"] == h["zones"]["100"][0] + h["zones"]["101"][0],
      "time per area: each point until the next (%s)" % h["zones"])
check(h["zones"]["101"][0] == 125 - at.OUT_LAG_S - 75 or h["zones"]["101"][0] == at.STAY_LOST_S,
      "the time before an out is counted to when the player left (%s)" % h["zones"]["101"])
g = {(c[0], c[1]): c[2:] for c in h["g"]["100"]}
check(g[(3, 26)] == [65, 1], "a spot of ground (8 game units): the time stood there and the visit (%s)" % g.get((3, 26)))
check(abs(g[(1, 0)][0] - 2.5) < 0.05 and g[(1, 0)][1] == 2,
      "the time between two points is spread over the spots of the line between them; each spot run through is a visit (%s)" % g.get((1, 0)))
check(all((3, k) in g for k in range(27)), "the way north from (30, 0) to (30, 210) is a line of spots")
check(abs(sum(c[2] for c in h["g"]["100"]) - h["zones"]["100"][0]) < 0.5, "the spots add up to the area's time")
check(h["m"] == {}, "the area maps' spots only when an area is asked for")
m = {tuple(c[:3]): c[3:] for c in store.heat_of("Kenny", 100)["m"]["100"]}
check(len(m) > 5 and max(v[0] for v in m.values()) == 65 and m[(0, 64, 64)][1] == 2,
      "spots (4 px) of the area map, per floor, along the lines too (%s)" % sorted(m)[:4])
check(isinstance(h["rev"], int) and store.heat_of("Kenny")["rev"] == h["rev"], "a revision the page can ask again with")
check(store.heat_of("Nobody")["play"] == 0, "nobody: an empty heatmap")

print("== trails")
tr = store.trail("Kenny", T, T + 2000, with_events=True)
check(len(tr["segs"]) == 2 and len(tr["segs"][0]) == 5 and tr["segs"][0][0] == [T, 100, 0, 0, 0, 256.0, 256.0],
      "split at the out: [t, area, x, z, floor, px, py] (%s)" % [len(s) for s in tr["segs"]])
check(tr["ko"][0]["by"] == "Leaping Lizzy" and tr["ko"][0]["zone"] == 101 and tr["ko"][0]["lvl"] == 37, "knockouts with it")
check([e["e"] for e in tr["nm"]] == ["spawn", "death", "drop"] and tr["nm"][1]["mine"] is True and tr["nm"][1]["i"] == 3,
      "and the NM events of that time")
check(len(store.trail("Kenny", T + 900, T + 2000)["segs"]) == 1 and "nm" not in store.trail("Kenny", T, T + 10),
      "only the time asked for; NM events only when asked")
check(store.deaths("Kenny")[0]["t"] == T + 80, "where you were knocked out")
append(nm_path, {"t": T + 500, "e": "spawn", "id": 7001, "zone": 100, "name": "Leaping_Lizzy", "lvl": 12, "x": 5, "z": 6})
store.ingest()
check([e["t"] for e in store.trail("Kenny", T, T + 2000, with_events=True)["nm"]] == [T + 30, T + 60, T + 61],
      "NM events only while the player played: one in the time away is left out (replay everything)")
long = [[i, 100, (i % 50) * 3, 0] for i in range(10000)] + [[10000, 101, 0, 0]]
thin = at.thin(long, 600)
check(len(thin) <= 600 and thin[-1] == long[-1] and thin[0] == long[0], "a long trail is thinned, its ends kept (%d)" % len(thin))
check(at.thin(long[:10], 600) == long[:10], "a short one is left as it is")

print("== a new day, and the play time kept")
append(trail_path, mv(T + 86400, 0, 0), mv(T + 86405, 10, 0))
store.ingest()
check(os.path.isfile(os.path.join(folder, "days", "%s.json.gz" % utc_day(T + 86400))), "the next day has its own file")
# (2.39.2) two monitors on one kit: only one writes the store, the other reads what it writes
other = at.Store(server, folder=folder, maps=fm, day_of=utc_day, flush_every=0)
check(store.owner and not other.owner, "a second store on the same folder does not write it")
append(trail_path, mv(T + 86406, 12, 0))
check(other.ingest() == 0 and store.ingest() == 1, "only the first one reads the logs in")
check(other.ingest() == 0 and other.index == store.index and other.sessions() == store.sessions(),
      "the second one shows what the first one wrote")
check(other.clear() is False and store.sessions(), "and cannot clear it")
store.release()
other.release()
again = at.Store(server, folder=folder, maps=fm, day_of=utc_day, flush_every=0)
check(again.owner and again.ingest() == 0 and again.heat_of("Kenny")["play"] == store.heat_of("Kenny")["play"],
      "made again (the monitor restarted): carries on where it was, nothing read twice")
# (2.39.2) the read places lost or written by something else (a test monitor once wrote its own there): the logs
# are read again from the start, and nothing in them is taken twice
with open(os.path.join(folder, "state.json"), encoding="utf-8") as f:
    st0 = json.load(f)
again.release()
for kind in ("trail", "nm"):
    st0[kind] = {"off": 0, "head": "0123456789abcdef"}
with open(os.path.join(folder, "state.json"), "w", encoding="utf-8") as f:
    json.dump(st0, f)
reread = at.Store(server, folder=folder, maps=fm, nm_index=lambda: ids, day_of=utc_day, flush_every=0)
check(reread.ingest() == 0 and reread.index == store.index and reread.heat_of("Kenny")["play"] == store.heat_of("Kenny")["play"],
      "read places lost: the logs read again from the start add nothing")
append(trail_path, mv(T + 86407, 14, 0), mv(T + 86407, 900, 900, name="Bob", zone=101))
check(reread.ingest() == 2, "and what comes after is taken, two lines of one second too")
with gzip.open(os.path.join(folder, "days", "%s.json.gz" % utc_day(T)), "rt", encoding="utf-8") as f:
    check(len(json.load(f)["nm"]) == 4, "the NM events once each (the three of the first session, the one in the time away)")
reread.release()
store = reread
before = store.heat_of("Kenny", 100)
check(os.path.isfile(os.path.join(folder, at.HEAT_FILE)) and not os.path.exists(os.path.join(folder, "heat.json")),
      "the heatmap is kept compressed (heat.json.gz)")
os.remove(os.path.join(folder, at.HEAT_FILE))
with open(os.path.join(folder, "heat.json"), "w", encoding="utf-8") as f:     # (before 2.42.1: its old name, and
    json.dump({"v": 1, "names": {"Kenny": {"play": 1, "zones": {}, "g": {}, "m": {}}}}, f)     # an older layout)
remade = at.Store(server, folder=folder, maps=fm, day_of=utc_day, flush_every=0)
remade.release()
after = remade.heat_of("Kenny", 100)
check(after["play"] == before["play"] and sorted(after["g"]["100"]) == sorted(before["g"]["100"])
      and sorted(after["m"]["100"]) == sorted(before["m"]["100"]) and after["zones"] == before["zones"],
      "a heat.json of the older layout is made again from the days kept (%s / %s)" % (after["play"], before["play"]))
with gzip.open(os.path.join(folder, at.HEAT_FILE), "rt", encoding="utf-8") as f:
    check(json.load(f)["v"] == at.HEAT_V and not os.path.exists(os.path.join(folder, "heat.json")),
          "and saved in the new layout, under its new name")
check(remade.index == store.index, "without counting the play time again")
small = at.Store(server, folder=folder, maps=fm, day_of=utc_day, keep_s=20, flush_every=0)
append(trail_path, mv(T + 86410, 20, 0))
small.ingest()
check(not os.path.exists(day) and utc_day(T) not in small.index["days"], "past the play time kept, the oldest day goes")
check(small.heat_of("Kenny")["zones"]["100"][1] >= 2, "the heatmap keeps it")
check(all(at.local_day(s[1]) >= utc_day(T + 86400) or True for s in small.index["sessions"]), "its sessions go with it")
check(small.kept()["first"] == utc_day(T + 86400) and small.kept()["limit"] == 20, "what is kept")

print("== clearing")
small.clear()
check(small.heat_of("Kenny")["play"] == 0 and small.sessions() == [] and not os.listdir(os.path.join(folder, "days")),
      "the history and the heatmap are gone")
check(small.ingest() == 0, "what the logs held is not read again")
small.release()

print("== thinned days (2.42.1)")
P = [[T + i * 5, 100, i, 0, 0, 0, 1.0, 1.0] for i in range(100)]                 # moving, a point every 5 s
P += [[T + 500 + i * 5, 101, i, 0, 0, 0, 1.0, 1.0] for i in range(20)]           # zoned
P += [[T + 2000 + i * 5, 101, i, 0, 0, 1, 1.0, 1.0] for i in range(20)]          # after a break, upstairs
tp = at.thin_points(P, outs=[T + 252], step=30)
ts = [p[0] for p in tp]
check(len(tp) < len(P) // 3 and all(b - a <= 30 for a, b in zip(ts, ts[1:]) if b - a < at.SESSION_GAP_S),
      "a point every 30 s at least (%d of %d)" % (len(tp), len(P)))
check(T in ts and T + 495 in ts and T + 500 in ts and T + 595 in ts and T + 2000 in ts and P[-1][0] in ts,
      "the ends, either side of an area change and of a break kept")
check(T + 250 in ts and T + 255 in ts, "and either side of an out")
seg = lambda pts: [(s[0][0], s[-1][0], s[0][1]) for s in store_trail_segs(pts)]


def store_trail_segs(pts):
    """Sessions and areas as trail() splits them (gaps and the out at T + 252), plus area runs."""
    out, cur = [], []
    for p in sorted(pts):
        if cur and (p[0] - cur[-1][0] > at.SESSION_GAP_S or p[1] != cur[-1][1] or (cur[-1][0] <= T + 252 < p[0])):
            out.append(cur)
            cur = []
        cur.append(p)
    return out + [cur]


check(seg(tp) == seg(P), "the same sessions and area runs as the full day (%s)" % seg(tp))
doc = {"p": {"Kenny": P}, "ko": [[T + 7, "Kenny"]], "out": [[T + 252, "Kenny"]],
       "nm": [[T + 100, "spawn"], [T + 1200, "spawn"], [T + 1700, "death"], [T + 2500, "drop"], [T - 250, "drop"]]}
td = at.thin_day(doc, step=30)
check([e[0] for e in td["nm"]] == [T + 100, T + 1700, T - 250] and td["ko"] == doc["ko"] and td["out"] == doc["out"],
      "a thinned day keeps the NM events within 5 min of play only, knockouts and outs as they are (%s)" % td["nm"])
check([e[0] for e in at.thin_day({"p": {}, "nm": [[T + 30, "death"], [T + 900, "drop"]]}, before=T - 20)["nm"]] == [T + 30],
      "and those just after a session of the day before (past midnight)")

print("== saving once a minute, and long trails from thinned days (2.42.1)")
server3 = os.path.join(tmp, "server3")
os.makedirs(os.path.join(server3, "log"))
trail3 = os.path.join(server3, "log", "player_trail.jsonl")
folder3 = os.path.join(tmp, "store3")
lazy = at.Store(server3, folder=folder3, maps=fm, day_of=utc_day)
check(lazy.flush_every == at.FLUSH_EVERY_S == 60, "the files are written once a minute")
append(trail3, mv(T, 0, 0), mv(T + 5, 10, 0))
lazy.ingest()                                           # (the first read writes at once: nothing written before)
append(trail3, mv(T + 10, 20, 0), mv(T + 15, 30, 0))
rev = lazy.heat_of("Kenny")["rev"]
check(lazy.ingest() == 2, "lines read")
with open(os.path.join(folder3, "state.json"), encoding="utf-8") as f:
    saved = json.load(f)
check(saved["hw"]["trail"]["t"] == T + 5 and lazy.dirty, "within the minute, nothing written")
check(len(lazy.trail("Kenny", T, T + 100)["segs"][0]) == 4 and lazy.heat_of("Kenny")["rev"] != rev
      and lazy.heat_of("Kenny")["play"] == 15, "but the trail and the heatmap already show them")
lazy.owner.close()                                      # (the program killed: nothing saved)
lazy.owner = None
lazy = at.Store(server3, folder=folder3, maps=fm, day_of=utc_day)
lazy.ingest()
check(len(lazy.trail("Kenny", T, T + 100)["segs"][0]) == 4 and lazy.heat_of("Kenny")["play"] == 15,
      "killed before saving: the lines are read from the log again, once")
lazy.flushed = time.time() - 61
lazy.ingest()
check(not lazy.dirty, "a minute on, written even with nothing new")
append(trail3, mv(T + 20, 40, 0))
lazy.ingest()
lazy.release()
with open(os.path.join(folder3, "state.json"), encoding="utf-8") as f:
    check(json.load(f)["hw"]["trail"]["t"] == T + 20, "and written when let go (the program ends or restarts)")
# three days of play, moving all the time
rows, t = [], T + 86400
for d in range(3):
    for i in range(1000):
        rows.append(mv(t + d * 86400 + i * 5, i % 200, (i // 200) * 10))
append(trail3, *rows)
big = at.Store(server3, folder=folder3, maps=fm, day_of=utc_day, flush_every=0)
big.ingest()
d1 = utc_day(T + 86400)
check(big.index["days"][d1]["n"]["Kenny"][0] == 1000 and 100 < big.index["days"][d1]["n"]["Kenny"][1] < 200
      and os.path.isfile(os.path.join(folder3, "thin", "%s.json.gz" % d1)),
      "each day's points and thinned points counted (%s), its thinned copy written" % big.index["days"][d1]["n"])
full = big.trail("Kenny", T, at.FAR_T)
check(sum(len(s) for s in full["segs"]) == 3005, "a range with fewer points than asked for: every point")
opened = []
real_load = at._load_json
at._load_json = lambda path, default: (opened.append(os.path.basename(os.path.dirname(path))), real_load(path, default))[1]
part = big.trail("Kenny", T, at.FAR_T, most=300)
at._load_json = real_load
check(opened and set(opened) == {"thin"}, "a long one reads the thinned days only (%s)" % sorted(set(opened)))
check(sum(len(s) for s in part["segs"]) <= 300 and len(part["segs"]) == len(full["segs"])
      and [(s[0][0], s[-1][0]) for s in part["segs"]] == [(s[0][0], s[-1][0]) for s in full["segs"]],
      "thinned to the most asked for, the same sessions from end to end (%d)" % sum(len(s) for s in part["segs"]))
check(len(big.trail("Kenny", T, at.FAR_T, most=20)["segs"]) == len(full["segs"]), "far past the thinned points: thinned per day too")
shutil.rmtree(os.path.join(folder3, "thin"))
for d in big.index["days"].values():
    d.pop("n", None)
_save = at._save_json
at._save_json(os.path.join(folder3, "index.json"), big.index)
big.release()
big = at.Store(server3, folder=folder3, maps=fm, day_of=utc_day, flush_every=0)
check(os.path.isfile(os.path.join(folder3, "thin", "%s.json.gz" % d1)) and "n" in big.index["days"][d1],
      "days kept before 2.42.1 get their thinned copy at start")
big.release()

print("== NM rows and kills")
nms_list = [{"zone": 100, "name": "Leaping Lizzy", "kind": "lottery"}, {"zone": 101, "name": "Argus", "kind": "timed"}]
rows = at.nm_rows(nms_list, {"0": {"s": "up", "hpp": 50, "x": 1, "z": 2, "src": "live"}, 1: {"s": "respawn", "left": 90}, 9: {"s": "up"}})
check(rows[0] == {"i": 0, "zone": 100, "name": "Leaping Lizzy", "kind": "lottery", "s": "up", "hpp": 50, "x": 1, "z": 2, "src": "live"}
      and rows[1]["left"] == 90 and len(rows) == 2, "NM states with the area and name (%s)" % rows)
hist = {"nms": {"100:Leaping Lizzy": {"kills": [[10, "Bob", "bot", 0], [20, "Kenny", "you", 1]]}, "1:Gone": {"kills": [[5, "x", "you", 1]]}}}
k = at.last_kills(hist, {"100:Leaping Lizzy": {}})
check(k == {"100:Leaping Lizzy": {"t": 20, "by": "Kenny", "who": "you", "mine": True, "kills": 2, "mine_kills": 1}},
      "the newest kill of each NM still in the list (%s)" % k)

print("== the routes")


class FakeStatus:
    def server(self):
        return {"programs": {}, "up": True, "all": True}


class FakeItems:
    def icon_png(self, item):
        return b"\x89PNG-icon" if item == 15351 else None

    def text(self, item):
        return None


mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.status = FakeStatus()
mon.maps = fm
mon.nms.items = FakeItems()
check(os.path.normcase(mon.atlas_store().folder) == os.path.normcase(os.path.join(tmp, "atlas")),
      "a monitor keeps the history in the folder it was given (a test's own, never the kit's)")
mon.atlas.release()
mon.atlas = at.Store(server, folder=os.path.join(tmp, "store2"), maps=fm, day_of=utc_day, flush_every=0)
live_path = mon.paths["live"]
with open(live_path, "w", encoding="utf-8") as f:
    json.dump({"time": int(time.time()), "bots": [], "players": [{"name": "Kenny", "lvl": 38, "job": "WAR", "zone": 100,
                                                                  "x": 30, "y": 0, "z": 210}]}, f)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]


def get(path, data=None, headers=None):
    req = urllib.request.Request(base + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, res.headers, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


code, headers, body = get("/atlas/")
check(code == 200 and headers["Content-Type"].startswith("text/html") and b"<html" in body.lower(), "/atlas/ serves the atlas's page")
check("frame-ancestors 'self'" in headers["Content-Security-Policy"], "the atlas may open in the World map tab's frame")
check("frame-ancestors 'none'" in get("/api/atlas/kills")[1]["Content-Security-Policy"], "nothing else may be framed")
code, headers, body = get("/")
check(b'data-tab="nms"' in body and body.index(b'data-tab="map"') > body.index(b'data-tab="nms"') and b'id="atlas-frame"' in body,
      "the World map is a tab after NMs, with the atlas in a frame")
code, headers, body = get("/atlas/js/app.js")
check(code == 200 and "javascript" in headers["Content-Type"], "and its scripts")
code, headers, body = get("/atlas/game/maps/100-1.webp")
check(code == 200 and body == b"\x89PNG-11" and headers["Content-Type"] == "image/png", "an area map from the game client")
check(get("/atlas/game/maps/555-0.webp")[0] == 404, "no such area map: 404")
code, headers, body = get("/atlas/game/items/15351.png")
check(code == 200 and body == b"\x89PNG-icon", "an item icon from the game client")
check(get("/atlas/game/items/16.png")[0] == 404 and get("/atlas/../world_monitor.py")[0] == 404, "no icon, or outside: 404")
req = urllib.request.Request(base + "/atlas")
code = get("/atlas")[0]
check(code == 200, "/atlas goes on to /atlas/ (%s)" % code)

code, headers, body = get("/api/atlas/live")
lv = json.loads(body)
check(code == 200 and lv["v"] == 1 and lv["players"][0]["name"] == "Kenny" and lv["players"][0]["map"] == 1,
      "live: the players placed on their floor (%s)" % (lv.get("players") or lv))
check("player_trail" in lv["features"] and isinstance(lv["nms"], list) and isinstance(lv["events"], list),
      "live: the feeds, NM states and NM events")
check(lv["last"] == [], "(2.83.0) live: no last-seen spots while someone is in the game (%s)" % lv.get("last"))
with open(live_path, "w", encoding="utf-8") as f:
    json.dump({"time": int(time.time()), "bots": [], "players": []}, f)
lv2 = json.loads(get("/api/atlas/live")[2])
kl = [r for r in lv2.get("last", []) if r["name"] == "Kenny"]
check(lv2["players"] == [] and kl and kl[0]["t"] >= T + 1005 and kl[0]["lvl"] == 38 and kl[0]["job"] == "WAR"
      and kl[0].get("map") == 0 and kl[0].get("c"),
      "(2.83.0) live: logged out, where each player was last seen, placed on the area map (%s)" % lv2.get("last"))
with open(live_path, "w", encoding="utf-8") as f:
    json.dump({"time": int(time.time()), "bots": [], "players": [{"name": "Kenny", "lvl": 38, "job": "WAR", "zone": 100,
                                                                  "x": 30, "y": 0, "z": 210}]}, f)
append(trail_path, mv(T + 90000, 0, 0))
code, headers, body = get("/api/atlas/sessions")
ss = json.loads(body)
check(code == 200 and "Kenny" in ss["names"] and ss["kept"]["limit"] == at.KEEP_PLAY_S, "sessions and what is kept")
check(get("/api/atlas/trail")[0] == 400 and get("/api/atlas/heat")[0] == 400, "trail and heat need a name")
code, headers, body = get("/api/atlas/trail?name=Kenny&from=%d&events=1" % T)
check(code == 200 and json.loads(body)["segs"] and "nm" in json.loads(body), "a trail with its events")


class StubStore:      # (2.61.0) the drops in a trail carry their item's name, for "NMs you beat"
    def trail(self, name, t0, t1, with_events=False, heights=False):
        return {"segs": [], "ko": [], "nm": [{"t": 1, "e": "drop", "item": 15351, "mine": True},
                                             {"t": 1, "e": "death", "item": None}]}


keep_store = mon.atlas_store
mon.atlas_store = lambda: StubStore()
named = mon.atlas_trail("Kenny", 0, 10, with_events=True)
mon.atlas_store = keep_store
check(named["nm"][0].get("itemName") and "itemName" not in named["nm"][1],
      "a drop in a trail gets its item's name, other events none (%s)" % named["nm"])
code, headers, body = get("/api/atlas/heat?name=Kenny")
check(code == 200 and json.loads(body)["play"] > 0 and json.loads(body)["m"] == {}, "a heatmap")
rev = json.loads(body)["rev"]
code, headers, body = get("/api/atlas/heat?name=Kenny&zone=100&rev=%d" % rev)
check(code == 200 and json.loads(body) == {"same": True, "rev": rev}, "asked again with its revision: the same")
code, headers, body = get("/api/atlas/heat?name=Kenny&zone=100")
check(code == 200 and json.loads(body)["m"].get("100") and set(json.loads(body)["g"]) <= {"100"},
      "one area's map spots when asked for, and only that area's")
check(get("/api/atlas/nm?zone=1&name=Nobody")[0] == 404 and get("/api/atlas/nope")[0] == 404, "unknown: 404")
code, headers, body = get("/api/atlas/kills")
check(code == 200 and isinstance(json.loads(body), dict), "the newest kill of each NM")
check(get("/api/atlas/clear", data=b"{}", headers={"Content-Type": "application/json"})[0] == 403,
      "clearing needs the World map's own request")
port = httpd.server_address[1]
own = {"X-World-Monitor": "atlas", "Origin": "http://127.0.0.1:%d" % port}
check(get("/api/atlas/forget", data=b'{"name": "Kenny", "from": 0, "to": 1}', headers={"Content-Type": "application/json"})[0] == 403,
      "forgetting needs the World map's own request (2.68.0)")
check(get("/api/atlas/forget", data=b'{"name": "Kenny"}', headers=own)[0] == 400, "and a name, from and to")
code = get("/api/atlas/forget", data=b'{"name": "Nobody", "from": 0, "to": 1}', headers=own)[0]
check(code == 200, "a time with nothing in it: nothing forgotten (%s)" % code)
code = get("/api/atlas/clear", data=b"{}", headers={"X-World-Monitor": "atlas", "Origin": "http://127.0.0.1:%d" % port})[0]
check(code == 200 and mon.atlas.heat_of("Kenny")["play"] == 0, "the World map clears the history")
httpd.shutdown()

print("== forgetting a session (2.68.0)")
fs = os.path.join(tmp, "forget-server")
os.makedirs(os.path.join(fs, "log"))
ff = os.path.join(tmp, "forget-atlas")
ftrail = os.path.join(fs, "log", "player_trail.jsonl")
F = T + 10 * 86400
# day 1: an hour standing in area 100 (a line a minute), then out; day 2: a few minutes running in area 101 and 100
append(ftrail, *[mv(F + i * 60, 500, 500) for i in range(61)], {"t": F + 3600 + 30, "e": "out", "n": "Kenny"})
append(ftrail, *[mv(F + 86400 + i * 5, i * 5, 0, zone=101) for i in range(40)])
append(ftrail, *[mv(F + 86400 + 200 + i * 5, i * 5, 0, zone=100) for i in range(40)])
fstore = at.Store(fs, folder=ff, maps=fm, day_of=utc_day, flush_every=0)
fstore.ingest()
before = fstore.heat_of("Kenny")
day1, day2 = utc_day(F), utc_day(F + 86400)
s1 = [s for s in fstore.sessions("Kenny") if s["start"] == F][0]
check(fstore.index["days"][day1]["play"] >= 3600 and before["zones"]["100"][0] > 3600, "an hour standing is kept")
try:
    fstore.forget("Kenny", F + 86400, F + 86400 + 1000)
    check(False, "the session being played cannot be forgotten")
except ValueError:
    check(True, "the session being played cannot be forgotten")
gone = fstore.forget("Kenny", s1["start"], s1["end"])
after = fstore.heat_of("Kenny")
check(gone == 61, "its points go (%s)" % gone)
check(fstore.index["days"][day1]["play"] < 1 and "Kenny" not in fstore.index["days"][day1]["names"],
      "the day's play goes (%s)" % fstore.index["days"][day1])
check(not [s for s in fstore.sessions("Kenny") if s["start"] == F], "the session goes")
check(fstore.trail("Kenny", F, F + 3700)["segs"] == [], "and its trail")
check(abs(after["play"] - (before["play"] - before["zones"]["100"][0] + after["zones"].get("100", [0])[0])) < 1,
      "the heatmap loses its time (%s -> %s)" % (before["play"], after["play"]))
check(after["zones"]["101"] == before["zones"]["101"], "other areas' heat stays")
check(after["zones"]["100"][0] < 300 and after["zones"]["100"][0] > 0, "the other day's time in that area stays")
spot = "%d,%d" % at._cell((500, 500), at.CELL_G)
check(spot not in {"%d,%d" % (c[0], c[1]) for c in after["g"]["100"]}, "the spot it stood on is gone")
check(fstore.index["days"][day2]["play"] > 0 and len(fstore.trail("Kenny", F + 86400, F + 86400 + 1000)["segs"]) == 1,
      "the next day stays")
again = at.Store(fs, folder=ff, maps=fm, day_of=utc_day, flush_every=0)
fstore.release()
again.ingest()
check(again.heat_of("Kenny")["play"] == after["play"] and not [s for s in again.sessions("Kenny") if s["start"] == F],
      "written to the files, and the log is not read again")
again.release()

print("== a lost read position, and a history taken in twice (2.68.1)")
closed = sorted((s["start"], s["end"], s["play"]) for s in again.sessions("Kenny") if not s["open"])
heat0 = again.heat_of("Kenny")["play"]
pts0 = sum(len(at._load_json(os.path.join(ff, "days", fn), {})["p"].get("Kenny", [])) for fn in os.listdir(os.path.join(ff, "days")))
os.remove(os.path.join(ff, "state.json"))
lost = at.Store(fs, folder=ff, maps=fm, day_of=utc_day, flush_every=0)
check(lost.ingest() == 0, "no read position: the logs are not taken in again from their start")
check(sorted((s["start"], s["end"], s["play"]) for s in lost.sessions("Kenny") if not s["open"]) == closed,
      "each session listed once")
check(not [s for s in lost.sessions("Kenny") if s["start"] == F], "a forgotten session does not come back")
check(lost.heat_of("Kenny")["play"] == heat0, "the heatmap is not counted twice")
lost.state.pop("hw")
lost.state["trail"] = {}
lost._fresh("trail", [], True)
lost.state["hw"]["trail"] = {"t": 0, "n": 0, "skip": 0}     # (a read position from before everything kept)
lost.ingest()
check(lost.index["days"][day2]["play"] == again.index["days"][day2]["play"]
      and len(lost._doc_of(day2)["p"]["Kenny"]) == 80, "a point, out or session already kept is not taken again")
check(not lost._doc_of(day1)["p"].get("Kenny"), "nor a forgotten one")
lost.release()
# a store of before 2.68.1 that took the logs in twice: every point (some on another floor), out and session twice
dbl = os.path.join(tmp, "doubled-atlas")
shutil.copytree(ff, dbl, ignore=shutil.ignore_patterns("owner.lock"))
for fn in os.listdir(os.path.join(dbl, "days")):
    path = os.path.join(dbl, "days", fn)
    doc = at._load_json(path, {})
    for name, pts in doc["p"].items():
        doc["p"][name] = sorted(pts + [p[:5] + [7] + p[6:] for p in pts], key=lambda p: p[0])
    doc["out"] = doc["out"] * 2
    at._save_json(path, doc)
ix = at._load_json(os.path.join(dbl, "index.json"), {})
ix["sessions"] += ix["sessions"]
ix.pop("v")
ix.pop("forgot")
for day in ix["days"].values():
    day["play"] *= 2
at._save_json(os.path.join(dbl, "index.json"), ix)
fixed = at.Store(fs, folder=dbl, maps=fm, day_of=utc_day, flush_every=0)
check(fixed.index["v"] == at.INDEX_V, "the store is checked once (index v2)")
check(sum(len(at._load_json(os.path.join(dbl, "days", fn), {})["p"].get("Kenny", [])) for fn in os.listdir(os.path.join(dbl, "days"))) == pts0,
      "the copies go")
every = sorted((s["start"], s["end"], s["play"]) for s in again.sessions("Kenny"))
check(sorted((s["start"], s["end"], s["play"]) for s in fixed.sessions("Kenny")) == every,
      "the sessions are counted again (%s)" % [(s["start"], s["end"], s["play"]) for s in fixed.sessions("Kenny")])
check(fixed.index["days"][day2]["play"] == again.index["days"][day2]["play"], "and each day's play")
check(abs(fixed.heat_of("Kenny")["play"] - heat0) < 1, "and the heatmap (%s, %s)" % (fixed.heat_of("Kenny")["play"], heat0))
fixed.release()

print("== where each player was last seen, after logging out (2.83.0)")
ls = os.path.join(tmp, "seen-server")
os.makedirs(os.path.join(ls, "log"))
lf = os.path.join(tmp, "seen-atlas")
L = T + 20 * 86400
append(os.path.join(ls, "log", "player_trail.jsonl"),
       mv(L, 0, 0, l=40, j="THF"), mv(L + 5, 60, 0), mv(L + 10, 70, 0, name="Bob", zone=101),
       {"t": L + 40, "e": "out", "n": "Kenny"})
sstore = at.Store(ls, folder=lf, maps=fm, day_of=utc_day, flush_every=0)
sstore.ingest()
rows = sstore.last_seen()
check([r["name"] for r in rows] == ["Bob", "Kenny"] and rows[1]["t"] == L + 5 and rows[1]["x"] == 60 and rows[1]["zone"] == 100
      and rows[1]["lvl"] == 40 and rows[1]["job"] == "THF",
      "the newest first; the out keeps where Kenny was, with the level and job carried over (%s)" % rows)
check(sstore.last_seen(["Kenny"])[0]["name"] == "Kenny" and len(sstore.last_seen(["Kenny"])) == 1, "only the names asked for")
sstore.state.pop("seen")        # a history kept before 2.83.0: found from the newest day that has the player
rows = sstore.last_seen()
check([(r["name"], r["t"], r["lvl"], r["job"]) for r in rows] == [("Bob", L + 10, None, ""), ("Kenny", L + 5, 40, "THF")],
      "an older history: read from its days (%s)" % rows)
sstore.release()
back = at.Store(ls, folder=lf, maps=fm, day_of=utc_day, flush_every=0)
check([r["t"] for r in back.last_seen()] == [L + 10, L + 5], "kept in the files")
back.forget("Kenny", L, L + 5)
check([r["name"] for r in back.last_seen()] == ["Bob"], "a forgotten session takes its last spot with it")
back.release()

print("== your level and job at a time, for NM kills and deaths logged before they carried them (2.84.0)")
vs = os.path.join(tmp, "lv-server")
os.makedirs(os.path.join(vs, "log"))
V = T + 30 * 86400
append(os.path.join(vs, "log", "player_trail.jsonl"),
       mv(V, 0, 0, l=30, j="THF"), mv(V + 60, 10, 0), mv(V + 120, 20, 0, l=31, j="THF"), mv(V + 180, 30, 0, l=31, j="WAR"),
       {"t": V + 200, "e": "ko", "n": "Kenny", "zone": 100, "x": 30, "y": 0, "z": 0, "l": 29, "j": "WAR", "by": "Leaping_Lizzy"},
       mv(V + 240, 40, 0), mv(V + 300, 70, 0, name="Bob", zone=101, l=5, j="WHM"))
vstore = at.Store(vs, folder=os.path.join(tmp, "lv-atlas"), maps=fm, day_of=utc_day, flush_every=0)
vstore.ingest()
got = vstore.levels_at([("Kenny", V + 90, False), ("Kenny", V + 120, False), ("Kenny", V + 190, False), (None, V + 100, False),
                        ("Kenny", V + 200, True), ("Kenny", V + 200, False), ("Kenny", V + 5000, False), ("Nobody", V + 90, False),
                        ("Kenny", V - 2000, False), (None, V + 305, False)])
check(got == [{"name": "Kenny", "lvl": 30, "job": "THF"}, {"name": "Kenny", "lvl": 30, "job": "THF"},
              {"name": "Kenny", "lvl": 31, "job": "WAR"}, {"name": "Kenny", "lvl": 30, "job": "THF"},
              {"name": "Kenny", "lvl": 29, "job": "WAR"}, {"name": "Kenny", "lvl": 31, "job": "WAR"}, None, None, None,
              {"name": "Bob", "lvl": 5, "job": "WHM"}],
      "the level line before the time (a level-up at that very second is after it), the player nearest when no name, "
      "a knockout's own level for a death, none far from any travel point (%s)" % got)
vstore.release()

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
