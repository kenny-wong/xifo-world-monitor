"""The item box of the Character page: what the client's record says of an item, the crafts and uses of an item
(world_monitor_item_book), the box the page writes (world_monitor/item-tip.js, run in Node), and the data file."""
import gzip
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import world_monitor_item_book as book      # noqa: E402
import world_monitor_items as items         # noqa: E402

FILE = next(p for p in (os.path.join(ROOT, d, "item_book.json.gz") for d in ("data", "world_monitor")) if os.path.isfile(p))


def record(kind, flags=0, stack=1, level=0, slots=0, races=0, jobs=0, skill=0):
    rec = bytearray(0x40)
    struct.pack_into("<HHHH", rec, 0x04, flags, 0, stack, kind)
    struct.pack_into("<HHHHI", rec, 0x10, level, slots, races, 0, jobs)
    rec[0x26] = skill
    return bytes(rec)


def recipe(result, levels=(), crystal=4096, parts=(640,), desynth=0):
    levels = list(levels) + [0] * (8 - len(levels))
    return [desynth, *levels, crystal, parts[0], result, sorted(set(parts))]


class BookTest(unittest.TestCase):
    def test_client_record(self):
        club = book.client_facts(record(book.WEAPON, book.RARE | book.EX, 1, 63, 3, 0x1FE, 0b110, 11))
        self.assertEqual(club, {"rare": True, "ex": True, "stack": 1, "t": 7, "lv": 63, "s": 3, "races": 0x1FE, "j": 0b11, "w": 11})
        # (an item that is no gear has other things in those places)
        self.assertEqual(book.client_facts(record(1, 0, 12, 99, 5, 5, 5, 5)), {"rare": False, "ex": False, "stack": 12})

    def test_crafts(self):
        name = lambda i: "item %d" % i
        rows = [recipe(650, (0, 2)), recipe(651, (0, 9)), recipe(652, (0, 74)), recipe(653, (0, 80)), recipe(660, (0, 0, 3)),
                recipe(670, (0, 0, 47), desynth=1), recipe(671, (5,), parts=(100, 640), desynth=1)]
        out = book.craft_uses(640, rows, [(3, 4, 100), (3, 3, 750), (0, 0, 24)], name)
        self.assertEqual(out, [
            {"k": "synth", "name": "Smithing", "n": 4, "lv": [2, 80], "eg": ["item 650", "item 651", "item 652"], "more": 1},
            {"k": "synth", "name": "Goldsmithing", "n": 1, "lv": [3, 3], "eg": ["item 660"], "more": 0},
            {"k": "desynth", "name": "Goldsmithing", "n": 1, "lv": [47, 47], "eg": ["item 670"], "more": 0},
            {"k": "guild", "name": "Fishing", "rank": "Amateur", "points": 24},
            {"k": "guild", "name": "Goldsmithing", "rank": "Novice", "points": 750}])
        self.assertEqual(book.craft_uses(4096, rows, [], name), [{"k": "crystal", "n": 5}])

    def test_uses_of_what_a_server_has(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "b.json.gz")
        uses = [["pop", "Some NM", 52, "???"], ["trade", "Nenne", "Whitegate"], ["quest", "A", "Bastok"],
                ["quest", "B", "Aht Urhgan"], ["mission", "C", "Zilart M4"], ["trade", "Bob", "Nowhere"]]
        rows = [recipe(650, (0, 2)), recipe(651, (0, 2), parts=(641, 640))]
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump({"uses": {"640": uses}, "areas": {"Whitegate": 50}, "recipes": rows, "kinds": {"640": [1, 38]}}, f)
        b = book.ItemBook(path)
        self.assertEqual(b.uses(640), uses)
        self.assertEqual([u[1] for u in b.uses(640, lambda z: z < 50, lambda exp: exp != "TOAU")], ["A", "C", "Bob"])
        self.assertEqual((len(b.recipes(640)), len(b.recipes(641)), len(b.recipes(4096)), b.recipes(1)), (2, 1, 2, []))
        self.assertEqual((b.kind(640), b.kind(2), b.guild(640), b.uses(2)), ((1, 38), (0, 0), [], []))
        self.assertEqual(book.ItemBook(path + "x").uses(640), [])               # no file: no uses

    def test_box(self):
        got = book.item_box(5, {"rare": True, "ex": False, "stack": 1, "lv": 0}, [], [], ({"name": "A", "desc": "b\n"}, None), None)
        self.assertEqual(got, {"id": 5, "en": "A", "ja": "", "desc": "b", "desc_ja": "", "icon": False, "uses": [], "crafts": [],
                               "rare": True, "stack": 1})

    def test_japanese_texts(self):
        self.assertEqual(items.decode_text("ソ\xef".encode("cp932", "ignore") + b"\xef\x1f+5", True), "ソ【火】+5")
        self.assertEqual(items.decode_text(b"\xef\x1f+5"), "[Fire]+5")

    def test_the_data_file(self):
        b = book.ItemBook(FILE)
        self.assertGreater(len(b._data()["uses"]), 1000)
        self.assertIn("pop", [u[0] for u in b.uses(1187)])                      # Bomb Queen Ash calls the Bomb Queen
        gil = {i for i in ("100", "1000", "3000", "5000", "10000") if i in b._data()["uses"]}
        self.assertEqual(gil, set())                                            # an amount of gil is no item


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageTest(unittest.TestCase):
    def node(self, script, *args):
        url = lambda *p: "file:///" + os.path.join(ROOT, *p).replace(os.sep, "/").lstrip("/")
        script = ("const m = await import(%s); globalThis.location = { hash: '', search: '' }; const nms = await import(%s); "
                  "const H = { ...await import(%s), usesLines: nms.usesLines }; const A = %s; console.log(JSON.stringify(%s));") % (
            json.dumps(url("world_monitor", "item-tip.js")), json.dumps(url("world_monitor", "nms.js")), json.dumps(url("atlas", "public", "js", "items.js")), json.dumps(args), script)
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertTrue(res.stdout.strip(), res.stderr)
        return json.loads(res.stdout)

    def test_words(self):
        out = self.node("[m.slotsText(3), m.slotsText(6144), m.slotsText(32, 'ja'), m.racesText(0x1fe), m.racesText(0x86), m.racesText(0x08), "
                        "m.racesText(0), m.racesText(6, 'ja'), m.whereText(A[0]), m.whereText({ bags: [], worn: [16, 17] })]",
                        {"bags": [{"bag": "Mog Safe", "n": 3}, {"bag": "Inventory", "n": 1}], "worn": [11, 12, 4]})
        self.assertEqual(out, ["Main/Sub", "Ear", "胴", "All Races", "Hume Mithra", "Elvaan ♂", "", "ヒューム",
                               "Mog Safe × 3, Inventory · equipped (Ear, Head)", "equipped (Linkshell)"])

    def test_box(self):
        box = {"id": 17440, "en": "Kraken <Club>", "ja": "クラーケンクラブ", "desc": "DMG:11", "desc_ja": "Ｄ11", "icon": True, "rare": True,
               "stack": 1, "t": 7, "w": 11, "s": 3, "races": 510, "j": 3, "lv": 63, "crafts": [{"k": "crystal", "n": 1}],
               "uses": [{"k": "pop", "nm": "Big NM", "zone": 5, "area": "There", "npc": "???", "i": 7}]
               + [{"k": "quest", "name": "Quest %d" % n, "area": "Bastok"} for n in range(9)]}
        row = {"bags": [{"bag": "Mog Safe", "n": 1}]}
        hover, kept, ja = self.node("[m.boxHtml(A[0], A[1], H), m.boxHtml(A[0], A[1], H, true), m.boxHtml(A[0], A[1], H, false, 'ja')]", box, row)
        for text in ("Kraken &lt;Club&gt;", "クラーケンクラブ", ">Rare<", "[Main/Sub] All Races", "DMG:11", "Lv 63 WAR / MNK", "Weapon · Club",
                     "Mog Safe", "+3 more (click the item)", 'data-goto-zone="5" data-goto-i="7"', "Click the item to keep"):
            self.assertIn(text, hover)
        self.assertNotIn(">Ex<", hover)
        self.assertNotIn("data-close", hover)
        for text in ("data-close", "Quest 8", "the crystal of 1 recipe", "bg-wiki.com/index.php?search=Quest%208"):
            self.assertIn(text, kept)
        self.assertNotIn("more (click", kept)
        self.assertIn("Ｄ11", ja)
        self.assertIn("[メイン/サブ] 全種族", ja)

    def test_crafts(self):
        eg = [{"en": "Bronze Ingot", "ja": "ブロンズインゴット"}]
        out = self.node("m.craftLines(A[0]).map((l) => l.replace(/<[^>]*>/g, ''))",
                        [{"k": "synth", "name": "Smithing", "n": 3, "lv": [2, 74], "eg": eg, "more": 2},
                         {"k": "desynth", "name": "Smithing", "n": 1, "lv": [9, 9], "eg": eg, "more": 0},
                         {"k": "guild", "name": "Smithing", "rank": "Novice", "points": 1750}])
        self.assertEqual(out, ["Craft Smithing Lv 2-74, 3 recipes: Bronze Ingot +2 more", "Desynth Smithing Lv 9, gives Bronze Ingot",
                               "Guild the Smithing guild takes it for points (Novice and up, 1,750 each)"])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
