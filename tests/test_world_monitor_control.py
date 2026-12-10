"""World monitor's Start / Stop buttons (2026-12-03): world_monitor_control.py (who holds the server, what the Server
tab may offer, the world's status and log, start and stop with stand-ins: nothing is started or stopped here), the
routes in world_monitor.py (only this page may use them), launcher_world.py's stop request (ask_to_stop) and the
page's helper in world_monitor/server-control.js (run in Node when it is installed).

    python tests/test_world_monitor_control.py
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
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_paths as wmp  # noqa: E402  (finds the kit: launcher_core, launcher_world, config.json)
import launcher_world  # noqa: E402
import world_monitor as wm  # noqa: E402
import world_monitor_control as ctl  # noqa: E402

# The installed kit decides whether a running world takes stop requests (an official kit's does not). The checks
# below are of the monitor, so they stand in a world that does, and check the other answer on its own.
ctl.world_takes_stop_requests = lambda: True

passed = failed = 0


def check(cond, what):
    global passed, failed
    if cond:
        passed += 1
        print("  ok   %s" % what)
    else:
        failed += 1
        print("  FAIL %s" % what)


tmp = tempfile.mkdtemp()
kit = os.path.join(tmp, "kit")
os.makedirs(os.path.join(kit, "logs"))
ALL = {n: True for n in ctl.core.SERVERS}
NONE = {n: False for n in ctl.core.SERVERS}

print("== what the Server tab may offer")
s = ctl.state(NONE, False, None, False, 0)
check(s["owner"] is None and s["can_start"] and not s["can_stop"], "nothing running, no launcher: Start, no Stop")
s = ctl.state(dict(NONE, xi_map=True), True, None, False, 0)
check(s["owner"] == "launcher" and not s["can_start"] and "launcher window" in s["why_start"] and s["can_stop"],
      "the launcher window holds a kept map server: no Start (its lock), Stop allowed")
s = ctl.state(NONE, True, None, False, 0)
check(not s["can_start"] and not s["can_stop"], "the launcher window open with nothing running: neither")
world = {"state": "running", "since": 100, "problem": "", "pid": 42, "updated": 1000}
s = ctl.state(ALL, True, world, True, 1)
check(s["owner"] == "world" and not s["can_start"] and s["can_stop"] and s["players"] == 1,
      "a world runs everything: no Start, Stop (its lock is the world's, not the window's)")
s = ctl.state(NONE, True, dict(world, state="starting"), True, 0)
check(s["owner"] == "world" and not s["can_start"] and s["can_stop"], "a world still starting can be stopped")
s = ctl.state(dict(NONE, xi_map=True, xi_connect=True), False, None, False, None)
check(s["owner"] == "none" and s["can_start"] and s["can_stop"] and s["running"] == ["xi_connect", "xi_map"],
      "programs with no launcher and no world: Start (the world cleans them up first) and Stop")
s = ctl.state(ALL, False, None, False, 0, busy="Stopping the game servers...")
check(not s["can_start"] and not s["can_stop"] and s["why_stop"].startswith("Stopping"), "while a stop runs: neither")

print("== the world's status and log")
check(ctl.read_world(kit) is None and ctl.log_tail(kit) == [], "no world yet: no status, no log")
with open(os.path.join(kit, "logs", ctl.STATUS_FILE), "w") as f:
    json.dump(world, f)
with open(os.path.join(kit, "logs", ctl.LOG_FILE), "w") as f:
    f.write("2026-12-03 10:00:00 Starting xi_map...\n2026-12-03 10:00:03 Loading the world (this can take a minute or two)...\n")
check(ctl.read_world(kit)["pid"] == 42, "the world's status file")
check(ctl.log_tail(kit) == ["Starting xi_map...", "Loading the world (this can take a minute or two)..."],
      "the world's last log lines, without their time")
check(ctl.world_alive(world, 1030, lambda pid: pid == 42), "a running world that wrote lately and whose process is there")
check(not ctl.world_alive(world, 1030, lambda pid: False), "its process gone: not running (it was stopped without saying)")
check(not ctl.world_alive(world, 1000 + ctl.WORLD_FRESH_S + 5, lambda pid: True), "silent for too long: not running")
check(not ctl.world_alive(dict(world, state="stopped"), 1030, lambda pid: True), "a stopped world")

print("== start and stop (stand-ins: nothing is started or stopped)")
orig = (ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill)
spawned, killed = [], []
lock = {"held": False}
ctl.launcher_lock_held = lambda: lock["held"]
ctl.pid_alive = lambda pid: pid == 42
ctl.spawn_detached = lambda cmd, cwd: spawned.append((cmd, cwd)) or 777
ctl.core.kill = lambda name: killed.append(name)
try:
    os.remove(os.path.join(kit, "logs", ctl.STATUS_FILE))
    players = {"n": 0}
    c = ctl.Control(kit, players=lambda: players["n"])
    r = c.start({"programs": NONE})
    check(r == {"ok": True, "pid": 777} and spawned[0][0][-2:] == [os.path.join(kit, "launcher_world.py"), "run"]
          and spawned[0][1] == kit, "Start: launcher_world.py run, started on its own in the kit folder")
    lock["held"] = True
    r = c.start({"programs": NONE})
    check(not r["ok"] and "launcher window" in r["error"] and len(spawned) == 1, "Start refused while the launcher window is open")
    r = c.stop({"programs": dict(NONE, xi_map=True)})
    deadline = time.time() + 5
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(r == {"ok": True, "how": "programs"} and killed == ["xi_map"] and c.busy is None,
          "Stop with the launcher's kept map server: the program is stopped")
    players["n"] = 1
    killed.clear()
    r = c.stop({"programs": dict(NONE, xi_map=True)})
    check(not r["ok"] and r.get("confirm") and "logged in" in r["error"] and killed == [], "a player logged in: Stop asks first")
    c.stop({"programs": dict(NONE, xi_map=True)}, confirmed=True)
    deadline = time.time() + 5
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(killed == ["xi_map"], "confirmed: stopped")
    players["n"] = 0
    with open(os.path.join(kit, "logs", ctl.STATUS_FILE), "w") as f:
        json.dump(dict(world, updated=int(time.time())), f)
    killed.clear()
    r = c.stop({"programs": ALL})
    request = os.path.join(kit, "logs", ctl.STOP_REQUEST)
    check(r == {"ok": True, "how": "world"} and os.path.exists(request) and killed == [],
          "Stop with a world running: its stop request is written, no program is stopped by hand")
    rep = c.report({"programs": ALL})
    check(rep["owner"] == "world" and rep["log"] and rep["message"].startswith("Asked the world to stop"), "the report says so")
    os.remove(request)
    ctl.world_takes_stop_requests = lambda: False
    r = c.stop({"programs": ALL})
    check(not r["ok"] and r["error"] == ctl.NO_STOP_REQUEST and not os.path.exists(request) and killed == [],
          "a world whose kit takes no stop requests: nothing is written or stopped, the page is told why")
    ctl.world_takes_stop_requests = lambda: True
finally:
    ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill = orig

print("== a Start / Restart message gives way once the world is ready (2.50.1)")
orig_alive = ctl.pid_alive
alive = {555}
ctl.pid_alive = lambda pid: pid in alive
try:
    c = ctl.Control(kit, players=lambda: 0)
    now = int(time.time())
    c.waiting_for(555, "The server is starting again (launcher_world.py run, pid 555)...", "The server was restarted: the world is ready.")
    c.settle({"state": "stopped", "pid": 42, "updated": now}, False)
    check(c.message.startswith("The server is starting again"), "the old world's status (another pid): still starting")
    c.settle({"state": "starting", "pid": 555, "updated": now}, True)
    check(c.message.startswith("The server is starting again"), "the new world loading: still starting")
    c.settle({"state": "running", "pid": 555, "updated": now}, True)
    check(c.message == "The server was restarted: the world is ready." and c.waiting is None, "the new world ready: says so")
    c.waiting_for(555, "Starting the server (launcher_world.py run, pid 555)...", "The server is running: the world is ready.")
    c.settle({"state": "stopped", "pid": 555, "updated": now, "problem": "xi_map stopped by itself"}, False)
    check(c.message.startswith("The server stopped while starting"), "the new world gave up: says so")
    c.waiting_for(556, "Starting the server (launcher_world.py run, pid 556)...", "done")
    c.settle(None, False)
    check(c.message.startswith("The server stopped while starting"), "it ended before writing a status: says so")
    c.waiting_for(555, "Starting the server (launcher_world.py run, pid 555)...", "done")
    c.message = "Asked the world to stop: the game servers and its database are stopping..."
    c.settle({"state": "running", "pid": 555, "updated": now}, True)
    check(c.message.startswith("Asked the world to stop") and c.waiting is None, "a message set since (Stop) is left alone")
finally:
    ctl.pid_alive = orig_alive

print("== one game server at a time (Map comes with the database)")
rows = {r["key"]: r for r in ctl.program_actions(dict(NONE, xi_map=True), "launcher", True)}
check([r["key"] for r in ctl.program_actions(NONE, None, False)] == ctl.core.SERVERS, "a card for each game server, in order")
check(rows["xi_map"]["label"] == "Map + Database" and rows["xi_map"]["db"] is True and rows["xi_map"]["can_stop"]
      and not rows["xi_map"]["can_start"], "the Map card: running, with the database, can be stopped")
check(rows["xi_search"]["can_start"] and not rows["xi_search"]["can_stop"], "a stopped server can be started, even with the launcher open")
w = {r["key"]: r for r in ctl.program_actions(ALL, "world", True)}
check(not w["xi_map"]["can_stop"] and not w["xi_search"]["can_start"] and "as a whole" in w["xi_map"]["why"],
      "a world started as a whole: no single starts or stops (it would stop when one goes)")
check(all(not r["can_start"] and r["why"] == "busy" for r in ctl.program_actions(NONE, None, False, busy="busy")), "while busy: none")

print("== a map server that stopped during a game (2026-12-04)")
FOUR = dict(ALL, xi_map=False)
cards = lambda link: {r["key"]: r for r in ctl.program_actions(FOUR, "launcher", True, launcher=link)}
m = cards({"state": "running", "map_down": True, "map_restart": 1})["xi_map"]
check(m["can_start"] and not m["can_stop"], "a launcher that can start it again: the Map card's Start is on")
m = cards({"state": "running", "map_down": True})["xi_map"]
check(not m["can_start"] and "STOP, then PLAY" in m["why"], "an older launcher: Start is off and the card says why")
m = cards({"state": "running", "map_down": False, "map_restart": 1})["xi_map"]
check(not m["can_start"] and "game is running" in m["why"], "a game still starting its map: Start is off, with why")
m = cards({"state": "idle", "map_restart": 1})["xi_map"]
check(m["can_start"] and m["why"] == "", "the launcher idle: Start is on, as before")

orig = (ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill, ctl.port_open)
spawned, killed, db = [], [], {"up": False}
ctl.launcher_lock_held = lambda: True
ctl.pid_alive = lambda pid: False
ctl.spawn_detached = lambda cmd, cwd, out=None: spawned.append((cmd, cwd, out)) or 900 + len(spawned)
ctl.core.kill = lambda name: killed.append(name)
ctl.port_open = lambda port, host="127.0.0.1": db["up"]
import launcher_setup  # noqa: E402
orig_portable = launcher_setup.start_portable
started_db = []


def fake_portable(cfg, popen=None):
    proc = popen(["mariadbd.exe", "--port=3307"], cwd=cfg["mariadb_dir"])
    started_db.append((cfg["mariadb_dir"], proc.pid))
    db["up"] = True


launcher_setup.start_portable = fake_portable
server_dir = os.path.join(tmp, "server")
os.makedirs(server_dir)
for n in ctl.core.SERVERS:
    open(os.path.join(server_dir, ctl.core.exe_name(n)), "w").close()


def settle(c):
    deadline = time.time() + 5
    while c.busy and time.time() < deadline:
        time.sleep(0.05)


try:
    os.remove(os.path.join(kit, "logs", ctl.STATUS_FILE))
    c = ctl.Control(kit, players=lambda: 0, cfg={"server_dir": server_dir, "mariadb_dir": os.path.join(tmp, "mariadb"), "db_port": 3307})
    c.list_procs = lambda: []       # (not this PC's real programs: a game server running here must not fail the checks)
    r = c.start_one("xi_map", {"programs": NONE})
    settle(c)
    check(r == {"ok": True} and started_db and started_db[0][0] == os.path.join(tmp, "mariadb"),
          "Map start with the database down: the kit's MariaDB is started first (on its own)")
    check(spawned[-1][0] == [os.path.join(server_dir, ctl.core.exe_name("xi_map"))] and spawned[-1][1] == server_dir
          and spawned[-1][2] == os.path.join(kit, "logs", "xi_map.log") and "xi_map started" in c.message,
          "then the map server, in the server folder, its output in the kit's logs")
    n = len(started_db)
    c.start_one("xi_map", {"programs": NONE})
    settle(c)
    check(len(started_db) == n, "the database answering: it is not started again")
    r = c.start_one("xi_search", {"programs": dict(NONE, xi_search=True)})
    check(not r["ok"] and "running" in r["error"], "a server that runs is not started again")
    check(not c.start_one("xi_nope", {"programs": NONE})["ok"], "an unknown name is refused")
    r = c.stop_one("xi_search", {"programs": dict(NONE, xi_search=True)})
    settle(c)
    check(r == {"ok": True} and killed == ["xi_search"] and c.message == "xi_search stopped.", "one server stopped")
    c.players = lambda: 1
    killed.clear()
    r = c.stop_one("xi_map", {"programs": dict(NONE, xi_map=True)})
    check(not r["ok"] and r.get("confirm") and killed == [], "Map with a player logged in: asked first")
    r = c.stop_one("xi_search", {"programs": dict(NONE, xi_search=True)})
    settle(c)
    check(r == {"ok": True} and killed == ["xi_search"], "Search with a player logged in: no need to ask")
    # restart: stop, wait until the old one is gone, start again
    c.players = lambda: 0
    killed.clear()
    looks = {"n": 0}

    def procs_during_restart():
        looks["n"] += 1
        return [(ctl.core.exe_name("xi_search").lower(), 55)] if looks["n"] < 3 else []

    c.list_procs = procs_during_restart
    n_spawned = len(spawned)
    r = c.restart_one("xi_search", {"programs": dict(NONE, xi_search=True)})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(r == {"ok": True} and killed == ["xi_search"] and looks["n"] >= 3 and len(spawned) == n_spawned + 1
          and spawned[-1][0][0].endswith(ctl.core.exe_name("xi_search")) and "xi_search restarted" in c.message,
          "Restart: stopped, waited until it was gone, started again")
    r = c.restart_one("xi_search", {"programs": NONE})
    check(not r["ok"] and "start it instead" in r["error"], "Restart of a server that is not running: refused")
    c.players = lambda: 2
    r = c.restart_one("xi_map", {"programs": dict(NONE, xi_map=True)})
    check(not r["ok"] and r.get("confirm") and "restarting xi_map" in r["error"] and "2 players" in r["error"],
          "Restart of Map with players logged in: asked first")
    c.players = lambda: 0
    killed.clear()
    db["up"] = True
    c.list_procs = lambda: []
    n_db = len(started_db)
    c.restart_one("xi_map", {"programs": dict(NONE, xi_map=True)})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(killed == ["xi_map"] and len(started_db) == n_db and "xi_map restarted" in c.message,
          "Restart of Map: the database that answers is left as it is")
    # (2026-12-03) the old one does not go (the launcher started it with administrator rights): no new copy, and why
    saved_wait = ctl.RESTART_WAIT_S
    ctl.RESTART_WAIT_S = 0.3
    c.list_procs = lambda: [(ctl.core.exe_name("xi_map").lower(), 12868)]
    n_spawned = len(spawned)
    c.restart_one("xi_map", {"programs": dict(NONE, xi_map=True)})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(len(spawned) == n_spawned and "did not stop" in c.message and "launcher" in c.message
          and "restarted" not in c.message, "Restart when the old one survives: nothing started, says why (%s)" % c.message)
    c.stop_one("xi_map", {"programs": dict(NONE, xi_map=True)})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check("did not stop" in c.message and "stopped." not in c.message, "Stop when it survives: says so (%s)" % c.message)
    ctl.RESTART_WAIT_S = saved_wait
    c.list_procs = lambda: []
    check(ctl.match_running([("xi_map.exe" if os.name == "nt" else "xi_map", 1), ("explorer.exe", 2)]) == {"xi_map"},
          "which game servers a process list has")
    os.remove(os.path.join(server_dir, ctl.core.exe_name("xi_world")))
    c.start_one("xi_world", {"programs": NONE})
    settle(c)
    check("did not start" in c.message and "missing" in c.message, "a server that was not built: says so")
finally:
    ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill, ctl.port_open = orig
    launcher_setup.start_portable = orig_portable

print("== Restart server (the whole server)")
check(ctl.state(dict(NONE, xi_map=True), True, None, False, 0)["can_restart"], "the launcher's programs: can restart")
check(ctl.state(ALL, True, world, True, 0)["can_restart"], "a running world: can restart")
st = ctl.state(NONE, True, dict(world, state="starting"), True, 0)
check(not st["can_restart"] and "starting" in st["why_restart"], "a world still starting: not yet")
st = ctl.state(NONE, False, None, False, 0)
check(not st["can_restart"] and "start it instead" in st["why_restart"], "nothing running: start it instead")

orig = (ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill, ctl.port_open, ctl.SERVER_GAP_S)
spawned, killed = [], []
lock = {"held": True}
alive = {"world": False}
ctl.launcher_lock_held = lambda: lock["held"]
ctl.pid_alive = lambda pid: pid == 42 and alive["world"]
ctl.spawn_detached = lambda cmd, cwd, out=None: spawned.append((cmd, cwd, out)) or 1000 + len(spawned)
ctl.core.kill = lambda name: killed.append(name)
ctl.port_open = lambda port, host="127.0.0.1": True
ctl.SERVER_GAP_S = 0


def wait_idle(c, seconds=10):
    deadline = time.time() + seconds
    while c.busy and time.time() < deadline:
        time.sleep(0.05)


try:
    for f in (ctl.STATUS_FILE, ctl.STOP_REQUEST):
        if os.path.exists(os.path.join(kit, "logs", f)):
            os.remove(os.path.join(kit, "logs", f))
    for n in ctl.core.SERVERS:
        open(os.path.join(server_dir, ctl.core.exe_name(n)), "w").close()
    c = ctl.Control(kit, players=lambda: 0, cfg={"server_dir": server_dir, "db_port": 3307})
    c.list_procs = lambda: []
    # the launcher window holds a kept map server: stopped, then the five started one by one
    r = c.restart({"programs": dict(NONE, xi_map=True)})
    wait_idle(c)
    check(r == {"ok": True, "how": "launcher"} and killed == ["xi_map"]
          and [os.path.basename(x[0][0]) for x in spawned] == [ctl.core.exe_name(n) for n in ctl.core.SERVERS]
          and "restarted" in c.message, "launcher window: its programs stopped, the five game servers started again in order")
    # programs nobody holds: stopped, then a world (which applies the rules)
    lock["held"] = False
    spawned.clear()
    killed.clear()
    r = c.restart({"programs": dict(NONE, xi_map=True, xi_connect=True)})
    wait_idle(c)
    check(r["how"] == "none" and killed == ["xi_map", "xi_connect"] and len(spawned) == 1
          and spawned[0][0][-2:] == [os.path.join(kit, "launcher_world.py"), "run"], "no launcher: the programs stopped, a world started")
    # a running world: asked to stop, waited for, started again
    spawned.clear()
    alive["world"] = True
    lock["held"] = True
    with open(os.path.join(kit, "logs", ctl.STATUS_FILE), "w") as f:
        json.dump(dict(world, updated=int(time.time())), f)

    def world_stops():
        time.sleep(0.6)
        alive["world"] = False
        lock["held"] = False

    threading.Thread(target=world_stops, daemon=True).start()
    r = c.restart({"programs": ALL})
    wait_idle(c)
    request_seen = os.path.exists(os.path.join(kit, "logs", ctl.STOP_REQUEST))   # (the stand-in world does not take it away)
    check(r["how"] == "world" and request_seen and len(spawned) == 1 and spawned[0][0][-1] == "run"
          and "starting again" in c.message, "a world: its stop request, waited for it to stop, a new world started")
    # a player logged in: asked first
    c.players = lambda: 1
    lock["held"] = True
    alive["world"] = False
    os.remove(os.path.join(kit, "logs", ctl.STATUS_FILE))
    r = c.restart({"programs": dict(NONE, xi_map=True)})
    check(not r["ok"] and r.get("confirm") and "restarting logs them out" in r["error"], "a player logged in: asked first")
    check(not c.restart({"programs": NONE}, confirmed=True)["ok"], "nothing running: refused")
finally:
    ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill, ctl.port_open, ctl.SERVER_GAP_S = orig

if not hasattr(launcher_world, "ask_to_stop"):
    print("== launcher_world.py stop: not in this kit, skipped")
else:
    print("== launcher_world.py stop")
    kit2 = os.path.join(tmp, "kit2")
    os.makedirs(os.path.join(kit2, "logs"))
    check(launcher_world.ask_to_stop(kit2, wait=1, sleep=lambda s: None) == 1, "no world running: says so (1)")
    with open(os.path.join(kit2, "logs", launcher_world.STATUS_FILE), "w") as f:
        json.dump({"state": "running"}, f)
    naps = []

    def nap(_s):
        naps.append(1)
        if len(naps) == 2:      # the world sees the request and stops
            os.remove(os.path.join(kit2, "logs", launcher_world.STOP_REQUEST))
            with open(os.path.join(kit2, "logs", launcher_world.STATUS_FILE), "w") as f:
                json.dump({"state": "stopped"}, f)

    check(launcher_world.ask_to_stop(kit2, wait=30, sleep=nap) == 0 and len(naps) == 2,
          "a running world: the request is written and it waits until the world says it stopped (0)")
    check(launcher_world.STOP_REQUEST == ctl.STOP_REQUEST and launcher_world.STATUS_FILE == ctl.STATUS_FILE,
          "the World monitor and the world use the same files")

print("== the routes (only this page may start or stop)")


class FakeStatus:
    def server(self):
        return {"programs": dict(NONE, xi_map=True), "up": True, "all": False}

    def read(self):
        return {"server": self.server(), "ai": {}}


mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.status = FakeStatus()
mon.control = ctl.Control(kit, players=lambda: 0)
calls = []
mon.control.stop = lambda server, confirmed=False: calls.append(("stop", confirmed)) or {"ok": True, "how": "programs"}
mon.control.start = lambda server: calls.append(("start",)) or {"ok": False, "error": "The launcher window is open"}
mon.control.start_one = lambda name, server: calls.append(("start_one", name)) or {"ok": True}
mon.control.stop_one = lambda name, server, confirmed=False: calls.append(("stop_one", name, confirmed)) or {"ok": True}
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
base = "http://127.0.0.1:%d" % port


def post(path, body, header=True):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers=dict({"Content-Type": "application/json"}, **({"X-World-Monitor": "server"} if header else {})))
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


code, body = post("/api/server/stop", {}, header=False)
check(code == 403 and calls == [], "without the page's header: refused, nothing done")
code, body = post("/api/server/stop", {"confirm": True})
check(code == 200 and calls == [("stop", True)], "Stop from the page, confirmed")
code, body = post("/api/server/start", {})
check(code == 409 and "launcher window" in body["error"], "a refused Start answers 409 with why")
code, body = post("/api/server/program", {"name": "xi_search", "action": "start"})
check(code == 200 and calls[-1] == ("start_one", "xi_search"), "one server started from the page")
code, body = post("/api/server/program", {"name": "xi_map", "action": "stop", "confirm": True})
check(code == 200 and calls[-1] == ("stop_one", "xi_map", True), "one server stopped from the page, confirmed")
mon.control.restart_one = lambda name, server, confirmed=False: calls.append(("restart_one", name, confirmed)) or {"ok": True}
mon.control.restart = lambda server, confirmed=False: calls.append(("restart", confirmed)) or {"ok": True, "how": "launcher"}
code, body = post("/api/server/restart", {"confirm": True})
check(code == 200 and calls[-1] == ("restart", True), "the whole server restarted from the page, confirmed")
code, body = post("/api/server/program", {"name": "xi_world", "action": "restart"})
check(code == 200 and calls[-1] == ("restart_one", "xi_world", False), "one server restarted from the page")
code, body = post("/api/server/program", {"name": "xi_map", "action": "boom"})
check(code == 400, "an unknown action is refused")
code, body = post("/api/server/program", {"name": "xi_map", "action": "stop"}, header=False)
check(code == 403 and calls[-1] == ("restart_one", "xi_world", False), "without the page's header: refused")
with urllib.request.urlopen(base + "/api/server/control", timeout=5) as res:
    rep = json.loads(res.read())
check("can_start" in rep and "owner" in rep and len(rep["programs"]) == 5, "/api/server/control: what the Server tab may offer, a card per server")
httpd.shutdown()

print("== server-control.js (Node)")
node = shutil.which("node")
if not node:
    print("(Node is not installed: server-control.js not checked)")
else:
    js = os.path.join(tmp, "check_ctl.mjs")
    with open(js, "w", encoding="utf-8") as f:
        f.write("""const page = await import(process.argv[2]);
console.log(JSON.stringify([page.ownerText(null), page.ownerText({ owner: null, running: [] }),
  page.ownerText({ owner: 'launcher', running: ['xi_map'] }), page.ownerText({ owner: 'launcher', running: [] }),
  page.ownerText({ owner: 'world', running: [], world: { state: 'starting' } }), page.ownerText({ owner: 'none', running: ['xi_map'] }),
  page.programState({ key: 'xi_search', running: false }), page.programState({ key: 'xi_map', running: true, db: true }),
  page.programState({ key: 'xi_map', running: false, db: false }),
  page.restartText({ owner: 'world' }).includes('world stops'), page.restartText({ owner: 'launcher' }).includes('the five start again'),
  page.restartText({ owner: 'none' }).includes("launcher's way"),
  page.versionText({ running: true }), page.versionText({ running: true, version: { text: 'v1.2.3', commit: 'abc1234', dirty: true, files: 'v0.3.0' } }),
  page.patchHtml(null), page.patchHtml({ release: { version: 'v1.2.0', by: '', date: '', groups: [] }, own: null }),
  page.patchHtml({ release: { version: 'v1.2.0', by: 'A', date: '9 May', groups: [{ title: 'New', items: ['<b>x</b>'] }] },
    own: { version: '0.2.0', by: 'B', versions: [{ version: '0.2.0', date: 'd2', changes: [{ where: 'launcher', text: 'two' }] }, { version: '0.1.0', date: 'd1', changes: [{ where: 'server', text: 'one' }] }] } })]));
""")
    url = "file:///" + os.path.join(ROOT, "world_monitor", "server-control.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "server-control.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        *o, none, bare, both = json.loads(res.stdout)
        check(none == "" and bare.count("<article") == 1 and "No patch notes" in bare, "patchHtml: nothing known, and a release without notes")
        check(both.count("<article") == 2 and "&lt;b&gt;x" in both and "v1.2.0" in both and both.index("two") < both.index("Earlier versions") < both.index("one")
              and "patch-where\">launcher" in both, "patchHtml: the release and the own version side by side, earlier versions after it")
        check(o == ["", "Stopped", "The launcher window holds the server", "The launcher window is open",
                    "Started without the launcher window (launcher_world.py): starting", "Running without the launcher (xi_map)",
                    "stopped", "map running, database answers", "map stopped, database stopped", True, True, True, None,
                    {"text": "v1.2.3 (changed)", "files": "files: v0.3.0", "title": "The version of the map server that is running. "
                     "Built from commit abc1234, with changes that were not committed. The server's files are v0.3.0 now: "
                     "build the server and restart it to run that."}],
              "ownerText and programState: who holds the server and each card's state, in words: %s" % o)

print("== a real start on its own, its output in a file (2.10.6)")
if os.name == "nt":
    # a program that keeps running and inherits what PowerShell holds, as a game server does: the start used to wait
    # for ever on the pipe it held
    out = os.path.join(tmp, "sleeper.log")
    t0 = time.time()
    pid = ctl.spawn_detached([sys.executable, "-c", "import time; print('up', flush=True); time.sleep(60)"], tmp, out=out)
    took = time.time() - t0
    try:
        check(pid is not None and ctl.pid_alive(pid), "the program runs and its pid comes back")
        check(took < 20, "the start returns while the program keeps running (took %.1f s)" % took)
        for _ in range(50):
            if os.path.exists(out) and "up" in open(out, encoding="utf-8", errors="replace").read():
                break
            time.sleep(0.1)
        check(os.path.exists(out) and "up" in open(out, encoding="utf-8", errors="replace").read(), "what it prints goes to its file")
        check(not [n for n in os.listdir(tempfile.gettempdir()) if n.startswith("world-monitor-start-")],
              "no pid file left behind")
    finally:
        if pid:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
    # (2.13.0) a program that logs to its error output (Ollama does), into the file asked for
    err = os.path.join(tmp, "talker.log")
    pid = ctl.spawn_detached([sys.executable, "-c", "import sys, time; sys.stderr.write('level=INFO msg=listening\\n'); sys.stderr.flush(); time.sleep(30)"],
                             tmp, out=os.path.join(tmp, "talker.out"), err=err)
    try:
        for _ in range(50):
            if os.path.exists(err) and "listening" in open(err, encoding="utf-8", errors="replace").read():
                break
            time.sleep(0.1)
        check(os.path.exists(err) and "listening" in open(err, encoding="utf-8", errors="replace").read(),
              "its error output goes to the file named (err)")
    finally:
        if pid:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
else:
    print("   (Windows only: skipped)")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
