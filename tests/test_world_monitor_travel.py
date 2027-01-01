"""(2.98.0) The World map's "Suggest route": what a character may use (world_monitor_travel), from a stand-in server
folder's scripts and a stand-in database. With a server folder as argument the parsers are also run on its real files."""
import os
import shutil
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import world_monitor_travel as tv   # noqa: E402

SERVER = sys.argv[1] if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else None

FILES = {
    "scripts/enum/zone.codegen.lua": """xi.zone =
{
    WEST_RONFAURE = 100,
    LA_THEINE_PLATEAU = 102,
    VALKURM_DUNES = 103,
    KONSCHTAT_HIGHLANDS = 108,
    CAEDARVA_MIRE = 79,
    AHT_URHGAN_WHITEGATE = 50,
    BASTOK_MINES = 234,
    PORT_BASTOK = 236,
    BASTOK_MARKETS = 235,
    LOWER_JEUNO = 245,
    WESTERN_ADOULIN = 256,
    YAHSE_HUNTING_GROUNDS = 260,
}
""",
    "scripts/enum/region.codegen.lua": "xi.region =\n{\n    RONFAURE = 0,\n    ZULKHEIM = 1,\n}\n",
    "scripts/globals/homepoint.lua": """local homepointData =
{
    [  0] = { group = 1, fee = 1, dest = {  -85.554, 1, -64.554,  45, xi.zone.BASTOK_MINES } }, -- Bastok Mines #1
    [ 35] = { group = 2, fee = 1, dest = {  40, 1, 20,  0, xi.zone.PORT_BASTOK } }, -- Port Bastok #2
}
""",
    "scripts/globals/teleports/survival_guide_map.lua": """survival.survivalGuides =
{
    [6] =
    {
        zoneId = xi.zone.WEST_RONFAURE,
        group = 1,
        groupMask = 2^0,
        groupIndex = 1,
        posX = -451.4,
        posY = -19.75,
        posZ = -218,
        posRot = 128
    },
    [11] =
    {
        zoneId = xi.zone.VALKURM_DUNES,
        group = 2,
        groupMask = 2^1,
        groupIndex = 2,
        posX = 137.9,
        posY = -7.5,
        posZ = 97,
        posRot = 162
    },
}
""",
    "scripts/globals/teleports.lua": """xi.teleport.destination =
{
    [ids.DEM]                   = {  220.000,   19.104,  300.000,   0, 108 },
    [ids.HOLLA]                 = {  420.000,   19.104,   20.000,   0, 102 },
    [ids.WHITEGATE]             = {   27.424,   -6.000, -123.792, 192,  50 },
    [ids.AZOUPH_SP]             = {  522.730,  -28.009, -502.621, 161,  79 },
}
local outpostDestinations =
{
    [xi.region.RONFAURE]              = { -437.688, -20.255, -219.227, 124, 100 }, -- Ronfaure (R)
    [xi.region.ZULKHEIM]              = {  148.231,  -7.975,   93.479, 154, 103 }, -- Zulkheim (R)
}
""",
    "scripts/globals/waypoint.lua": """local waypointInfo =
{
    [1] = { 0, 1, 5000, { 4.896, 0, -4.789, 33, xi.zone.WESTERN_ADOULIN }, 0 }, -- Platea Triumphus
    [31] = { 38, 4, 5000, { 321, 0, -199.8, 127, xi.zone.YAHSE_HUNTING_GROUNDS }, 22 }, -- Frontier Station
    [100] = { nil, 10, 10121, { -33.550, 0, -31.840, 150, xi.zone.LOWER_JEUNO } },
    [200] = { nil, nil, nil, { 96.642, -0.199, -4.8, 160, xi.zone.NORTHERN_SAN_DORIA } }, -- Northern San d'Oria
    [201] = { nil, nil, nil, { -176.619, -8, -30.091, 128, xi.zone.BASTOK_MARKETS } }, -- Bastok Markets
}
local runeKeyItems =
{
    xi.keyItem.SAN_DORIA_WARP_RUNE,
    xi.keyItem.BASTOK_WARP_RUNE,
}
""",
    "scripts/enum/key_item.codegen.lua": """xi.keyItem =
{
    SAN_DORIA_WARP_RUNE = 2248,
    BASTOK_WARP_RUNE = 2249,
}
""",
    "scripts/globals/conquest.lua": """local outposts =
{
    [xi.region.RONFAURE]  = { zone = xi.zone.WEST_RONFAURE, ki = xi.keyItem.RONFAURE_SUPPLIES, cp = 10, lvl = 10, fee = 100 },
    [xi.region.ZULKHEIM]  = { zone = xi.zone.VALKURM_DUNES, ki = xi.keyItem.ZULKHEIM_SUPPLIES, cp = 30, lvl = 30, fee = 100 },
}
""",
    "modules/custom/lua/hardcore_profiles.lua": """return {
    [1] = { ['map.EXP_RATE'] = 1, ['main.HOMEPOINT_TELEPORT'] = 1, ['main.ENABLE_SURVIVAL_GUIDE'] = 1 },
    [2] = { ['map.EXP_RATE'] = 2, ['main.HOMEPOINT_TELEPORT'] = 0, ['main.ENABLE_SURVIVAL_GUIDE'] = 0 },
}
""",
    "settings/main.lua": "xi.settings.main =\n{\n    HOMEPOINT_TELEPORT = 1,\n    ENABLE_SURVIVAL_GUIDE = 1,\n"
                         "    ENABLE_WOTG = 0,\n}\n",
}


def keyitems(*ids):
    blob = bytearray(7 * 128)
    for ki in ids:
        table, rest = divmod(ki, 512)
        blob[table * 128 + rest // 8] |= 1 << (rest % 8)
    return bytes(blob)


def bits(*ids):
    words = [0, 0, 0, 0]
    for i in ids:
        words[i // 32] |= 1 << (i % 32)
    return struct.pack("<4I", *words) + b"\0" * 40


class FakeDb:
    def __init__(self, **over):
        self.c = dict(nation=1, home=(236, 39.0, 21.0), keys=keyitems(), mjob=1, mlvl=20, sjob=2, slvl=10,
                      hp=bits(), guides=bits(), runic=0, ways=b"", outposts=(0, 0, 0), spells=(), items=(), vars={}, owners={})
        self.c.update(over)
        self.asked = 0

    def __call__(self, sql, params=()):
        c = self.c
        if "FROM chars c" in sql:
            self.asked += 1
            return [] if params[0] != "Tester" else [(7, c["nation"], c["home"][0], c["home"][1], c["home"][2], c["keys"],
                                                    c["mjob"], c["mlvl"], c["sjob"], c["slvl"])]
        if "char_unlocks" in sql:
            return [(c["hp"], c["guides"], c["runic"], c["ways"], *c["outposts"])]
        if "char_spells" in sql:
            return [(i,) for i in c["spells"]]
        if "char_inventory" in sql:
            return list(c["items"])
        if "char_vars" in sql:
            return list(c["vars"].items())
        if "conquest_system" in sql:
            return list(c["owners"].items())
        raise AssertionError(sql)


class TravelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = tempfile.mkdtemp()
        for name, text in FILES.items():
            path = os.path.join(cls.server, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.server, True)

    def of(self, **over):
        return tv.Travel(self.server, FakeDb(**over)).of("Tester")

    def test_unlocked_home_points_and_guides(self):
        out = self.of(hp=bits(35), guides=struct.pack("<4I", 0, 2, 0, 0))
        self.assertEqual([(p["kind"], p["zone"], p["name"]) for p in out["points"]],
                         [("home", 236, "Home Point #2"), ("guide", 103, "Survival Guide")])
        self.assertEqual(out["off"], ["wotg"])

    def test_warp_goes_to_the_home_point_that_is_set(self):
        self.assertIsNone(self.of()["warp"])       # nothing to warp with
        out = self.of(items=[(28540, 8)])
        self.assertEqual(out["warp"], {"name": "Warp Ring", "by": "ring", "to": {"zone": 236, "x": 39.0, "z": 21.0}})
        self.assertIsNone(self.of(items=[(28540, 1)])["warp"])         # in the Mog Safe
        self.assertEqual(self.of(mjob=tv.BLM, mlvl=17, spells=[261])["warp"]["by"], "spell")
        self.assertIsNone(self.of(mjob=tv.BLM, mlvl=17)["warp"])      # not learned
        self.assertIsNone(self.of(home=(0, 0, 0), items=[(28540, 0)])["warp"])

    def test_crag_teleports_need_the_crystal_and_the_spell_or_ring(self):
        dem = keyitems(353)
        self.assertEqual(self.of(mjob=tv.WHM, mlvl=36, keys=dem)["crags"], {})     # not learned
        self.assertEqual(self.of(mjob=tv.WHM, mlvl=36, spells=[123])["crags"], {})  # no gate crystal
        out = self.of(mjob=tv.WHM, mlvl=36, keys=dem, spells=[123])
        self.assertEqual(out["crags"], {108: {"name": "Teleport-Dem", "by": "spell"}})
        self.assertEqual([(p["kind"], p["zone"]) for p in out["points"]], [("crag", 108)])
        self.assertEqual(self.of(keys=dem, items=[(14662, 0)])["crags"][108]["by"], "ring")

    def test_outposts_and_runic_portals(self):
        ways = lambda out: [(l["way"], l["to"]["zone"]) for l in out["links"]]
        # Bastok's outpost bits (region + 5): Ronfaure and Zulkheim; Zulkheim asks level 30, and Bastok holds both
        unlocked = (0, 1 << 5 | 1 << 6, 0)
        self.assertEqual(ways(self.of(outposts=unlocked, owners={0: 1, 1: 1})),
                         [("outpost", 100), ("outpost_home", 234), ("outpost_home", 234)])
        self.assertEqual(ways(self.of(outposts=unlocked, owners={0: 0, 1: 2})), [])      # others hold them
        out = self.of(keys=keyitems(782), runic=1 << 1)
        self.assertEqual(ways(out), [("runic", 79), ("runic", 50)])
        self.assertEqual(ways(self.of(runic=1 << 1)), [])                                # no permit

    def test_waypoints_and_warp_runes(self):
        self.assertEqual(self.of()["points"], [])
        out = self.of(ways=bits(0, 22), keys=keyitems(2156, 2249))
        self.assertEqual([(p["kind"], p["zone"], p["name"], p.get("wp")) for p in out["points"]],
                         [("waypoint", 256, "Platea Triumphus waypoint", "city"),
                          ("waypoint", 260, "Frontier Station waypoint", "field"),
                          ("waypoint", 245, "Waypoint", "jeuno"),
                          ("rune", 235, "Warp rune", None)])

    def test_hardcore_characters(self):
        have = dict(hp=bits(0), guides=bits(0), items=[(28540, 0)])
        iron = self.of(vars={"[HC]Mode": 1}, **have)
        self.assertEqual(len(iron["points"]), 2)
        steel = self.of(vars={"[HC]Mode": 2}, **have)
        self.assertEqual(steel["points"], [])
        self.assertEqual(steel["warp"]["by"], "ring")

    def test_mount_passes_and_names(self):
        out = self.of(keys=keyitems(8, 138, 3073))
        self.assertTrue(out["mount"])
        self.assertEqual(out["keys"], {"airship": True, "kazham": False, "boarding": False, "adoulin": False,
                                       "delkfutt": False, "brands": False, "pioneer": False})
        self.assertFalse(self.of(keys=keyitems(138))["mount"])
        self.assertIsNone(tv.Travel(self.server, FakeDb()).of("Nobody"))

    def test_kept_for_a_while(self):
        db, now = FakeDb(), [0.0]
        travel = tv.Travel(self.server, db, clock=lambda: now[0])
        travel.of("Tester")
        travel.of("Tester")
        self.assertEqual(db.asked, 1)
        now[0] = tv.TTL_S + 1
        travel.of("Tester")
        self.assertEqual(db.asked, 2)


@unittest.skipUnless(SERVER, "no server folder given")
class RealServerTests(unittest.TestCase):
    def test_the_scripts_are_read(self):
        st = tv.Travel(SERVER, None).static()
        self.assertGreater(len(st["home"]), 100)
        self.assertGreater(len(st["guide"]), 80)
        self.assertEqual(len(st["outposts"]), 18)
        for where in ("DEM", "HOLLA", "MEA", "WHITEGATE", "AZOUPH_SP", "NYZUL_SP"):
            self.assertIn(where, st["dest"])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
