"""World monitor 2.6.0: updates from GitHub releases (world_monitor_update.py) against a stand-in GitHub: versions,
the daily check and its cache, a failed check, updating a copy (backup, files in place, the version checked, unsafe
zips refused, a git checkout never updated), the routes (/api/update; only the page may check or update; a finished
update restarts the monitor), the page's notices (monitor-state.js updateNotice / addonNotice, Node), the server
add-on's state for the page (world_monitor.install_addon, Monitor.addon_state) and the release notes
(tools/make_release.py).

    python tests/test_world_monitor_update.py

No network: GitHub is a stand-in.
"""
import io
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
import zipfile
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_release  # noqa: E402
import world_monitor as wm  # noqa: E402
import world_monitor_update as up  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def make_zip(files, top="kenny-wong-xifo-world-monitor-abc1234"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("%s/" % top, b"")
        for rel, data in files.items():
            z.writestr("%s/%s" % (top, rel) if top else rel, data)
    return buf.getvalue()


NEW = {"world_monitor.py": b'VERSION = "9.9.0"\nprint("new")\n', "world_monitor/app.js": b"// new page\n",
       "server-addon/world_status.lua": b"-- new\n"}
RELEASE = {"tag_name": "v9.9.0", "name": "World monitor 9.9.0", "body": "- the NM log says more\n- smaller fixes",
           "html_url": "https://github.com/kenny-wong/xifo-world-monitor/releases/tag/v9.9.0",
           "zipball_url": "https://api.github.com/repos/kenny-wong/xifo-world-monitor/zipball/v9.9.0",
           "draft": False, "prerelease": False, "published_at": "2026-12-04T10:00:00Z"}


class Stand:
    """A stand-in GitHub: answers by URL, counts the calls."""

    def __init__(self, release=RELEASE, zipdata=None):
        self.release, self.zip, self.calls, self.fail = release, zipdata if zipdata is not None else make_zip(NEW), [], None

    def __call__(self, url):
        self.calls.append(url)
        if self.fail:
            raise OSError(self.fail)
        if url.endswith("/releases/latest"):
            return json.dumps(self.release).encode("utf-8")
        if url == self.release["zipball_url"] or url in [a["browser_download_url"] for a in self.release.get("assets", [])]:
            self.zips = getattr(self, "zips", []) + [url]
            return self.zip
        raise OSError("404 %s" % url)


tmp = tempfile.mkdtemp(prefix="xifo-wm-update-")
try:
    print("== versions")
    check(up.parse_version("v2.6.0") == (2, 6, 0) and up.parse_version("2.10.1") == (2, 10, 1), "v2.6.0, 2.10.1")
    check(up.parse_version("latest") is None and up.parse_version("2.6") is None, "not a version: None")
    check(up.is_newer("2.10.0", "2.9.9") and not up.is_newer("2.6.0", "2.6.0") and not up.is_newer("2.5.9", "2.6.0"),
          "newer by number, not by text")
    check(up.release_info(RELEASE)["version"] == "9.9.0", "a release: its version")
    check(up.release_info(dict(RELEASE, prerelease=True)) is None and up.release_info(dict(RELEASE, draft=True)) is None
          and up.release_info(dict(RELEASE, tag_name="nightly")) is None, "pre-releases, drafts and other tags: none")
    # (2.81.0) the release's attached zip first (GitHub counts its downloads), the source zip for older releases
    ASSET = "https://github.com/kenny-wong/xifo-world-monitor/releases/download/v9.9.0/xifo-world-monitor-9.9.0.zip"
    with_asset = dict(RELEASE, assets=[{"name": "notes.txt", "browser_download_url": "https://github.com/x/notes.txt"},
                                       {"name": "xifo-world-monitor-9.9.0.zip", "browser_download_url": ASSET}])
    check(up.release_info(with_asset)["zip"] == ASSET, "a release with its zip attached: that file")
    check(up.release_info(RELEASE)["zip"] == RELEASE["zipball_url"], "no zip attached: the source zip")
    check(up.release_info(dict(RELEASE, assets=[{"name": "xifo-world-monitor-9.8.0.zip", "browser_download_url": ASSET}]))["zip"]
          == RELEASE["zipball_url"], "another version's zip is not taken")
    check(up.asset_name("9.9.0") == make_release.asset_name("9.9.0"), "the updater and the release tool name the zip alike")
    check("release-assets.githubusercontent.com" in up.ALLOWED_HOSTS, "the host github.com sends release files to is allowed")
    try:
        up.fetch("http://example.com/x.zip", "1.0.0")
        check(False, "only GitHub")
    except ValueError:
        check(True, "fetch: only GitHub's addresses")

    print("== the check and its cache")
    copy = os.path.join(tmp, "monitor")
    os.makedirs(os.path.join(copy, "world_monitor"))
    with open(os.path.join(copy, "world_monitor.py"), "w") as f:
        f.write('VERSION = "2.6.0"\n')
    with open(os.path.join(copy, "world_monitor", "app.js"), "w") as f:
        f.write("// old page\n")
    with open(os.path.join(copy, "my_notes.txt"), "w") as f:
        f.write("not part of the monitor\n")
    clock = {"t": 1000000.0}
    gh = Stand()
    u = up.Updater("2.6.0", here=copy, cache_path=os.path.join(tmp, "cache.json"), fetcher=gh, now=lambda: clock["t"],
                   backup_root=os.path.join(tmp, "backups"))
    st = u.status(refresh=False)
    check(not st["available"] and st["latest"] is None and st["checked"] is None, "before any check: nothing known")
    st = u.check()
    check(st["available"] and st["latest"]["version"] == "9.9.0" and st["can_update"] and st["why_not"] is None,
          "after the check: 9.9.0 available, can update (%s)" % st)
    check(gh.calls == ["https://api.github.com/repos/kenny-wong/xifo-world-monitor/releases/latest"], "one request")
    u2 = up.Updater("2.6.0", here=copy, cache_path=os.path.join(tmp, "cache.json"), fetcher=gh, now=lambda: clock["t"] + 3600)
    check(u2.status(refresh=True)["available"] and len(gh.calls) == 1 and not u2.checking,
          "a fresh copy reads the kept answer and does not ask again within an hour")
    u2.now = lambda: clock["t"] + 3601
    u2.status(refresh=True)
    until = time.time() + 5
    while (u2.checking or len(gh.calls) < 2) and time.time() < until:
        time.sleep(0.02)
    check(len(gh.calls) == 2 and not u2.checking, "(2.94.1) after an hour it asks again by itself")
    gh.fail = "no network"
    clock["t"] += 2 * 24 * 3600
    st = u.check()
    check(st["error"] == "no network" and st["latest"]["version"] == "9.9.0", "a failed check keeps the last answer and says why")
    check(u.status(refresh=False)["checked"] == clock["t"], "  and counts as a check (tried again after an hour)")
    gh.fail = None

    print("== updating a copy")
    u.check()
    res = u.apply()
    check(res["ok"] and res["version"] == "9.9.0" and res["files"] == 3, "updated (%s)" % res)
    with open(os.path.join(copy, "world_monitor.py"), "rb") as f:
        check(f.read() == NEW["world_monitor.py"], "the new world_monitor.py in place")
    check(os.path.isfile(os.path.join(copy, "server-addon", "world_status.lua")), "a new folder made")
    check(os.path.isfile(os.path.join(copy, "my_notes.txt")), "a file the release does not have is left alone")
    check(not any(n.endswith(".new") for _, _, ns in os.walk(copy) for n in ns), "no .new files left")
    backup = os.path.join(tmp, "backups", "backup-2.6.0")
    with open(os.path.join(backup, "world_monitor", "app.js")) as f:
        check(f.read() == "// old page\n", "the replaced files kept in backup-<old version>")
    u3 = up.Updater("9.9.0", here=copy, cache_path=os.path.join(tmp, "cache.json"), fetcher=gh, now=lambda: clock["t"])
    check(not u3.status(refresh=False)["available"] and not u3.apply()["ok"], "the same version: nothing to update")

    print("== (2.81.0) updating from the attached zip")
    acopy = os.path.join(tmp, "asset-copy")
    os.makedirs(acopy)
    with open(os.path.join(acopy, "world_monitor.py"), "w") as f:
        f.write('VERSION = "2.6.0"\n')
    ga = Stand(release=with_asset)
    ua = up.Updater("2.6.0", here=acopy, cache_path=os.path.join(acopy, "c.json"), fetcher=ga,
                    backup_root=os.path.join(acopy, "b"), tryer=lambda files: None)
    ua.check()
    r = ua.apply()
    check(r["ok"] and ga.zips == [ASSET], "downloaded the attached zip, not the source zip (%s)" % r)
    files = up.zip_members(make_release.archive("HEAD"))
    check(up.parse_version(up.version_in(files)) and "world_monitor_update.py" in files and "tools/make_release.py" in files,
          "the release tool's zip (git archive) reads like GitHub's source zip: one top folder, a version")

    print("== downloads that are refused")
    for label, data in (("another version inside", make_zip({"world_monitor.py": b'VERSION = "9.8.0"\n'})),
                        ("a path out of the folder", make_zip({"../evil.py": b"x", "world_monitor.py": b'VERSION = "9.9.0"\n'})),
                        ("not a zip", b"<html>rate limited</html>")):
        bad = os.path.join(tmp, "bad-%d" % len(label))
        os.makedirs(bad)
        with open(os.path.join(bad, "world_monitor.py"), "w") as f:
            f.write('VERSION = "2.6.0"\n')
        ub = up.Updater("2.6.0", here=bad, cache_path=os.path.join(bad, "c.json"), fetcher=Stand(zipdata=data),
                        backup_root=os.path.join(bad, "b"))
        ub.check()
        r = ub.apply()
        with open(os.path.join(bad, "world_monitor.py")) as f:
            check(not r["ok"] and f.read() == 'VERSION = "2.6.0"\n' and not os.path.exists(os.path.join(tmp, "evil.py")),
                  "%s: refused, nothing changed (%s)" % (label, r.get("error")))

    print("== (2.80.2) a version that does not start with this Python is not installed")
    nostart = os.path.join(tmp, "nostart")
    os.makedirs(nostart)
    with open(os.path.join(nostart, "world_monitor.py"), "w") as f:
        f.write('VERSION = "2.6.0"\n')
    tried = []
    un = up.Updater("2.6.0", here=nostart, cache_path=os.path.join(nostart, "c.json"), fetcher=Stand(),
                    backup_root=os.path.join(nostart, "b"),
                    tryer=lambda files: tried.append(sorted(files)) or "ModuleNotFoundError: No module named 'html.parser'")
    un.check()
    r = un.apply()
    with open(os.path.join(nostart, "world_monitor.py")) as f:
        kept = f.read()
    check(not r["ok"] and kept == 'VERSION = "2.6.0"\n' and not os.path.exists(os.path.join(nostart, "b")),
          "refused before anything is replaced or backed up (%s)" % r)
    check(tried and "world_monitor.py" in tried[0], "the whole download was handed to the try")
    check("9.9.0 was not installed" in r["error"] and "html.parser" in r["error"] and "you keep 2.6.0" in r["error"]
          and "Update XI: Forever Offline" in r["error"], "the reason says what, why and what to do: %s" % r["error"])
    check(not un.busy, "  and the updater is free again")

    print("== a git checkout is told, never updated")
    gitcopy = os.path.join(tmp, "gitcopy")
    os.makedirs(os.path.join(gitcopy, ".git"))
    ug = up.Updater("2.6.0", here=gitcopy, cache_path=os.path.join(gitcopy, "c.json"), fetcher=Stand())
    st = ug.check()
    check(st["available"] and not st["can_update"] and "git pull" in st["why_not"], "available, not from the page (%s)" % st["why_not"])
    check(not ug.apply()["ok"] and not os.path.exists(os.path.join(gitcopy, "world_monitor.py")), "apply refused")

    print("== the routes")
    mon = wm.Monitor({"server_dir": os.path.join(tmp, "no-server")}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
    mon.updater = up.Updater("2.6.0", here=os.path.join(tmp, "route-copy"), cache_path=os.path.join(tmp, "route.json"),
                             fetcher=Stand(), backup_root=os.path.join(tmp, "route-b"))
    os.makedirs(os.path.join(tmp, "route-copy"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port

    def post(body, headers):
        req = urllib.request.Request(base + "/api/update", data=json.dumps(body).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json"}, **headers))
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    with urllib.request.urlopen(base + "/api/update", timeout=10) as res:
        st = json.loads(res.read())
    check(st["current"] == "2.6.0" and "available" in st, "GET /api/update: the status")
    code, _ = post({"action": "check"}, {})
    check(code == 403, "a check without the page's header: refused (%d)" % code)
    code, st = post({"action": "check"}, {"X-World-Monitor": "update"})
    check(code == 200 and st["available"], "the page's check: 9.9.0 available")
    code, _ = post({"action": "nonsense"}, {"X-World-Monitor": "update"})
    check(code == 400, "an unknown action: 400")
    code, r = post({"action": "apply"}, {"X-World-Monitor": "update"})
    check(code == 200 and r["ok"] and mon.restart_wanted.is_set(), "the page's update: done, and the monitor restarts")

    def post_to(path, body, headers):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json"}, **headers))
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    # (2.66.0) the add-on banner's Restart add-on
    code, _ = post_to("/api/addon/restart", {}, {})
    check(code == 403, "Restart add-on without the page's header: refused (%d)" % code)
    code, r = post_to("/api/addon/restart", {}, {"X-World-Monitor": "server"})
    check(code == 409 and "server_dir" in r.get("error", ""), "Restart add-on with no game server folder: said, nothing restarted (%s)" % r)
    httpd.shutdown()

    print("== the server add-on for the page")
    r = wm.install_addon(os.path.join(tmp, "no-server"))
    check(not r["ok"] and "server_dir" in r["message"] and "not found" in r["message"],
          "server_dir is not a game server: said in words (%s)" % r["message"])
    mon.addon_result = r
    a = mon.addon_state()
    check(a["install"] == r and a["pending"] is None and a["server_dir"].endswith("no-server"), "addon_state carries it")
    calls = []
    real_install = wm.install_addon
    wm.install_addon = lambda server: {"ok": True, "message": "updated", "changed": ["nm_events.lua"]}
    mon.control.restart_one = lambda name, server, confirmed=False: calls.append((name, confirmed)) or (
        {"ok": True} if confirmed else {"ok": False, "confirm": True, "error": "A player is logged in to the game"})
    try:
        r = mon.restart_addon()
        check(r.get("confirm") and calls == [("xi_map", False)] and mon.addon_result["changed"] == ["nm_events.lua"],
              "restart_addon: the add-on installed again, then the map server restarted, asked first with players in (%s)" % r)
        check(mon.restart_addon(confirmed=True)["ok"] and calls[-1] == ("xi_map", True), "restart_addon: Restart anyway")
    finally:
        wm.install_addon = real_install

    print("== the page's notices (monitor-state.js, Node)")
    page = "file:///" + os.path.join(ROOT, "world_monitor", "monitor-state.js").replace(os.sep, "/").lstrip("/")
    avail = {"available": True, "current": "2.6.0", "can_update": True, "why_not": None, "busy": None,
             "latest": {"version": "9.9.0", "notes": "- the NM log says more\n- smaller fixes", "url": RELEASE["html_url"]}}
    cases = [avail, dict(avail, can_update=False, why_not="this copy is a git checkout: update it with git pull"),
             {"available": False}, {"install": {"ok": False, "message": "not found"}}, {"pending": True}, {"pending": False}, {"pending": True, "map_started": 1796300000, "changed": 1796310000}]
    script = ("import(%s).then((m) => { const c = %s; console.log(JSON.stringify([m.updateNotice(c[0], null), "
              "m.updateNotice(c[1], null), m.updateNotice(c[0], '9.9.0'), m.updateNotice(c[2], null), m.addonNotice(c[3]), "
              "m.addonNotice(c[4]), m.addonNotice(c[5]), m.addonNotice(null), m.addonNotice(c[6])])); })" % (json.dumps(page), json.dumps(cases)))
    try:
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        n = json.loads(res.stdout.strip() or "null")
        check(n and n[0]["text"] == "World monitor 9.9.0 is available (you have 2.6.0)." and n[0]["button"] == "Update now"
              and n[0]["notes"] == "the NM log says more" and n[0]["url"] == RELEASE["html_url"], "available: text, first note, button, link (%s)" % (n and n[0]))
        check(n and n[1]["button"] is None and "git pull" in n[1]["why"], "a git checkout: no button, says why")
        check(n and n[2] is None and n[3] is None, "Later for that version, or nothing newer: no notice")
        check(n and n[4] == {"kind": "failed", "text": "not found"}, "the add-on not installed: the program's words")
        check(n and "Restart the map server" in n[5]["text"] and n[5]["button"] == "Restart add-on" and n[6] is None and n[7] is None,
              "the add-on waiting for a map server restart, with a Restart add-on button")
        check(n and "map server running since" in n[8]["text"] and "add-on changed" in n[8]["text"], "  with when the map server started and when the add-on changed")
        res = subprocess.run(["node", "-e", "import(%s).then((m) => console.log(JSON.stringify([null, {error: 'no route', available: true, latest: {version: '9.9.0'}}, "
                              "{available: true, latest: {version: '9.9.0'}}, {available: false, current: '2.6.0'}].map((u) => m.checkResult(u).text))))" % json.dumps(page)],
                             capture_output=True, text=True, timeout=30)
        check(res.stdout.strip() == '["Check failed","Check failed","9.9.0 is out","Up to date"]', "(2.94.0) Check for updates: what it says (%s)" % (res.stdout + res.stderr)[:300])
        # (2.66.0) the banner with its button: asking, restarting, what came of it, and when it goes
        bcases = ("const n = m.addonNotice({ pending: true }); const f = m.addonNotice({ install: { ok: false, message: 'x' } }); "
                  "console.log(JSON.stringify([m.addonBanner(n, null), m.addonBanner(null, null), "
                  "m.addonBanner(n, { stage: 'ask', text: 'A player is logged in' }), m.addonBanner(null, { stage: 'ask', text: 'q' }), "
                  "m.addonBanner(n, { stage: 'busy', text: 'Restarting xi_map...' }), m.addonBanner(null, { stage: 'busy', text: 'b' }), "
                  "m.addonBanner(null, { stage: 'note', text: 'xi_map restarted', until: 100 }, 50), "
                  "m.addonBanner(null, { stage: 'note', text: 'xi_map restarted', until: 100 }, 150), "
                  "m.addonBanner(n, { stage: 'note', text: 'did not start', until: 100 }, 150), "
                  "m.addonBanner(f, { stage: 'note', text: 'Not restarted: x', until: 100 }, 150)]));")
        res = subprocess.run(["node", "-e", "import(%s).then((m) => { %s })" % (json.dumps(page), bcases)],
                             capture_output=True, text=True, timeout=30)
        b = json.loads(res.stdout.strip() or "null")
        check(b and b[0]["button"] == "Restart add-on" and not b[0]["hidden"] and not b[0]["cancel"] and b[1]["hidden"],
              "addonBanner: the notice with its button; nothing pending, no banner (%s)" % (b and b[0]))
        check(b and b[2]["button"] == "Restart anyway" and b[2]["cancel"] and b[2]["text"] == "A player is logged in"
              and b[3]["hidden"] and b[3]["done"], "  players in: Restart anyway or Cancel; dropped once nothing waits")
        check(b and b[4]["disabled"] and b[4]["button"] == "Restarting..." and not b[5]["hidden"] and not b[5]["done"],
              "  restarting: a disabled button, kept while the old map server is gone")
        check(b and not b[6]["hidden"] and b[6]["button"] == "" and b[7]["hidden"] and b[7]["done"],
              "  what came of it: shown its time, then gone")
        check(b and not b[8]["hidden"] and b[8]["text"] == "did not start" and b[8]["button"] == "Restart add-on",
              "  still waiting after it: the note stays with the button to try again")
        check(b and b[9]["done"] and b[9]["kind"] == "failed" and b[9]["text"] == "x", "  the add-on not installed: its own notice")
    except FileNotFoundError:
        print("  (no Node: skipped)")

    print("== release notes (tools/make_release.py)")
    sample = ('#   2.5.0 older\n#   2.6.0 updates from GitHub: a notice\n#         and one click\n#   2.6.1 later\nVERSION = "2.6.0"\n')
    check(make_release.version_and_notes(sample) == ("2.6.0", "updates from GitHub: a notice and one click"), "a version's lines")
    sample2 = ('#   2.5.0 older\n#   2.5.1 a fix (user, 2026-12-04)\n#   2.6.0 updates (user, 2026-12-04: asked twice): a notice\n'
               '#         and one click\n#   2.6.1 later\nVERSION = "2.6.0"\n')
    check(make_release.version_and_notes(sample2, "2.5.0") == ("2.6.0", "- 2.6.0: updates (asked twice): a notice and one click\n- 2.5.1: a fix"),
          "every version since the last release, newest first, without the list's (user, date) marks (2.17.6): %r"
          % (make_release.version_and_notes(sample2, "2.5.0"),))
    check(make_release.version_and_notes(sample2, "2.6.0")[1] == "", "nothing newer than the last release: no notes")
    with open(os.path.join(ROOT, "world_monitor.py"), encoding="utf-8") as f:
        version, notes = make_release.version_and_notes(f.read())
    bad = make_release.forbidden()
    check(version == wm.VERSION and notes and not (bad and bad.search(notes)),
          "this version has notes, with nothing that must not be public (%s)" % notes[:80])
    words = os.path.join(tmp, "forbidden")
    with open(words, "w", encoding="utf-8") as f:
        f.write("\n".join(["# a comment", "Secret Word", "", "other", ""]))
    check(make_release.forbidden(words).search("has a secret word in it") and make_release.forbidden(os.path.join(tmp, "none")) is None,
          "the private list: words matched in any case; no list, no check")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
