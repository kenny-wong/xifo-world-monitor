"""The Magic page of My stats: the client's spell table, what the page is sent, and the page's lists (in Node).

    python tests/test_world_monitor_spells.py
"""
import gzip
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)

import world_monitor_spells as spells  # noqa: E402

PASSED, FAILED = 0, 0


def check(ok, what):
    global PASSED, FAILED
    if ok:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL  " + what)


def record(sid, skill, levels):
    """A spell record as the client's file holds it: the bytes rotated the other way than decode() turns them."""
    plain = bytearray(spells.RECORD)
    struct.pack_into("<H", plain, 0, sid)
    struct.pack_into("<H", plain, 8, skill)
    struct.pack_into("<%dh" % (len(spells.JOBS) + 1), plain, 14,
                     *([-1] + [levels.get(j, -1) for j in spells.JOBS]))
    bits = lambda b: bin(b).count("1")
    shift = (7, 1, 6, 2, 5)[abs(bits(plain[2]) - bits(plain[11]) + bits(plain[12])) % 5]
    return bytes(((b << shift) | (b >> (8 - shift))) & 0xFF for b in plain)


def section(name, body):
    size = (16 + len(body) + 15) // 16
    return (name + struct.pack("<I", size << 7) + bytes(8) + body).ljust(size * 16, b"\0")


print("== the client's spell table")
rows = {1: (33, {"WHM": 1, "RDM": 3, "PLD": 5}), 2: (33, {"RDM": 1200}), 3: (43, {})}
body = b"".join(record(i, *rows[i]) if i in rows else bytes(spells.RECORD) for i in range(4))
data = section(b"menu", bytes(32)) + section(b"mgc_", body) + section(b"end ", b"")
table = spells.spell_table(data)
check(table.get(1) == {"jobs": {"WHM": 1, "RDM": 3, "PLD": 5}, "skill": 33}, "job levels of a spell: %r" % table.get(1))
check(table.get(2, {}).get("jobs") == {"RDM": 1200}, "a job point level is kept")
check(3 not in table and 0 not in table, "a spell no job can learn is left out")
check(spells.spell_table(b"") == {} and spells.spell_table(section(b"menu", bytes(32))) == {}, "no table, no spells")

print("== what is held")
parts = {8193: {"slot": 1}, 8225: {"slot": 2}, 8449: {"slot": 3}, 8501: {"slot": 3}}
attachments = bytearray(32)
attachments[0x01 // 8] |= 1 << (0x01 % 8)
check(spells.held_parts(parts, 1 << 1, 1 << 1, bytes(attachments)) == {8193, 8225, 8449}, "heads, frames, attachments")
check(spells.held_parts(parts, 0, 0, b"") == set(), "nothing unlocked")
check(spells.bit(b"\x02", 1) and not spells.bit(b"\x02", 0) and not spells.bit(b"\x02", 99) and not spells.bit(b"", 0),
      "bits, the lowest first")

print("== what the page is sent")


class Book:
    spells = {
        1: {"n": "cure", "g": "white", "jobs": {"WHM": 1, "SCH": 5}, "x": "", "i": 4609, "w": [
            ["shop", 10, "Ann", 67, "", ""], ["shop", 99, "Bob", 68, "", ""], ["shop", 10, "Cid", 1, "wotg", ""],
            ["quest", "A Quest", "wotg"], ["mission", "A Mission", ""], ["chest", 10, "acp"], ["chest", 10],
            ["battle", "A fight", 99], ["trade", "Sparks of Eminence"], ["cipher", 500]]},
        2: {"n": "cure_vi", "g": "white", "jobs": {"WHM": 80}, "x": "", "w": []},
        3: {"n": "later", "g": "black", "jobs": {"BLM": 5}, "x": "soa", "w": []},
        900: {"n": "friend", "g": "trust", "jobs": {"WHM": 1}, "x": "", "w": []},
    }
    rolls = {98: {"n": "fighters_roll", "lv": 49, "x": "toau", "w": []}}
    puppet = {8193: {"n": "harlequin_head", "slot": 1, "w": [["npc", 10, "Ghatsad"]]}}


class Client:
    spells = {1: {"jobs": {"WHM": 2}, "skill": 33}, 4: {"jobs": {"BLM": 9}, "skill": 36},
              5: {"jobs": {"BLM": 9}, "skill": 36}}
    spell_names = {1: ("Cure", "ja"), 4: ("Fire", "ja")}
    ability_names = {610: ("Fighter's Roll", "ja")}


out = spells.page(Book, Client, {2}, None, {8193}, enabled=lambda tag: tag not in ("wotg", "soa", "acp", "roe"),
                  zone_ok=lambda z: z != 99, areas={10: {"en": "Town", "ja": "machi"}}, max_level=75, trusts=False)
got = {(e["k"], e["id"]): e for e in out["entries"]}
cure = got.get(("s", 1)) or {}
check(cure.get("j") == {"WHM": 1}, "a job of an expansion that is off is left out: %r" % cure.get("j"))
check([w[0] for w in cure.get("w", [])] == ["shop", "mission", "chest", "cipher"],
      "ways that are closed are left out: %r" % [w[0] for w in cure.get("w", [])])
check(cure.get("h") == 0 and cure.get("en") == "Cure" and cure.get("ja") == "ja", "names and not held")
check(cure.get("key") == {"WHM": "your main heal"} and "key" not in got[("s", 2)], "important, for the jobs that can learn it")
check(cure.get("i") == 4609 and got[("s", 2)]["i"] == 0 and got[("p", 8193)]["i"] == 8193, "the item with the icon")
check(cure["w"][-1] == ["cipher", "Item 500", ""], "a Trust cipher is named")
check(got.get(("s", 2), {}).get("h") == 1 and got[("s", 2)]["j"] == {}, "a held spell over the level cap still shows")
check(("s", 3) not in got and ("s", 900) not in got, "content that is off and Trusts that are off are left out")
check(got.get(("r", 98), {}).get("h") is None and got[("r", 98)]["en"] == "Fighter's Roll", "rolls: not known")
check(got.get(("p", 8193), {}).get("h") == 1 and got[("p", 8193)]["c"] == "head", "an automaton part held")
check(out["known"] == {"s": True, "r": False, "p": True}, "what can be told: %r" % out["known"])
check(out["areas"] == {"10": ["Town", "machi"]}, "the areas the ways name: %r" % out["areas"])

mine = spells.page(Book, Client, None, client_levels=True, areas={})
got = {(e["k"], e["id"]): e for e in mine["entries"]}
check(got.get(("s", 1), {}).get("j") == {"WHM": 2} and got[("s", 1)]["h"] is None, "the client's job levels")
check(got.get(("s", 4), {}).get("c") == "black", "a spell only the client has, by its skill")
check(("s", 5) not in got, "a spell the client has no name of is left out")
check(mine["known"]["s"] is False, "spells not known")
check(spells.words("cure_ii") == "Cure II" and spells.words("fighters_roll") == "Fighters Roll", "names from the server's")

print("== the server's settings")
with tempfile.TemporaryDirectory() as tmp:
    os.makedirs(os.path.join(tmp, "settings", "default"))
    with open(os.path.join(tmp, "settings", "default", "main.lua"), "w") as f:
        f.write("    MAX_LEVEL = 99,\n    ENABLE_TRUST_CASTING = 1,\n")
    with open(os.path.join(tmp, "settings", "main.lua"), "w") as f:
        f.write("    MAX_LEVEL = 75, -- the cap\n")
    check(spells.server_setting(tmp, "MAX_LEVEL") == 75, "its own setting first")
    check(spells.server_setting(tmp, "ENABLE_TRUST_CASTING", 0) == 1, "else the default")
    check(spells.server_setting(tmp, "NONE_SUCH", 3) == 3, "else what is asked for")

print("== the book that comes with the program")
paths = [p for p in (os.path.join(ROOT, d, "spell_book.json.gz") for d in ("data", "world_monitor")) if os.path.isfile(p)]
check(bool(paths) or os.path.isfile(os.path.join(ROOT, "tools", "make_data.py")),
      "spell_book.json.gz is there (a program that builds its data may not have it yet)")
for path in paths:
    with open(path, "rb") as f:
        book = json.loads(gzip.decompress(f.read()))
    kinds = {w[0] for part in ("spells", "rolls", "puppet") for e in book[part].values() for w in e["w"]}
    check(len(book["spells"]) > 500 and len(book["rolls"]) > 20 and len(book["puppet"]) > 100, "spells, rolls, parts")
    names = {e["n"] for part in ("spells", "rolls") for e in book[part].values()}
    unknown = sorted(set(spells.key_spells.KEY) - names)
    check(not unknown, "every important spell is one the game has: %r" % unknown)
    check(kinds <= {"shop", "drop", "quest", "mission", "battle", "npc", "craft", "chest", "trade", "blue",
                    "reservoir", "cipher"}, "only ways the page can say: %r" % sorted(kinds))

print("== the page's lists (Node)")
node = shutil.which("node")
if node:
    script = """
const m = await import(process.argv[1]);
const e = (id, c, j, h, k = 's') => ({ k, id, en: 'Spell ' + id, ja: '', c, j, h, w: [] });
const all = [e(1, 'white', { WHM: 1, RDM: 3 }, 1), e(2, 'white', { WHM: 30 }, 0), e(3, 'black', { BLM: 5 }, 0),
  e(4, 'trust', { WHM: 1 }, 0), e(5, 'roll', { COR: 8 }, null, 'r')];
const mine = { WHM: 20, BLM: 10 };
const lists = m.lists(all, mine);
const area = (z) => 'Area' + z;
console.log(JSON.stringify({
  ids: lists.map((l) => l.id), whm: lists.find((l) => l.id === 'WHM'), cor: lists.find((l) => l.id === 'COR'),
  all: lists[0], missing: m.groups(all, 'all', { show: 'missing' }).map((g) => [g.c, g.entries.map((x) => x.id)]),
  ready: m.groups(all, 'all', { onlyReady: true, mine }).flatMap((g) => g.entries.map((x) => x.id)),
  text: m.groups(all, 'all', { text: 'spell 2' }).flatMap((g) => g.entries.map((x) => x.id)),
  icons: [m.iconHtml({ i: 4609 }), m.iconHtml({ i: 0 })],
  key: [m.keyFor({ key: { WHM: 'heal', PLD: 'aggro' } }, 'PLD'), m.keyFor({ key: { WHM: 'heal' } }, 'all'), m.keyFor({ key: { WHM: 'heal' } }, 'trust'),
    m.groups([{ ...e(7, 'white', { WHM: 1 }, 0), key: { WHM: 'heal' } }, e(8, 'white', { WHM: 1 }, 0)], 'WHM', { onlyKey: true }).flatMap((g) => g.entries.map((x) => x.id))],
  keynote: m.keyNote([{ ...e(7, 'white', { WHM: 1 }, 0), key: { WHM: 'heal' } }, { ...e(8, 'white', { WHM: 9 }, 0), key: { WHM: 'heal' } }], 'WHM', { WHM: 5 }),
  why: m.tipHtml({ en: 'Cure', ja: '', w: [] }, area, false, [['WHM', 'your <heal>'], ['PLD', 'your <heal>']]),
  learn: [m.learnState(e(9, 'white', { WHM: 5 }, 0), 'WHM', { WHM: 5 }), m.learnState(e(9, 'white', { WHM: 6 }, 0), 'WHM', { WHM: 5 }),
    m.learnState(e(9, 'white', { WHM: 1 }, 1), 'WHM', { WHM: 5 }), m.learnState(e(9, 'trust', { WHM: 1 }, 0), 'trust', {})],
  notes: [m.levelNote({ id: 'RDM', name: 'Red Mage', level: 36, have: 1, of: 9, now: 3 }),
    m.levelNote({ id: 'BLU', name: 'Blue Mage', level: 0, have: 0, of: 9, now: 0 })],
  tips: [m.tipHtml({ en: 'Cure', ja: '', w: [['npc', 1, 'Guy']] }, area), m.tipHtml({ en: 'X', ja: '', w: [] }, area, true)],
  lines: m.wayLines([['shop', 1, 'Ann', 100, '', ''], ['shop', 2, 'Ann', 100, '', ''], ['drop', 1, 'Bat', 5],
    ['drop', 2, 'Bat', 5], ['blue', 1, 'Bee', 1, 2, 0], ['blue', 2, 'Bee', 1, 2, 0], ['quest', '<b>', ''],
    ['craft', 'Cooking', 3], ['chest', 1], ['npc', 1, 'Guy'], ['trade', 'Sparks'], ['battle', 'Fight', 1],
    ['mission', 'Go', ''], ['reservoir', 1], ['cipher', 'Cipher: A', '']], area),
}));
"""
    url = "file:///" + os.path.join(ROOT, "world_monitor", "magic.js").replace("\\", "/").lstrip("/")
    res = subprocess.run([node, "--input-type=module", "-e", script, url], capture_output=True, text=True,
                         encoding="utf-8")
    check(res.returncode == 0, "magic.js runs in Node: %s" % res.stderr[:600])
    if res.returncode == 0:
        r = json.loads(res.stdout)
        check(r["ids"] == ["all", "WHM", "BLM", "RDM", "COR", "trust"], "the lists, only those with something: %r" % r["ids"])
        check((r["whm"]["have"], r["whm"]["of"], r["whm"]["now"]) == (1, 2, 0), "White Mage's count: %r" % r["whm"])
        check(r["cor"]["unknown"] and (r["all"]["have"], r["all"]["of"]) == (1, 3), "not known; spells only in All")
        check(r["missing"] == [["white", [2]], ["black", [3]]], "missing: %r" % r["missing"])
        check(r["ready"] == [3], "what your level allows: %r" % r["ready"])
        check(r["text"] == [2], "search by name")
        lines = " | ".join(r["lines"])
        check(len(r["lines"]) == 12, "a line for each kind of way: %d" % len(r["lines"]))
        check(lines.count("<b>Ann</b>") == 1 and "Area1 or Area2" in lines, "a shopkeeper once, with both areas")
        check(lines.count("<b>Bat</b>") == 1 and lines.count("<b>Bee</b>") == 1, "a monster once, with both areas")
        check("&lt;b&gt;" in lines, "names are escaped")
        check('src="/api/item/icon?id=4609"' in r["icons"][0] and "<svg" in r["icons"][1],
              "the item's icon, else a plain scroll")
        check(r["key"] == [[["PLD", "aggro"]], [["WHM", "heal"]], [], [7]], "important for the list shown: %r" % r["key"])
        check("<b>2</b> you are missing" in r["keynote"] and "1</b> of them" in r["keynote"], "the important ones at the top")
        check("Important for White Mage, Paladin: your &lt;heal&gt;" in r["why"], "the box says why")
        check(r["learn"] == ["now", "later", "", ""], "learn now, level too low, or no mark")
        check("Red Mage Lv 36" in r["notes"][0] and "no Blue Mage level" in r["notes"][1], "the note about your level")
        check("Guy" in r["tips"][0] and "data-close" not in r["tips"][0] and "No way" in r["tips"][1] and "data-close" in r["tips"][1],
              "the box of how to get one")
else:
    print("skipped: Node is not installed")

print("\n%d passed, %d failed" % (PASSED, FAILED))
sys.exit(1 if FAILED else 0)
