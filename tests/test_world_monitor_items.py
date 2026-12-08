"""World monitor's NM card, 1.16.0 (2026-12-03): items from the game client (world_monitor_items.py: icons, names and
descriptions out of the item DATs), the NM's jobs and base stats (as the map server works them out, in nm_data.json, with
NM_STAT_MULTIPLIER applied by world_monitor_nms.py), /api/item/icon, and the page's helpers for an item's hover details
and the stats grid (world_monitor/nms.js, run in Node when it is installed). No server, database, game or screen
needed: the item DAT is made in a temporary folder.

    python tests/test_world_monitor_items.py
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_paths as wmp  # noqa: E402  (finds the kit: launcher_core, launcher_world, config.json)
import world_monitor as wm  # noqa: E402
import world_monitor_items as items  # noqa: E402
import world_monitor_nms as nms  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def rotate(data):
    """The opposite of items.unrotate: each byte rotated left by 5 bits."""
    return bytes(((b << 5) | (b >> 3)) & 0xFF for b in data)


def record(item_id, texts, colour=(200, 40, 40)):
    """An item record of 0x1400 bytes: id, a string table at 0x10 (name, article, singular, plural, description) and a
    32 x 32 palette icon filled with one colour."""
    rec = bytearray(items.RECORD)
    struct.pack_into("<I", rec, 0, item_id)
    table = 0x10
    entries = [(texts[0], 0), ("", 1), (texts[1], 0), (texts[2], 0), (texts[3], 0)]
    struct.pack_into("<I", rec, table, len(entries))
    at = 4 + len(entries) * 8
    for k, (text, kind) in enumerate(entries):
        struct.pack_into("<II", rec, table + 4 + k * 8, at, kind)
        if kind == 0:
            body = text.encode("shift_jis") if isinstance(text, str) else text
            rec[table + at + 28:table + at + 28 + len(body)] = body
            at += 28 + len(body) + 4
        else:
            at += 8
    header = struct.pack("<IiiHHIIiiII", 40, 32, 32, 1, 8, 0, 0, 0, 0, 0, 0)
    palette = bytes([colour[2], colour[1], colour[0], 0x80]) + bytes(1020)
    pic = bytes([0x91]) + b"item    %-8d" % item_id + header + palette + bytes(32 * 32)
    struct.pack_into("<I", rec, items.ICON_AT, len(pic))
    rec[items.ICON_AT + 4:items.ICON_AT + 4 + len(pic)] = pic
    return bytes(rec)


tmp = tempfile.mkdtemp(prefix="wm-items-")
game = os.path.join(tmp, "game")
os.makedirs(os.path.join(game, "ROM", "5"))
# file id 76 (armour) holds items 15350 and 15351
vt, ft = bytearray(100), bytearray(200)
vt[76] = 1
struct.pack_into("<H", ft, 76 * 2, 5 * 128 + 9)
with open(os.path.join(game, "VTABLE.DAT"), "wb") as f:
    f.write(bytes(vt))
with open(os.path.join(game, "FTABLE.DAT"), "wb") as f:
    f.write(bytes(ft))
boots = record(15351, ["Bounding Boots", "bounding boots", "pairs of bounding boots", "DEF:3 DEX+3 AGI+3"])
staff = record(15350, ["Fire Staff", "fire staff", "fire staves", b"Affinity: \xef\x1f+1\nEnhances magic"], (40, 200, 40))
with open(os.path.join(game, "ROM", "5", "9.DAT"), "wb") as f:
    f.write(rotate(staff) + rotate(boots))

print("== item DATs")
check(items.unrotate(rotate(b"\x00\x12\xff\xa5")) == b"\x00\x12\xff\xa5", "the byte rotation is undone")
check(items.decode_text(b"Affinity: \xef\x1f+1") == "Affinity: [Fire]+1", "the client's element marks become words")
reader = items.Items(game, cache_dir=os.path.join(tmp, "icons"))
check(reader._index() and reader._index()[0][:3] == (15350, 2, items.RECORD), "item files indexed by their first id")
check(reader.text(15351) == {"name": "Bounding Boots", "desc": "DEF:3 DEX+3 AGI+3"}, "name and description")
check(reader.text(15350)["desc"] == "Affinity: [Fire]+1\nEnhances magic", "a description over two lines")
check(reader.text(15352) is None and reader.text(1) is None, "an item the client does not have")
png = reader.icon_png(15351)
check(png and png.startswith(b"\x89PNG") and struct.unpack(">II", png[16:24]) == (32, 32), "the icon as a 32 x 32 PNG")
check(os.path.isfile(os.path.join(tmp, "icons", "15351.png")), "the icon is kept on disk")
pic = items.icon(items.unrotate(rotate(boots)))
check(pic[2][:4] == bytes([200, 40, 40, 255]), "icon colours from the palette, alpha 128 = solid")
check(reader.icon_png(99) is None, "no icon for an unknown item")

print("== stats")
server = os.path.join(tmp, "server")
os.makedirs(os.path.join(server, "settings", "default"))
with open(os.path.join(server, "settings", "default", "map.lua"), "w") as f:
    f.write("    NM_STAT_MULTIPLIER        = 1.0,\n")
check(nms.stat_multiplier(server) == 1.0, "NM_STAT_MULTIPLIER from the default settings")
with open(os.path.join(server, "settings", "map.lua"), "w") as f:
    f.write("    NM_STAT_MULTIPLIER        = 1.5,\n")
check(nms.stat_multiplier(server) == 1.5, "the local settings first")
with open(os.path.join(server, "settings", "map.lua"), "w") as f:
    f.write("    NM_STAT_MULTIPLIER        = 9,\n")
check(nms.stat_multiplier(server) == 1.0, "out of 0.1..2 counts as 1, as the map server does")

real = nms.load_data()
lizzy = next((n for n in real["nms"] if n["name"] == "Leaping Lizzy" and n["zone"] == 107), None)
# by hand from mobutils.cpp: Lv 10 WAR / WAR, family STR rank D: 3 + 9*35//100 = 6; WAR STR grade A: 5 + 9*50//100 = 9;
# sub WAR A in an Original area below Lv 50: floor(9 / (4.0 - 0.225 * (10 - 30))) = 1, at least 2
check(lizzy and lizzy["stat"]["lo"][0] == 17, "nm_data.json: Leaping Lizzy's STR at Lv 10 is 17 (worked by hand)")
check(lizzy and lizzy["jobs"] == ["war", "war"] and lizzy["job_default"], "nm_data.json: no job in the zone data, WAR / WAR")

data_file = os.path.join(tmp, "nm_data.json")
with open(data_file, "w") as f:
    json.dump({"zones": {"107": {"name": "South Gustaberg", "exp": "Original", "open": True}},
               "items": {"bounding_boots": [15351, "JA", "equip", 1, 1, 7, 2473969, 256], "nothing_known": [42, "", "item", 0, 0, 0, 0, 0]},
               "nms": [{"zone": 107, "name": "Leaping Lizzy", "kind": "lottery", "ids": [1], "lvl": [10, 11],
                        "jobs": ["war", "war"], "job_default": True,
                        "stat": {"lo": [17, 16, 12, 15, 11, 11, 12], "hi": [18, 18, 13, 16, 11, 11, 13], "ranks": "dcedddd"},
                        "drops": [["bounding_boots", 150], ["nothing_known", 100]], "steal": ["bounding_boots"], "time": {}}]}, f)
book = nms.Nms(server, None, None, data_path=data_file)
book.items = reader
with open(os.path.join(server, "settings", "map.lua"), "w") as f:
    f.write("    NM_STAT_MULTIPLIER        = 1.5,\n")
dt = book.detail(0)
check(dt["jobs"] == ["WAR", "WAR"] and dt["job_default"], "card: jobs, and that they are the default")
check(dt["stat"]["lo"][0] == 25 and dt["stat"]["hi"][0] == 27 and dt["stat"]["rate"] == 1.5, "card: stats times NM_STAT_MULTIPLIER")
check(dt["stat"]["ranks"] == "DCEDDDD", "card: the family's ranks")
boots_row = dt["drops"][0]
check(boots_row["desc"] == "DEF:3 DEX+3 AGI+3" and boots_row["icon"], "card: a drop has the client's description and an icon")
check(not dt["drops"][1].get("icon"), "card: an item the client lacks has no icon")
check(dt["steal"][0]["desc"].startswith("DEF:3"), "card: the steal item too")
book.items = None
check("desc" not in book.detail(0)["drops"][0], "card: without the client, no description")

mon = wm.Monitor({"server_dir": server, "ffxi_client_dir": game}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.nms.items = reader
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/item/icon?id=15351", timeout=5) as res:
    check(res.status == 200 and res.headers.get("Content-Type") == "image/png", "/api/item/icon: the icon")
for bad in ("99", "abc", "70000"):
    try:
        urllib.request.urlopen(base + "/api/item/icon?id=" + bad, timeout=5)
        check(False, "/api/item/icon?id=%s is refused" % bad)
    except urllib.error.HTTPError as e:
        check(e.code in (400, 404), "/api/item/icon?id=%s is refused" % bad)
httpd.shutdown()

print("== nms.js helpers")
node = shutil.which("node")
if not node:
    print("(Node is not installed: nms.js helpers not checked)")
else:
    script = r"""
globalThis.location = { hash: '' };
const page = await import(process.argv[2]);
const tip = page.itemTipHtml({ slug: 'b', id: 15351, icon: true, name: 'Bounding Boots', ja: 'JA', kind: 'equip', rare: true, ex: true,
  lvl: 7, slot: 'feet', jobs: 'WAR / THF', desc: 'DEF:3 DEX+3 <AGI>+3', rate: 15 });
const plain = page.itemTipHtml({ slug: 'l', name: 'Lizard Tail', kind: 'item', rate: 24 });
const stats = page.statsHtml({ names: ['STR', 'DEX', 'VIT', 'AGI', 'INT', 'MND', 'CHR'], lvl: [10, 11], lo: [17, 16, 12, 15, 11, 11, 12],
  hi: [18, 16, 13, 16, 11, 11, 13], ranks: 'DCEDDDD', rate: 1 });
console.log(JSON.stringify({ tip, plain, stats }));
"""
    js = os.path.join(tmp, "check.mjs")
    with open(js, "w") as f:
        f.write(script)
    url = "file:///" + os.path.join(ROOT, "world_monitor", "nms.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "nms.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check("/api/item/icon?id=15351" in o["tip"] and "Bounding Boots" in o["tip"], "hover: icon and name")
        check("Armour &middot; Rare &middot; Ex" in o["tip"] and "Lv 7 &middot; feet" in o["tip"], "hover: kind, Rare / Ex, gear line")
        check("&lt;AGI&gt;" in o["tip"] and "Chance a kill: 15%" in o["tip"], "hover: the description (escaped) and the chance")
        check("<img" not in o["plain"] and "Item" in o["plain"], "hover: an item without an icon")
        check(">17-18<" in o["stats"] and ">16<" in o["stats"] and "Lv 10-11" in o["stats"], "stats: a range, a single value, the level")
        check("x1" not in o["stats"], "stats: no multiplier note at 1")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
