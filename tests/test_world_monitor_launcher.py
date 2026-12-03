"""World monitor 2.7.0: the Server tab hands Start / Stop / Restart to the launcher window when it holds the server and
takes requests (world_monitor_control.launcher_link / ask_launcher / Control.via_launcher), against a stand-in launcher
that answers through logs/launcher-request.json and logs/launcher-response.json as the real one does.

    python tests/test_world_monitor_launcher.py

No server, launcher or screen needed.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_control as ctl  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def alive(kit, state, at=None, requests=1):
    with open(os.path.join(kit, "logs", ctl.LAUNCHER_ALIVE), "w", encoding="utf-8") as f:
        json.dump({"pid": 4242, "at": time.time() if at is None else at, "requests": requests, "state": state}, f)


class StandIn:
    """Answers each request once, as launcher_gui.monitor_requests_tick does."""

    def __init__(self, kit, ok=True, message="The launcher restarted the map server."):
        self.kit, self.ok, self.message, self.seen, self.stop = kit, ok, message, [], False
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        path = os.path.join(self.kit, "logs", ctl.LAUNCHER_REQUEST)
        while not self.stop:
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    req = json.load(f)
                os.remove(path)
                self.seen.append(req)
                with open(os.path.join(self.kit, "logs", ctl.LAUNCHER_RESPONSE), "w", encoding="utf-8") as f:
                    json.dump({"id": req["id"], "ok": self.ok, "message": self.message}, f)
            time.sleep(0.05)


ALL = {n: True for n in ctl.core.SERVERS}
MAP = {n: n == "xi_map" for n in ctl.core.SERVERS}

kit = tempfile.mkdtemp(prefix="xifo-wm-launcher-")
os.makedirs(os.path.join(kit, "logs"))
orig = (ctl.launcher_lock_held, ctl.pid_alive)
try:
    print("== launcher_link: a launcher that takes requests says so")
    check(ctl.launcher_link(kit) is None, "no file: none")
    alive(kit, "kept")
    check(ctl.launcher_link(kit)["state"] == "kept", "a fresh report: its state")
    alive(kit, "kept", at=time.time() - 60)
    check(ctl.launcher_link(kit) is None, "an old report (the launcher closed or hung): none")
    alive(kit, "kept", requests=0)
    check(ctl.launcher_link(kit) is None, "a launcher that takes no requests: none")

    print("== what the Server tab offers")
    link = {"state": "kept"}
    st = ctl.state(MAP, True, None, False, 0, launcher=link)
    check(st["owner"] == "launcher" and st.get("via") == "launcher", "the launcher holds the map: asked of the launcher")
    check(st["can_restart"] and st["can_stop"] and not st["can_start"], "restart and stop, not start (%s)" % st)
    st = ctl.state({n: False for n in ctl.core.SERVERS}, True, None, False, 0, launcher={"state": "idle"})
    check(st["can_start"] and not st["can_stop"], "nothing running in an open launcher: start (the map) offered")
    st = ctl.state(MAP, True, None, False, 0, launcher=None)
    check(not st.get("via") and not st["can_start"] and "PLAY" in st["why_start"], "an older launcher: as before")
    rows = {r["key"]: r for r in ctl.program_actions(ALL, "launcher", True, launcher=link)}
    check(rows["xi_map"]["can_stop"] and not rows["xi_world"]["can_stop"] and "launcher" in rows["xi_world"]["why"],
          "the Map card asks the launcher; the others say to use the launcher")

    print("== ask_launcher")
    stand = StandIn(kit)
    r = ctl.ask_launcher(kit, "restart", wait=5)
    check(r == {"ok": True, "message": "The launcher restarted the map server."} and stand.seen[-1]["action"] == "restart",
          "the request goes over, the answer comes back (%s)" % r)
    stand.stop = True
    time.sleep(0.1)
    r = ctl.ask_launcher(kit, "stop", wait=0.6)
    check(not r["ok"] and "did not answer" in r["message"], "no answer: says so (%s)" % r)
    os.remove(os.path.join(kit, "logs", ctl.LAUNCHER_REQUEST))

    print("== Control: Restart / Stop / Start go to the launcher")
    ctl.launcher_lock_held = lambda: True
    ctl.pid_alive = lambda pid: False
    alive(kit, "kept")
    stand = StandIn(kit, message="The launcher restarted the map server.")
    c = ctl.Control(kit, players=lambda: 0, cfg={"db_port": 1})
    r = c.restart({"programs": MAP})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(r == {"ok": True, "how": "launcher"} and stand.seen[-1]["action"] == "restart"
          and c.message == "The launcher restarted the map server.", "Restart server: asked of the launcher (%s)" % c.message)
    r = c.restart_one("xi_map", {"programs": MAP})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(r["ok"] and stand.seen[-1]["action"] == "restart", "the Map card's Restart: asked of the launcher")
    stand.message, stand.ok = "The game is running from the launcher: use its STOP, then start again.", False
    c.stop({"programs": MAP})
    deadline = time.time() + 10
    while c.busy and time.time() < deadline:
        time.sleep(0.05)
    check(stand.seen[-1]["action"] == "stop" and "use its STOP" in c.message, "a refusal: its words on the page")
    r = c.restart_one("xi_world", {"programs": ALL})
    check(not r["ok"] and "launcher" in r["error"], "another program's card: use the launcher (%s)" % r.get("error"))
    stand.stop = True
finally:
    ctl.launcher_lock_held, ctl.pid_alive = orig
    shutil.rmtree(kit, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
