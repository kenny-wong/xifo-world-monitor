"""The page in a real, hidden browser: nothing may lie on what you can click, and the main buttons work with a real mouse.

Made for a mistake the other tests could not see (2.138.1): the Watch / List switch could be seen but not pressed, since the
empty edge of the number boxes lay on it. Here every tab is opened at five window sizes; browser_clicks.mjs does the browser's
part. The world is made up, every file is in a temporary folder, and neither half can reach the internet.

Left out without Node 22 or newer, or without Chrome, Chromium or Edge (the CHROME environment variable names another one).

    python tests/test_world_monitor_clicks.py
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="xifo-wm-clicks-")
os.environ["XIFO_KIT"] = TMP            # before the import: nothing of a real kit here is read or written
os.environ["XIFO_WM_NO_ADDON"] = "1"
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor as wm  # noqa: E402

SIZES = ("2233x1298", "1600x900", "1300x900", "1200x800", "390x800")


def clean_up():
    for _ in range(40):                 # (the browser lets go of its files a moment after it ends)
        shutil.rmtree(TMP, ignore_errors=True)
        if not os.path.exists(TMP):
            return
        time.sleep(0.25)


atexit.register(clean_up)


def find_node():
    node = shutil.which("node")
    if not node:
        return None
    said = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=20).stdout
    major = re.match(r"v(\d+)", said)
    return node if major and int(major.group(1)) >= 22 else None


def find_browser():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData")]
    for parts in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")):
        for root in filter(None, roots):
            if os.path.isfile(os.path.join(root, *parts)):
                return os.path.join(root, *parts)
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if os.path.isfile(mac):
        return mac
    return next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))), None)


NODE, BROWSER = find_node(), find_browser()
ZONES = {100: "West Ronfaure", 103: "Valkurm Dunes", 230: "Southern San d'Oria", 234: "Bastok Mines"}
KINDS = (("hunt", 103, "hunting monsters"), ("town", 230, "hanging around town"), ("fish", 103, "fishing"), ("craft", 234, "crafting"), ("hunt", 100, "hunting monsters"))


def made_up_world():
    bots = []
    for i in range(60):
        kind, zone, doing = KINDS[i % len(KINDS)]
        bots.append({"id": 16000001 + i, "name": "Bot" + chr(65 + i // 26) + chr(97 + i % 26), "lvl": 5 + i, "job": ("WAR", "WHM", "BLM", "THF")[i % 4], "zone": zone,
                     "area": ZONES[zone], "kind": kind, "doing": doing, "hpp": 100 - i, "mpp": 80, "gil": 100 * i, "nation": i % 3,
                     "fight": kind == "hunt", "ls": "Tea" if i % 2 else "Salt"})
    for b in bots:
        if b["kind"] == "hunt":
            b["leader"] = "BotAa" if b["zone"] == 103 else "BotAe"
            b["mob"] = {"id": 17000000 + b["zone"], "name": "Sand_Hare", "lvl": 20, "hpp": 60}
    return bots, [{"id": 1, "name": "Kurami", "lvl": 30, "job": "RDM", "zone": 103, "area": "Valkurm Dunes"}]


class MadeUpDb(wm.Database):
    """What the Bots tab asks for; everything else gets the answer of a stopped database."""
    def __init__(self, cfg, bots):
        super().__init__(cfg)
        self.bots = [{k: b[k] for k in ("id", "name", "lvl", "job", "zone", "area", "gil", "nation")} for b in bots]

    def query(self, *_a, **_k):
        raise ConnectionRefusedError("no database in this test")

    def roster(self):
        return [dict(b) for b in self.bots]

    def zones(self):
        return dict(ZONES)

    def job_levels(self, cid):
        return {"WAR": 22, "THF": 11}

    def players(self):
        return [{"id": 1, "name": "Kurami"}]

    def players_online(self):
        return 1


class MadeUpStatus:
    def server(self):
        return {"programs": {n: True for n in ("xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map")}, "up": True, "all": True}

    def read(self):
        return {"server": self.server(), "ai": {"running": False, "models": [], "gpus": [], "gpu_mb": None, "vram_mb": 0}}


@unittest.skipUnless(NODE, "Node 22 or newer is not installed")
@unittest.skipUnless(BROWSER, "no Chrome, Chromium or Edge here")
class Clicks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = os.path.join(TMP, "server")
        os.makedirs(server)
        bots, players = made_up_world()
        cfg = {"server_dir": server, "db_host": "127.0.0.1", "db_port": 1}         # (a port nothing listens on)
        mon = wm.Monitor(cfg, perf_csv=os.path.join(TMP, "perf.csv"), atlas_dir=os.path.join(TMP, "atlas"),
                         stats_dir=os.path.join(TMP, "stats"), online_dir=os.path.join(TMP, "online"))
        cls.mon = mon
        mon.db, mon.status = MadeUpDb(cfg, bots), MadeUpStatus()
        report = mon.control.report

        def stopped_once(server):                   # (the longest thing the Server tab can say: lines of a log)
            log = "xi_connect stopped by itself. The last lines of its log:\n[connect][info] " + "=" * 90 + " (db::CachingDatabase::getState::<lambda_1>::operator():102)"
            return dict(report(server), world={"state": "stopped", "since": None, "problem": log, "pid": None})

        mon.control.report = stopped_once
        mon.updater.status = lambda: {"version": wm.VERSION, "latest": None}       # (the real one asks GitHub)
        live = os.path.join(TMP, "world_status.json")
        mon.paths = dict(mon.paths, live=live)
        cls.stop = threading.Event()

        def play():
            while not cls.stop.is_set():
                with open(live + ".new", "w", encoding="utf-8") as f:
                    json.dump({"time": int(time.time()), "every": 5, "bots": bots, "players": players, "says": [], "kills": []}, f)
                try:
                    os.replace(live + ".new", live)
                except PermissionError:         # (the page is reading it just now: the next round writes it)
                    pass
                cls.stop.wait(2)

        cls.httpd = wm.PageServer(("127.0.0.1", 0), wm.make_handler(mon))
        threading.Thread(target=play, daemon=True).start()
        threading.Thread(target=cls.httpd.serve_forever, args=(0.05,), daemon=True).start()
        res = subprocess.run([NODE, os.path.join(HERE, "browser_clicks.mjs"), BROWSER, os.path.join(TMP, "browser"), "http://127.0.0.1:%d" % cls.httpd.server_address[1], *SIZES],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        assert res.stdout.strip(), res.stderr
        cls.got = {size: (problems, looked) for size, problems, looked in json.loads(res.stdout)["sizes"]}

    @classmethod
    def tearDownClass(cls):
        cls.stop.set()
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.mon.save_atlas(release=True)            # (its lock file, or the folder cannot go)

    def test_everything_can_be_clicked(self):
        for size in SIZES:
            with self.subTest(size=size):
                problems, looked = self.got[size]
                self.assertEqual(problems, [], "\n" + "\n".join(problems))
                self.assertGreater(looked, 150, "the page was not really looked at")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
