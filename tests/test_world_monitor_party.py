"""World monitor's Party chat feed (world_monitor.py parse_feed / read_feed / feed_report, /api/party): the lines the
server's squad.lua writes to log/squad_chat_feed.log (squadChatLog), AI-written or built-in, and the player's own.
No server, database or screen needed.

    python tests/test_world_monitor_party.py
"""
import json
import os
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor as wm  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


TAB = "\t"


def row(*parts):
    return TAB.join(str(p) for p in parts) + "\n"


print("== the feed file")
text = (row(1000, "you", 4, "Naruto", "hi all") + row(1001, "ai", 4, "Chloe", "Hello! Ready when you are.")
        + row(1002, "call", 4, "Gubie", "Pulling >> Wild Sheep <<") + row(1003, "line", 5, "Kenny", "Evening, all.")
        + "broken line\n" + row("x", "ai", 4, "Bad", "time is not a number") + row(1004, "shout", 4, "Who", "unknown kind")
        + row(1005, "ai", 4, "Hayley", "A tab\tinside stays in the text"))
rows = wm.parse_feed(text)
check([r["kind"] for r in rows] == ["you", "ai", "call", "line", "ai"], "the four kinds; broken lines and unknown kinds skipped")
check(rows[0] == {"t": 1000, "kind": "you", "channel": 4, "name": "Naruto", "text": "hi all"}, "a line's fields")
check(rows[3]["channel"] == 5, "a linkshell line keeps its channel")
check(rows[4]["text"] == "A tab\tinside stays in the text", "only the first four tabs split the line")

print("== reading the files")
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "squad_chat_feed.log")
check(wm.read_feed(path) == [], "no feed yet: nothing, no error")
with open(path + ".1", "w", encoding="utf-8") as f:
    f.write(row(900, "ai", 4, "Chloe", "from the older file"))
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
both = wm.read_feed(path)
check(both[0]["text"] == "from the older file" and len(both) == 6, "the older file first, then the current one")
with open(path, "w", encoding="utf-8") as f:
    f.write("".join(row(2000 + i, "line", 4, "Mate", "line %d" % i) for i in range(200)))
tail = wm.read_feed(path, most=500)
check(tail and tail[-1]["text"] == "line 199" and all(r["name"] == "Mate" for r in tail[1:]),
      "a long file: only its end is read, the cut first line dropped")

print("== the report")
rep = wm.feed_report(rows, now=1005 + 10, limit=3, since_s=60)
check([l["t"] for l in rep["lines"]] == [1005, 1003, 1002], "newest first, at most the limit")
check(rep["counts"] == {"ai": 2, "line": 1, "call": 1, "you": 1} and rep["total"] == 5, "counts of each kind in the last hour")
check(wm.feed_report(rows, now=10_000, since_s=60)["counts"]["ai"] == 0, "old lines are not counted as recent")

print("== the route")
mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.paths["feed"] = os.path.join(tmp, "feed.log")
with open(mon.paths["feed"], "w", encoding="utf-8") as f:
    f.write(text)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/party", timeout=5) as res:
    body = json.loads(res.read())
check(body["exists"] and body["lines"][0]["name"] == "Hayley" and body["total"] == 5, "/api/party: newest line first")
with urllib.request.urlopen(base + "/party.js", timeout=5) as res:
    check(res.status == 200, "the page's party.js is served")
with urllib.request.urlopen(base + "/", timeout=5) as res:
    check(b'id="party-feed"' in res.read(), "the page has the Party chat feed")
check(wm.server_paths({"server_dir": tmp})["feed"].endswith(os.path.join("log", "squad_chat_feed.log")),
      "the feed is the server's log/squad_chat_feed.log")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
