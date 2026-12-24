"""World monitor 2.96.0: the Maps page of My stats (world_monitor_magic_maps.py, GET /api/me/maps, magic-maps.js).
Checks: the map shops' whole list and the era module's shorter ones (and which counts when), quests, NPCs that complete a
quest, chests and coffers, other traders, the maps of switched-off expansions and those with no way to get them, the
route on a stand-in database, and the page's sums and texts (Node).

    python tests/test_world_monitor_magic_maps.py [<game server folder>]

Needs nothing else. With a game server folder (argv[1] or XIFO_SERVER) it also checks the table of maps and what is read
against that server's real scripts.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_commands as commands_info  # noqa: E402
import world_monitor_guide as gd  # noqa: E402
import world_monitor_magic_maps as mm  # noqa: E402
from world_monitor_paths import server_dir  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


BASE = """
local mapInfo =
{
--   ID      Key Item                       Cost
    [ 0] = { xi.keyItem.MAP_OF_THE_JEUNO_AREA,    600 },
    [ 1] = { xi.keyItem.MAP_OF_BEADEAUX,          600 },
    [ 2] = { xi.keyItem.MAP_OF_NORG,             3000 }, -- later
    -- [ 3] = { xi.keyItem.MAP_OF_DAVOI,         3000 },
}
"""
ERA = """
local m = Module:new('era_map_vendors', xi.pre(xi.expansion.SOA))
local eraMaps =
{
    [ 0] = { xi.keyItem.MAP_OF_THE_JEUNO_AREA,    600 },
    [ 1] = { xi.keyItem.MAP_OF_BEADEAUX,         3000 }, -- The base table has 600.
}
local bastokStock =
{
    xi.keyItem.MAP_OF_THE_JEUNO_AREA, -- everywhere
    xi.keyItem.MAP_OF_BEADEAUX,
}
local selbinaStock =
{
    xi.keyItem.MAP_OF_THE_JEUNO_AREA,
}
local mapVendors =
{
    ['Karine']   = { event = 210, stock = bastokStock  },
    ['Rex']      = { event = 115, stock = bastokStock  },
    ['Lombaria'] = { event = 500, stock = selbinaStock },
}
m:addOverride('xi.maps.onTrigger', function(player, npc)
end)
"""
CHESTS = """
local keyTable =
{
    [xi.zone.PSOXJA            ] = { xi.item.PSOXJA_CHEST_KEY, 0 },
}
local mapTable =
{
    [xi.zone.PSOXJA            ] = { xi.keyItem.MAP_OF_PSOXJA, 0 },
    [xi.zone.SACRARIUM         ] = { 0, 0 },
    [xi.zone.SEA_SERPENT_GROTTO] = { xi.keyItem.MAP_OF_SEA_SERPENT_GROTTO, xi.keyItem.MAP_OF_SEA_SERPENT_GROTTO },
}
"""
SELLS_MAPS = "entity.onTrigger = function(player, npc)\n    xi.maps.onTrigger(player, npc)\nend\n"
KEY_ITEMS = {"MAP_OF_THE_JEUNO_AREA": 388, "MAP_OF_BEADEAUX": 407, "MAP_OF_NORG": 417, "MAP_OF_PSOXJA": 433,
             "MAP_OF_SEA_SERPENT_GROTTO": 426, "MAP_OF_FEIYIN": 411, "MAP_OF_THE_ULEGUERAND_RANGE": 431,
             "MAP_OF_ALZADAAL_RUINS": 1865, "MAP_OF_ALTAIEU": 444, "MAP_OF_GRAUBERG": 1881, "MAP_OF_MAMOOK": 1862,
             "MAP_OF_DYNAMIS_JEUNO": 1897, "MAP_OF_ADOULIN": 1904}
ZONES = {"PORT_BASTOK": 236, "BASTOK_MARKETS": 235, "SELBINA": 248, "PSOXJA": 9, "SEA_SERPENT_GROTTO": 176,
         "BHAFLAU_THICKETS": 52, "ULEGUERAND_RANGE": 5, "NASHMAU": 53, "BEADEAUX": 147, "EASTERN_ADOULIN": 257}
ZONE_NAMES = {236: "Port Bastok", 235: "Bastok Markets", 248: "Selbina", 9: "PsoXja", 176: "Sea Serpent Grotto",
              52: "Bhaflau Thickets", 53: "Nashmau", 147: "Beadeaux", 257: "Eastern Adoulin"}

tmp = tempfile.mkdtemp(prefix="xifo-wm-magic-")
try:
    print("== names")
    check(mm.short_name("map of the San d'Oria area") == "San d'Oria area" and mm.short_name("ノーグ地図", "ja") == "ノーグ", "short names")
    check(mm.covers("A map of the Altepa Desert and Rabao.\n\nDisplays your") == "Altepa Desert and Rabao", "what a map covers")
    check(mm.covers("A map of Riverne geological sites\n#A01 and #B01.\n\nDisplays") == "Riverne geological sites #A01 and #B01",
          "over two lines")
    check(mm.plain_name("THE_JEUNO_AREA") == "map of the Jeuno area", "a name without a client (%s)" % mm.plain_name("THE_JEUNO_AREA"))

    print("== the server's files")
    check(mm.map_prices(BASE) == {"THE_JEUNO_AREA": 600, "BEADEAUX": 600, "NORG": 3000}, "the shops' list, no commented rows")
    era = mm.era_shops(ERA)
    check(era == {"pre": "soa", "stock": {"Karine": {"THE_JEUNO_AREA": 600, "BEADEAUX": 3000},
                                          "Rex": {"THE_JEUNO_AREA": 600, "BEADEAUX": 3000}, "Lombaria": {"THE_JEUNO_AREA": 600}}},
          "the era module's lists (%s)" % era)
    check(mm.era_shops("m:addOverride('xi.maps.onTrigger', f)") is None, "a module written in another way: none")
    check(mm.chest_maps(CHESTS) == {"PSOXJA": [("PSOXJA", "chest")], "SEA_SERPENT_GROTTO": [("SEA_SERPENT_GROTTO", "chest"),
                                                                                           ("SEA_SERPENT_GROTTO", "coffer")]}, "chests and coffers")
    check(mm.given("if not player:hasKeyItem(xi.keyItem.MAP_OF_NORG) then\n return quest:event(37, xi.keyItem.MAP_OF_DAVOI)\n"
                   "npcUtil.giveKeyItem(player, xi.ki.MAP_OF_BEADEAUX)\nkeyItem = xi.keyItem.MAP_OF_FEIYIN, -- MAP\n")
          == ["BEADEAUX", "FEIYIN"], "given, not only named or checked")

    server = os.path.join(tmp, "server")
    zones = os.path.join(server, "scripts", "zones")
    write(os.path.join(server, "scripts", "globals", "maps.lua"), BASE)
    write(os.path.join(server, "scripts", "globals", "treasure.lua"), CHESTS)
    write(os.path.join(server, "scripts", "globals", "besieged.lua"),
          "local sanctionMaps =\n{\n    [0] = xi.keyItem.MAP_OF_MAMOOK,\n}\nplayer:delCurrency('imperial_standing', 1000)\n")
    write(os.path.join(server, "scripts", "globals", "dynamis.lua"),
          "xi.dynamis.mapShopCosts =\n{\n    [xi.keyItem.MAP_OF_DYNAMIS_JEUNO] = 10000,\n}\n")
    write(os.path.join(server, "scripts", "globals", "quests.lua"), """
xi.quest.area =
{
    [xi.questLog.SANDORIA] = 'sandoria',
    [xi.questLog.WINDURST] = 'windurst',
}
xi.quest.id =
{
    [xi.quest.area[xi.questLog.SANDORIA]] =
    {
        OVER_THE_HILLS_AND_FAR_AWAY = 112,
    },
    [xi.quest.area[xi.questLog.WINDURST]] =
    {
        A_SMUDGE_ON_ONES_RECORD = 12,
    },
}
""")
    write(os.path.join(server, "scripts", "globals", "missions.lua"), "xi.mission.id =\n{\n}\n")
    write(os.path.join(server, "scripts", "quests", "windurst", "Smudge.lua"),
          "local quest = Quest:new(xi.questLog.WINDURST, xi.quest.id.windurst.A_SMUDGE_ON_ONES_RECORD)\n"
          "quest.reward =\n{\n    keyItem = xi.keyItem.MAP_OF_FEIYIN,\n}\n")
    write(os.path.join(zones, "Uleguerand_Range", "npcs", "qm_hotrok.lua"),
          "npcUtil.completeQuest(player, xi.questLog.SANDORIA, xi.quest.id.sandoria.OVER_THE_HILLS_AND_FAR_AWAY, {\n"
          "    keyItem = xi.keyItem.MAP_OF_THE_ULEGUERAND_RANGE,\n})\n")
    write(os.path.join(zones, "Bhaflau_Thickets", "npcs", "Kamih_Mapokhalam.lua"),
          "npcUtil.giveKeyItem(player, xi.keyItem.MAP_OF_ALZADAAL_RUINS)\n")
    write(os.path.join(zones, "Eastern_Adoulin", "npcs", "Sifa_Alani.lua"),
          "local maps = -- bought with bayld\n{\n    { xi.keyItem.MAP_OF_ADOULIN, 0 },\n}\nplayer:getCurrency('bayld')\n")
    write(os.path.join(zones, "Bastok_Markets", "npcs", "Karine.lua"), SELLS_MAPS)
    write(os.path.join(zones, "Port_Bastok", "npcs", "Rex.lua"), SELLS_MAPS)
    write(os.path.join(zones, "Selbina", "npcs", "Lombaria.lua"), SELLS_MAPS)
    write(os.path.join(zones, "Nashmau", "npcs", "Nabihwah.lua"), "    xi.besieged.onTrigger(player, npc, 1)\n")
    write(os.path.join(zones, "Beadeaux", "npcs", "Haggleblix.lua"),
          "    xi.dynamis.hourglassAndCurrencyExchangeNPCOnTrigger(player, npc)\n")
    write(os.path.join(server, "modules", "init.txt"), "era/lua\n")
    write(os.path.join(server, "modules", "era", "lua", "globals", "maps.lua"), ERA)
    enum = os.path.join(server, "scripts", "enum")
    write(os.path.join(enum, "key_item.codegen.lua"), "xi.keyItem =\n{\n%s}\n" % "".join("    %s = %d,\n" % kv for kv in KEY_ITEMS.items()))
    write(os.path.join(enum, "zone.codegen.lua"), "xi.zone =\n{\n%s}\n" % "".join("    %s = %d,\n" % kv for kv in ZONES.items()))
    write(os.path.join(server, "settings", "main.lua"), "xi.settings.main =\n{\n    RESTRICT_CONTENT = 1,\n    ENABLE_WOTG = 0,\n    ENABLE_SOA = 0,\n}\n")

    index = gd.ScriptIndex(server).build()
    check(len(index.kept_texts) == 9 and "scripts/quests/windurst/Smudge.lua" in index.kept_texts,
          "the index keeps the scripts about maps (%s)" % sorted(index.kept_texts))
    src = mm.Sources(server, index, commands_info.loaded_module_files(server))
    client = {388: {"en": "map of the Jeuno area", "ja": "ジュノ周辺地図", "desc_en": "A map of Batallia Downs and Jeuno.\n", "desc_ja": ""}}

    def page(off=("wotg", "soa"), held=()):
        maps = mm.MagicMaps(src, client, KEY_ITEMS, ZONES, {"Jeuno": "ジュノ大公国", "Bastok": "バストゥーク"}, ZONE_NAMES,
                            {(235, "Karine"): {"name": "Karine", "pos": [1, 2, 3]}},
                            lambda zone, pos: {"map": 0, "c": [5, 6], "grid": "H-9"},
                            lambda kind, log, qid: ("%s %d:%d" % (kind, log, qid), "ja"), lambda tag: tag not in off)
        out = maps.of(lambda ki: ki in held)
        return out, {m["id"]: m for land in out["lands"] for r in land["regions"] for m in r["maps"]}

    print("== the page's data")
    out, by = page(held={388})
    check([(s["kind"], s["town"], [n["npc"] for n in s["npcs"]], s["sells"]) for s in out["shops"]]
          == [("town", "Bastok", ["Karine", "Rex"], {"388": 600, "407": 3000}), ("town", "Selbina", ["Lombaria"], {"388": 600}),
              ("standing", "Nashmau", ["Nabihwah"], {"1862": 1000}), ("dynamis", "Beadeaux", ["Haggleblix"], {"1897": 10000})],
          "a town's vendors with one list are one shop; the era's lists (%s)" % out["shops"])
    check(out["shops"][0]["town_ja"] == "バストゥーク" and out["shops"][0]["npcs"][0]["grid"] == "H-9" and "grid" not in out["shops"][0]["npcs"][1],
          "its Japanese name; map squares where the spot is known")
    check(by[388]["have"] and by[388]["en"] == "Jeuno area" and by[388]["ja"] == "ジュノ周辺" and by[388]["covers_en"] == "Batallia Downs and Jeuno"
          and by[388]["how"] == [{"kind": "shop", "group": "town", "price": 600, "cur": "gil", "shops": [0, 1]}], "a map you hold (%s)" % by[388])
    check(by[407]["how"][0]["price"] == 3000 and by[407]["how"][0]["shops"] == [0], "the era's price, in one town")
    check([(h["kind"], h["log"], h["id"]) for h in by[411]["how"] + by[431]["how"]] == [("quest", 2, 12), ("quest", 0, 112)],
          "from a quest's reward, and a quest an NPC's script completes")
    check([(h["kind"], h["box"]) for h in by[433]["how"] + by[426]["how"]] == [("box", "chest"), ("box", "chest or coffer")], "chests")
    check(by[1865]["how"][0]["kind"] == "note" and by[1865]["how"][0]["npc"] == "Kamih Mapokhalam", "what a trader asks for")
    check(sorted(m["id"] for m in out["none"]) == [417, 444] and 417 not in by, "no way to get them: Norg, Al'Taieu (%s)" % out["none"])
    check(out["off"] == ["Wings of the Goddess", "Seekers of Adoulin"] and 1881 not in by and 1904 not in by
          and 1881 not in [m["id"] for m in out["none"]], "maps of expansions that are off are left out")
    check(all("on" not in m for m in by.values()), "nothing the page has no use for")
    _, by = page(held={1881, 444})
    check(by[1881]["have"] and by[444]["have"], "a map you hold anyway shows")
    out, by = page(off=())
    check(out["shops"][0]["sells"] == {"388": 600, "407": 600, "417": 3000} and by[417]["how"][0]["shops"] == [0, 1],
          "Adoulin on: the era module does not count, every shop sells the whole list (%s)" % out["shops"][:2])
    check(by[1904]["how"][0]["cur"] == "bayld" and by[1904]["how"][0]["price"] == 0, "a trader's list in another currency")
    none = mm.Sources(os.path.join(tmp, "nothing"), gd.ScriptIndex(os.path.join(tmp, "nothing")).build())
    empty = mm.MagicMaps(none, {}, {}, {}, {}, {}, {}, None, None, lambda tag: True).of(lambda ki: False)
    check(empty["lands"] == [] and empty["shops"] == [], "no server folder: nothing, no error")

    print("== the route on a stand-in database")
    import world_monitor as wm

    class FakeDb:
        keys = bytearray(8 * 128)

        def players(self):
            return [{"id": 1, "name": "Kenny", "gm": 0}, {"id": 2, "name": "Alt", "gm": 0}]

        def zones(self):
            return ZONE_NAMES

        def gil_and_keys(self, cid):
            return (5000, bytes(self.keys)) if cid == 1 else (0, b"")

    FakeDb.keys[(407 // 512) * 128 + (407 % 512) // 8] |= 1 << (407 % 8)
    mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"),
                     stats_dir=os.path.join(tmp, "stats"), online_dir=os.path.join(tmp, "online"))
    mon.db = FakeDb()
    out = mon.magic_maps(1)
    have = [m["en"] for land in out["lands"] for r in land["regions"] for m in r["maps"] if m["have"]]
    check(have == ["Beadeaux"] and out["char"] == 1 and out["gil"] == 5000, "the maps of a character (%s)" % have)
    check(out["shops"][0]["sells"] == {"388": 600, "407": 3000}, "the server's settings: the era's lists")
    check(not any(m["have"] for land in mon.magic_maps(2)["lands"] for r in land["regions"] for m in r["maps"]), "another character's own")
    write(os.path.join(server, "settings", "main.lua"), "xi.settings.main =\n{\n    RESTRICT_CONTENT = 1,\n    ENABLE_WOTG = 0,\n    ENABLE_SOA = 1,\n}\n")
    check(mon.magic_maps(1)["off"] == ["Wings of the Goddess"], "an expansion switched on shows without a restart")
    json.dumps(out)

    real = (sys.argv[1] if len(sys.argv) > 1 else server_dir()) or ""
    if os.path.isfile(os.path.join(real, "scripts", "globals", "maps.lua")):
        print("== the real server")
        ids = gd.enum_ids(os.path.join(real, "scripts", "enum", "key_item.codegen.lua"))
        ours = [n for _, regions in mm.LANDS for _, maps in regions for n in maps.split()]
        check(sorted(ours + mm.NOT_KEPT) == sorted(k[7:] for k in ids if k.startswith("MAP_OF_")),
              "every map once, none forgotten (%s)" % sorted(set(ours + mm.NOT_KEPT) ^ {k[7:] for k in ids if k.startswith("MAP_OF_")}))
        check(set(mm.NEED_OF) <= set(ours) and len(mm.NEED_OF) == sum(len(v.split()) for v in mm.NEEDS.values()), "each needs one expansion")
        idx = gd.ScriptIndex(real).build()
        src = mm.Sources(real, idx, commands_info.loaded_module_files(real))
        check(len(src.vendors["town"]) >= 12 and len(src.vendors["dynamis"]) == 3 and len(src.vendors["standing"]) >= 4, "the sellers (%s)" % src.vendors)
        check(len(src.prices) >= 60 and len(src.chests) >= 12 and len(src.standing) == 3 and len(src.dynamis) == 10,
              "shops, chests and traders read (%d, %d, %d, %d)" % (len(src.prices), len(src.chests), len(src.standing), len(src.dynamis)))
        check(len(src.story) >= 25 and src.story["THE_ULEGUERAND_RANGE"] == [("q", 0, 112)], "quests and missions (%d)" % len(src.story))
        check(set(mm.NOTES) - {mm.ISLAND[0]} <= set(src.npcs) and src.island, "every note's map is still given that way")
        path = os.path.join(real, "modules", "era", "lua", "globals", "maps.lua")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            era = mm.era_shops(text)
            named = set(re.findall(r"\['(\w+)'\]\s*=\s*\{\s*event", text))
            check(era and set(era["stock"]) == named and named <= {npc for _, npc in src.vendors["town"]}, "the era module's vendors (%s)" % named)
            check(len({m for s in era["stock"].values() for m in s}) == len(mm.map_prices(text)), "each of its maps is on a vendor's list")
    else:
        print("  (no game server folder: the real scripts skipped)")

    print("== magic-maps.js (Node)")
    url = "file:///" + os.path.join(ROOT, "world_monitor", "magic-maps.js").replace(os.sep, "/").lstrip("/")
    town = {"kind": "shop", "group": "town", "price": 500, "cur": "gil"}
    lands = [{"name": "A", "regions": [
        {"name": "Ronfaure", "ja": "ロンフォール", "maps": [
            {"id": 1, "en": "Ghelsba", "covers_en": "Yughott", "have": False, "how": [dict(town, shops=[0])]},
            {"id": 2, "en": "Tomb", "have": True, "how": [dict(town, shops=[0])]}]},
        {"name": "Far", "ja": "", "maps": [{"id": 3, "en": "Pit", "have": False, "how": [{"kind": "box", "box": "coffer"}]}]}]}]
    shops = [{"kind": "town", "town": "Bastok", "zone": 235, "npcs": [{"npc": "Karine", "zone": 235, "area": "Bastok Markets", "map": 0, "c": [1, 2],
                                                                       "grid": "H-9"}, {"npc": "Rex", "zone": 236}]},
             {"kind": "town", "town": "Jeuno", "zone": 244, "npcs": []}, {"kind": "town", "town": "Mhaura", "zone": 249, "npcs": []}]
    script = ("const m = await import(%s); const L = %s, S = %s; const ids = (l) => m.allMaps(l).map((x) => x.id); "
              "const text = (at) => m.wayText({ kind: 'shop', group: 'town', price: 3000, cur: 'gil', shops: at }, S).replace(/<[^>]+>/g, ''); "
              "console.log(JSON.stringify([m.shopping(m.allMaps(L)), ids(m.pickMaps(L, 'all', '')), ids(m.pickMaps(L, 'missing', '')), "
              "ids(m.pickMaps(L, 'have', '')), ids(m.pickMaps(L, 'all', 'ロンフ yugh')), m.pickMaps(L, 'have', 'pit').length, "
              "text([0]), text([0, 1]), text([0, 1, 2]), m.orList(['a', 'b', 'c'])]));" % (json.dumps(url), json.dumps(lands), json.dumps(shops)))
    try:
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
        o = json.loads(res.stdout.strip() or "null")
        check(o and o[:6] == [{"n": 1, "gil": 500}, [1, 2, 3], [1, 3], [2], [1], 0], "sums, All / Missing / Have, find (%s %s)" % (o, res.stderr[-400:]))
        check(o and o[6:] == ["3,000 gil in Bastok: Karine (H-9) or Rex", "3,000 gil at the map shops of Bastok or Jeuno",
                              "3,000 gil at any map shop", "a, b or c"], "where to buy, in words (%s)" % (o and o[6:]))
    except FileNotFoundError:
        print("  (no Node: skipped)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
