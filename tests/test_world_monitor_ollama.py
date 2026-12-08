"""World monitor's AI activity (world_monitor_ollama.py): Ollama's log read request by request (wait, prompt and reply
tokens, speeds, model loads, full re-reads, a second Ollama trying to start, warnings), the helpers' own log lines,
matching the two to say who asked, the totals, and the /api/ai/activity route. Cut-down copies of real log lines are
used; no Ollama, server or screen needed.

    python tests/test_world_monitor_ollama.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor as wm  # noqa: E402
import world_monitor_ollama as wo  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def local(y, mo, d, h, mi, s):
    return int(datetime(y, mo, d, h, mi, s).timestamp())


SERVER_LOG = """\
time=2026-12-01T23:04:44.100Z level=INFO source=server.go:1 msg="starting runner"
time=2026-12-01T23:04:46.000Z level=WARN source=sched.go:2 msg="unable to refresh free memory, using old values"
time=2026-12-01T23:04:52.653Z level=INFO source=llama_server.go:1467 msg="llama-server started in 7.78 seconds"
time=2026-12-01T23:04:52.653Z level=INFO source=images.go:431 msg="template selection" model=registry.ollama.ai/library/gemma4:12b selected=renderer_parser
time=2026-12-01T23:04:52.653Z level=INFO source=llama_server.go:1467 msg="llama-server started in 7.78 seconds"
slot   operator(): id  0 | task 0 | new prompt, n_ctx_slot = 32768, n_keep = 4, task.n_tokens = 3655
Error: listen tcp 127.0.0.1:11434: bind: Only one usage of each socket address (protocol/network address/port) is normally permitted.
slot print_timing: id  0 | task 0 | prompt eval time =    1490.78 ms /  3655 tokens (    0.41 ms per token,  2451.74 tokens per second)
slot print_timing: id  0 | task 0 |        eval time =     227.99 ms /    19 tokens (   12.67 ms per token,    78.95 tokens per second)
slot print_timing: id  0 | task 0 |       total time =    1718.77 ms /  3674 tokens
[GIN] 2026/12/01 - 23:04:54 | 200 |   12.18s |       127.0.0.1 | POST     "/api/chat"
[GIN] 2026/12/01 - 23:04:55 | 200 |       0s |       127.0.0.1 | GET      "/api/ps"
slot   operator(): id  0 | task 15 | new prompt, n_ctx_slot = 32768, n_keep = 4, task.n_tokens = 3642
slot   operator(): id  0 | task 15 | forcing full prompt re-processing due to lack of cache data (likely due to SWA)
slot print_timing: id  0 | task 15 | prompt eval time =    1200.00 ms /  3642 tokens (    0.33 ms per token,  3035.00 tokens per second)
slot print_timing: id  0 | task 15 |        eval time =     250.00 ms /    36 tokens (    6.94 ms per token,   144.00 tokens per second)
Error: listen tcp 127.0.0.1:11434: bind: Only one usage of each socket address (protocol/network address/port) is normally permitted.
[GIN] 2026/12/01 - 23:04:56 | 200 |    1.69s |       127.0.0.1 | POST     "/api/chat"
slot   operator(): id  0 | task 20 | new prompt, n_ctx_slot = 32768, n_keep = 4, task.n_tokens = 4000
slot print_timing: id  0 | task 20 | prompt eval time =     100.00 ms /   300 tokens (    0.33 ms per token,  3000.00 tokens per second)
slot print_timing: id  0 | task 20 |        eval time =    1000.00 ms /   100 tokens (   10.00 ms per token,   100.00 tokens per second)
[GIN] 2026/12/01 - 23:05:10 | 200 |  850ms |       127.0.0.1 | POST     "/api/chat"
[GIN] 2026/12/01 - 23:06:00 | 500 |  1m2.5s |       127.0.0.1 | POST     "/api/chat"
[GIN] 2026/12/01 - 23:06:01 | 200 |  12.3ms |       127.0.0.1 | POST     "/api/show"
"""

print("== durations and names")
check(wo.seconds_of("12.18s") == 12.18 and wo.seconds_of("850ms") == 0.85 and wo.seconds_of("0s") == 0, "s, ms, 0s")
check(wo.seconds_of("1m2.5s") == 62.5 and wo.seconds_of("38.2µs") == 0, "minutes and microseconds")
check(wo.short_model("registry.ollama.ai/library/gemma4:12b") == "gemma4:12b" and wo.short_model(None) == "", "model names")

print("== Ollama's log")
p = wo.parse_server_log(SERVER_LOG)
reqs = p["requests"]
check(len(reqs) == 4 and [r["path"] for r in reqs] == ["/api/chat"] * 4, "only the answers count (not /api/ps or /api/show)")
a, b, c, d = reqs
check(a["t"] == local(2026, 12, 1, 23, 4, 54) and a["seconds"] == 12.18 and a["status"] == 200, "when, how long, result")
check(a["load_s"] == 7.78 and a["model"] == "gemma4:12b", "the first one waited for the model to load (counted once)")
check(a["prompt"] == 3655 and a["read"] == 3655 and a["read_tps"] == 2452 and a["wrote"] == 19 and a["write_tps"] == 79.0,
      "prompt tokens, read speed, reply tokens, write speed")
check(b["reprocessed"] and not a["reprocessed"] and b["load_s"] is None and b["model"] == "gemma4:12b",
      "the second re-read the whole prompt, no load, same model")
check(c["prompt"] == 4000 and c["read"] == 300 and c["seconds"] == 0.85, "the third reused 3,700 of its 4,000 prompt tokens")
check(d["status"] == 500 and d["seconds"] == 62.5 and d["prompt"] is None, "an error answer with no timings")
check(len(p["dupes"]) == 2 and p["dupes"][0] is None and p["dupes"][1] == local(2026, 12, 1, 23, 4, 55),
      "a second Ollama trying to start, timed by the request line before it")
check(p["problems"] and p["problems"][0][1] == "WARN" and "free memory" in p["problems"][0][2], "Ollama's warnings")
check(wo.parse_server_log("")["requests"] == [], "an empty log")

print("== the helpers' logs")
end = local(2026, 12, 1, 23, 10, 0)
helpers = wo.parse_helper_log("23:04:54 ollama 12.2s, 4173 chars\n23:04:56 ready\n23:04:57 ollama 1.7s, 80 chars\n",
                              "squad chat", end)
check(helpers == [(local(2026, 12, 1, 23, 4, 54), "squad chat", 12.2), (local(2026, 12, 1, 23, 4, 57), "squad chat", 1.7)],
      "squad chat: 'ollama 12.2s, N chars'")
crowd = wo.parse_helper_log("23:05:10 ollama ls: 0.9s\n23:06:00 [bots chat] ollama reply: 62.0s\n23:06:30 squad chat is busy - waiting\n",
                            "town crowd lines", end)
check(crowd == [(local(2026, 12, 1, 23, 5, 10), "town crowd lines (ls)", 0.9), (local(2026, 12, 1, 23, 6, 0), "bot players", 62.0)],
      "crowd lines with their kind, and the bot players' lines in the same log")
late = wo.parse_helper_log("23:59:50 ollama 1.0s, 5 chars\n", "squad chat", local(2026, 12, 2, 0, 0, 30))
check(late[0][0] == local(2026, 12, 1, 23, 59, 50), "a line from just before midnight is yesterday's")
hood = wo.parse_hood("===== 23:04:56  bot players  |  model gemma4:12b  |  1.7s =====\n--- user ---\nhi\n", end)
check(hood == [(local(2026, 12, 1, 23, 4, 56), "bot players", 1.7)], "the AI hood log's headers")

print("== who asked")
wo.attribute(reqs, helpers + crowd)
check(a["who"] == "squad chat", "12.18 s ending 23:04:54: squad chat's 12.2 s")
check(b["who"] is None or b["who"] == "squad chat", "1.69 s at 23:04:56: squad chat's 1.7 s line (one second later)")
check(c["who"] == "town crowd lines (ls)" and d["who"] == "bot players", "the crowd line and the bot player")
r2 = wo.parse_server_log(SERVER_LOG)["requests"]
wo.attribute(r2, [(local(2026, 12, 1, 23, 4, 54), "squad chat", 12.2)])
check(r2[0]["who"] == "squad chat" and r2[1]["who"] is None, "each helper line is used once; the rest stay unknown")

print("== the totals")
s = wo.summarize(reqs, p["dupes"], p["problems"], 0)
check(s["count"] == 4 and s["max_s"] == 62.5 and s["errors"] == 1, "answers, slowest, errors")
check(s["loads"] == 1 and s["load_s"] == 7.8 and s["reprocessed"] == 1, "one model load, one full re-read")
check(s["read_tps"] is not None and s["write_tps"] is not None, "typical read and write speeds")
check(s["dupes"] == 1, "start attempts with a time inside the range")
check(s["sources"][0]["who"] == "bot players" and s["sources"][0]["busy"] == 62.5, "who kept it busiest comes first")
check(s["problems"][0]["n"] == 1 and s["problems"][0]["level"] == "WARN", "warnings, grouped")
later = wo.summarize(reqs, p["dupes"], p["problems"], local(2026, 12, 1, 23, 5, 0))
check(later["count"] == 2 and later["loads"] == 0 and later["dupes"] == 0, "a later start: only what came after")
check(wo.summarize([], [], [], 0)["median_s"] is None, "nothing at all")

print("== the files and the route")
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "logs"))
with open(os.path.join(tmp, "logs", "ollama.log"), "w", encoding="utf-8") as f:
    f.write(SERVER_LOG.replace("2026/12/01", time.strftime("%Y/%m/%d")))
with open(os.path.join(tmp, "logs", "squad-chat.log"), "w", encoding="utf-8") as f:
    f.write("23:04:54 ollama 12.2s, 4173 chars\n")
real = wo.log_candidates
wo.log_candidates = lambda kit: [os.path.join(kit, "logs", "ollama.log"), os.path.join(kit, "none.log")]
try:
    check(wo.pick_log(tmp) == os.path.join(tmp, "logs", "ollama.log"), "the launcher's own Ollama log")
    act = wo.Activity(tmp)
    rep = act.report(168)
    check(rep["log"].endswith("ollama.log") and rep["summary"]["count"] >= 0 and "requests" in rep, "a report")
    check(act.report(168)["log"] == rep["log"] and act.parsed is not None, "read again: parsed only when a file changed")
    mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
    mon.activity = act
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    with urllib.request.urlopen(base + "/api/ai/activity?hours=24", timeout=5) as res:
        body = json.loads(res.read())
    check(body["hours"] == 24 and "summary" in body, "/api/ai/activity answers")
    try:
        urllib.request.urlopen(base + "/api/ai/activity?hours=x", timeout=5)
        check(False, "bad hours")
    except urllib.error.HTTPError as e:
        check(e.code == 400, "bad hours: 400")
    with urllib.request.urlopen(base + "/activity.js", timeout=5) as res:
        check(res.status == 200, "the page's activity.js is served")
finally:
    wo.log_candidates = real

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
