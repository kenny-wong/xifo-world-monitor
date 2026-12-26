"""The page on other PCs (world_monitor_lan.py, lan.js): off at first, view only whatever a request says, the addresses
followed, the port let go of for a restart. 127.0.0.2 stands in for a home-network address, so no firewall asks.

    python tests/test_world_monitor_lan.py
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import world_monitor as wm
import world_monitor_lan as lan

SERVER = getattr(wm, "PageServer", None) or wm.Server
HOME = "127.0.0.2"
JS = """import(process.argv[1]).then((m) => {
  const url = (ip) => `http://${ip}:1/`;
  const on = (addresses, name = null) => ({ on: true, addresses, name });
  const one = on([{ url: url('10.0.0.5'), error: null }, { url: url('192.168.1.2'), error: null }], url('pc'));
  const bad = on([{ url: url('10.0.0.5'), error: 'port 1 is taken' }]);
  console.log(JSON.stringify({
    view: ['127.0.0.1', 'localhost', undefined, '10.0.0.5', 'pc'].map(m.viewOnlyAt),
    look: [{ on: false, addresses: [] }, one, bad, on([])].map((d) => m.lanLook(d).cls),
    lines: [one, bad, on([]), { on: false, addresses: [] }].map(m.lanLines) }));
});"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ask(ip, port, path="/lan.js", method="GET", headers=None, body=None):
    c = http.client.HTTPConnection(ip, port, timeout=5)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


class AddressTest(unittest.TestCase):
    def test_only_home_networks(self):
        yes = ["10.0.0.18", "172.16.0.1", "172.31.255.1", "192.168.137.1", "100.64.0.1"]
        no = ["127.0.0.1", "169.254.1.1", "172.32.0.1", "8.8.8.8", "100.128.0.1", "0.0.0.0", "10.0.0", "10.0.0.300", "::1", "x"]
        self.assertEqual([ip for ip in yes + no if lan.private(ip)], yes)
        self.assertTrue(all(lan.private(ip) for ip in lan.addresses()))


class LanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = os.path.join(self.tmp, "deep", "lan.json")
        self.port = free_port()
        self.found = [HOME]
        self.monitor = types.SimpleNamespace(lan=None, restart_wanted=threading.Event(), restart_error=None)
        self.lan = self.monitor.lan = self.make()
        self.httpd = SERVER(("127.0.0.1", self.port), wm.make_handler(self.monitor))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def make(self, **kw):
        kw.setdefault("allowed", lambda ip: True)
        got = lan.Lan(self.port, wm.make_handler(self.monitor), SERVER, self.store, find=lambda: list(self.found), name="My-PC", **kw)
        self.addCleanup(got.stop)
        return got

    def closed(self, ip=HOME):
        try:
            socket.create_connection((ip, self.port), timeout=0.3).close()
            return False
        except OSError:
            return True

    def switch(self, on, ip="127.0.0.1", **headers):
        head = dict({"X-World-Monitor": "lan"}, **headers)
        code, body = ask(ip, self.port, "/api/lan", "POST", head, json.dumps({"on": on}))
        return code, json.loads(body)

    def test_off_until_the_page_turns_it_on(self):
        self.lan.start()
        self.assertEqual(json.loads(ask("127.0.0.1", self.port, "/api/lan")[1])["on"], False)
        self.assertTrue(self.closed())
        self.assertEqual(self.switch(True, **{"X-World-Monitor": "x"})[0], 403)
        self.assertEqual(self.switch(True, Origin="http://example.com")[0], 403)
        self.assertEqual(self.switch("yes")[0], 400)
        self.assertTrue(self.closed())
        code, got = self.switch(True)
        self.assertEqual((code, got["on"], got["addresses"], got["name"]),
                         (200, True, [{"url": "http://%s:%d/" % (HOME, self.port), "error": None}], "http://my-pc:%d/" % self.port))
        self.assertEqual(ask(HOME, self.port)[0], 200)
        self.assertEqual(ask(HOME, self.port, headers={"Host": "MY-PC:%d" % self.port})[0], 200)
        self.assertEqual(self.switch(False)[1]["addresses"], [])
        self.assertTrue(self.closed())

    def test_view_only_whatever_the_request_says(self):
        self.lan.start()
        self.lan.change({"on": True})
        own = {"Host": "127.0.0.1:%d" % self.port, "Origin": "http://127.0.0.1:%d" % self.port}
        for host in ({}, own):
            for path, what in (("/api/restart", "restart"), ("/api/lan", "lan"), ("/api/nms/checklist", "checklist")):
                for method in ("POST", "PUT", "DELETE"):
                    code, _ = ask(HOME, self.port, path, method, dict(host, **{"X-World-Monitor": what}), b'{"on": false}')
                    self.assertEqual(code, 403, (path, method, host))
        self.assertIn(b"view only", ask(HOME, self.port, "/api/restart", "POST", {}, b"{}")[1])
        self.assertFalse(self.monitor.restart_wanted.is_set())
        self.assertTrue(self.lan.on)
        self.assertEqual(ask(HOME, self.port, headers={"Host": "example.com:%d" % self.port})[0], 403)

    def test_visitors_from_elsewhere_are_dropped(self):
        got = self.monitor.lan = self.make(allowed=lan.private)      # (127.0.0.1 is no home-network address)
        got.start()
        got.change({"on": True})
        with self.assertRaises((OSError, http.client.HTTPException)):
            ask(HOME, self.port)

    def test_kept_for_the_port_it_was_turned_on_for(self):
        self.lan.start()
        self.lan.change({"on": True})
        self.lan.stop()
        self.assertTrue(self.closed(), "a restart's fresh copy can have the port")
        again = self.make()
        self.assertTrue(again.on)
        again.start()
        end = time.time() + 5
        while self.closed() and time.time() < end:
            time.sleep(0.05)
        self.assertFalse(self.closed())
        self.assertFalse(lan.Lan(self.port + 1, wm.make_handler(self.monitor), SERVER, self.store, find=list).on)
        with open(self.store, "w") as f:
            f.write("broken")
        self.assertFalse(self.make().on)

    def test_follows_the_addresses(self):
        self.lan.start()
        self.lan.change({"on": True})
        self.found = ["127.0.0.3"]
        self.lan.look()
        self.assertEqual((self.closed(), self.closed("127.0.0.3")), (True, False))
        self.assertEqual(ask("127.0.0.3", self.port)[0], 200)
        self.found = []
        self.assertEqual((self.lan.look(), self.lan.report()["addresses"], self.lan.report()["name"]), (None, [], None))
        with socket.socket() as other:      # another program has the port there: said, and tried again
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                other.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            other.bind((HOME, self.port))
            other.listen()
            self.found = [HOME]
            self.lan.look()
            self.assertIn("port %d could not be opened" % self.port, self.lan.report()["addresses"][0]["error"])
        self.lan.look()
        self.assertIsNone(self.lan.report()["addresses"][0]["error"])


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageTest(unittest.TestCase):
    def test_what_the_panel_says(self):
        page = "file:///" + os.path.join(ROOT, "world_monitor", "lan.js").replace(os.sep, "/").lstrip("/")
        out = subprocess.run(["node", "-e", JS, page], capture_output=True, text=True, timeout=30, encoding="utf-8")
        got = json.loads(out.stdout or "null")
        self.assertIsNotNone(got, out.stderr)
        self.assertEqual(got["view"], [False, False, False, True, True])
        self.assertEqual(got["look"], ["", "on", "warn", "warn"])
        one, bad, none, off = got["lines"]
        self.assertEqual((one["main"], one["more"], one["problem"]),
                         ("http://10.0.0.5:1/", ["http://192.168.1.2:1/", "http://pc:1/"], ""))
        self.assertEqual((bad["main"], bad["problem"]), ("", "Other devices cannot open the page: port 1 is taken."))
        self.assertIn("not on a home network", none["problem"])
        self.assertEqual(off, {"main": "", "more": [], "problem": ""})

    def test_on_the_page(self):
        with open(os.path.join(ROOT, "world_monitor", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="lan"', html)
        self.assertIn('href="lan.css"', html)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
