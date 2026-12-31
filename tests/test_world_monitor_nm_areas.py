"""The NMs tab's list of areas (world_monitor/nm-areas.js), the sizes of its three columns (boardSizes in nms.js) and
what the page and the World map tell each other (atlas-link.js), run in Node when it is installed. No server, database,
game or screen.

    python tests/test_world_monitor_nm_areas.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILED = []


def check(ok, what):
    print("  %s %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILED.append(what)


SCRIPT = r"""
globalThis.location = { hash: '', origin: 'http://here' };
globalThis.window = new EventTarget();
const { areaGroups, isOpen, areaListHtml, zoneCounts } = await import(process.argv[2]);
const { boardSizes, savedSizes, AREA_LEAST } = await import(process.argv[3]);
const { setupAtlasLink } = await import(process.argv[4]);
const nms = [{ zone: 1, kind: 'timed', up: 1 }, { zone: 1, kind: 'unused' }, { zone: 2, kind: 'quest' }, { zone: 3, kind: 'timed', up: 1 }, { zone: 4, kind: 'timed' }];
const regions = { 1: 'Zulkheim', 2: 'Zulkheim', 3: 'Aragoneu', 4: '<Other>' };
const lands = { Zulkheim: "San d'Oria", Aragoneu: 'Windurst' };
const groups = areaGroups(nms, { regionOf: (z) => regions[z], landOf: (r) => lands[r] || null, inOrder: (ids) => ids.slice().sort((a, b) => b - a),
  upCount: (list) => list.filter((n) => n.up).length });
const say = { zone: 2, you: new Map([[3, true]]), regionName: (r) => r, regionTitle: (r) => r, zoneName: (z) => `Area ${z}`, zoneTitle: (z) => `Area ${z}`,
  landClass: () => 'n-x', beaten: (list) => (list[0].zone === 2 ? 1 : 0) };
const html = areaListHtml(groups, { ...say, open: (r) => r === 'Zulkheim' });

const told = [];
const shown = [];
const opened = [];
const inFrame = { postMessage: (data, origin) => told.push([data, origin]) };
let counts = { 1: [1, 2] };
setupAtlasLink({ frame: { contentWindow: inFrame }, showMap: () => shown.push(1), counts: async () => counts });
const hear = (data, more = {}) => window.dispatchEvent(Object.assign(new Event('message'), { data, origin: 'http://here', source: inFrame, ...more }));
const event = (type, detail) => window.dispatchEvent(Object.assign(new Event(type), { detail }));
const settle = () => new Promise((r) => setTimeout(r, 0));
window.addEventListener('wm-open-nm', (e) => opened.push(e.detail));
event('wm-map-spot', { zone: 5 });
event('wm-nm-filters');
await settle();
const before = told.length;
hear({ wmReady: true }, { origin: 'http://elsewhere' });
hear({ wmReady: true }, { source: {} });
await settle();
const strangers = told.length;
hear({ wmReady: true });
await settle();
event('wm-nm-filters'); // (the same numbers: not told again)
await settle();
counts = { 1: [2, 2] };
event('wm-nm-filters');
await settle();
hear({ wmNms: 7 });
hear({ wmNms: 'x' });
console.log(JSON.stringify({
  groups: groups.map((g) => [g.region, g.nms, g.up, g.zones.map((z) => z.zone)]), html,
  open: [isOpen('a', 'a', new Set(), false), isOpen('b', 'a', new Set(), false), isOpen('a', 'a', new Set(['a']), false),
    isOpen('b', 'a', new Set(), true), isOpen('b', 'a', new Set(['b']), true)],
  counts: zoneCounts(nms, (n) => n.kind === 'timed'),
  sizes: [[1500, 541], [1884, 794], [2175, 981], [2808, 1348]].map((s) => boardSizes(...s)), low: boardSizes(1124, 541), map: boardSizes(1884, 794, 'map'), least: AREA_LEAST,
  mine: { left: boardSizes(1884, 794, 'list', { list: 0.2 }), other: boardSizes(1884, 794, 'map', { list: 0.2 }), wide: boardSizes(1884, 794, 'list', { list: 0.9 }),
    tiny: boardSizes(1884, 794, 'list', { list: 0.001, right: 0.001 }), right: boardSizes(1884, 794, 'list', { right: 0.3 }), table: boardSizes(1884, 794, 'list', { table: 0.35 }),
    tableLeast: boardSizes(1884, 794, 'list', { table: 0.01 }), tableMost: boardSizes(1884, 794, 'list', { table: 0.9 }), under: boardSizes(1124, 541, 'list', { under: 0.4 }),
    small: boardSizes(1124, 541, 'list', { table: 0.19 }) },
  kept: savedSizes({ list: 0.2, right: 2, table: 'x', under: null, junk: 0.5 }), none: savedSizes(undefined),
  link: { before, strangers, told, shown: shown.length, opened },
}));
"""

print("== the list, the sizes and the World map's messages")
node = shutil.which("node")
if not node:
    print("(Node is not installed: not checked)")
else:
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "check.mjs")
        with open(js, "w", encoding="utf-8") as f:
            f.write(SCRIPT)
        urls = ["file:///" + os.path.join(ROOT, "world_monitor", name).replace(os.sep, "/").lstrip("/")
                for name in ("nm-areas.js", "nms.js", "atlas-link.js")]
        res = subprocess.run([node, js] + urls, capture_output=True, text=True, encoding="utf-8", timeout=30)
    if res.returncode != 0:
        check(False, "the files load in Node: %s" % res.stderr.strip()[-600:])
    else:
        o = json.loads(res.stdout)
        check(o["groups"] == [["Zulkheim", 3, 1, [2, 1]], ["Aragoneu", 1, 1, [3]], ["<Other>", 1, 0, [4]]],
              "areaGroups: the nations' regions first, their areas in the order given, NMs and how many are up: %s" % o["groups"])
        html = o["html"]
        check(html.count('data-list-region="') == 3 and html.count('data-zone="') == 2, "areaListHtml: only the open region's areas")
        check('class="nl-zone sel" data-zone="2" aria-current="true"' in html and "&#10003; 1" in html, "the picked area is marked, one with every NM beaten ticked")
        check("Aragoneu <span" in html and "Zulkheim <span" not in html, "a closed region says that you are in it")
        check("&lt;Other&gt;" in html and "<Other>" not in html, "names are written as text")
        check(o["open"] == [True, False, False, True, False], "isOpen: the picked region, or all of them; a click turns one round: %s" % o["open"])
        check(o["counts"] == {"1": [1, 1], "2": [0, 1], "3": [1, 1], "4": [1, 1]}, "zoneCounts: [shown, all], without those that never spawn: %s" % o["counts"])
        areas = [s["area"] for s in o["sizes"]]
        check(areas == [485, 719, 925, 1292] and not any(s["under"] for s in o["sizes"]), "boardSizes: the map as tall as the board, or what the columns leave: %s" % o["sizes"])
        for w, s in zip((1500, 1884, 2175, 2808), o["sizes"]):
            check(w - s["left"] - s["right"] - 24 - 18 - s["area"] >= 370, "the table keeps its room beside the map (%d px wide): %s" % (w, s))
        check(o["low"]["under"] and 200 <= o["low"]["area"] <= 900, "a small board: the table goes under the map: %s" % o["low"])
        check(o["map"]["left"] > o["sizes"][1]["left"] and o["map"]["right"] == o["sizes"][1]["right"], "with the world map the left column is wider")
        m = o["mine"]
        check(m["left"]["left"] == 377 and m["left"]["right"] == 413 and m["other"]["left"] == o["map"]["left"], "a left panel of your own width, for the list alone: %s" % m["left"])
        check(m["wide"]["left"] + m["wide"]["right"] + 24 + 430 == 1884 and m["wide"]["right"] == 240, "as wide as it goes: the others keep their least: %s" % m["wide"])
        check(m["tiny"]["left"] == 180 and m["tiny"]["right"] == 240, "and never under its own: %s" % m["tiny"])
        check(m["right"]["right"] == 565 and m["right"]["left"] == 280, "a right list of your own width: %s" % m["right"])
        check(abs(m["table"]["table"] - 659) <= 1 and m["tableLeast"]["area"] == 794 - 56 and m["tableMost"]["area"] == 160,
              "the table beside the map: the map takes the rest, up to the board's height: %s" % [m["table"], m["tableLeast"], m["tableMost"]])
        check(m["under"]["under"] and m["under"]["area"] == 216, "the map's height over the table: %s" % m["under"])
        check(not m["small"]["under"] and m["small"]["area"] == 282, "a small table of your own stays beside the map where it fits: %s" % m["small"])
        check(o["kept"] == {"list": 0.2} and o["none"] == {}, "kept sizes are checked: %s" % o["kept"])
        link = o["link"]
        check(link["before"] == 0 and link["strangers"] == 0, "nothing is told before the map says it is ready, and only its own word counts")
        check(link["told"] == [[{"wmSpot": {"zone": 5}}, "http://here"], [{"wmNmCounts": {"1": [1, 2]}}, "http://here"],
                               [{"wmNmCounts": {"1": [2, 2]}}, "http://here"]], "then the area asked for, and the numbers whenever they change: %s" % link["told"])
        check(link["shown"] == 1 and link["opened"] == [{"zone": 7}], "an area to show opens the map; the map's area opens its NMs: %s" % link["opened"])

print()
print("FAILED: %d" % len(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
