"""World monitor 2.10.0: EN / JA for game names. The client's d_msg string tables (world_monitor_maps.dmsg_first_strings)
on a hand-made file, the area names and the English / Japanese logos of the real client when there is one
(Maps.area_names, Maps.logo(key, lang)), the routes (/api/areas, /api/logo?lang=), and lang.js's order of the two
names (Node).

    python tests/test_world_monitor_lang.py

The real-client part needs the kit's config.json ffxi_client_dir (skipped without it).
"""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor as wm  # noqa: E402
import world_monitor_maps as maps  # noqa: E402
import world_monitor_paths as wmp  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def inv(b):
    return bytes(x ^ 0xFF for x in b)


def make_dmsg(texts, encoding):
    """A d_msg file with one string per entry, laid out as the client's."""
    blocks = []
    for t in texts:
        raw = t.encode(encoding) + b"\x00"
        body = struct.pack("<I", 1) + struct.pack("<II", 12, 0) + b"\x00" * 28 + raw     # count, (offset, flags), text
        blocks.append(body)
    table, data, off = b"", b"", 0
    for b in blocks:
        table += struct.pack("<II", off, len(b))
        data += inv(b)
        off += len(b)
    header = bytearray(0x40)
    header[0:5] = b"d_msg"
    struct.pack_into("<I", header, 0x18, 0x40)
    struct.pack_into("<I", header, 0x1C, len(table))
    struct.pack_into("<I", header, 0x24, len(data))
    struct.pack_into("<I", header, 0x28, len(texts))
    return bytes(header) + inv(table) + data


print("== d_msg string tables")
en = maps.dmsg_first_strings(make_dmsg(["unknown", "Phanauet Channel", "La Theine Plateau"], "cp1252"), "cp1252")
ja = maps.dmsg_first_strings(make_dmsg(["unknown", "ファノエ運河", "ラテーヌ高原"], "shift_jis"), "shift_jis")
check(en == ["unknown", "Phanauet Channel", "La Theine Plateau"], "English entries in order (%s)" % en)
check(ja == ["unknown", "ファノエ運河", "ラテーヌ高原"], "Japanese entries in order (%s)" % ja)
check(maps.dmsg_first_strings(b"XISTRING....", "cp1252") == [], "not a d_msg file: nothing")

print("== the routes")
mon = wm.Monitor({"server_dir": tempfile.mkdtemp(prefix="xifo-wm-lang-")}, perf_csv=os.path.join(tempfile.gettempdir(), "x.csv"), atlas_dir=tempfile.mkdtemp(prefix="xifo-wm-atlas-"))


class StandMaps:
    def area_names(self):
        return {102: {"en": "La Theine Plateau", "ja": "ラテーヌ高原"}}

    def region_names(self):
        return {"Kuzotz": "クゾッツ"}

    def logo(self, key, lang="ja"):
        return b"\x89PNG-" + lang.encode() if key == "rotz" else None


mon.maps = StandMaps()
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/areas", timeout=10) as res:
    check(json.loads(res.read()) == {"102": {"en": "La Theine Plateau", "ja": "ラテーヌ高原"}}, "/api/areas: both names by zone")
with urllib.request.urlopen(base + "/api/regions", timeout=10) as res:
    check(json.loads(res.read()) == {"Kuzotz": "クゾッツ"}, "/api/regions: English name to Japanese")
with urllib.request.urlopen(base + "/api/logo?exp=rotz&lang=en", timeout=10) as res:
    check(res.read().endswith(b"en"), "/api/logo?lang=en: the English logo")
with urllib.request.urlopen(base + "/api/logo?exp=rotz", timeout=10) as res:
    check(res.read().endswith(b"ja"), "/api/logo without lang: the Japanese one, as before")
httpd.shutdown()

print("== lang.js: the chosen language first (Node)")
page = "file:///" + os.path.join(ROOT, "world_monitor", "lang.js").replace(os.sep, "/").lstrip("/")
script = ("import(%s).then((m) => console.log(JSON.stringify([m.order('Arioch Fang', 'アリオクの牙', 'en'), "
          "m.order('Arioch Fang', 'アリオクの牙', 'ja'), m.order('Kraken Club', '', 'ja'), m.order('Same', 'Same', 'ja'), "
          "m.dual('A <b>', 'ア'), m.dualText('Fire Crystal', '炎のクリスタル'), m.lang()])))" % json.dumps(page))
try:
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
    o = json.loads(res.stdout.strip() or "null")
    check(o and o[0] == ["Arioch Fang", "アリオクの牙"] and o[1] == ["アリオクの牙", "Arioch Fang"], "EN: English first; JA: Japanese first (%s)" % o)
    check(o and o[2] == ["Kraken Club", ""] and o[3] == ["Same", ""], "no other name, or the same: one name")
    check(o and o[4] == 'A &lt;b&gt; <span class="alt">ア</span>' and o[5] == "Fire Crystal / 炎のクリスタル" and o[6] == "en",
          "dual() as escaped HTML, dualText() as text, English by default (%s)" % (o and o[4:]))
except FileNotFoundError:
    print("  (no Node: skipped)")

print("== one language switch for the monitor and the World map (2.43.0)")
def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()
index, app_js, atlas_js, atlas_i18n = read("world_monitor", "index.html"), read("world_monitor", "app.js"), \
    read("atlas", "public", "js", "app.js"), read("atlas", "public", "js", "i18n.js")
check(re.search(r'data-wm-lang="en"[^>]*>EN</button>\s*<button[^>]*data-wm-lang="ja"[^>]*>JP</button>', index),
      "the top bar: two buttons, EN | JP")
check("postMessage({ wmLang: lang() }, location.origin)" in app_js, "the monitor tells the World map's frame")
check("xifo:wm:lang:v1" in atlas_i18n and "ev.data?.wmLang" in atlas_js, "the atlas reads the same key and the message")
check('document.querySelector(".search .lang").hidden = framed;' in atlas_js, "the atlas's own switch is hidden in the tab")

print("== the real client")
game = None
try:
    with open(wmp.kit_file("config.json"), encoding="utf-8-sig") as f:
        game = json.load(f).get("ffxi_client_dir")
except (OSError, ValueError):
    pass
if game and os.path.isdir(game):
    m = maps.Maps(game, cache_dir=tempfile.mkdtemp())   # (an empty cache: the logos are made from the client)
    names = m.area_names()
    check(names.get(102) == {"en": "La Theine Plateau", "ja": "ラテーヌ高原"}, "La Theine Plateau in both languages (%s)" % names.get(102))
    check(names.get(256, {}).get("ja") == "西アドゥリン" and len(names) > 250, "Western Adoulin too; %d areas" % len(names))
    regions = m.region_names()
    check(regions.get("Kuzotz") == "クゾッツ" and regions.get("Ronfaure") == "ロンフォール", "region names in Japanese")
    check(regions.get("Qufim Island") == "クフィム" and regions.get("Alzadaal") == "アルザダール文明遺跡群",
          "the server's own region names mapped too (Qufim Island, Alzadaal)")
    for key in ("orig", "rotz", "abyssea", "soa"):
        e, j = m.logo(key, "en"), m.logo(key, "ja")
        check(e and j and e[:8] == j[:8] == b"\x89PNG\r\n\x1a\n" and e != j, "%s: an English and a Japanese logo" % key)
else:
    print("  (no game client: skipped)")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
