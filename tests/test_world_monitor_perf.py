"""World monitor performance numbers (world_monitor_perf.py): the readings file, CPU by bots online, the estimated
limit, the time line, the sampler with a stand-in process, and the /api/perf route. No server or database needed;
when xi_map happens to be running, its real CPU and memory are read too.

    python tests/test_world_monitor_perf.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor as wm  # noqa: E402
import world_monitor_perf as perf  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


print("== the readings file")
lines = ["time,bots,cpu,mem,warn,warmup\n", "1000,120,55.5,2900,0,0\n", "broken\n", "1005,130,x,2900,0,0\n",
         "1010,140,60.0,2901,2,1\n"]
s = perf.parse_lines(lines)
check(len(s) == 2, "the header and broken lines are skipped")
check(s[0] == {"t": 1000, "bots": 120, "cpu": 55.5, "mem": 2900, "warn": 0, "warmup": False}, "one reading")
check(s[1]["warmup"] is True and s[1]["warn"] == 2, "warm-up flag and warnings")
check(perf.parse_lines([perf.format_line(s[1])]) == [s[1]], "a written line reads back the same")

print("== CPU by bots online")
samples = []
t = 0
for bots in range(0, 800, 10):              # 50% plus 4% per 100 bots, a little noise
    for k in range(12):
        t += 5
        samples.append({"t": t, "bots": bots, "cpu": 50 + bots * 0.04 + (k % 3 - 1), "mem": 2900, "warn": 0, "warmup": False})
samples.append({"t": t + 5, "bots": 10, "cpu": 300.0, "mem": 2900, "warn": 0, "warmup": True})   # loading the world
samples.append({"t": t + 10, "bots": 790, "cpu": 90.0, "mem": 2950, "warn": 3, "warmup": False})
rows = perf.buckets(samples)
check(len(rows) == 16 and rows[0]["from"] == 0 and rows[-1]["to"] == 799, "16 bars of 50 bots")
check(rows[0]["max"] < 100, "a warm-up reading is left out")
check(abs(rows[0]["avg"] - 50.8) < 0.6 and abs(rows[-1]["avg"] - 80.2) < 1, "averages follow the load")
check(rows[-1]["warn"] == 3 and rows[0]["warn"] == 0, "warnings are counted per bar")
check(rows[0]["p90"] <= rows[0]["max"] and rows[0]["n"] == 60, "90% mark and the number of readings")

print("== the estimated limit")
lim = perf.estimate_limit(rows)
check(lim is not None and 1100 <= lim["bots"] <= 1150, "95% average CPU near 1,125 bots (50% + 4% per 100)")
check(abs(lim["per100"] - 4) < 0.3 and lim["highest_seen"] == 800, "4% per 100 bots, seen up to 800")
check(perf.estimate_limit(rows[:3]) is None, "too few bars: no estimate")
flat = [dict(r, avg=60) for r in rows]
check(perf.estimate_limit(flat) is None, "CPU not rising with bots: no estimate")
check(perf.estimate_limit([dict(r, n=3) for r in rows]) is None, "bars with few readings do not count")

print("== the time line")
tl = perf.timeline(samples, since=0, points=50)
check(0 < len(tl) <= 51, "averaged down to about 50 points")
check(tl[0]["t"] < tl[-1]["t"] and all(a["t"] < b["t"] for a, b in zip(tl, tl[1:])), "in time order")
check(sum(p["warn"] for p in tl) == 3, "warnings are kept when averaging")
check(perf.timeline(samples, since=10 ** 9) == [], "nothing in the range: empty")

print("== the sampler (stand-in process)")
tmp = tempfile.mkdtemp()
csv_path = os.path.join(tmp, "logs", "perf.csv")
log_path = os.path.join(tmp, "map-server.log")
with open(log_path, "w") as f:
    f.write("old line\n")
clock = {"cpu": 100.0}
orig_pid, orig_times, orig_time = perf.find_map_pid, perf.process_times, perf.time.time
now = {"t": 10000.0}
perf.find_map_pid = lambda: 4242
perf.process_times = lambda pid: (clock["cpu"], 2900.0)
perf.time.time = lambda: now["t"]
try:
    sampler = perf.PerfSampler(csv_path, log_path, lambda: 321)
    check(sampler.step() is None, "the first look only sets the starting point")
    now["t"] += 5
    clock["cpu"] += 3.5                       # 3.5 s of CPU in 5 s = 70% of one core
    with open(log_path, "a") as f:
        f.write("12 outgoing datagrams dropped this tick\n3 sends pushed back by the OS this tick\n")
    r = sampler.step()
    check(r is not None and abs(r["cpu"] - 70) < 0.01, "CPU as a share of one core")
    check(r["bots"] == 321 and r["mem"] == 2900 and r["warn"] == 2, "bots, memory and new overload warnings")
    check(r["warmup"] is True, "just started: warm-up")
    now["t"] += perf.WARMUP_S
    clock["cpu"] += perf.WARMUP_S * 0.6
    r = sampler.step()
    check(r["warmup"] is False and r["warn"] == 0 and abs(r["cpu"] - 60) < 0.01, "after warm-up, no new warnings")
    with open(csv_path, encoding="utf-8") as f:
        check(len(perf.parse_lines(f)) == 2, "each reading is written to the file")
    rep = sampler.report(hours=2)
    check(rep["now"]["pid"] == 4242 and rep["samples"] == 2 and rep["warnings"] == 2, "the report")
    perf.find_map_pid = lambda: None
    check(sampler.step() is None and sampler.report()["now"] is None, "map server gone: nothing recorded, no 'now'")
    again = perf.PerfSampler(csv_path, log_path, lambda: 0)
    check(len(again.samples) == 2, "a new start reads the readings back")
finally:
    perf.find_map_pid, perf.process_times, perf.time.time = orig_pid, orig_times, orig_time

print("== every server program and the database (2026-12-03)")
check(perf.match_programs([("explorer.exe", 1), ("xi_map.exe", 50), ("mariadbd.exe", 60), ("xi_connect.exe", 70)])
      == {"xi_map": 50, "db": 60, "xi_connect": 70}, "the programs found in this PC's process list")
check(perf.match_programs(None) == {}, "no process list: nothing")
two_dbs = [("mysqld.exe", 8488), ("xi_map.exe", 50), ("mariadbd.exe", 1004)]
check(perf.match_programs(two_dbs)["db"] == 1004, "two databases, no port known: mariadbd before mysqld")
check(perf.match_programs(two_dbs, db_pid=8488)["db"] == 8488 and perf.match_programs(two_dbs, db_pid=999)["db"] == 1004,
      "the process on the game's database port wins; a gone one is ignored")
netstat = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:3306           0.0.0.0:0              LISTENING       8148
  TCP    0.0.0.0:3306           0.0.0.0:0              LISTENING       8488
  TCP    127.0.0.1:3307         0.0.0.0:0              LISTENING       1004
  TCP    127.0.0.1:3307         127.0.0.1:50000        ESTABLISHED     1004
  TCP    127.0.0.1:50000        127.0.0.1:3307         ESTABLISHED     12868
"""
check(perf.parse_netstat_listening(netstat, 3307) == 1004 and perf.parse_netstat_listening(netstat, 3306) == 8148
      and perf.parse_netstat_listening(netstat, 5432) is None, "netstat: the process listening on a port (not a connection to it)")
procs = [("xi_map.exe", 50), ("xi_world.exe", 51), ("mariadbd.exe", 60)]
cpu_of = {50: 100.0, 51: 10.0}
orig_times, orig_started = perf.process_times, perf.process_started
perf.process_times = lambda pid: (cpu_of[pid], 2000.0 if pid == 50 else 120.0) if pid in cpu_of else None
perf.process_started = lambda pid: 9000.0
try:
    asked = []
    ps = perf.PerfSampler(os.path.join(tmp, "p.csv"), os.path.join(tmp, "none.log"), lambda: 0, list_procs=lambda: procs,
                          db_port=3307, find_listener=lambda port: asked.append(port) or 60)
    ps.sample_programs(now=10000.0)
    cpu_of[50] += 2.5                          # 2.5 s of CPU in 5 s = 50% of one core
    cpu_of[51] += 0.1
    ps.sample_programs(now=10005.0)
    rows = {r["key"]: r for r in ps.programs_report(now=10005.0)}
    check([r["key"] for r in ps.programs_report(now=10005.0)] == ["xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map", "db"],
          "the table lists every program, in order")
    check(rows["xi_map"]["running"] and rows["xi_map"]["cpu"] == 50.0 and rows["xi_map"]["mem"] == 2000 and rows["xi_map"]["up"] == 1005,
          "a running program: CPU since the last reading, memory, how long it has run")
    check(rows["xi_world"]["cpu"] == 2.0 and rows["xi_map"]["spark"] == [50.0], "each program's own CPU, and its short history")
    check(not rows["xi_connect"]["running"] and rows["xi_connect"]["cpu"] is None, "a program that is not running")
    check(rows["db"]["running"] and not rows["db"]["readable"], "a program Windows will not give the numbers of (a service)")
    check(asked == [3307], "the database port's listener is looked up once, and again only when it is gone")
    procs.remove(("xi_world.exe", 51))
    ps.sample_programs(now=10010.0)
    check(not {r["key"]: r for r in ps.programs_report()}["xi_world"]["running"], "a program that stopped is dropped")
    check("programs" in ps.report() and len(ps.report()["programs"]) == 6, "the report carries the table")
finally:
    perf.process_times, perf.process_started = orig_times, orig_started

print("== this PC's process list (2.10.5)")
t0 = time.time()
procs = perf.list_processes()
took = time.time() - t0
me = os.path.basename(sys.executable).lower()
check(procs is not None and (me, os.getpid()) in procs, "this test's own process is in the list, its name in lower case")
check(took < 0.5, "read in under half a second (tasklist took 0.6 to 2 s); took %.3f s" % took)
if perf.IS_WINDOWS:
    snap = perf._toolhelp_processes()
    check(snap is not None and (me, os.getpid()) in snap, "on Windows from a Toolhelp snapshot")
    orig_toolhelp = perf._toolhelp_processes
    perf._toolhelp_processes = lambda: None
    try:
        slow = perf.list_processes()
        check(slow is not None and (me, os.getpid()) in slow, "no snapshot: tasklist still gives the list")
    finally:
        perf._toolhelp_processes = orig_toolhelp

print("== the real map server (only when it is running)")
pid = perf.find_map_pid()
if pid:
    times = perf.process_times(pid)
    check(times is not None and times[0] > 0 and times[1] > 100, "xi_map's CPU seconds and memory can be read")
else:
    print("   (xi_map is not running: skipped)")

print("== /api/perf")


class FakeDb:
    def roster(self):
        return []

    def zones(self):
        return {}

    def bots_online(self):
        return 7


mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "api.csv"), atlas_dir=tempfile.mkdtemp(prefix="xifo-wm-atlas-"))
mon.db = FakeDb()
mon.perf.samples.extend(samples)
check(mon.bots_online() == 7, "no live file: bots online from the database")
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/perf?hours=6", timeout=5) as res:
    d = json.loads(res.read())
check(len(d["buckets"]) == 16 and d["limit"]["bots"] > 1000 and d["hours"] == 6, "buckets and the limit")
try:
    urllib.request.urlopen(base + "/api/perf?hours=x", timeout=5)
    check(False, "bad hours: 400")
except urllib.error.HTTPError as e:
    check(e.code == 400, "bad hours: 400")
with urllib.request.urlopen(base + "/perf.js", timeout=5) as res:
    check(b"refreshPerf" in res.read(), "the page's performance script is served")
httpd.shutdown()

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
