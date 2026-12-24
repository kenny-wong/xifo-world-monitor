"""The NMs tab's column sorting (world_monitor/nm-sort.js, run in Node when it is installed) and its headers. No
server, database, game or screen.

    python tests/test_world_monitor_nm_sort.py
"""
import json
import os
import re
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


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


print("== headers")
html = read("world_monitor", "index.html")
table = html[html.index('<table id="nm-table"'):]
table = table[:table.index("</thead>")]
nms, own = read("world_monitor", "nms.js"), read("world_monitor", "nms-own.js")
keys = re.findall(r'data-sort="(\w+)"', table)
check(len(keys) == len(re.findall(r"<th[ >]", table)) >= 9, "every column of NMs here sorts: %s" % keys)
keys += re.findall(r'data-sort="(\w+)"', nms + own) + re.findall(r"STATE_COL = \{ key: '(\w+)'", own)
cases = {key for text in (nms, own) for key in re.findall(r"case '(\w+)':", re.search(r"function sortValue\(.*?\n\}", text, re.S).group())}
check(set(keys) == cases, "each header's key has its value in a sortValue (nms.js, nms-own.js), and no more: %s" % sorted(set(keys) ^ cases))

print("== nm-sort.js")
node = shutil.which("node")
if not node:
    print("(Node is not installed: nm-sort.js not checked)")
else:
    script = """const s = await import(process.argv[2]);
const rows = [{ n: 'b', v: 2 }, { n: 'none', v: null }, { n: 'a', v: 10 }, { n: 'c', v: 2 }, { n: 'blank', v: '' }, { n: 'nan', v: NaN }];
const by = (sort) => s.sortRows(rows, sort, (r, key) => r[key]).map((r) => r.n);
console.log(JSON.stringify({
  clicks: [s.nextSort(null, 'name'), s.nextSort({ key: 'name', dir: 1 }, 'name'), s.nextSort({ key: 'name', dir: -1 }, 'name'),
    s.nextSort({ key: 'name', dir: -1 }, 'lvl'), s.nextSort({ key: 'lvl', dir: -1 }, 'lvl'), s.nextSort({ key: 'lvl', dir: 1 }, 'lvl')],
  saved: [s.savedSort({ key: 'lvl', dir: -1, x: 1 }), s.savedSort({ key: 'lvl', dir: 2 }), s.savedSort('lvl'), s.savedSort(undefined)],
  own: by(null), up: by({ key: 'v', dir: 1 }), down: by({ key: 'v', dir: -1 }), text: by({ key: 'n', dir: 1 }),
  grids: s.sortRows(['G-10', 'G-8', 'F-12'], { key: 'x', dir: 1 }, (g) => g),
  lists: s.sortRows([[10, 12], [9, 75], [10, 11]], { key: 'x', dir: -1 }, (l) => l),
  untouched: rows.map((r) => r.n),
}));
"""
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "check_sort.mjs")
        with open(js, "w") as f:
            f.write(script)
        url = "file:///" + os.path.join(ROOT, "world_monitor", "nm-sort.js").replace(os.sep, "/").lstrip("/")
        res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "nm-sort.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check(o["clicks"] == [{"key": "name", "dir": 1}, {"key": "name", "dir": -1}, None,
                              {"key": "lvl", "dir": -1}, {"key": "lvl", "dir": 1}, None],
              "a header: one way, the other way, the table's own order; levels start high: %s" % o["clicks"])
        check(o["saved"] == [{"key": "lvl", "dir": -1}, None, None, None], "a kept sort is checked: %s" % o["saved"])
        check(o["own"] == ["b", "none", "a", "c", "blank", "nan"], "no sort: the table's own order")
        check(o["up"] == ["b", "c", "a", "none", "blank", "nan"], "numbers, ties kept, no value last: %s" % o["up"])
        check(o["down"] == ["a", "b", "c", "none", "blank", "nan"], "the other way, no value still last: %s" % o["down"])
        check(o["text"] == ["a", "b", "blank", "c", "nan", "none"], "texts: %s" % o["text"])
        check(o["grids"] == ["F-12", "G-8", "G-10"], "grid squares by their numbers: %s" % o["grids"])
        check(o["lists"] == [[10, 12], [10, 11], [9, 75]], "levels by lowest then highest: %s" % o["lists"])
        check(o["untouched"] == ["b", "none", "a", "c", "blank", "nan"], "the rows given are left as they were")

print()
print("FAILED: %d" % len(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
