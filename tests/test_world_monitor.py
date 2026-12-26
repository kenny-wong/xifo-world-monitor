"""World monitor (world_monitor.py): the live file, the life stories, retired bots, merging the database with the live
rows, the area summary and the web routes. No server, database or screen needed (a stand-in database is used).

    python tests/test_world_monitor.py
"""
import json
import re
import shutil
import subprocess
import os
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor as wm  # noqa: E402

os.environ["XIFO_WM_NO_ADDON"] = "1"   # real starts of the monitor leave the game server's add-on alone
passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


tmp = tempfile.mkdtemp()

print("== the live file")
r = wm.read_live(os.path.join(tmp, "missing.json"))
check(r["ok"] is False and "log in" in r["reason"], "no file yet: not ok, and it says to log in")
live_path = os.path.join(tmp, "world_status.json")
live = {"time": 1000, "every": 5,
        "bots": [{"id": 16000001, "name": "Ayame", "lvl": 22, "job": "WAR", "zone": 103, "area": "Valkurm Dunes",
                  "kind": "hunt", "doing": "hunting monsters", "hpp": 80, "fight": True, "gil": 999},
                 {"id": 16000005, "name": "Newbie", "lvl": 1, "job": "WHM", "zone": 238, "area": "Windurst Waters",
                  "kind": "town", "doing": "hanging around town"}],
        "players": [{"name": "Kurami", "lvl": 30, "job": "RDM", "zone": 103, "area": "Valkurm Dunes"}],
        "crowds": {"238": {"crowd": 12}, "103": {"field": [{"lvl": 15, "jobs": "WAR/WHM", "state": "fight", "kills": 3, "alive": 5}]}}}
with open(live_path, "w", encoding="utf-8") as f:
    json.dump(live, f)
r = wm.read_live(live_path, now=1004)
check(r["ok"] and r["age"] == 4 and r["stale"] is False, "a fresh file: ok, 4 s old")
check(wm.read_live(live_path, now=1100)["stale"] is True, "a file 100 s old is stale")
with open(os.path.join(tmp, "bad.json"), "w") as f:
    f.write("{half")
check(wm.read_live(os.path.join(tmp, "bad.json"))["ok"] is False, "half a file: not ok, no crash")

print("== life stories and retired bots")
story = wm.parse_story("100\tAyame\treached level 20\nbroken line\n200\tBobo\tjoined the linkshell Tea\n")
check(story == [(100, "Ayame", "reached level 20"), (200, "Bobo", "joined the linkshell Tea")], "story lines, broken ones skipped")
check(wm.parse_retired("return {\n    [16000002] = true,\n    [16000009] = true,\n}\n") == {16000002, 16000009}, "retired ids")
check(wm.read_story(os.path.join(tmp, "none.txt")) == [] and wm.read_retired(os.path.join(tmp, "none.lua")) == set(),
      "missing files are empty, not errors")
check(wm.area_name("Valkurm_Dunes") == "Valkurm Dunes" and wm.area_name("") == "?", "area names")
check(wm.area_name("Port_San_dOria") == "Port San d'Oria", "San d'Oria gets its apostrophe back")

print("== merging the database with the live rows")
roster = [{"id": 16000001, "name": "Ayame", "lvl": 21, "job": "WAR", "zone": 230, "area": "Southern San d'Oria", "gil": 500},
          {"id": 16000002, "name": "Bobo", "lvl": 40, "job": "BLM", "zone": 241, "area": "Windurst Woods", "gil": 10},
          {"id": 16000003, "name": "Cid", "lvl": 12, "job": "THF", "zone": 235, "area": "Bastok Markets", "gil": 0}]
live_ok = wm.read_live(live_path, now=1004)
rows = wm.merge(roster, live_ok, retired={16000002})
by = {x["id"]: x for x in rows}
check(len(rows) == 4, "three from the database plus one made a moment ago")
check(by[16000001]["online"] and by[16000001]["lvl"] == 22 and by[16000001]["area"] == "Valkurm Dunes",
      "an online bot takes its live level and area")
check(by[16000001]["gil"] == 999 and by[16000001]["kind"] == "hunt", "and its live gil and activity")
check(by[16000002]["retired"] and not by[16000002]["online"], "a retired bot")
check(not by[16000003]["online"] and by[16000003]["area"] == "Bastok Markets", "an offline bot keeps its last area")
check(by[16000005]["online"] and by[16000005]["name"] == "Newbie", "a bot only in the live file is still shown")
check(all(not x["online"] for x in wm.merge(roster, {"ok": False})), "no live file and no sessions: everyone offline")
with_session = [dict(roster[0], session=True), dict(roster[2], session=False)]
m = {x["id"]: x for x in wm.merge(with_session, {"ok": False})}
check(m[16000001]["online"] and not m[16000003]["online"], "no live file: a logged-in session means online")
check(not wm.merge(with_session, {"ok": True, "bots": []})[0]["online"], "with a live file, the live file decides")
stopped = wm.merge(with_session, live_ok, server_up=False)
check(len(stopped) == 2 and not any(x["online"] for x in stopped),
      "(2026-12-01) xi_map not running: nobody online, whatever the old live file or a left-over session says")
check(wm.merge(with_session, {"ok": False}, server_up=True)[0]["online"], "server running, no live file: sessions still count")
t0, _ = wm.summarize(list(m.values()), {"ok": False})
check(t0["kinds"] == {"online": 1}, "an online bot with no live details counts as plain online")

print("== the summary")
totals, zones = wm.summarize(rows, live_ok, {103: "Valkurm Dunes", 238: "Windurst Waters"})
check(totals["roster"] == 3 and totals["retired"] == 1, "roster counts without the retired one")
check(totals["online"] == 2 and totals["players"] == 1 and totals["fighting"] == 1, "online, real players, fighting")
check(totals["kinds"] == {"hunt": 1, "town": 1}, "activities")
check(totals["avg_lvl"] == 11.5 and totals["max_lvl"] == 22, "average level online, highest of the roster")
check(totals["levels"][0] == 1 and totals["levels"][2] == 1 and totals["levels"][4] == 1 and sum(totals["levels"]) == 3,
      "level brackets of 5 (the retired one left out)")
zv = {z["zone"]: z for z in zones}
check(zones[0]["zone"] == 103, "the area you are in comes first")
check(zv[103]["bots"] == 1 and zv[103]["hunting"] == 1 and zv[103]["players"] == 1, "Valkurm: one bot hunting, and you")
check(len(zv[103]["field"]) == 1 and zv[103]["field"][0]["jobs"] == "WAR/WHM", "Valkurm's field party")
check(zv[238]["crowd"] == 12 and zv[238]["town"] == 1, "Windurst Waters: its crowd and one bot in town")

print("== a stopped database answers at once (2.10.4)")
import socket  # noqa: E402
with socket.socket() as s:      # a port nobody listens on: bind one, then let it go
    s.bind(("127.0.0.1", 0))
    free_port = s.getsockname()[1]
db = wm.Database({"db_host": "127.0.0.1", "db_port": free_port, "db_user": "u", "db_pass": "p", "db_name": "d"})
drives = []
db._driver_connect = lambda: drives.append(1)
t0 = time.time()
try:
    db.query("SELECT 1")
    err = None
except Exception as e:
    err = e
check(isinstance(err, ConnectionRefusedError) and str(free_port) in str(err), "nothing on the port: refused, naming the port")
check(time.time() - t0 < 2 and not drives, "within the port check's time, without waiting for the driver")
t0 = time.time()
try:
    db.query("SELECT 1")
except Exception as e:
    err2 = e
check(err2 is err and time.time() - t0 < 0.1, "tried again at once: the same failure, no new connect (back-off)")
db.failed = (time.time() - wm.DB_RETRY_S - 1, err)
listener = socket.socket()
listener.bind(("127.0.0.1", free_port))
listener.listen(1)
try:
    try:
        db._connect()
    except Exception:
        pass
    check(drives == [1] and db.failed is None, "after the back-off, with the port answering, the driver connects")
finally:
    listener.close()

print("== the web routes (stand-in database)")


class FakeDb:
    def roster(self):
        return roster

    def zones(self):
        return {103: "Valkurm Dunes"}

    def job_levels(self, cid):
        return {"WAR": 22, "THF": 11} if cid == 16000001 else {}


mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.paths = {"live": live_path, "story": os.path.join(tmp, "story.txt"), "retired": os.path.join(tmp, "none.lua"),
             "config": os.path.join(tmp, "bots_config.lua")}
with open(mon.paths["config"], "w", encoding="utf-8") as f:   # (as the launcher writes it)
    f.write("-- Written by the launcher\nreturn { enabled = true, roster = 1700, online = 1000, growth = 'fast' }\n")
check(wm.read_bot_config(mon.paths["config"]) == {"online": 1000} and wm.read_bot_config(os.path.join(tmp, "x.lua")) == {"online": None},
      "the launcher's bot settings: the most bots online (none without the file)")
mon.db = FakeDb()


class FakeStatus:
    """This PC's process list and Ollama, stood in: the test must not depend on a server running here."""
    up = True

    def server(self):
        programs = {n: self.up for n in ("xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map")}
        return {"programs": programs, "up": self.up, "all": self.up}

    def read(self):
        return {"server": self.server(), "ai": {"running": True, "models": [{"name": "gemma4:12b", "vram_mb": 7000}]}}


mon.status = FakeStatus()
with open(mon.paths["story"], "w", encoding="utf-8") as f:
    f.write("100\tAyame\treached level 20\n200\tBobo\tjoined the linkshell Tea\n300\tAyame\tbecame a THF\n")
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]


def get(path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as res:
            return res.status, res.headers, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


with open(live_path, "w", encoding="utf-8") as f:   # (a fresh file for the routes: an old one is the last session)
    json.dump(dict(live, time=int(time.time())), f)
code, headers, body = get("/api/world")
w = json.loads(body)
check(re.fullmatch(r"\d+\.\d+\.\d+", w.get("version", "")) is not None and w["version"] == wm.VERSION,
      "the page gets the World monitor's version, x.y.z")
check(code == 200 and w["totals"]["roster"] == 4 and len(w["bots"]) == 4, "/api/world answers with the world")
check("no-store" in headers.get("Cache-Control", "") and "default-src 'self'" in headers.get("Content-Security-Policy", ""),
      "no caching, and a content security policy")
check(w["server"]["up"] is True and w["db_ok"] is True, "/api/world says the server runs and the database answers")
check(w["totals"]["online_max"] == 1000 and w["totals"]["online_target"] == int(w["totals"]["roster"] * 0.9 + 0.5) == 4,
      "(2026-12-03) the Online tile: the setting, and the 90% of the roster the server aims for when that is less")
check(w["world_file"] is None, "no FFXI client here: no world map picture (the Areas map is the sketch)")
check(w["map_v"] == "game", "(2.20.2) no FFXI client here: the HD packs' mark for the picture addresses is \"game\"")
class _PackMaps:
    def available(self):
        return True

    def version(self):
        return "9b4b624b"

check(wm.Monitor.map_version(type("M", (), {"maps": _PackMaps()})()) == "9b4b624b",
      "  with packs: their mark (maps.version()), the one the NMs tab uses too")
mon.status.up = False
w = json.loads(get("/api/world")[2])
check(w["server"]["up"] is False and w["live"]["ok"] is False and w["live"].get("stopped") is True,
      "(2026-12-01) a stopped server: the old live file is not shown as the world now")
check(w["totals"]["online"] == 0 and w["totals"]["players"] == 0 and w["totals"]["roster"] == 3,
      "a stopped server: nobody online, no players, the roster still from the database")
mon.status.up = True
with open(live_path, "w", encoding="utf-8") as f:   # the server runs, but its bot status is from an hour ago
    json.dump(dict(live, time=int(time.time()) - 3600), f)
w = json.loads(get("/api/world")[2])
check(w["live"]["ok"] is False and w["live"].get("asleep") is True and abs(w["live"]["time"] - (int(time.time()) - 3600)) <= 2,
      "(2026-12-03) the server runs with an old bot status: the bots are asleep until you log in")
check(w["totals"]["online"] == 0 and w["totals"]["players"] == 0 and len(w["bots"]) == 3,
      "an old bot status is the last session: its 2 bots and 1 player are not counted as online now")
with open(live_path, "w", encoding="utf-8") as f:   # (2.7.1) fresh, but nobody online: the add-on writes it anyway
    json.dump(dict(live, time=int(time.time()), bots=[], players=[]), f)
w = json.loads(get("/api/world")[2])
check(w["live"]["ok"] is False and w["live"].get("asleep") is True and not w["live"].get("stale"),
      "a fresh bot status with no bot and no player online: the bots are asleep until you log in")
with open(live_path, "w", encoding="utf-8") as f:
    json.dump(dict(live, time=int(time.time())), f)
w = json.loads(get("/api/world")[2])
check(w["live"]["ok"] is True and not w["live"].get("asleep"), "  and with bots online again: live")
a = json.loads(get("/api/area?zone=103")[2])
check(a["zone"] == 103 and [b["name"] for b in a["bots"]] == ["Ayame"] and [p["name"] for p in a["players"]] == ["Kurami"]
      and a["maps_ok"] is False and a["maps"] == [] and "c" not in a["bots"][0] and set(a["bots"][0]) <= {
          "id", "name", "lvl", "job", "sub", "kind", "doing", "hpp", "map", "c", "grid"},
      "(2.18.0) /api/area: the area's online bots and players (no FFXI client here: no maps, so no spots): %s" % a)
check(a["map_v"] == "game", "(2.20.2) /api/area carries the HD packs' mark for its picture addresses")
check(get("/api/area?zone=x")[0] == 400, "  a zone that is not a number is refused")
code, body = get("/api/ai")[0], get("/api/ai")[2]
check(code == 200 and json.loads(body)["models"][0]["name"] == "gemma4:12b", "/api/ai: the local AI")
code, _, body = get("/api/bot?id=16000001")
b = json.loads(body)
check(code == 200 and b["jobs"] == {"WAR": 22, "THF": 11}, "/api/bot: job levels")
check([s["text"] for s in b["story"]] == ["became a THF", "reached level 20"], "/api/bot: its own story, newest first")
check(get("/api/bot?id=42")[0] == 404 and get("/api/bot?id=x")[0] == 400, "unknown or bad bot id")
code, _, body = get("/api/news")
check(code == 200 and json.loads(body)[0]["text"] == "became a THF", "/api/news: newest first")
code, headers, body = get("/")
check(code == 200 and b"<title>XIFO World Monitor</title>" in body and "text/html" in headers.get("Content-Type", ""), "the page itself")
check(get("/app.js")[0] == 200 and get("/style.css")[0] == 200, "its script and style sheet")
check(b'id="version"' in get("/")[2], "the page has a place for the version")
check(b'href="https://github.com/kenny-wong/xifo-world-monitor"' in get("/")[2] and b"by kenny-wong" in get("/")[2],
      "(2.46.1) the version links to the repo, with the credit beside it")
regions = get("/regions.js")[2].decode("utf-8")
check("\"230\": \"San d'Oria\"" in regions and '"100": "Ronfaure"' in regions and '"103": "Zulkheim"' in regions,
      "areas know their region (San d'Oria city, Ronfaure, Zulkheim)")
check("\"Ronfaure\": \"San d'Oria\"" in regions and '"Gustaberg": "Bastok"' in regions and '"Sarutabaruta": "Windurst"' in regions,
      "each nation's starting region belongs to it")
for name in ("perf.js", "areas.js", "area-panel.js", "ai.js"):
    check(get("/" + name)[0] == 200, "the page's %s is served" % name)
check(get("/../world_monitor.py")[0] == 404 and get("/%2e%2e/config.json")[0] == 404, "nothing outside the page folder")

print("== areas.js and area-panel.js helpers (Node)")
node = shutil.which("node")
if not node:
    print("(Node is not installed: areas.js and area-panel.js helpers not checked)")
else:
    js = os.path.join(tmp, "check_areas.mjs")
    with open(js, "w", encoding="utf-8") as f:
        f.write("""const page = { ...await import(process.argv[2]), ...await import(process.argv[3]) };
const s = [{ t: 100, v: 300 }, { t: 130, v: 320 }, { t: 160, v: 390 }];
console.log(JSON.stringify({ up: page.rateOf(s, 160), window: page.rateOf(s, 430), one: page.rateOf([{ t: 1, v: 5 }], 1),
  down: page.rateOf([{ t: 0, v: 50 }, { t: 60, v: 45 }, { t: 120, v: 40 }], 120), brief: page.rateOf([{ t: 10, v: 50 }, { t: 15, v: 40 }], 15),
  none: page.rateOf([], 5),
  src: [page.mapSrc(5316, true, '9b4b624b'), page.mapSrc(5312, false, 'a b'), page.mapSrc(1, false)],
  pos: page.WORLD_POS.Ronfaure, short: page.SHORT['West Aht Urhgan'], hasAllSketch: Object.keys(page.POS).every((k) => page.WORLD_POS[k]),
  lands: ['Ronfaure', 'Zulkheim', 'Movalpolos', "Li'Telor", 'Valdeaunia', 'Tavnazia', 'West Aht Urhgan', 'Dynamis'].map(page.landOf),
  cls: [page.landClass('Jeuno'), page.landClass('Kuzotz'), page.landClass('Arrapago')],
  unplaced: Object.values(page.NATION_LANDS).flat().filter((r) => !page.POS[r] || !page.WORLD_POS[r]),
  twice: Object.values(page.NATION_LANDS).flat().length - new Set(Object.values(page.NATION_LANDS).flat()).size,
  ungrouped: Object.keys(page.POS).filter((r) => !page.landOf(r) && !/Tavnazia|Aht Urhgan|Mamool|Halvung|Arrapago|Alzadaal/.test(r)),
  capitals: page.MAP_NATIONS.map(page.isCapital).concat(page.isCapital('Ronfaure')),
  titles: page.MAP_NATIONS.every((n) => page.NATION_TITLE[n]),
  shield: page.shieldPath(100, 100, 10),
  names: [page.nameAt("San d'Oria", 100, 100, 10, 1), page.nameAt('Gustaberg', 100, 100, 10, 1)],
  tint: page.landsSvg({ Bastok: [5, 6] }, 30), legend: page.nationLegend(),
  floors: [page.firstFloor([{ map: 0 }, { map: 1 }], [{ map: 1 }, { map: 1 }, { map: 0 }], []),
    page.firstFloor([{ map: 0 }, { map: 1 }], [{ map: 1 }], [{ map: 0 }]), page.firstFloor([], [], []),
    page.firstFloor([{ map: 2 }], [], [{ map: 5 }])],
  last: [page.youOrLast([{ name: 'A', zone: 1 }], [{ name: 'K', t: 5, zone: 2 }]), page.youOrLast([], [{ name: 'K', t: 5, zone: 2 }, { name: 'B', t: 3, zone: 4 }]),
    page.youOrLast([], []), page.youOrLast(null, undefined)],
  ago: [page.agoText(100, 130), page.agoText(100, 100 + 600), page.agoText(0, 3 * 3600 + 5), page.agoText(0, 86400), page.agoText(0, 5 * 86400), page.agoText(200, 100)],
  away: page.youMarkAway(10, 20, { name: 'K<', seen: 0, grid: 'G-8', lvl: 30, job: 'WAR' }, 7200),
  colors: [page.KIND_COLOR.hunt, page.KIND_COLOR['party hunt'], page.KIND_COLOR.fish],
  spread: page.spreadDots([[100, 100], [101, 100], [100, 102], [300, 300], [100, 100]]),
  east: { regions: page.EAST_REGIONS, sketch: page.EAST_REGIONS.every((r) => page.EAST_SKETCH[r]),
    offMain: page.EAST_REGIONS.filter((r) => page.POS[r] || page.WORLD_POS[r]),
    inside: Object.values(page.EAST_POS).every(([x, y]) => x > 20 && x < 492 && y > 20 && y < 492)
      && Object.values(page.EAST_SKETCH).every(([x, y]) => x > 10 && x < 350 && y > 10 && y < 210),
    is: [page.isEast('Halvung'), page.isEast('Ronfaure'), page.isEast('Tavnazia')],
    sheet: [page.sheetFor(null, []), page.sheetFor(null, ['Arrapago']), page.sheetFor('main', ['Arrapago']),
      page.sheetFor('east', ['Ronfaure']), page.sheetFor('junk', ['Ronfaure'])],
    btnEast: page.sheetButton('east', { real: true, note: '12 bots', you: true }),
    btnBack: page.sheetButton('main', { real: false, w: 360, h: 220 }) },
  who: [page.whoIsHere([{ lvl: 10, job: 'WAR' }, { lvl: 12, job: 'BLM' }, { lvl: 12, job: 'WAR' }, { lvl: 13, job: 'THF' }]),
    page.whoIsHere([{ lvl: 1, job: 'WAR' }, { lvl: 30, job: 'WAR' }]), page.whoIsHere([])] }));
""")
    urls = ["file:///" + os.path.join(ROOT, "world_monitor", name).replace(os.sep, "/").lstrip("/") for name in ("areas.js", "area-panel.js")]
    res = subprocess.run([node, js] + urls, capture_output=True, text=True, encoding="utf-8", timeout=30)
    if res.returncode != 0:
        check(False, "areas.js and area-panel.js load in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check(o["up"] == {"rate": 90, "span": 60} and o["window"] == {"rate": 140, "span": 30}
              and o["one"] == {"rate": 0, "span": 0} and o["down"] == {"rate": -5, "span": 120}
              and o["brief"] == {"rate": 0, "span": 5} and o["none"] == {"rate": 0, "span": 0},
              "rateOf: the change per minute over the last 5 minutes, 0 under 30 s of samples: %s" % o)
        check(o["src"] == ["/api/map?file=5316&size=512&v=9b4b624b", "/api/map?file=5312&v=a%20b", "/api/map?file=1&v=game"],
              "(2.20.2) mapSrc: the Bots tab's picture addresses carry the HD packs' mark, as the NMs tab's: %s" % o["src"])
        e = o["east"]
        check(sorted(e["regions"]) == ["Alzadaal", "Arrapago", "Halvung", "Mamool Ja Savagelands", "West Aht Urhgan"]
              and e["sketch"] and e["offMain"] == [] and e["inside"] and e["is"] == [True, False, False],
              "(2.25.0) Aht Urhgan's five regions are on their own map (game picture and sketch), not on Vana'diel's: %s" % e)
        check(e["sheet"] == ["main", "east", "main", "east", "main"],
              "(2.25.0) sheetFor: the map you picked, else the one where you are: %s" % e["sheet"])
        be, bb = e["btnEast"], e["btnBack"]
        check('data-sheet="east"' in be and "Aht Urhgan" in be and "12 bots" in be and "YOU" in be and 'role="button"' in be
              and 'x="356"' in be and 'y="470"' in be,
              "(2.25.0) the main map's button to Aht Urhgan sits at its east edge (bottom right), with its count and YOU: %s" % be)
        check('data-sheet="main"' in bb and "Vana" in bb and 'x="3"' in bb and "YOU" not in bb,
              "(2.25.0) Aht Urhgan's map has a button back to Vana'diel at its top left: %s" % bb)
        check(o["pos"] == [146, 190] and o["short"] == "W. Aht Urhgan" and o["hasAllSketch"],
              "the world map's region places are shared (areas.js), with a place for every region of the sketch")
        check(o["lands"] == ["San d'Oria", "San d'Oria", "Bastok", "Windurst", "Jeuno", None, None, None]
              and o["cls"] == ["n-jeuno", "n-bastok", "n-other"],
              "the maps group regions by nation (San d'Oria, Bastok, Windurst, Jeuno); Tavnazia, Aht Urhgan and the rest stay neutral: %s" % o["lands"])
        check(o["unplaced"] == [] and o["twice"] == 0 and o["ungrouped"] == [],
              "every middle-lands region belongs to exactly one nation and has a place on both maps: %s" % [o["unplaced"], o["ungrouped"]])
        check(o["capitals"] == [True, True, True, True, False] and o["titles"],
              "the four cities are the nations' crests, each with its nation's title")
        check(o["shield"] == "M90.0 90.0 H110.0 V100.0 Q110.0 108.0 100.0 112.5 Q90.0 108.0 90.0 100.0 Z",
              "shieldPath: a crest centred on its point: %s" % o["shield"])
        check('<g class="land n-bastok"><circle cx="5" cy="6" r="30"/></g>' in o["tint"] and '<g class="land n-sandy"></g>' in o["tint"],
              "landsSvg: one tint group per nation, a circle per placed region of it")
        check(o["names"] == [[100, 85, "middle"], None], "nameAt: San d'Oria's name above its crest, the others below: %s" % o["names"])
        check(o["legend"].count('class="swatch') == 5 and "Grand Duchy of Jeuno" in o["legend"],
              "the nation legend: four nations and the other regions")
        check(o["last"] == [[{"name": "A", "zone": 1}], [{"name": "K", "t": 5, "zone": 2, "seen": 5}], [], []],
              "(2.83.0) youOrLast: the players in the game, else the one seen last, with when: %s" % o["last"])
        check(o["ago"] == ["just now", "10 min ago", "3 h ago", "1 day ago", "5 days ago", "just now"], "(2.83.0) agoText: %s" % o["ago"])
        a = o["away"]
        check('class="you-mark away"' in a and "Last seen 2 h ago" in a and "K&lt; was last seen here (G-8), 2 h ago (Lv30 WAR)" in a
              and "you-pulse" not in a, "(2.83.0) youMarkAway: a still mark with when, the name escaped: %s" % a)
        check(o["floors"] == [1, 0, None, 2],
              "(2.18.0) firstFloor: the area map opens on your floor, else the one with the most bots, else the first: %s" % o["floors"])
        check(o["colors"] == ["--hunt", "--party", "--craft"], "(2.18.0) the area map's bot dots in the colours of the activity bars")
        sp = o["spread"]
        apart = all(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 >= 5 for i, a in enumerate(sp[:3] + sp[4:]) for b in (sp[:3] + sp[4:])[i + 1:])
        check(sp[0] == [100, 100] and sp[3] == [300, 300] and apart and all(abs(p[0] - 100) <= 10 and abs(p[1] - 100) <= 10 for p in sp[1:3] + sp[4:]),
              "(2.19.1) spreadDots: bots on one spot fanned out round it, each with its own dot, a bot elsewhere kept: %s" % sp)
        w = o["who"]
        check(w[0] == {"n": 4, "avg": 11.8, "levels": [{"from": 10, "to": 10, "n": 1}, {"from": 11, "to": 11, "n": 0},
                                                         {"from": 12, "to": 12, "n": 2}, {"from": 13, "to": 13, "n": 1}],
                       "jobs": [{"job": "WAR", "n": 2}, {"job": "BLM", "n": 1}, {"job": "THF", "n": 1}]},
              "(2.20.0) whoIsHere: the area's bots, average level, a bar per level, jobs most first: %s" % w[0])
        check(len(w[1]["levels"]) == 15 and w[1]["levels"][0] == {"from": 1, "to": 2, "n": 1} and w[1]["levels"][-1]["to"] == 30
              and w[2] == {"n": 0, "avg": None, "levels": [], "jobs": []},
              "(2.20.0) whoIsHere: levels spread over more than 15 go in bands, no bots gives empty lists: %s" % w[1:])
    js2 = os.path.join(tmp, "check_perf.mjs")
    with open(js2, "w", encoding="utf-8") as f:
        f.write("""globalThis.localStorage = { getItem: () => null, setItem() {} };
const page = await import(process.argv[2]);
console.log(JSON.stringify({ path: page.sparkPath([0, 5, 10], 100, 20), flat: page.sparkPath([1], 100, 20),
  big: page.sparkPath([0, 50], 10, 10), up: [page.upText(null), page.upText(45), page.upText(720), page.upText(11100), page.upText(190000)] }));
""")
    url2 = "file:///" + os.path.join(ROOT, "world_monitor", "perf.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js2, url2], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "perf.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check(o["path"] == "M0.0 20.0 L50.0 10.0 L100.0 0.0" and o["flat"] == "" and o["big"] == "M0.0 10.0 L10.0 0.0",
              "sparkPath: 0 at the bottom, the top at least 10, nothing for one reading: %s" % o)
        check(o["up"] == ["-", "45 s", "12 min", "3 h 5 min", "2 d 4 h"], "upText: how long a program has run: %s" % o["up"])

print("== the launcher's button (launcher_core.start_world_monitor)")
import socket  # noqa: E402
import launcher_core as core  # noqa: E402

import world_monitor_paths as wmp  # noqa: E402

if not os.path.exists(wmp.kit_file("config.json")):
    httpd.shutdown()
    print("  (no config.json in the kit, so the monitor cannot start: skipped)")
elif not hasattr(core, "start_world_monitor"):
    # A launcher without the World monitor button: this part checks that button, not the monitor itself.
    httpd.shutdown()
    print("  (this kit's launcher_core.py has no start_world_monitor: the button's checks skipped)")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free = sock.getsockname()[1]
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "world_monitor.py"), "--no-browser", "--port", str(free)],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end = time.time() + 15
        while time.time() < end and not wm.port_answers(free):
            time.sleep(0.2)
        with urllib.request.urlopen("http://127.0.0.1:%d/" % free, timeout=5) as res:
            check(b"XIFO World Monitor" in res.read(), "world_monitor.py started as the launcher would: its page comes up")
    finally:
        proc.kill()
        proc.wait(timeout=10)
else:
    proc, url = core.start_world_monitor(port=httpd.server_address[1])
    check(proc is None and url.endswith(":%d/" % httpd.server_address[1]), "already answering: nothing new is started")
    httpd.shutdown()

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free = sock.getsockname()[1]
    proc, url = core.start_world_monitor(port=free, wait=15)
    try:
        check(proc is not None and core.port_open(free), "not running: world_monitor.py is started and answers")
        with urllib.request.urlopen(url, timeout=5) as res:
            check(b"XIFO World Monitor" in res.read(), "its page comes up")
    finally:
        if proc is not None:
            proc.kill()
            proc.wait(timeout=10)

    class DeadProc:
        def poll(self):
            return 1

        def kill(self):
            pass

    dead_kit = os.path.join(tmp, "dead-kit")      # a kit that names this monitor in its config.json
    os.makedirs(dead_kit, exist_ok=True)
    with open(os.path.join(dead_kit, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"world_monitor_dir": ROOT}, f)
    try:
        core.start_world_monitor(kit_dir=dead_kit, port=free, wait=2, popen=lambda *a, **k: DeadProc())
        check(False, "a program that stops at once is reported")
    except RuntimeError as e:
        check("world_monitor.log" in str(e), "a program that stops at once is reported, with where its log is")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
