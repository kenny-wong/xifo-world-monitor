"""Adventurers online (world_monitor_online.py and its routes in world_monitor.py): nothing leaves this PC while sharing
is off, what a sync sends, what you are doing from the live file, the answer's list, leaving when sharing is turned off
or you log out, the waits (the service's pace, errors, its daily limit), moving to another address and back, and the
/api/online routes. A stand-in service; no network, server or game client needed.

    python tests/test_world_monitor_online.py
"""
import json
import os
import shutil
import subprocess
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
os.environ.pop("XIFO_ONLINE_URL", None)
import world_monitor as wm  # noqa: E402
import world_monitor_online as on  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


tmp = tempfile.mkdtemp(prefix="xifo-wm-online-")
COLS = ["id", "name", "job", "sub", "lv", "slv", "zone", "x", "y", "z", "doing", "every", "age"]
T = 1_800_000_000


class Service:
    """The stand-in: keeps what it was sent, answers with .answer (a dict, or a (code, dict, text) of its own)."""

    def __init__(self):
        self.sent, self.answer = [], None

    def __call__(self, url, body, version=""):
        self.sent.append((url, body))
        a = self.answer
        if isinstance(a, Exception):
            raise a
        if isinstance(a, tuple):
            return a
        if url.endswith("/leave"):
            return 200, {"v": 1, "ok": True}, ""
        return 200, dict({"v": 1, "you": "me00", "next": body["every"], "pace": 60, "held": 0, "cols": COLS, "players": [
            ["me00", "Naruto", "WAR", "", 60, 0, 230, 0, 0, 0, "town", 60, 0],
            ["aa11", "Ayvel", "RDM", "WHM", 24, 12, 103, -10, 0, 230, "fighting", 300, 100],
            ["bb22", None, "THF", "", 9, 0, 100, 0, 0, 0, "town", 60, 5]]}, **(a or {})), ""


def player(**more):
    return dict({"name": "Naruto", "lvl": 60, "job": "WAR", "sub": "NIN", "slvl": 30, "zone": 230, "x": -109, "y": 1, "z": -35,
                 "fight": False, "anim": 0}, **more)


class World:
    def __init__(self, name, url="https://one.example"):
        self.players, self.service, self.folder = [player()], Service(), os.path.join(tmp, name)
        self.o = self.fresh(url)

    def fresh(self, url="https://one.example"):
        return on.Online(self.folder, lambda: self.players, url=url, version="9.9", post=self.service, cities={230})

    def syncs(self):
        return [b for u, b in self.service.sent if u.endswith("/status")]

    def leaves(self):
        return [b for u, b in self.service.sent if u.endswith("/leave")]


print("== off: nothing is sent")
w = World("off")
for t in range(0, 4000, 5):
    w.o.tick(T + t)
r = w.o.report(T + 4000)
check(w.service.sent == [], "nothing is asked of the service while sharing is off (%s)" % w.service.sent[:1])
check(r["state"] == "off" and not r["share"] and r["players"] == [] and r["char"] == "Naruto", "the page: off, no players")
check(r["sends"]["name"] == "Naruto" and "made when" in r["sends"]["install"], "the page can show what would be sent, before any id is made")
check(not os.path.exists(w.o.path), "no file is written either")
check(r["chosen"] is False, "nothing chosen yet: the popup may tell about it")
c = World("chosen")
c.o.change({"every": 900})
check(not c.fresh().set["chosen"], "another setting is not a choice")
c.o.change({"share": True})
c.o.change({"share": False})
check(c.fresh().set["chosen"] and not c.fresh().set["share"] and c.fresh().report(T)["chosen"], "on, then off: off is remembered, and that it was chosen")
with open(c.o.path, "w", encoding="utf-8") as f:
    json.dump({"v": 1, "share": False, "install": "ab" * 16}, f)
check(c.fresh().set["chosen"], "turned off in 2.92.0 or before: chosen too")
n = World("none", url="")
try:
    n.o.change({"share": True})
    check(False, "no service: sharing cannot be turned on")
except ValueError as e:
    check("not running" in str(e) and n.o.report(T)["state"] == "none", "no service: sharing cannot be turned on")

print("== the graph and the records (2.120.0)")
m = World("records")
m.o.change({"share": True, "board": False})
m.service.answer = {"held": 10, "aged": 100, "ever": 49,
                    "trend": {"age": 7200, "n": [3, 5, 4], "ever": [None, 40, 49], "days": {"age": 86400, "n": [6, 5], "ever": [30, 49]}},
                    "records": {"age": 3600, "played": 500, "total": [["aa11", "Ayvel", "RDM", 24, 900], ["bad", "<b>", "RDM", 1, 1], ["c", None, "THF", 9, 30], None],
                                "stay": [], "areas": [[103, 400], [230, 100]], "jobs": [["RDM", 500], ["GM", 1]], "doing": [["town", 70], ["cheating", 1]]}}
m.o.tick(T)
r = m.o.report(T + 1)
check(m.syncs()[0]["stats"] is False and r["board"] is False, "not listed: the sync says so")
check(r["ever"] == 49 and r["trend"] == {"t": T - 7300, "n": [3, 5, 4], "ever": [None, 40, 49], "days": {"t": T - 86500, "n": [6, 5], "ever": [30, 49]}},
      "the graph, by the hour and by the day, on this PC's clock (%s)" % r["trend"])
check(r["records"]["doing"] == [["town", 70]], "what people do (%s)" % r["records"]["doing"])
check([p["name"] for p in r["records"]["total"]] == ["Ayvel", None] and r["records"]["jobs"] == [["RDM", 500]]
      and r["records"]["areas"] == [[103, 400], [230, 100]] and r["records"]["since"] == T - 3700, "the records, rows that are not right left out (%s)" % r["records"])
again = on.Online(m.folder, lambda: m.players, url="https://one.example", post=m.service, clock=lambda: T + 5, cities={230})
again.look(T + 5)
check(again.report(T + 5)["records"] == r["records"] and again.report(T + 5)["trend"] == r["trend"], "kept for a restart")
m.o.change({"share": False})
r = m.o.report(T + 2)
check(r["trend"] is None and r["records"] is None, "gone with sharing")
m.service.answer = {"aged": 0, "trend": {"age": 1, "n": [1], "ever": []}, "records": {"total": 5}}
m.o.change({"share": True})
m.o.tick(T + 100)
r = m.o.report(T + 101)
check(r["state"] == "ok" and r["trend"] is None and r["records"] is None, "a bad graph or records: the list still shows")

print("== on: a sync and its list")
w = World("on")
w.o.change({"share": True})
w.o.tick(T)
url, body = w.service.sent[0]
check(url == "https://one.example/api/status", "asks the service (%s)" % url)
check({k: v for k, v in body.items() if k != "install"} == {"v": 1, "name": "Naruto", "job": "WAR", "sub": "NIN", "lv": 60, "slv": 30,
      "zone": 230, "pos": [-110, 0, -40], "doing": "town", "every": 60, "keep": True, "stats": True}, "sends just this, the position rounded to 10 (%s)" % body)
check(len(body["install"]) == 32 and w.fresh().set["install"] == body["install"], "the random id is kept for next time")
r = w.o.report(T + 1)
check([p["id"] for p in r["players"]] == ["aa11", "bb22"], "the others, without ourselves (%s)" % r["players"])
check(r["players"][0]["t"] == T - 100 and r["players"][0]["lvl"] == 24 and r["players"][1]["name"] is None, "how old each is, levels, anonymous")
check(r["state"] == "ok" and r["last"] == T and r["next"] == 59, "synced, next in 59 s (%s)" % r)
check(r["sends"]["install"] == body["install"][:6] + "...", "the page never shows the whole id")
check(r["trend"] is None and r["records"] is None and r["board"], "a service from before 2.120.0 sends no graph or records; listed unless turned off")
w.o.tick(T + 59)
check(len(w.syncs()) == 1, "not again before a minute")
w.o.tick(T + 60)
check(len(w.syncs()) == 2, "again after it")
w.service.answer = {"next": 600, "pace": 600}
w.o.tick(T + 120)
for t in range(125, 720, 5):
    w.o.tick(T + t)
check(len(w.syncs()) == 3, "waits as long as the service asks (%d)" % len(w.syncs()))
w.o.tick(T + 720)
check(len(w.syncs()) == 4 and w.o.report(T + 720)["pace"] == 600, "then syncs again")
w.service.answer = {"next": 10 ** 9, "held": 30, "players": [["x"], ["c", "<b>", "WAR", "", 1, 0, 1, 0, 0, 0, "town", 60, 0], ["d", "Good", "WAR", "", 1, 0, 1, 0, 0, 0, "town", 60, 5], None]}
w.o.tick(T + 1320)
r = w.o.report(T + 1320)
check([p["name"] for p in r["players"]] == ["Good"] and r["players"][0]["t"] == T + 1285, "rows that are not right are left out (%s)" % r["players"])
check(r["next"] == 3600, "never waits more than an hour (%s)" % r["next"])

w = World("place")
asked = []


def place(rows):
    asked.append(len(rows))
    check(w.o.report(T)["state"] == "ok" and len(w.o.rows) == 2, "the list shows before the area maps are looked at")
    return [dict(r, map=0, c=[1, 2], grid="A-1") for r in rows]


w.o.place = place
w.o.change({"share": True})
w.o.tick(T)
check([p["grid"] for p in w.o.report(T)["players"]] == ["A-1", "A-1"], "then each player is on its area's map")
w.o.tick(T + 60)
check(asked == [2] and w.o.report(T + 60)["players"][0]["c"] == [1, 2], "a spot is looked up once (%s)" % asked)

print("== the settings")
w = World("set")
w.o.change({"share": True})
w.o.tick(T)
w.o.change({"name": "someoneelse"})
w.o.tick(T + 5)
check(len(w.syncs()) == 1, "a changed name waits a little (typed in steps)")
w.o.tick(T + 20)
check(w.syncs()[-1]["name"] == "Someoneelse", "then goes out")
w.o.change({"anon": True, "every": 900})
w.o.tick(T + 45)
check(w.syncs()[-1]["name"] is None and w.syncs()[-1]["every"] == 900, "anonymous: no name is sent; the interval")
w.o.change({"name": "", "anon": False})
w.o.tick(T + 70)
check(w.syncs()[-1]["name"] == "Naruto", "no name of your own: the character's")
for bad in ({"name": "a b"}, {"name": "<b>x</b>"}, {"name": "ab"}, {"every": 5}, {"share": "yes"}, {"anon": 1}, [], None):
    try:
        w.o.change(bad)
        check(False, "refused: %s" % (bad,))
    except ValueError:
        check(True, "refused")
again = w.fresh()
check(again.set["every"] == 900 and again.set["share"] and not again.set["anon"], "kept for the next start")
with open(w.o.path, "w", encoding="utf-8") as f:
    f.write("not json")
check(w.fresh().set["share"] is False, "a broken settings file: off")
check(w.fresh().set["chosen"] is False, "and nothing chosen yet")

print("== off again, and logging out")
w.o.change({"share": False})
check(w.o.report(T + 71)["players"] == [], "the list goes at once")
w.o.tick(T + 71)
w.o.tick(T + 76)
check(len(w.leaves()) == 1 and set(w.leaves()[0]) == {"v", "install"}, "turned off: leaves the map once")
k = len(w.service.sent)
for t in range(80, 2000, 5):
    w.o.tick(T + t)
check(len(w.service.sent) == k, "and nothing more is sent")
w = World("out")
w.o.change({"share": True})
w.o.tick(T)
w.players = []
w.o.tick(T + 60)
check(not w.leaves() and w.o.report(T + 60)["state"] == "ok", "changing area (nobody in the file for a moment) is not logging out")
w.o.tick(T + 65)
w.o.tick(T + 130)
check(len(w.leaves()) == 1 and w.leaves()[0]["off"] is True, "logged out: said once, as offline (%s)" % w.service.sent)
k = len(w.service.sent)
for t in range(135, 4000, 5):
    w.o.tick(T + t)
r = w.o.report(T + 4000)
check(len(w.service.sent) == k and r["state"] == "out" and r["players"] == [] and r["sends"] is None, "logged out: nothing sent, nobody seen")
w.players = [player()]
w.o.tick(T + 4005)
check(len(w.service.sent) == k + 1, "logged in again: shares again")

print("== (2.94.0) who logged out: a day in a list of their own")
w = World("offline")
w.service.answer = {"cols": COLS + ["keep"], "offline": [["cc33", "Shiro", "WHM", "", 30, 0, 230, 10, 0, 20, "away", 60, 7200, 1],
                                                        ["dd44", "Kuro", "BLM", "", 30, 0, 230, 10, 0, 20, "away", 60, 86390, 1],
                                                        ["me00", "Naruto", "WAR", "", 60, 0, 230, 0, 0, 0, "town", 60, 9000, 1], ["bad"]]}
w.o.place = lambda rows: [dict(r, grid="G-8") for r in rows]
w.o.change({"share": True})
w.o.tick(T)
r = w.o.report(T)
check([(p["id"], p["t"], p.get("grid")) for p in r["offline"]] == [("cc33", T - 7200, "G-8"), ("dd44", T - 86390, "G-8")],
      "listed with when they were last active and their place, without yourself (%s)" % r["offline"])
check("cc33" not in [p["id"] for p in r["players"]], "and not among those who play")
check([p["id"] for p in w.o.report(T + 30)["offline"]] == ["cc33"], "gone after a day")
w.o.change({"share": False})
check(w.o.report(T + 31)["offline"] == [], "nobody to see once sharing is off")
w = World("oldservice")
w.o.change({"share": True})
w.o.tick(T)
check(w.o.report(T)["offline"] == [] and len(w.o.report(T)["players"]) == 2, "a service without the list")
check(w.o.report(T)["peak"] is None, "nor the most at once")

w = World("peak")
w.o.change({"share": True})
w.service.answer = {"held": 10, "peak": {"day": [3, 100], "ever": [9, 86400]}}
w.o.tick(T)
check(w.o.report(T)["peak"] == {"day": {"n": 3, "t": T - 110}, "ever": {"n": 9, "t": T - 86410}},
      "the most at once, on this PC's clock (%s)" % w.o.report(T)["peak"])
w.service.answer = {"peak": {"day": None, "ever": [9, 1]}}
w.o.tick(T + 60)
check(w.o.report(T + 60)["peak"] is None, "a bad one is left out, and the list still shows")
check(len(w.o.report(T + 60)["players"]) == 2, "the list still shows")
w.o.change({"share": False})
check(w.o.report(T + 61)["peak"] is None, "nothing once sharing is off")

w = World("gone")
w.o.change({"share": True})
w.o.tick(T)
w.players = []
w.o.tick(T + 5)
w.o.tick(T + 130)
w.o.change({"share": False})
w.o.tick(T + 200)
check(["off" in b for b in w.leaves()] == [True, False], "turned off after logging out: the offline row goes too (%s)" % w.leaves())
w = World("goneretry")
w.o.change({"share": True})
w.o.tick(T)
w.service.answer = OSError("no route")
w.o.change({"share": False})
w.o.tick(T + 5)
w.o.tick(T + 10)
check(len(w.leaves()) == 1 and w.fresh().set["leave"], "turned off while the service is down: kept for later")
again = w.fresh()
w.service.answer = None
again.tick(T + 20)
check(len(w.leaves()) == 2 and not w.fresh().set["leave"], "and said after a restart")
again.tick(T + 700)
check(len(w.leaves()) == 2, "once")
w.service.answer = OSError("no route")
again.change({"share": True})
again.change({"share": False})
again.tick(T + 800)
again.change({"share": True})
w.service.answer = None
again.tick(T + 900)
check(len(w.leaves()) == 3 and not w.fresh().set["leave"], "turned on again before it was heard: no leaving after all")

w = World("brief")
check(w.o.brief() == {"share": False, "chosen": False, "state": "off"}, "the top bar's switch: off")
w.o.change({"share": True})
check(w.o.brief() == {"share": True, "chosen": True, "state": "out"}, "on, nobody seen in the game yet")
w.o.tick(T)
check(w.o.brief()["state"] == "ok", "on, and synced")
check(World("nobrief", url="").o.brief()["state"] == "none", "no service")

print("== what you are doing")
w = World("doing")


def act(t, **more):
    p = player(**more)
    w.o.observe([p], T + t)
    return w.o.doing(p, T + t)


check(act(0) == "town", "in town")
check(act(10, zone=100, x=0) == "travelling", "out in the field")
check(act(20, zone=100, x=0, fight=True) == "fighting" and act(60, zone=100, x=9) == "fighting", "fighting, and on the way to the next one")
check(act(70, zone=100, x=9) == "travelling", "a while after the last fight")
check(act(80, zone=100, x=9, anim=33) == "resting", "resting")
check(act(90, zone=100, x=9, anim=56) == "fishing" and act(130, zone=100, x=9) == "fishing", "fishing, and between two casts")
check(act(200, zone=230, x=9, anim=44) == "crafting" and act(250, zone=230, x=9) == "crafting", "crafting, and between two tries")
check(act(270, zone=230, x=9) == "town", "done crafting")
check(act(805, zone=230, x=10) == "away", "nothing done for ten minutes (a rounded step does not count)")
check(act(810, zone=230, x=30) == "town", "back")
check(w.o.doing({"name": "New", "zone": 100}, T) == "travelling", "an older add-on's row without the new fields")

print("== which character is you")
w = World("me")
w.players = [player(name="Beta"), player(name="Alpha")]
w.o.look(T)
check(w.o.me()["name"] == "Alpha", "the first by name")
w.o.read_recent = lambda: ["Gone", "Beta"]
check(w.o.me()["name"] == "Beta", "the last one of the travel history")
w.o.change({"me": "Alpha"})
check(w.o.me()["name"] == "Alpha", "the one chosen on the World map")

print("== trouble")
w = World("trouble")
w.o.change({"share": True})
w.service.answer = OSError("no route")
waits = []
now = T
for _ in range(5):
    w.o.tick(now)
    waits.append(w.o.report(now)["next"])
    now += waits[-1]
check(waits == [60, 120, 300, 600, 600] and w.o.report(now)["state"] == "error", "network trouble: waits longer each time (%s)" % waits)
w.service.answer = None
w.o.tick(now)
check(w.o.report(now)["state"] == "ok", "and is over when it is over")
for name, ans in (("Cloudflare's", (429, None, "error code: 1027")), ("the service's", (503, {"error": "x", "paused": True}, "{}"))):
    w = World("limit-" + name[:3])
    w.o.change({"share": True})
    w.service.answer = ans
    w.o.tick(T)
    mid = on.next_utc_midnight(T)
    check(w.o.report(T)["state"] == "limit" and mid + 30 <= w.o.next_at <= mid + 600, "%s daily limit: waits for midnight UTC" % name)
    w.o.change({"every": 300})
    w.o.change({"share": False})
    w.o.change({"share": True})
    w.o.tick(T + 100)
    check(len(w.syncs()) == 1, "%s daily limit: turning it off and on does not ask again" % name)
w = World("soon")
w.o.change({"share": True})
w.service.answer = (429, {"error": "too soon", "next": 15}, "{}")
w.o.tick(T)
check(w.o.report(T)["next"] == 20 and w.o.report(T)["state"] == "wait", "too soon: a short wait, not an error")

print("== a restart soon after a sync (2.114.2)")
w = World("again")


def restart(at):
    return on.Online(w.folder, lambda: w.players, url="https://one.example", version="9.9", post=w.service, cities={230}, clock=lambda: at)


w.o.change({"share": True})
w.o.tick(T)
o = restart(T + 3)
o.tick(T + 3)
r, was = o.report(T + 3), w.o.report(T + 3)
check(r["state"] == "ok" and len(r["players"]) == 2 and r["players"] == was["players"] and r["last"] == T and r["you"] == "me00",
      "the list is there at once (%s, %d players)" % (r["state"], len(r["players"])))
check(len(w.syncs()) == 1 and r["next"] == on.SOON_S - 3, "and nothing is sent that the service would refuse")
o.tick(T + on.SOON_S)
check(len(w.syncs()) == 2 and o.report(T + on.SOON_S)["last"] == T + on.SOON_S, "then it syncs again")
o = restart(T + 2 * on.SOON_S)
check(o.rows_at is None and o.rows == [] and o.next_at == 0, "a later start syncs at once, without an old list")
o.tick(T + 2 * on.SOON_S)
check(len(w.syncs()) == 3 and o.report(T + 2 * on.SOON_S)["state"] == "ok", "and has the list from that")
o.change({"share": False})
check(not os.path.exists(o.last_path) and restart(T + 41).rows == [], "turned off: the kept list is deleted")
o.change({"share": True})
o.tick(T + 100)
check(os.path.exists(o.last_path), "kept again when sharing is on again")
w.players = []
o.tick(T + 100 + on.OUT_S + 1)
check(not os.path.exists(o.last_path), "logged out: deleted too")
os.makedirs(w.folder, exist_ok=True)
for bad in ("", "[]", "{}", '{"v": 1, "url": "https://one.example", "at": "x"}',
            json.dumps({"v": 1, "url": "https://one.example", "at": T, "pace": 60, "you": "a", "peak": None, "players": [1], "offline": []}),
            json.dumps({"v": 1, "url": "https://two.example", "at": T, "pace": 60, "you": "a", "peak": None, "players": [], "offline": []})):
    with open(o.last_path, "w", encoding="utf-8") as f:
        f.write(bad)
    check(restart(T + 1).rows_at is None, "a damaged or another service's file is left alone: %s" % bad[:50])

print("== the service moves")
w = World("move")
w.o.change({"share": True})
w.service.answer = {"moved": "https://two.example/"}
w.o.tick(T)
w.service.answer = None
w.o.tick(T + 5)
check([u for u, _ in w.service.sent] == ["https://one.example/api/status", "https://two.example/api/status"] and w.o.report(T + 5)["state"] == "ok",
      "goes to the new address by itself (%s)" % [u for u, _ in w.service.sent])
check(w.fresh().url() == "https://two.example", "and keeps it")
check(w.fresh("https://three.example").url() == "https://three.example", "until a new version of the monitor has another address")
w.service.answer = OSError("gone")
now = T + 65
for _ in range(5):
    w.o.tick(now)
    now += w.o.report(now)["next"]
check(w.o.url() == "https://one.example", "a move that does not work is undone")
for bad in ("http://two.example", "https://two.example/x", "https://a:b@two.example", "file:///c:/x", "", None, "https://one.example"):
    w = World("bad-move")
    w.o.set["moved"] = None
    w.o.change({"share": True})
    w.service.answer = {"moved": bad} if bad else {"moved": bad, "players": []}
    w.o.tick(T)
    check(w.o.url() == "https://one.example", "not a move: %s" % bad)

print("== the job icons of the player's own XIUI")
ashita = os.path.join(tmp, "Ashita")
jobs = os.path.join(ashita, "addons", "xiui", "assets", "jobs", "FFXI")
os.makedirs(jobs)
for j in ("war", "mnk"):
    with open(os.path.join(jobs, j + ".png"), "wb") as f:
        f.write(b"\x89PNG-" + j.encode())
check(on.icon_themes(ashita) == ["FFXI"] and on.icon_themes(None) == [] and on.icon_themes(tmp) == [], "the sets there are")
check(on.job_icon(ashita, "FFXI", "WAR") == b"\x89PNG-war" and on.job_icon(ashita, "FFXI", "../x") is None
      and on.job_icon(ashita, "..", "WAR") is None and on.job_icon(None, "FFXI", "WAR") is None, "one icon, nothing outside")

print("== the routes")
server = os.path.join(tmp, "server")
os.makedirs(os.path.join(server, "log"))
mon = wm.Monitor({"server_dir": server, "ashita_dir": ashita, "online_service_url": "https://one.example"}, perf_csv=os.path.join(tmp, "perf.csv"),
                 atlas_dir=os.path.join(tmp, "atlas"), stats_dir=os.path.join(tmp, "stats"), online_dir=os.path.join(tmp, "route"))
mon.online.post = Service()
with open(mon.paths["live"], "w", encoding="utf-8") as f:
    json.dump({"time": int(time.time()), "bots": [], "players": [player()]}, f)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]


def ask(path, data=None, headers=None):
    req = urllib.request.Request(base + path, data=None if data is None else json.dumps(data).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


mine = {"X-World-Monitor": "online"}
code, raw = ask("/api/online")
d = json.loads(raw)
check(code == 200 and d["state"] == "off" and d["icons"] == ["FFXI"] and d["char"] == "Naruto", "GET /api/online (%s)" % raw[:200])
check(d["me"]["x"] == -109 and d["me"]["z"] == -35 and d["here"] == ["Naruto"], "your own spot and characters, for your own map (%s)" % d["me"])
check(ask("/api/online", {"share": True})[0] == 403 and not mon.online.set["share"], "another page cannot turn sharing on (no header)")
check(ask("/api/online", {"share": True}, dict(mine, Origin="https://evil.example"))[0] == 403, "nor with a foreign Origin")
check(ask("/api/online", {"every": 7}, mine)[0] == 400, "a bad setting: 400")
code, raw = ask("/api/online", {"share": True}, mine)
check(code == 200 and json.loads(raw)["share"], "the Live Players tab can")
mon.online.tick()
d = json.loads(ask("/api/online")[1])
check(d["state"] == "ok" and len(d["players"]) == 2, "and then the others show (%s)" % d["state"])
check(ask("/api/online/job?set=FFXI&job=WAR") == (200, b"\x89PNG-war") and ask("/api/online/job?set=FFXI&job=XXX")[0] == 404, "a job icon")

print("== the tab and the popup about it")
html = ask("/")[1].decode("utf-8")
check(0 < html.index('data-tab="players"') < html.index('data-tab="world"') and 'data-src="/atlas/players.html"' in html, "Live Players is the tab before Bots")
check(ask("/atlas/players.html")[0] == 200 and ask("/atlas/js/players.js")[0] == 200 and ask("/atlas/players.css")[0] == 200, "its page is served")
if shutil.which("node"):
    news = "file:///" + os.path.abspath(os.path.join(HERE, "..", "world_monitor", "whats-new.js")).replace(os.sep, "/")
    out = subprocess.run(["node", "--input-type=module", "-e",
                          "const {FEATURES} = await import(%s); const s = FEATURES.find((f) => f.id === 'live-players').skip;"
                          "console.log(JSON.stringify([s({here: true, state: 'off'}), s({here: true, state: 'none'}), s({here: true, state: 'off', chosen: true}), s({})]))"
                          % json.dumps(news.replace("whats-new.js", "features.js"))], capture_output=True, text=True, timeout=30)
    check(out.stdout.strip() == "[false,true,true,true]", "the popup leaves it out once it was turned on or off, or without a service (%s)" % (out.stdout + out.stderr)[:300])
    last = news.replace("whats-new.js", "last-tab.js")
    out = subprocess.run(["node", "--input-type=module", "-e",
                          "const {startTab: s, lastTab, keepTab} = await import(%s); const T = ['players','world','nms','ai']; keepTab('nms');"
                          "console.log(JSON.stringify([s('', null, T), s('', 'nms', T), s('#', 'nms', T), s('#tab=players', 'nms', T), s('#tab=world', 'nms', T),"
                          "s('#show=all', 'nms', T), s('', 'gone', T), s('#tab=gone', 'nms', T), s('#tab=chat', null, T), lastTab()]))" % json.dumps(last)],
                         capture_output=True, text=True, timeout=30)
    check(out.stdout.strip() == '["world","nms","nms","players","world","world","world","world","ai",null]',
          "the page opens on the address's tab, a plain address on the last one, and storage may be blocked (%s)" % (out.stdout + out.stderr)[:300])
    look = news.replace("whats-new.js", "share-switch.js")
    out = subprocess.run(["node", "--input-type=module", "-e",
                          "const {shareLook: s} = await import(%s); const k = (o) => { const l = s(o); return l && [l.on, l.cls, l.text]; };"
                          "console.log(JSON.stringify([k(null), k({state: 'none'}), k({share: false, state: 'off'}), k({share: true, state: 'ok'}), k({share: true, state: 'out'}),"
                          "k({share: true, state: 'error'}), k({share: true, state: 'new'}), s({share: false, chosen: false, state: 'off'}).title !== s({share: false, chosen: true, state: 'off'}).title]))" % json.dumps(look)],
                         capture_output=True, text=True, timeout=30)
    check(out.stdout.strip() == '[null,null,[false,"off","Not sharing"],[true,"on","Sharing live"],[true,"wait","Sharing on"],[true,"warn","Sharing paused"],[true,"wait","Sharing on"],true]',
          "the top bar's switch says how sharing goes (%s)" % (out.stdout + out.stderr)[:300])
check('id="share-switch"' in html and json.loads(ask("/api/world")[1])["online"]["share"] is True, "it is on the page, and /api/world tells it")
check('href="./#tab=world" data-tab="world"' in html, "the Bots link names its tab (a plain address is the last tab)")
httpd.shutdown()

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
