"""World monitor's Start / Stop buttons (2026-12-03): world_monitor_control.py (who holds the server, what the Server
tab may offer, the world's status and log, start and stop with stand-ins: nothing is started or stopped here), the
routes in world_monitor.py (only this page may use them), launcher_world.py's stop request (ask_to_stop) and the
page's helper in world_monitor/server-control.js (run in Node when it is installed).

    python dev/launcher-tests/test_world_monitor_control.py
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
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, KIT)
import launcher_world  # noqa: E402
import world_monitor as wm  # noqa: E402
import world_monitor_control as ctl  # noqa: E402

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
finally:
    ctl.launcher_lock_held, ctl.pid_alive, ctl.spawn_detached, ctl.core.kill = orig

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


mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"))
mon.status = FakeStatus()
mon.control = ctl.Control(kit, players=lambda: 0)
calls = []
mon.control.stop = lambda server, confirmed=False: calls.append(("stop", confirmed)) or {"ok": True, "how": "programs"}
mon.control.start = lambda server: calls.append(("start",)) or {"ok": False, "error": "The launcher window is open"}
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
with urllib.request.urlopen(base + "/api/server/control", timeout=5) as res:
    rep = json.loads(res.read())
check("can_start" in rep and "owner" in rep, "/api/server/control: what the Server tab may offer")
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
  page.ownerText({ owner: 'world', running: [], world: { state: 'starting' } }), page.ownerText({ owner: 'none', running: ['xi_map'] })]));
""")
    url = "file:///" + os.path.join(KIT, "world_monitor", "server-control.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "server-control.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check(o == ["", "Stopped", "The launcher window holds the server", "The launcher window is open",
                    "Started without the launcher window (launcher_world.py): starting", "Running without the launcher (xi_map)"],
              "ownerText: who holds the server, in words: %s" % o)

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
