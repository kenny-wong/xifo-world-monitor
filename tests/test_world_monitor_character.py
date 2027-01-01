"""(2.100.0) The Character and Teleports pages of My stats: every teleport point of a server and which ones a character
has (world_monitor_teleports), the jobs, key items and bags (/api/me/character), and the pages' own sums, from a stand-in
server folder's scripts and a stand-in database. With a server folder as argument its real files are read too."""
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
sys.path.insert(0, os.path.join(ROOT, "tests"))
SERVER = sys.argv[1] if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else None

import world_monitor as wm               # noqa: E402
import world_monitor_guide as guide      # noqa: E402
import world_monitor_teleports as tp     # noqa: E402
import world_monitor_travel as tv        # noqa: E402
from test_world_monitor_travel import FILES, bits, keyitems   # noqa: E402

MAWS = """local mawData =
{
    [xi.zone.LA_THEINE_PLATEAU] = { bit = 1, cs = { new = 1 }, dest = { -580, 0, 320, 0, 84 } },
    [xi.zone.BATALLIA_DOWNS_S]  = { bit = 1, cs = { new = 2 }, dest = {  420, 0,  20, 0, 102 } },
}
"""
WAYPOINTS = """local waypointInfo =
{
    [1] = { 1, 2, 3, { -165, -1, -29, 64, xi.zone.WESTERN_ADOULIN }, 4 }, -- Platea Triumphus
}
"""
ZONES = "    BATALLIA_DOWNS_S = 84,\n    WESTERN_ADOULIN = 256,\n"
KEYS = [["tp", 234, "home", "Home Point #1", -85, -64], ["tp", 236, "home", "Home Point #1", 0, 0],
        ["tp", 236, "home", "Home Point #2", 40, 20], ["tp", 100, "guide", "Survival Guide", -451, -218],
        ["tp", 108, "crag", "Teleport-Dem", 220, 300], ["tp", 102, "maw", "Cavernous Maw", 421, 21],
        ["tp", 84, "maw", "Cavernous Maw", -580, 321], ["boat", 1, "home", "x", 0, 0]]


class FakeDb:
    """Answers what the Teleports page asks of the database."""

    def __init__(self, **over):
        self.c = dict(nation=1, keys=b"", hp=bits(), guides=bits(), ways=b"", runic=0, maw=0, outposts=(0, 0, 0), vars={},
                      owners={0: 1, 1: 1}, unlocks=True)
        self.c.update(over)
        self.asked = 0

    def __call__(self, sql, params=()):
        c = self.c
        if "FROM chars WHERE charid" in sql:
            self.asked += 1
            return [(c["nation"], c["keys"])]
        if "FROM chars WHERE charname" in sql:
            return [(7,)] if params[0] == "Tester" else []
        if "char_unlocks" in sql:
            return [(c["hp"], c["guides"], c["ways"], c["runic"], c["maw"], *c["outposts"])] if c["unlocks"] else []
        if "char_vars" in sql:
            return list(c["vars"].items())
        if "conquest_system" in sql:
            return list(c["owners"].items())
        raise AssertionError(sql)


def make_server(folder):
    files = dict(FILES, **{"scripts/globals/maws.lua": MAWS, "scripts/globals/waypoint.lua": WAYPOINTS})
    files["scripts/enum/zone.codegen.lua"] = files["scripts/enum/zone.codegen.lua"].replace("}", ZONES + "}")
    for name, text in files.items():
        path = os.path.join(folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


class TeleportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = tempfile.mkdtemp()
        make_server(cls.server)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.server, True)

    def teleports(self, clock=None, **over):
        db = FakeDb(**over)
        travel = tv.Travel(self.server, db)
        t = tp.Teleports(travel, db, *([clock] if clock else []))
        t.db = db
        t._points = tp.build_points(travel.static(), tp.parse_maws(MAWS, {"LA_THEINE_PLATEAU": 102, "BATALLIA_DOWNS_S": 84}),
                                    tp.parse_waypoints(WAYPOINTS, {"WESTERN_ADOULIN": 256}), KEYS)
        return t

    def have(self, **over):
        return {(p["kind"], p["zone"], p["name"]) for p, have, _ in self.teleports(**over).states(7) if have}

    def notes(self, kind, **over):
        return {p["zone"]: note for p, _, note in self.teleports(**over).states(7) if p["kind"] == kind}

    def test_every_point_once(self):
        points = self.teleports().points()
        self.assertEqual([(p["kind"], p["zone"]) for p in points],
                         [("home", 234), ("home", 236), ("guide", 100), ("guide", 103), ("outpost", 100), ("outpost", 103),
                          ("crag", 102), ("crag", 108), ("runic", 79), ("maw", 102), ("waypoint", 256)])
        self.assertEqual([p["name"] for p in points if p["kind"] == "waypoint"], ["Platea Triumphus"])

    def test_nothing_unlocked(self):
        self.assertEqual(self.have(), set())
        self.assertEqual(self.have(unlocks=False), set())          # a character that never touched one

    def test_unlocked(self):
        self.assertEqual(self.have(hp=bits(35)), {("home", 236, "Home Point #2")})
        self.assertEqual(self.have(guides=struct.pack("<4I", 1, 2, 0, 0)),
                         {("guide", 100, "Survival Guide"), ("guide", 103, "Survival Guide")})
        self.assertEqual(self.have(keys=keyitems(353)), {("crag", 108, "Teleport-Dem")})
        self.assertEqual(self.have(ways=bytes([16])), {("waypoint", 256, "Platea Triumphus")})
        self.assertEqual(self.have(runic=1 << 1), {("runic", 79, [p["name"] for p in self.teleports().points() if p["kind"] == "runic"][0])})
        self.assertEqual(self.have(maw=1 << 1), {("maw", 102, "Cavernous Maw")})

    def test_a_menu_s_favourites_are_not_unlocked_points(self):
        self.assertEqual(self.have(hp=bits() [:16] + b"\xff" * 40), set())

    def test_outposts_go_by_nation(self):
        ronfaure = 1 << 5
        self.assertEqual(self.have(outposts=(0, ronfaure, 0)), {("outpost", 100, "Outpost")})
        self.assertEqual(self.have(outposts=(ronfaure, 0, ronfaure)), set())     # unlocked for another nation
        self.assertEqual(self.notes("outpost", owners={0: 0, 1: 3}),
                         {100: "closed while the region is held by San d'Oria", 103: "closed while the region is held by the beastmen"})
        self.assertEqual(self.notes("outpost"), {100: "", 103: ""})

    def test_hardcore_rules_are_told(self):
        self.assertTrue(all(self.notes("home", vars={"[HC]Mode": 2}).values()))
        self.assertFalse(any(self.notes("home").values()))

    def test_expansions_that_are_off(self):
        off = lambda zone: zone not in (84, 256)
        kinds = lambda out: {p["kind"] for la in out["lands"] for r in la["regions"] for a in r["areas"] for p in a["points"]}
        self.assertEqual(kinds(self.teleports().of(7, off)), {"home", "guide", "outpost", "crag", "runic"})
        self.assertEqual(kinds(self.teleports().of(7)), set(tp.KINDS))
        self.assertIn("maw", kinds(self.teleports(maw=1 << 1).of(7, off)))       # one you have is always listed

    def test_by_land_and_region(self):
        out = self.teleports(hp=bits(0)).of(7, area_names={234: "Bastok Mines"}, region_ja={"Bastok": "JA"})["lands"]
        self.assertEqual([la["name"] for la in out], ["San d'Oria", "Bastok", "Aht Urhgan", "Adoulin"])
        bastok = [r for r in out[1]["regions"] if r["name"] == "Bastok"][0]
        self.assertEqual(bastok["ja"], "JA")
        mines = [a for a in bastok["areas"] if a["zone"] == 234][0]
        spot = mines["points"][0].pop("spot")
        self.assertEqual(mines, {"zone": 234, "area": "Bastok Mines", "points": [{"kind": "home", "name": "Home Point #1", "have": True}]})
        with open(os.path.join(tp.ATLAS, "game", "mobs", "234.json"), encoding="utf-8") as f:
            self.assertEqual(spot, next(t for t in json.load(f)["tp"] if t[1] == "Home Point #1")[2:6])

    def test_spots_on_the_area_s_map(self):
        """(2.127.0) Where a click shows each point: its mark, else where it puts you."""
        t, asked = self.teleports(), []

        def place(zone, pos):
            asked.append((zone, *pos))
            return {"map": 0, "c": [224.5, 291.8], "grid": "G-9"} if zone == 100 else {}

        spot = {(p["kind"], p["zone"]): t.spot(p, place) for p in t.points()}
        self.assertEqual(spot["outpost", 100], [0, 224.5, 291.8, "G-9"])
        self.assertIsNone(spot["outpost", 103])                                  # no map has it
        self.assertEqual({zone for zone, *_ in asked}, {p["zone"] for p in t.points() if not p["marks"]})
        with open(os.path.join(tp.ATLAS, "game", "mobs", "102.json"), encoding="utf-8") as f:
            maw = next(m for m in json.load(f)["tp"] if m[0] == "maw")
        self.assertEqual(spot["maw", 102], maw[2:6])                             # the end in the page's own area

    def test_runic_portals_stand_on_their_own_floor(self):
        """Caedarva Mire's two are on different maps: the nearest portal on its own floor counts."""
        here = {1: (350, 290), 2: (456, 372)}
        self.assertEqual(tp.Teleports._portal_spot(79, 0, 0, lambda zone, m, x, z: here[m])[0], 1)
        here = {1: (195, 198), 2: (300, 280)}
        self.assertEqual(tp.Teleports._portal_spot(79, 0, 0, lambda zone, m, x, z: here[m])[0], 2)
        self.assertIsNone(tp.Teleports._portal_spot(79, 0, 0, lambda *at: (None, None)))

    def test_marks_of_the_world_map(self):
        t = self.teleports(hp=bits(35), maw=1 << 1)
        self.assertEqual(t.marks("Tester"), {"234:home:0": 0, "236:home:1": 1, "100:guide:0": 0, "108:crag:0": 0,
                                             "84:maw:0": 1, "102:maw:0": 1})
        self.assertEqual(self.teleports().marks("Tester", lambda: lambda zone: zone not in (84, 234)),
                         {"236:home:1": 0, "100:guide:0": 0, "108:crag:0": 0})
        self.assertEqual(self.teleports().marks("Nobody"), {})

    def test_marks_are_kept_for_a_while(self):
        now = [0.0]
        t = self.teleports(clock=lambda: now[0])
        t.marks("Tester")
        t.marks("Tester")
        self.assertEqual(t.db.asked, 1)
        now[0] = tp.TTL_S + 1
        t.marks("Tester")
        self.assertEqual(t.db.asked, 2)


class CharacterTests(unittest.TestCase):
    def test_key_items_held(self):
        blob = bytearray(keyitems(8, 511, 512, 3073))
        blob[64] = 255                                              # "seen", not held
        self.assertEqual(tp.key_items_held(bytes(blob)), [8, 511, 512, 3073])
        self.assertEqual(tp.key_items_held(None), [])

    def test_jobs_shown_are_the_unlocked_ones(self):
        db = wm.Database.__new__(wm.Database)
        n = len(wm.JOBS) - 1
        # WAR and WHM unlocked; MNK has a level but is not unlocked
        db.query = lambda sql, params=(): [(1 << 1 | 1 << 3, 60, 44, 5) + (0,) * (n - 3)]
        self.assertEqual(db.all_jobs(7), {"WAR": 60, "WHM": 5})
        db.query = lambda sql, params=(): []
        self.assertEqual((db.all_jobs(7), db.rank_points(7)), ({}, None))

    def test_every_open_bag_is_listed(self):
        db = wm.Database.__new__(wm.Database)
        db.query = lambda sql, params=(): [(0, 42), (8, 2), (2, 3)] if "char_inventory" in sql else \
            [(80, 70, 0, 80, 80, 80, 80, 80, 0, 0, 0, 0, 0, 0)]
        bags = guide.open_bags(*db.bag_slots(7))
        self.assertEqual([(b["bag"], b["used"], b["size"]) for b in bags],
                         [("Inventory", 42, 80), ("Mog Safe", 0, 70), ("Mog Safe 2", 0, 70), ("Storage", 3, None), ("Mog Satchel", 0, 80),
                          ("Mog Sack", 0, 80), ("Mog Case", 0, 80), ("Mog Wardrobe", 2, 80), ("Mog Wardrobe 2", 0, 80)])
        self.assertEqual(guide.open_bags({3: 1}, {3: 50, 17: 10}), [{"bag": "Temporary", "used": 1, "size": 50}])
        self.assertEqual(sorted(guide.BAG_ORDER), sorted(guide.BAGS))

    def test_the_answer(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        make_server(os.path.join(tmp, "server"))
        mon = wm.Monitor({"server_dir": os.path.join(tmp, "server")}, perf_csv=os.path.join(tmp, "perf.csv"),
                         atlas_dir=os.path.join(tmp, "atlas"), stats_dir=os.path.join(tmp, "stats"),
                         online_dir=os.path.join(tmp, "online"))

        class Db:
            chars = [{"id": 7, "name": "Tester"}]
            query = staticmethod(FakeDb(hp=bits(0)))
            players = lambda self: self.chars
            char_stats = lambda self, cid: {"rank": 2}
            gil_and_keys = lambda self, cid: (541, keyitems(8))
            bags = lambda self, cid: [(4096, 0, 3), (4096, 5, 9)]
            worn = lambda self, cid: [(4096, 12), (4096, 4), (9, 0)]
            bag_slots = lambda self, cid: ({0: 1, 5: 1}, {0: 80, 5: 80, 10: 80, 11: 0})
            all_jobs = lambda self, cid: {"WAR": 60}
            rank_points = lambda self, cid: 4000
            zones = lambda self: {234: "Bastok Mines"}
            fame = lambda self, cid: {"sandoria": 100, "bastok": 300, "windurst": 20, "norg": 0, "adoulin": 60}
        mon.db = Db()
        mon.travel.query = mon.teleports.query = Db.query
        out = mon.character(99)                                     # not one of yours: your first
        self.assertEqual((out["char"], out["gil"], out["rank"], out["rankpoints"], out["jobs"]), (7, 541, 2, 4000, {"WAR": 60}))
        self.assertEqual([k["id"] for k in out["keyitems"]], [8])
        self.assertEqual([(i["id"], i["count"], i["bags"]) for i in out["items"]],
                         [(4096, 12, [{"bag": "Inventory", "n": 3}, {"bag": "Mog Satchel", "n": 9}])])
        self.assertEqual(out["bags"], [{"bag": "Inventory", "used": 1, "size": 80}, {"bag": "Mog Satchel", "used": 1, "size": 80},
                                       {"bag": "Mog Wardrobe 2", "used": 0, "size": 80}])
        self.assertEqual(out["items"][0]["worn"], [4, 12])            # by equipment slot; (9 is not in the bags)
        self.assertTrue(out["teleports"]["lands"])
        fame = lambda: {r["key"]: (r["points"], r["rank"], r["next"]) for r in mon.fame(7)}
        self.assertEqual(fame(), {"sandoria": (100, 2, 125), "bastok": (300, 4, 325), "windurst": (20, 1, 50), "jeuno": (210, 3, 225),
                                  "selbina": (266, 4, 325), "norg": (0, 1, 50), "adoulin": (60, 2, 125)})
        self.assertEqual([r["key"] for r in out["fame"]], list(fame()))
        json.dumps(out)
        self.assertEqual(mon.teleport_marks([{"name": "Tester"}])["Tester"]["234:home:0"], 1)
        # the item box: the server's own values, a recipe of content it has off left out; without a database none
        settings = os.path.join(tmp, "server", "settings", "main.lua")
        os.makedirs(os.path.dirname(settings), exist_ok=True)
        with open(settings, "w", encoding="utf-8") as f:
            f.write("xi.settings.main = {\n    RESTRICT_CONTENT = 1,\n    ENABLE_SOA = 0,\n    ENABLE_ROV = 0,\n}\n")
        # before Rhapsodies a rank takes more points, by the server's era module; no Adoulin while it is off
        self.assertEqual(fame()["bastok"], (300, 4, 325))           # (a server without that module)
        era = os.path.join(tmp, "server", "modules", "era", "lua", "data")
        os.makedirs(era)
        with open(os.path.join(era, "fame_rank_points.lua"), "w", encoding="utf-8") as f:
            f.write("xi.data.fame.rankPoints =\n{\n%s}\nfameConversionPoints = { [1] = 0 }\n" % "".join(
                "    [%d] = %d,\n" % r for r in enumerate((0, 200, 500, 900, 1300, 1700, 1950, 2200, 2450), 1)))
        self.assertEqual((fame()["bastok"], "adoulin" in fame()), ((300, 2, 500), False))
        mon.db.fame = lambda cid: None
        self.assertEqual(mon.fame(7), [])
        mon.db.item_facts = lambda iid: {"t": 1, "c": 38, "stack": 12, "rare": True}
        made = lambda result, tag: (0, 0, 2, 0, 0, 0, 0, 0, 0, 4096, 640, result, tag)
        mon.db.item_recipes = lambda iid, ok: wm.Database.item_recipes(mon.db, iid, ok)
        mon.db.query = lambda sql, params=(): [made(649, None), made(650, "SOA")] if "synth_recipes" in sql else [(2, 0, 9)]
        box = mon.item_box(640)
        self.assertEqual((box["stack"], box["rare"], box["c"]), (12, True, 38))
        self.assertEqual([(c["k"], c["name"], c.get("n")) for c in box["crafts"]], [("synth", "Smithing", 1), ("guild", "Smithing", None)])
        json.dumps(box)
        del mon.db.item_facts
        self.assertEqual(mon.item_box(1187)["crafts"], [])
        self.assertIsNone(mon.item_box(65000))
        mon.db.chars = []
        self.assertEqual(mon.character(), {"char": None})


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageTests(unittest.TestCase):
    def node(self, page, script, *args):
        url = "file:///" + os.path.join(ROOT, "world_monitor", page).replace(os.sep, "/").lstrip("/")
        script = "const m = await import(%s); const A = %s; console.log(JSON.stringify(%s));" % (json.dumps(url), json.dumps(args), script)
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30,
                             encoding="utf-8")
        self.assertTrue(res.stdout.strip(), res.stderr)
        return json.loads(res.stdout)

    def test_teleports(self):
        points = [{"kind": "home", "name": "Home Point #1", "have": True}, {"kind": "home", "name": "Home Point #2", "have": False},
                  {"kind": "outpost", "name": "Outpost", "have": True, "level": 10, "note": "closed while the region is held by Bastok"}]
        lands = [{"name": "Bastok", "regions": [{"name": "Gustaberg", "ja": "JA", "areas": [{"zone": 234, "area": "Mines", "points": points}]}]}]
        names = "((l) => m.allPoints(l).map((p) => m.shortName(p)))"
        out = self.node("teleports.js", "[m.tally(m.allPoints(A[0])), m.kindsOf(A[0]), %s(m.pickTeleports(A[0], 'all', 'missing', '')), "
                        "%s(m.pickTeleports(A[0], 'home', 'have', '')), %s(m.pickTeleports(A[0], 'outpost', 'all', 'gusta ja')), "
                        "m.pickTeleports(A[0], 'all', 'all', 'nowhere').length, m.pointTitle(m.allPoints(A[0])[2])]" % (names, names, names), lands)
        self.assertEqual(out, [{"have": 2, "of": 3, "known": 3}, ["all", "home", "outpost"], ["HP #2"], ["HP #1"], ["Outpost"], 0,
                               "Outpost: unlocked, from level 10 (closed while the region is held by Bastok)"])

    def test_character(self):
        items = [{"id": 1, "en": "Fire Crystal", "ja": "FC", "count": 12, "bags": [{"bag": "Mog Sack", "n": 9}, {"bag": "Inventory", "n": 3}]},
                 {"id": 2, "en": "Potion", "ja": "", "count": 1, "bags": [{"bag": "Mog Case", "n": 1}]}]
        out = self.node("character.js", "[m.bagLabel({ bag: 'Mog Sack', used: 0, size: 80 }), m.bagLabel({ bag: 'Storage', used: 3, size: null }), m.inBag(A[0], '').length, m.inBag(A[0], 'Mog Sack').map((i) => [i.id, i.count]), "
                        "m.findRows(A[0], 'crys fire').map((i) => i.id), m.findRows(A[0], 'fc').length, m.findRows(A[0], '').length]", items)
        self.assertEqual(out, ["Mog Sack (0 / 80)", "Storage (3)", 2, [[1, 9]], [1], 1, 2])


@unittest.skipUnless(SERVER, "no server folder given")
class RealServerTests(unittest.TestCase):
    def test_the_scripts_are_read(self):
        t = tp.Teleports(tv.Travel(SERVER, None), None)
        n = {kind: sum(p["kind"] == kind for p in t.points()) for kind in tp.KINDS}
        self.assertGreater(n["home"], 100)
        self.assertGreater(n["guide"], 80)
        self.assertGreater(n["waypoint"], 40)
        self.assertEqual((n["outpost"], n["crag"], n["runic"], n["maw"]), (18, 9, 6, 9))
        marks = [(p["kind"], m) for p in t.points() for m in p["marks"]]
        self.assertEqual(len(marks), len(set(marks)))              # no mark stands for two points
        listed = {r for _, regions in tp.LANDS for r in regions}
        self.assertEqual({t.zones()[p["zone"]][0] for p in t.points()} - listed, set())


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
