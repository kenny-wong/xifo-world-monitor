"""The introduction of new features after an update (world_monitor_intro.py, whats-new.js, features.js): the version you
came from, what is introduced to whom, once only, and the /api/intro routes. Every feature in the list has its example.

    python tests/test_world_monitor_intro.py
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
os.environ["XIFO_WM_NO_ADDON"] = "1"
import world_monitor as wm  # noqa: E402
import world_monitor_intro as intro  # noqa: E402

PAGE = os.path.join(ROOT, "world_monitor")


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="xifo-wm-intro-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = os.path.join(self.tmp, "logs", "intro.json")
        self.log = os.path.join(self.tmp, "world_monitor.log")
        self.backups = os.path.join(self.tmp, "updates")

    def ran(self, *versions):
        with open(self.log, "a", encoding="utf-8") as f:
            for v in versions:
                f.write("World monitor: the server add-on is up to date\nWorld monitor %s: http://127.0.0.1:8870/  (Ctrl+C to stop)\n" % v)

    def start(self, version):
        return intro.Intro(version, self.store, self.log, self.backups)


class CameFrom(Folder):
    def test_from_the_log(self):
        self.ran("2.9.0", "2.90.0", "2.89.3", "2.119.0")    # (this copy's own line, or a newer one, is not the one before)
        self.assertEqual(self.start("2.119.0").report(), {"version": "2.119.0", "from": "2.90.0", "seen": []})

    def test_from_the_backups(self):
        self.ran("2.90.0")
        for name in ("backup-2.95.1", "backup-2.97.0-old", "other"):
            os.makedirs(os.path.join(self.backups, name))
        self.assertEqual(self.start("2.119.0").came_from, "2.95.1")

    def test_nothing_to_go_by(self):
        self.assertIsNone(self.start("2.119.0").came_from)

    def test_a_log_that_is_not_text(self):
        with open(self.log, "wb") as f:
            f.write(b"\xff\xfe\x00\nWorld monitor 2.95.0: http://127.0.0.1:8870/\n\x81")
        self.assertEqual(self.start("2.119.0").came_from, "2.95.0")

    def test_kept_from_the_first_start(self):
        """Two updates before the page is opened: still the version before the first."""
        self.ran("2.90.0")
        self.start("2.119.0")
        self.ran("2.119.0")
        self.assertEqual(self.start("2.120.0").came_from, "2.90.0")

    def test_a_broken_file_is_made_anew(self):
        self.ran("2.90.0")
        os.makedirs(os.path.dirname(self.store))
        for text in ("", "[]", '{"from": 3, "seen": []}', '{"from": "x", "seen": []}', '{"from": null}'):
            with open(self.store, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.start("2.119.0").came_from, "2.90.0", text)


class Introduced(Folder):
    def test_seen_and_done(self):
        self.ran("2.90.0")
        i = self.start("2.119.0")
        i.change({"seen": ["live-players"]})
        self.assertEqual(self.start("2.119.0").change({"seen": ["live-players", "route"]})["seen"], ["live-players", "route"])
        self.assertEqual(self.start("2.119.0").change({"done": True}), {"version": "2.119.0", "from": "2.119.0", "seen": []})
        self.assertEqual(self.start("2.120.0").came_from, "2.119.0")

    def test_bad_input(self):
        i = self.start("2.119.0")
        for body in (None, [], {}, {"seen": []}, {"seen": "route"}, {"seen": [1]}, {"seen": ["<b>"]}, {"done": 1}, {"done": False}):
            with self.assertRaises(ValueError, msg=repr(body)):
                i.change(body)


class Routes(Folder):
    def setUp(self):
        super().setUp()
        mon = wm.Monitor({}, atlas_dir=os.path.join(self.tmp, "atlas"), stats_dir=os.path.join(self.tmp, "stats"),
                         online_dir=os.path.join(self.tmp, "online"))
        self.mon = mon
        self.httpd = wm.PageServer(("127.0.0.1", 0), wm.make_handler(mon))
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def ask(self, method="GET", body=None, headers=None, path="/api/intro"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, json.dumps(body) if method == "POST" else None, headers or {})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, raw

    def test_routes(self):
        self.assertEqual(self.ask()[0], 404, "only main() has one, so tests never touch the real kit")
        self.ran("2.95.1")
        self.mon.intro = self.start("2.119.0")
        self.assertEqual(json.loads(self.ask()[1]), {"version": "2.119.0", "from": "2.95.1", "seen": []})
        mine = {"X-World-Monitor": "intro"}
        self.assertEqual(self.ask("POST", {"done": True})[0], 403, "not without the page's header")
        self.assertEqual(self.ask("POST", {"done": True}, dict(mine, Origin="https://evil.example"))[0], 403)
        self.assertEqual(self.ask("POST", {"x": 1}, mine)[0], 400)
        self.assertEqual(self.mon.intro.came_from, "2.95.1")
        code, raw = self.ask("POST", {"done": True}, mine)
        self.assertEqual((code, json.loads(raw)["from"]), (200, "2.119.0"))

    def test_pages(self):
        for path in ("/whats-new.html", "/whats-new-demo.js", "/whats-new-demo.css", "/features.js"):
            self.assertEqual(self.ask(path=path)[0], 200, path)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Page(unittest.TestCase):
    def node(self, code):
        head = "const {FEATURES} = await import(%s); const {pending, newer, headFor} = await import(%s);" % tuple(
            json.dumps("file:///" + os.path.join(PAGE, n).replace(os.sep, "/")) for n in ("features.js", "whats-new.js"))
        out = subprocess.run(["node", "--input-type=module", "-e", head + code], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_who_gets_what(self):
        got = self.node("""const on = (from, version = '2.119.0', seen = []) => pending(FEATURES.slice(0, 3), {version, from, seen}).map((f) => f.id);
            console.log(JSON.stringify([on('2.90.0'), on('2.95.1'), on('2.110.0'), on('2.118.0'), on('2.118.1'), on(null), on('2.9.0'),
              on('2.90.0', '2.100.0'), on('2.90.0', '2.119.0', ['route']), on('3.0.0')]))""")
        every = ["live-players", "route", "other-pcs"]
        self.assertEqual(got, [every, every[1:], every[2:], [], [], every, every, every[:2], ["live-players", "other-pcs"], []])

    def test_order_of_versions(self):
        self.assertEqual(self.node("console.log(JSON.stringify([newer('2.100.0','2.99.9'), newer('2.9.0','2.10.0'), newer('2.1.0','2.1.0')]))"),
                         [True, False, False])

    def test_every_feature_is_complete(self):
        """A new entry in features.js: its own id, a version that is out, in order, texts, and an example that exists."""
        rows = self.node("""const v = (x, d) => typeof x === 'function' ? x(d) : x;
            console.log(JSON.stringify(FEATURES.map((f) => ({...f, skip: null, texts: [{}, {share: true}].map((d) => [f.title, f.lead, f.how, f.note ?? ''].map((x) => v(x, d)))}))))""")
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        versions = [intro.parse_version(r["since"]) for r in rows]
        self.assertEqual(versions, sorted(versions), "oldest first")
        self.assertLessEqual(versions[-1], intro.parse_version(wm.VERSION))
        with open(os.path.join(PAGE, "index.html"), encoding="utf-8") as f:
            index = f.read()
        for r in rows:
            self.assertRegex(r["id"], r"^[a-z0-9-]{1,40}$")
            self.assertLessEqual(len(r["name"]), 16, "the step's name fits its button")
            for title, lead, how, note in r["texts"]:
                self.assertTrue(title and lead and how and all(how), r["id"])
                self.assertNotRegex(title + lead + note + "".join(how), r"undefined|<(?!/?b>)")
            self.assertTrue(r["example"].startswith("/atlas/"), "only the atlas's pages may be framed")
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "atlas", "public", re.sub(r"^/atlas/|\?.*$", "", r["example"]))), r["example"])
            if "tab" in r["go"]:
                self.assertIn('data-tab="%s"' % r["go"]["tab"], index)
            else:
                self.assertTrue(r["go"]["press"])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
