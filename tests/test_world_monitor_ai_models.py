"""World monitor's Load / Unload buttons for the local AI (2.11.0): world_monitor_ai.py (the installed models from
Ollama's /api/tags, the request that loads or unloads one, what may be sent, Status.act with a stand-in Ollama) and the
POST /api/ai/model route in world_monitor.py (only this page may use it). No Ollama, server or screen needed.

    python tests/test_world_monitor_ai_models.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor as wm  # noqa: E402
import world_monitor_ai as ai  # noqa: E402

os.environ["XIFO_WM_NO_ADDON"] = "1"
passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


tmp = tempfile.mkdtemp()
GB = 1024 * 1024 * 1024

# cut down from a real Ollama 0.40.19 answer, plus an embedding model
TAGS = {"models": [
    {"name": "gemma4:12b", "model": "gemma4:12b", "size": 8021618941,
     "details": {"parameter_size": "11.9B", "quantization_level": "Q4_K_M"},
     "capabilities": ["completion", "vision", "audio", "tools", "thinking"]},
    {"name": "Nomic-embed-text:latest", "size": 274 * 1024 * 1024,
     "details": {"parameter_size": "137M", "quantization_level": "F16"}, "capabilities": ["embedding"]},
]}

print("== the installed models (/api/tags)")
rows = ai.parse_tags(TAGS)
check([r["name"] for r in rows] == ["gemma4:12b", "Nomic-embed-text:latest"], "by name, case ignored")
check(rows[0]["size_mb"] == 7650 and rows[0]["params"] == "11.9B" and rows[0]["quant"] == "Q4_K_M" and not rows[0]["embed"],
      "size in MB, parameters and quantization; a chat model is not an embedding model")
check(rows[1]["embed"] is True, "a model that only embeds is marked as one")
check(ai.parse_tags(None) == [] and ai.parse_tags({"models": None}) == [], "no answer: no models")

print("== the requests sent to Ollama")
check(ai.model_request("load", "gemma4:12b") == ("/api/generate", {"model": "gemma4:12b", "keep_alive": "30m"}),
      "load: a request with no prompt, kept as long as after a chat")
check(ai.model_request("load", "e", embed=True)[0] == "/api/embed", "an embedding model loads through /api/embed")
check(ai.model_request("unload", "gemma4:12b") == ("/api/generate", {"model": "gemma4:12b", "keep_alive": 0}),
      "unload: keep_alive 0")

print("== what may be sent")
inst = ["gemma4:12b", "llama3:8b"]
check(ai.check_action("load", "gemma4:12b", inst, []) is None, "load an installed model that is not loaded")
check("not installed" in ai.check_action("load", "evil:1b", inst, []), "a model that is not installed: refused")
check("already loaded" in ai.check_action("load", "gemma4:12b", inst, ["gemma4:12b"]), "a loaded model: not loaded again")
check(ai.check_action("unload", "gemma4:12b", inst, ["gemma4:12b"]) is None, "unload a loaded model")
check("not loaded" in ai.check_action("unload", "llama3:8b", inst, ["gemma4:12b"]), "unload one that is not loaded: refused")
check(ai.check_action("load", "", inst, []) == "no model named" and "must be" in ai.check_action("x", "a", inst, []),
      "no name, or another action: refused")

print("== Status.act with a stand-in Ollama")


class FakeOllama:
    def __init__(self):
        self.loaded, self.sent, self.fail, self.up = [], [], None, True

    def get(self, url, timeout=1.5):
        if not self.up:
            raise OSError("refused")
        if url.endswith("/api/tags"):
            return TAGS
        if url.endswith("/api/ps"):
            return {"models": [{"name": n, "size": GB, "size_vram": GB} for n in self.loaded]}
        return {"version": "0.40.19"}

    def post(self, url, body, timeout):
        self.sent.append((url.split("11434", 1)[1], body, timeout))
        if self.fail:
            raise RuntimeError(self.fail)
        if body["keep_alive"] == 0:
            self.loaded.remove(body["model"])
        else:
            self.loaded.append(body["model"])
        return {"model": body["model"], "done": True}


olla = FakeOllama()
st = ai.Status(tmp, get=olla.get, post=olla.post)
refreshed = []
st.refresh = lambda: refreshed.append(1)
r = st.act("load", "gemma4:12b")
check(r["ok"] and olla.loaded == ["gemma4:12b"] and refreshed, "load: sent to Ollama, and the reading taken again")
check(olla.sent[-1] == ("/api/generate", {"model": "gemma4:12b", "keep_alive": "30m"}, ai.LOAD_TIMEOUT_S),
      "load waits as long as a big model can take")
r = st.act("load", "Nomic-embed-text:latest")
check(r["ok"] and olla.sent[-1][0] == "/api/embed", "an embedding model is loaded through /api/embed")
r = st.act("unload", "gemma4:12b")
check(r["ok"] and olla.loaded == ["Nomic-embed-text:latest"] and olla.sent[-1][2] == ai.UNLOAD_TIMEOUT_S, "unload")
n = len(olla.sent)
r = st.act("unload", "gemma4:12b")
check(not r["ok"] and "not loaded" in r["error"] and len(olla.sent) == n, "unload what is not loaded: nothing sent")
r = st.act("load", "evil:1b")
check(not r["ok"] and len(olla.sent) == n, "a model that is not installed: nothing sent")
olla.fail = "model requires more system memory (12.0 GiB) than is available (4.0 GiB)"
r = st.act("load", "gemma4:12b")
check(not r["ok"] and "more system memory" in r["error"] and st.busy == {}, "Ollama's own error is shown, and it is not left busy")
olla.fail = None
st.busy["gemma4:12b"] = "load"
r = st.act("load", "gemma4:12b")
check(not r["ok"] and "already loading" in r["error"], "one request per model at a time")
st.busy.clear()
olla.up = False
r = st.act("load", "gemma4:12b")
check(not r["ok"] and "not running" in r["error"], "Ollama not running: said so")
olla.up = True

print("== POST /api/ai/model (only this page may use it)")


class FakeStatus:
    def __init__(self):
        self.calls = []

    def server(self):
        return {"programs": {}, "up": False, "all": False}

    def read(self):
        return {"server": self.server(), "ai": {}}

    def act(self, action, name):
        self.calls.append((action, name))
        return {"ok": name == "gemma4:12b", "error": "%s is not installed in Ollama" % name, "seconds": 1.0}


mon = wm.Monitor({"server_dir": tmp}, perf_csv=os.path.join(tmp, "perf.csv"))
mon.status = FakeStatus()
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]


def post(body, headers=None):
    req = urllib.request.Request(base + "/api/ai/model", data=json.dumps(body).encode(), method="POST",
                                 headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


page = {"X-World-Monitor": "ai"}
code, _ = post({"action": "load", "name": "gemma4:12b"})
check(code == 403 and mon.status.calls == [], "without the page's header: refused, nothing done")
code, _ = post({"action": "load", "name": "gemma4:12b"}, {"X-World-Monitor": "server"})
check(code == 403 and mon.status.calls == [], "another button's header: refused")
code, _ = post({"action": "load", "name": "gemma4:12b"}, dict(page, Origin="https://example.com"))
check(code == 403 and mon.status.calls == [], "from another site: refused")
code, body = post({"action": "load", "name": "gemma4:12b"}, page)
check(code == 200 and body["ok"] and mon.status.calls == [("load", "gemma4:12b")], "Load from the page")
code, body = post({"action": "unload", "name": "other:1b"}, page)
check(code == 409 and "not installed" in body["error"], "a refused action answers 409 with why")
code, _ = post({"action": "delete", "name": "gemma4:12b"}, page)
check(code == 400 and len(mon.status.calls) == 2, "another action: 400, nothing done")
code, _ = post(["load"], page)
check(code == 400, "a body that is not an object: 400")
httpd.shutdown()

print("== the page")
with open(os.path.join(ROOT, "world_monitor", "ai.js"), encoding="utf-8") as f:
    js = f.read()
check("'/api/ai/model'" in js and "'X-World-Monitor': 'ai'" in js, "ai.js sends Load / Unload with the page's header")
check('data-ai="unload"' in js and 'data-ai="load"' in js, "an Unload button per loaded model and a Load button")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
