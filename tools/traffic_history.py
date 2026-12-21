"""Keeps the World monitor repo's GitHub traffic for longer than GitHub does (14 days), with the download counts of the
zips attached to its releases (tools/make_release.py, 2.81.0: each Update now from 2.81.0 on downloads one).

    python tools/traffic_history.py               ask GitHub now, add it to the history, print a summary
    python tools/traffic_history.py --show        only print the summary from the history
    python tools/traffic_history.py --schedule    ask every day (Windows Task Scheduler, at noon or at the next start)
    python tools/traffic_history.py --unschedule  stop asking every day

The history is a JSON file beside this repo, not in it: <workspace>/monitor-stats/traffic.json (--out to put it
elsewhere), with a log of each run in traffic.log. Needs push access to the repo: the token comes from Git Credential
Manager and is never printed. It must run at least once in 14 days, or the days in between are lost.

What the figures mean: clones and views are per day as GitHub counts them (bots and the maintainer's own clones
included; "unique" is per day, so a sum over days counts a person once per day). Downloads are how many times each
release's zip was fetched, which from 2.81.0 is about how many copies updated to that version (a kit download that
already holds the monitor is not counted).
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
REPO = "kenny-wong/xifo-world-monitor"
API = "https://api.github.com"
DEFAULT_OUT = os.path.join(os.path.dirname(ROOT_DIR), "monitor-stats")
TASK = "XIFO World monitor traffic"
WINDOW_DAYS = 14


def empty():
    return {"repo": REPO, "days": {}, "referrers": {}, "paths": {}, "downloads": {}, "repo_stats": {}, "fetched": []}


def merge(history, today, clones, views, referrers, paths, releases, repo):
    """Adds one fetch (GitHub's JSON answers) to the history; returns it. A day GitHub still lists replaces what was
    kept for it (a newer count of the same day is the fuller one); days it no longer lists stay as they were.
    Referrers, paths, downloads and stars are kept as one snapshot per fetch day (the last fetch of a day wins)."""
    days = history.setdefault("days", {})
    for kind, rows in (("clones", (clones or {}).get("clones")), ("views", (views or {}).get("views"))):
        for row in rows or []:
            day = (row.get("timestamp") or "")[:10]
            if day:
                d = days.setdefault(day, {})
                d[kind], d[kind[:-1] + "_uniques"] = row.get("count", 0), row.get("uniques", 0)
    history["days"] = dict(sorted(days.items()))
    if referrers is not None:
        history.setdefault("referrers", {})[today] = referrers
    if paths is not None:
        history.setdefault("paths", {})[today] = [{k: p.get(k) for k in ("path", "count", "uniques")} for p in paths]
    if releases is not None:
        history.setdefault("downloads", {})[today] = {
            r["tag_name"]: {a["name"]: a.get("download_count", 0) for a in r.get("assets") or []}
            for r in releases if r.get("assets")}
    if repo is not None:
        history.setdefault("repo_stats", {})[today] = {k: repo.get(k, 0) for k in
                                                       ("stargazers_count", "forks_count", "subscribers_count")}
    fetched = history.setdefault("fetched", [])
    if today not in fetched:
        fetched.append(today)
    return history


def latest(snapshots):
    """The newest snapshot of a {day: value} dict, or None."""
    return snapshots[max(snapshots)] if snapshots else None


def summary(history, today):
    """The history in words (a list of lines)."""
    days = history.get("days") or {}
    lines = ["World monitor traffic (%s), kept since %s" % (history.get("repo", REPO), min(days) if days else "-")]
    fetched = history.get("fetched") or []
    if fetched:
        gap = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(max(fetched))).days
        lines.append("last asked GitHub: %s%s" % (max(fetched), "  ** more than %d days ago: days are being lost **"
                                                  % WINDOW_DAYS if gap > WINDOW_DAYS else ""))

    def total(keys, since=None):
        rows = [v for d, v in days.items() if since is None or d >= since]
        return tuple(sum(r.get(k, 0) for r in rows) for k in keys)

    since30 = (datetime.date.fromisoformat(today) - datetime.timedelta(days=30)).isoformat()
    for label, since in (("last 30 days", since30), ("all kept", None)):
        c, cu, v, vu = total(("clones", "clone_uniques", "views", "view_uniques"), since)
        lines.append("%-13s clones %d (unique per day %d), views %d (unique per day %d)" % (label + ":", c, cu, v, vu))
    lines.append("by day (clones / unique, views / unique):")
    for day in sorted(days)[-14:]:
        d = days[day]
        lines.append("  %s  %4d / %-4d %4d / %d" % (day, d.get("clones", 0), d.get("clone_uniques", 0),
                                                   d.get("views", 0), d.get("view_uniques", 0)))
    downloads = latest(history.get("downloads") or {})
    if downloads:
        lines.append("update downloads (each release's zip, 2.81.0 on):")
        for tag in sorted(downloads, key=lambda t: [int(n) for n in t.lstrip("v").split(".") if n.isdigit()], reverse=True):
            lines.append("  %-9s %d" % (tag, sum(downloads[tag].values())))
        lines.append("  total     %d" % sum(sum(a.values()) for a in downloads.values()))
    else:
        lines.append("update downloads: none yet (the first counted release is the one after 2.81.0 is installed)")
    refs = latest(history.get("referrers") or {})
    if refs:
        lines.append("referrers (GitHub's last 14 days): " + ", ".join("%s %d" % (r.get("referrer"), r.get("uniques", 0))
                                                                     for r in refs))
    stats = latest(history.get("repo_stats") or {})
    if stats:
        lines.append("stars %d, forks %d, watchers %d" % (stats["stargazers_count"], stats["forks_count"],
                                                         stats["subscribers_count"]))
    return lines


def token():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import make_release
    return make_release.token()


def get(path, key):
    req = urllib.request.Request(API + path, headers={"Authorization": "Bearer %s" % key, "User-Agent": "xifo-world-monitor-traffic",
                                                      "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.loads(res.read())


def fetch_all():
    """GitHub's answers for merge(), keyword by keyword."""
    key = token()
    base = "/repos/%s" % REPO
    releases, page = [], 1
    while True:
        batch = get("%s/releases?per_page=100&page=%d" % (base, page), key)
        releases += batch
        if len(batch) < 100:
            break
        page += 1
    return {"clones": get(base + "/traffic/clones", key), "views": get(base + "/traffic/views", key),
            "referrers": get(base + "/traffic/popular/referrers", key), "paths": get(base + "/traffic/popular/paths", key),
            "releases": releases, "repo": get(base, key)}


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return empty()


def save(path, history):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=1)
    os.replace(tmp, path)


def log(out, text):
    try:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "traffic.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), text))
    except OSError:
        pass


def schedule(out, remove=False):
    """Windows only: a daily task (noon, or at the next start when the PC was off) running this with pythonw."""
    if remove:
        cmd = "Unregister-ScheduledTask -TaskName '%s' -Confirm:$false" % TASK
    else:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        exe = pyw if os.path.isfile(pyw) else sys.executable
        args = '"%s" --quiet --out "%s"' % (os.path.abspath(__file__), out)
        cmd = ("$a = New-ScheduledTaskAction -Execute '%s' -Argument '%s' -WorkingDirectory '%s'; "
               "$t = New-ScheduledTaskTrigger -Daily -At 12:00; "
               "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; "
               "Register-ScheduledTask -TaskName '%s' -Action $a -Trigger $t -Settings $s "
               "-Description 'Keeps the GitHub traffic of xifo-world-monitor (tools/traffic_history.py)' -Force | Out-Null"
               % (exe, args.replace("'", "''"), ROOT_DIR, TASK))
    res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("Task Scheduler: %s" % (res.stderr.strip() or res.stdout.strip()))
    print("the daily task '%s' is %s" % (TASK, "removed" if remove else "set (noon, or at the next start)"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--show", action="store_true", help="only print the summary")
    ap.add_argument("--quiet", action="store_true", help="print nothing (for the daily task)")
    ap.add_argument("--schedule", action="store_true")
    ap.add_argument("--unschedule", action="store_true")
    ap.add_argument("--out", default=DEFAULT_OUT, help="folder of traffic.json (default %(default)s)")
    args = ap.parse_args(argv)
    if args.schedule or args.unschedule:
        schedule(os.path.abspath(args.out), remove=args.unschedule)
        return 0
    path = os.path.join(args.out, "traffic.json")
    today = datetime.date.today().isoformat()
    history = load(path)
    if not args.show:
        try:
            got = fetch_all()
        except (urllib.error.URLError, OSError, ValueError, SystemExit) as e:
            log(args.out, "failed: %s" % e)
            if args.quiet:
                return 1
            raise SystemExit("GitHub did not answer: %s" % e)
        merge(history, today, **got)
        save(path, history)
        log(args.out, "ok: %d days kept" % len(history["days"]))
    if not args.quiet:
        print("\n".join(summary(history, today)))
        print("(%s)" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
