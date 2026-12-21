"""World monitor 2.81.0: tools/traffic_history.py keeps GitHub's 14 days of traffic and the release zips' download
counts: days merged (a newer count of a day replaces the older one, days GitHub no longer lists stay), snapshots per
fetch day, the summary (totals, downloads per version, a warning when days were lost), the history file written whole.

    python tests/test_traffic_history.py

No network: GitHub's answers are written here.
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import traffic_history as th  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def day(d, count, uniques):
    return {"timestamp": "%sT00:00:00Z" % d, "count": count, "uniques": uniques}


def release(tag, downloads):
    return {"tag_name": tag, "assets": [{"name": "xifo-world-monitor-%s.zip" % tag[1:], "download_count": downloads}]}


REPO = {"stargazers_count": 1, "forks_count": 0, "subscribers_count": 0, "name": "ignored"}

print("== merging fetches")
h = th.empty()
th.merge(h, "2026-12-10", clones={"clones": [day("2026-12-09", 5, 3), day("2026-12-10", 1, 1)]},
         views={"views": [day("2026-12-10", 4, 2)]}, referrers=[{"referrer": "xiforever.com", "count": 3, "uniques": 3}],
         paths=[{"path": "/kenny-wong/xifo-world-monitor", "title": "t", "count": 4, "uniques": 2}],
         releases=[release("v2.81.0", 2), {"tag_name": "v2.80.3", "assets": []}], repo=REPO)
check(h["days"]["2026-12-09"] == {"clones": 5, "clone_uniques": 3}, "a day's clones")
check(h["days"]["2026-12-10"] == {"clones": 1, "clone_uniques": 1, "views": 4, "view_uniques": 2}, "clones and views of one day")
check(h["downloads"] == {"2026-12-10": {"v2.81.0": {"xifo-world-monitor-2.81.0.zip": 2}}}, "downloads: releases with a zip only")
check(h["paths"]["2026-12-10"] == [{"path": "/kenny-wong/xifo-world-monitor", "count": 4, "uniques": 2}], "paths without titles")
check(h["repo_stats"]["2026-12-10"] == {"stargazers_count": 1, "forks_count": 0, "subscribers_count": 0}, "stars, forks, watchers")
th.merge(h, "2026-12-25", clones={"clones": [day("2026-12-10", 7, 4), day("2026-12-24", 2, 2)]}, views={"views": []},
         referrers=[], paths=[], releases=[release("v2.82.0", 1), release("v2.81.0", 9)], repo=REPO)
check(h["days"]["2026-12-09"]["clones"] == 5, "a day GitHub no longer lists is kept")
check(h["days"]["2026-12-10"]["clones"] == 7 and h["days"]["2026-12-10"]["views"] == 4,
      "a day listed again: the newer count replaces it, the other kind stays")
check(list(h["days"]) == sorted(h["days"]), "days in order")
check(sorted(h["downloads"]) == ["2026-12-10", "2026-12-25"] and h["fetched"] == ["2026-12-10", "2026-12-25"],
      "one snapshot per fetch day")
th.merge(h, "2026-12-25", clones=None, views=None, referrers=None, paths=None, releases=[release("v2.82.0", 3)], repo=None)
check(h["downloads"]["2026-12-25"] == {"v2.82.0": {"xifo-world-monitor-2.82.0.zip": 3}} and h["fetched"].count("2026-12-25") == 1,
      "a second fetch the same day replaces that day's snapshot")

print("== the summary")
th.merge(h, "2026-12-25", clones={}, views={}, referrers=[], paths=[], releases=[release("v2.82.0", 3), release("v2.81.0", 9)], repo=REPO)
text = "\n".join(th.summary(h, "2026-12-26"))
check("kept since 2026-12-09" in text and "last asked GitHub: 2026-12-25" in text and "days are being lost" not in text,
      "since when, last fetch")
check("all kept:     clones 14" in text, "all kept clones summed (%s)" % text)
check(text.index("v2.82.0") < text.index("v2.81.0") and "total     12" in text, "downloads per version, newest first, total")
check("days are being lost" in "\n".join(th.summary(h, "2027-01-20")), "no fetch for more than 14 days: said")
check("none yet" in "\n".join(th.summary(th.empty(), "2026-12-26")), "no history: no downloads yet")

print("== the history file")
tmp = tempfile.mkdtemp(prefix="xifo-traffic-")
try:
    path = os.path.join(tmp, "stats", "traffic.json")
    check(th.load(path) == th.empty(), "no file: an empty history")
    th.save(path, h)
    check(th.load(path) == h and not os.path.exists(path + ".new"), "written whole and read back")
    th.log(os.path.join(tmp, "stats"), "ok")
    check(os.path.isfile(os.path.join(tmp, "stats", "traffic.log")), "a log line per run")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
check(os.path.dirname(th.DEFAULT_OUT) == os.path.dirname(ROOT), "the history is kept beside the repo, not in it")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
