"""World monitor restart (world_monitor.py 1.13.0): the running program against its files, who may ask for a restart,
POST /api/restart, a real restart on a spare port (a fresh copy takes the port and the old one ends), the launcher
stopping the copy that took over (launcher_core.stop_world_monitor), and the page's offers (monitor-state.js, Node).

Needs the kit's config.json for the real restart (skipped without it) and Node for the page part (skipped without it).
No game server or database needed.

    python tests/test_world_monitor_restart.py
"""
import json
import os
import re
import shutil
import signal
import socket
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
import world_monitor as wm  # noqa: E402
import launcher_core as core  # noqa: E402

HAS_BUTTON = hasattr(core, "stop_world_monitor")   # the launcher's World monitor button (not in every kit)

os.environ["XIFO_WM_NO_ADDON"] = "1"   # real starts of the monitor leave the game server's add-on alone
passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


print("== files_state: the version on disk (a saved file of the same version asks for nothing)")
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, "world_monitor.py"), "w", encoding="utf-8") as f:
    f.write('# x\nVERSION = "9.9.9"\n')
check(wm.files_state(folder=tmp) == {"version": "9.9.9"}, "the version written in world_monitor.py")
check(wm.files_state(folder=os.path.join(tmp, "missing")) == {"version": None}, "no folder: nothing")
check(wm.files_state()["version"] == wm.VERSION, "the real files' version is the running one")
shutil.rmtree(tmp, ignore_errors=True)

print("== restart_allowed: only this page on this PC")
ok = {"Host": "127.0.0.1:8870", "X-World-Monitor": "restart"}
check(wm.restart_allowed(ok, 8870), "the page's own request")
check(wm.restart_allowed(dict(ok, Origin="http://127.0.0.1:8870"), 8870), "with its Origin")
check(wm.restart_allowed(dict(ok, Host="localhost:8870", Origin="http://localhost:8870"), 8870), "opened as localhost")
check(not wm.restart_allowed(dict(ok, Origin="https://example.com"), 8870), "another site's page")
check(not wm.restart_allowed(dict(ok, Host="evil.example:8870"), 8870), "another name pointed at this PC")
check(not wm.restart_allowed(dict(ok, Host="127.0.0.1:8871"), 8870), "another port")
check(not wm.restart_allowed({"Host": "127.0.0.1:8870"}, 8870), "without the page's header")

print("== child_cmd: started the way this copy was")
cmd = wm.child_cmd(8871)
check(cmd[0] == sys.executable and cmd[1].endswith("world_monitor.py") and cmd[-3:] == ["--no-browser", "--port", "8871"],
      "python world_monitor.py --no-browser --port N (%s)" % cmd)
sys.frozen = True
try:
    cmd = wm.child_cmd(8871)
finally:
    del sys.frozen
check(cmd[1] == "--run" and cmd[2].endswith("world_monitor.py"), "packaged: the launcher exe's --run mode (%s)" % cmd)

print("== hand_over: a fresh copy that does not come up")


class DeadProc:
    pid = 1

    def poll(self):
        return 1

    def kill(self):
        pass


log = os.path.join(tempfile.mkdtemp(), "logs", "world_monitor.log")


def dead_popen(cmd, **kw):
    kw["stdout"].write(b"Traceback: SyntaxError in world_monitor.py\n")
    kw["stdout"].flush()
    return DeadProc()


why = wm.hand_over(free_port(), wait=3, popen=dead_popen, log_path=log)
check(why and "it stopped" in why and "SyntaxError" in why, "it says it stopped, with the end of its output (%s)" % why)


def no_popen(cmd, **kw):
    raise OSError("no python")


why = wm.hand_over(free_port(), wait=1, popen=no_popen, log_path=log)
check(why and "could not be started" in why, "it could not be started (%s)" % why)

print("== /api/program and POST /api/restart")
server = (sys.argv[1] if len(sys.argv) > 1 else wmp.server_dir()) or ""
mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(tempfile.mkdtemp(), "perf.csv"), atlas_dir=tempfile.mkdtemp(prefix="xifo-wm-atlas-"))
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/program", timeout=5) as res:
    prog = json.loads(res.read())
check(prog["version"] == wm.VERSION and prog["pid"] == os.getpid() and prog["files"]["version"] == wm.VERSION
      and prog["restart_error"] is None, "the running copy and its files (%s)" % prog)


def post(headers):
    req = urllib.request.Request(base + "/api/restart", data=b"", method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


code, _ = post({})
check(code == 403 and not mon.restart_wanted.is_set(), "without the page's header: refused (%s)" % code)
code, _ = post({"X-World-Monitor": "restart", "Origin": "https://example.com"})
check(code == 403 and not mon.restart_wanted.is_set(), "from another site: refused (%s)" % code)
mon.restart_error = "old failure"
code, body = post({"X-World-Monitor": "restart"})
check(code == 202 and body["restarting"] and mon.restart_wanted.is_set() and mon.restart_error is None,
      "the page's request: accepted, the old failure forgotten (%s)" % code)
httpd.shutdown()

print("== (2.93.1) one monitor on a port")
port = free_port()
mine = wm.take_port(port, wm.make_handler(mon), wait=0)
try:
    wm.PageServer(("127.0.0.1", port), wm.make_handler(mon)).server_close()
    check(False, "a second server on the port is refused")
except OSError:
    check(True, "a second server on the port is refused")
threading.Thread(target=mine.serve_forever, daemon=True).start()
check(wm.monitor_answers(port) and wm.take_port(port, wm.make_handler(mon), wait=0) is None, "a monitor has the port: this copy is not needed")
mine.shutdown()
mine.server_close()
late = socket.socket()
late.bind(("127.0.0.1", 0))
late.listen()
busy = late.getsockname()[1]
threading.Timer(0.6, late.close).start()
got = wm.take_port(busy, wm.make_handler(mon), wait=8)
check(got is not None, "a port still being let go of is waited for")
got.server_close()
with socket.socket() as other:
    other.bind(("127.0.0.1", 0))
    other.listen()
    real, wm.monitor_answers = wm.monitor_answers, lambda p: False
    try:
        wm.take_port(other.getsockname()[1], wm.make_handler(mon), wait=0.3)
        check(False, "another program's port: an error, not a second listener")
    except OSError:
        check(True, "another program's port: an error, not a second listener")
    finally:
        wm.monitor_answers = real

print("== a real restart on a spare port")
if not os.path.exists(wmp.kit_file("config.json")):
    print("  (no config.json in the kit: skipped)")
else:
    port = free_port()
    first = subprocess.Popen([sys.executable, os.path.join(ROOT, "world_monitor.py"), "--no-browser", "--port", str(port)],
                             cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = "http://127.0.0.1:%d" % port

    def program():
        with urllib.request.urlopen(url + "/api/program", timeout=3) as res:
            return json.loads(res.read())

    end, before = time.time() + 15, None
    while time.time() < end and before is None:
        try:
            before = program()
        except OSError:
            time.sleep(0.3)
    check(before and before["pid"] == first.pid, "the first copy answers (%s)" % before)
    second = subprocess.run([sys.executable, os.path.join(ROOT, "world_monitor.py"), "--no-browser", "--port", str(port)],
                            cwd=ROOT, capture_output=True, text=True, timeout=30)
    check(second.returncode == 0 and "running already" in second.stdout and program()["pid"] == first.pid,
          "a second start on the port ends by itself (%s)" % (second.stdout + second.stderr)[-200:])
    port2 = free_port()
    pair = [subprocess.Popen([sys.executable, os.path.join(ROOT, "world_monitor.py"), "--no-browser", "--port", str(port2)],
                             cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
    end = time.time() + 25
    while time.time() < end and all(p.poll() is None for p in pair):
        time.sleep(0.2)
    left = [p for p in pair if p.poll() is None]
    check(len(left) == 1 and wm.monitor_answers(port2), "two started at the same moment: one stays (%d left)" % len(left))
    for p in left:
        p.kill()
    req = urllib.request.Request(url + "/api/restart", data=b"", method="POST", headers={"X-World-Monitor": "restart"})
    with urllib.request.urlopen(req, timeout=5) as res:
        check(res.status == 202, "restart asked")
    end, after = time.time() + 30, None
    while time.time() < end:
        try:
            p = program()
            if p["pid"] != first.pid:
                after = p
                break
        except OSError:
            pass
        time.sleep(0.5)
    check(after is not None and after["version"] == wm.VERSION, "a fresh copy answers on the same port (%s)" % after)
    try:
        first.wait(timeout=10)
    except subprocess.TimeoutExpired:
        first.kill()
    check(first.returncode == 0, "the old copy ended by itself (%s)" % first.returncode)

    if HAS_BUTTON:
        print("== launcher_core.stop_world_monitor stops the copy that took over")
        core.stop_world_monitor(first, port=port)
        end = time.time() + 10
        while time.time() < end and wm.port_answers(port):
            time.sleep(0.3)
        check(not wm.port_answers(port), "nothing answers on the port after the launcher's stop")
    else:
        after_pid = int((after or {}).get("pid") or 0)
        if after_pid:
            os.kill(after_pid, signal.SIGTERM)

print("== the page's own version (for a program too old to say)")
with open(os.path.join(ROOT, "world_monitor", "app.js"), "r", encoding="utf-8") as f:
    found = re.search(r"const PAGE_VERSION = '([^']+)'", f.read())
check(found and found.group(1) == wm.VERSION, "app.js PAGE_VERSION equals world_monitor.py VERSION (%s)" % (found and found.group(1)))

if not HAS_BUTTON:
    print("== stop_world_monitor: this kit's launcher_core.py has no World monitor button, skipped")
else:
    print("== stop_world_monitor (stand-ins)")

    class Proc:
        pid = 100

        def __init__(self):
            self.killed = False

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            return 0

    killed = []
    p = Proc()
    core.stop_world_monitor(p, read=lambda: {"pid": 200}, kill=killed.append)
    check(p.killed and killed == [200], "the started process and the copy on the port (%s)" % killed)
    killed = []
    core.stop_world_monitor(Proc(), read=lambda: {"pid": 100}, kill=killed.append)
    check(killed == [], "the port's copy is the started one: stopped once")
    killed = []
    core.stop_world_monitor(None, read=lambda: {"pid": 200}, kill=killed.append)
    check(killed == [], "not started by the launcher: left alone")

    def down():
        raise OSError("refused")

    killed = []
    core.stop_world_monitor(Proc(), read=down, kill=killed.append)
    check(killed == [], "nothing on the port: nothing more to stop")

print("== monitor-state.js (Node)")
node = shutil.which("node")
if not node:
    print("  (Node is not installed: skipped)")
else:
    js = os.path.join(tempfile.mkdtemp(), "run.mjs")
    page = "file:///" + os.path.join(ROOT, "world_monitor", "monitor-state.js").replace("\\", "/")
    with open(js, "w", encoding="utf-8") as f:
        f.write("""
const m = await import(process.argv[2]);
const prog = (o) => ({ version: '1.13.0', program: { version: '1.13.0', pid: 5, started: 0, files: { version: '1.13.0' }, restart_error: null, ...o } });
const out = {
  same: m.monitorNotice(prog({}), '1.13.0'),
  noProgram: m.monitorNotice({ version: '1.8.0' }, null),
  oldProgram: m.monitorNotice({ version: '1.12.1' }, '1.13.0'),
  oldBadge: m.versionBadge({ version: '1.12.1' }, '1.13.0'),
  newer: m.monitorNotice(prog({ files: { version: '1.14.0' } }), '1.14.0'),
  changed: m.monitorNotice(prog({ files: { version: '1.13.0', changed: ['world_monitor_nms.py'] } }), '1.13.0'),
  reload: m.monitorNotice(prog({}), '1.12.1'),
  failed: m.monitorNotice(prog({ restart_error: 'it stopped' }), '1.13.0'),
  badge: m.versionBadge(prog({}), '1.13.0'),
  badgeOld: m.versionBadge(prog({ version: '1.8.0', files: { version: '1.13.0' } }), '1.13.0'),
  auto: [m.autoReload(m.monitorNotice(prog({}), '1.12.1'), '1.13.0', ''),
         m.autoReload(m.monitorNotice(prog({}), '1.12.1'), '1.13.0', '1.13.0'),
         m.autoReload(m.monitorNotice(prog({ files: { version: '1.14.0' } }), '1.13.0'), '1.13.0', ''),
         m.autoReload(null, '1.13.0', '')],
};
// (2.39.1) worldAsker: a stuck program (never answers, only the abort ends it), then one that answers
let asked = 0;
const keep = setInterval(() => {}, 1000);   // AbortSignal.timeout's timer does not keep Node running
const stuck = m.worldAsker((url, o) => { asked += 1; return new Promise((_, no) => o.signal.addEventListener('abort', () => no(o.signal.reason))); }, 60);
const first = stuck();
const whileOut = stuck();
let why = null;
try { await first; } catch (e) { why = e.name; }
const again = stuck();
again.catch(() => {});
const fine = m.worldAsker(async (url, o) => ({ ok: true, json: async () => ({ url, cache: o.cache, signal: !!o.signal }) }));
const bad = m.worldAsker(async () => ({ ok: false, status: 500, json: async () => ({}) }));
let badWhy = null;
try { await bad(); } catch (e) { badWhy = e.message; }
out.asker = { whileOut, why, again: again !== null, asked, answer: await fine(), badWhy, limit: m.WORLD_TIMEOUT_MS };
clearInterval(keep);
console.log(JSON.stringify(out));
""")
    res = subprocess.run([node, js, page], capture_output=True, text=True, timeout=30)
    if res.returncode:
        check(False, "monitor-state.js runs: %s" % res.stderr[-400:])
    else:
        r = json.loads(res.stdout)
        check(r["same"] is None and r["noProgram"] is None, "in step (or an old program without the field): no offer")
        check(r["oldProgram"]["action"] is None and "cannot restart itself" in r["oldProgram"]["text"]
              and "launcher" in r["oldProgram"]["text"], "a program from before 1.13.0: start it again by hand (%s)" % r["oldProgram"])
        check(r["oldBadge"]["text"] == "v1.12.1 running, page v1.13.0" and r["oldBadge"]["stale"], "badge for it (%s)" % r["oldBadge"])
        check(r["newer"]["action"] == "restart" and "1.14.0" in r["newer"]["text"] and r["newer"]["button"] == "Restart monitor",
              "files newer than the program: Restart monitor (%s)" % r["newer"])
        check(r["changed"] is None, "a file saved again, same version (an older program's list): no offer (%s)" % r["changed"])
        check(r["reload"]["action"] == "reload" and "1.12.1" in r["reload"]["text"], "older page: Reload page (%s)" % r["reload"])
        check(r["failed"]["kind"] == "failed" and "it stopped" in r["failed"]["text"], "a failed restart says why (%s)" % r["failed"])
        check(r["auto"] == [True, False, False, False],
              "(2.75.1) a page older than the running monitor reloads by itself, once per version; not for a restart "
              "still to do, nor when in step (%s)" % r["auto"])
        check(r["badge"]["text"] == "v1.13.0" and not r["badge"]["stale"], "badge: one version when in step")
        check(r["badgeOld"]["text"] == "v1.8.0 running, v1.13.0 on disk" and r["badgeOld"]["stale"], "badge: both when not (%s)" % r["badgeOld"])
        a = r["asker"]
        check(a["whileOut"] is None and a["asked"] == 2,
              "(2.39.1) worldAsker: no second /api/world while one is out, so a stuck program cannot pile them up (%s)" % a)
        check(a["why"] == "TimeoutError" and a["again"], "(2.39.1) a request with no answer is given up (TimeoutError) and the next tick asks again (%s)" % a)
        check(a["answer"] == {"url": "/api/world", "cache": "no-store", "signal": True} and a["badWhy"] == "HTTP 500"
              and a["limit"] == 15000, "(2.39.1) the answer comes back; an error status is an error; the limit is 15 s (%s)" % a)

print("== (2.51.1) boot.js: a page whose script never starts loads again")
with open(os.path.join(ROOT, "world_monitor", "index.html"), "r", encoding="utf-8") as f:
    index_html = f.read()
with open(os.path.join(ROOT, "world_monitor", "boot.js"), "r", encoding="utf-8") as f:
    boot_js = f.read()
with open(os.path.join(ROOT, "world_monitor", "app.js"), "r", encoding="utf-8") as f:
    app_js = f.read()
boot_at, app_at = index_html.find('<script type="module" src="boot.js">'), index_html.find('<script type="module" src="app.js">')
check(0 <= boot_at < app_at, "index.html loads boot.js on its own, before app.js (its error listener is in place first)")
check("import " not in boot_js, "boot.js imports nothing, so it runs when a file of app.js's graph does not arrive")
check("window.wmStarted = true" in app_js and "new Event('wm-started')" in app_js, "app.js says when it has started")
if node:
    js = os.path.join(tempfile.mkdtemp(), "boot.mjs")
    page = "file:///" + os.path.join(ROOT, "world_monitor", "boot.js").replace("\\", "/")
    with open(js, "w", encoding="utf-8") as f:
        f.write("""
const b = await import(process.argv[2]);
console.log(JSON.stringify({ first: b.bootPlan(0), last: b.bootPlan(b.MAX_TRIES - 1), over: b.bootPlan(b.MAX_TRIES),
  start: b.START_MS, max: b.MAX_TRIES }));
""")
    res = subprocess.run([node, js, page], capture_output=True, text=True, timeout=30)
    if res.returncode:
        check(False, "boot.js runs in Node (no page): %s" % res.stderr[-400:])
    else:
        r = json.loads(res.stdout)
        check(r["first"]["reload"] and "1 of 4" in r["first"]["title"] and r["last"]["reload"],
              "the first tries load the page again (%s)" % r["first"])
        check(not r["over"]["reload"] and r["over"]["pill"] == "Page did not load" and "F5" in r["over"]["title"],
              "after %d tries it stops and says to press F5 (%s)" % (r["max"], r["over"]))
        check(r["start"] == 15000, "app.js has 15 s to start (%s)" % r["start"])

print()
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
