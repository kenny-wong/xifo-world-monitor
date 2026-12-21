"""World monitor 2.80.1: nm_data.json's mob ids against the game server's zone data (tools/nm_data_check.py), and the
NMs a quest or mission file's NPC calls (tools/nm_quest_pops.py, read by make_nm_data.py).

The monitor follows each NM by its mob id, so ids made from older zone data point at the wrong monster. In December
2026 an upstream merge renumbered six Adoulin areas' monsters by 1 or 2 and 246 ids in nm_data.json kept the old
numbers; the last part of this test fails while that is so.

First the check and the quest reader on stand-in data (no server needed), then the real nm_data.json against a game
server folder (argv[1], else XIFO_SERVER or the kit's config.json server_dir). That part needs PyYAML and the kit's
build_mobdb_data.py, and is skipped without a server folder or either of them.

    python tests/test_world_monitor_nm_ids.py [<game server folder>]

When the last part fails: python tools/make_nm_data.py <game server folder>
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
sys.path.insert(1, os.path.join(ROOT, "tools"))
import world_monitor_paths as wmp  # noqa: E402
import world_monitor_nms as nms  # noqa: E402
import nm_data_check as chk  # noqa: E402
import nm_quest_pops as qp  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


# ----------------------------------------------------------------- the check on stand-in data
print("== nm_data_check on stand-in zone data")
spot = [1.0, 2.0, 3.0]
zones = {258: ({17834137: {"template": "Duskbringer_Bat", "at": spot},
                17834139: {"template": "Awoken_Hakenmann", "at": spot},
                17834140: {"template": "Rala_Bat", "region": "a"},
                17834141: {"template": "Hidden_NM"},                     # no spot: the server never makes it
                17834142: {"template": "Two_Spot_NM", "at": spot},
                17834143: {"template": "Two_Spot_NM", "at": spot},
                17834144: {"template": "Two_Spot_NM"}}, False),           # an id kept free for scripts
         75: ({500: {"template": "Inside_NM"}}, True),                    # an instanced area: all are made
         9: None}


def nm(zone, name, ids, **more):
    return dict({"zone": zone, "name": name, "ids": ids, "spawn": [{"id": i, "at": [1, 3]} for i in ids]}, **more)


good = [nm(258, "Awoken Hakenmann", [17834139], ph_ids=[17834140]), nm(258, "Hidden NM", [17834141]),
        nm(258, "Two Spot NM", [17834142, 17834143]), nm(75, "Inside NM", [500])]
check(chk.problems(good, zones) == [], "ids that are the server's: no problems: %s" % chk.problems(good, zones))
old = chk.problems([nm(258, "Awoken Hakenmann", [17834137])], zones)
check(len(old) == 1 and "17834137 is Duskbringer_Bat" in old[0] and "17834139" in old[0],
      "an id two below the NM's (the December 2026 renumbering): names what it is now and the NM's id: %s" % old)
gone = chk.problems([nm(258, "Awoken Hakenmann", [17834138])], zones)
check(len(gone) == 1 and "17834138 is none" in gone[0], "an id the server has no spawn for: %s" % gone)
short = chk.problems([nm(258, "Two Spot NM", [17834142])], zones)
check(len(short) == 1 and "17834143" in short[0] and "17834144" not in short[0],
      "a spawn the server makes that is not listed (an id kept free for scripts is not wanted): %s" % short)
stray = chk.problems([dict(nm(258, "Awoken Hakenmann", [17834139]), spawn=[{"id": 17834137, "at": [1, 3]}])], zones)
check(len(stray) == 1 and "map spot" in stray[0], "a map spot with an id the NM does not list: %s" % stray)
ph = chk.problems([nm(258, "Awoken Hakenmann", [17834139], ph_ids=[17834140, 17834139, 17834199])], zones)
check(len(ph) == 1 and "17834139" in ph[0] and "17834199" in ph[0] and "17834140" not in ph[0],
      "placeholders that are the NM itself or no monster: %s" % ph)
noarea = chk.problems([nm(9, "Lost NM", [1])], zones)
check(len(noarea) == 1 and "no zone data" in noarea[0], "an area the server has no zone data for: %s" % noarea)
check(chk.listed_ids(zones[258][0], "Hidden_NM", False) == [17834141], "a template the server never makes: all its ids")

# ----------------------------------------------------------------- the quest reader
print("== nm_quest_pops on a stand-in quest file")
quest = """-----------------------------------
-- A Moral Manifest
-----------------------------------
local altarRoomID = zones[xi.zone.ALTAR_ROOM]
local quest = Quest:new(xi.questLog.OTHER_AREAS, xi.quest.id.otherAreas.A_MORAL_MANIFEST)
quest.sections =
{
    {
        [xi.zone.ALTAR_ROOM] =
        {
            ['Hooknox'] = quest:progressEvent(46),
            ['Stone_Lid'] =
            {
                onTrade = function(player, npc, trade)
                    if npcUtil.tradeMatches(trade, { { xi.item.YAGUDO_HEADGEAR, 1 } }) then
                        return quest:progressEvent(50) -- the end of the quest, no NM
                    end
                end,

                onTrigger = function(player, npc)
                    local progress = quest:getVar(player, 'Prog')
                    if progress == 4 and player:getEquipID(xi.slot.HEAD) == xi.item.YAGUDO_HEADGEAR then
                        return quest:progressEvent(48)
                    elseif progress == 5 then
                        return quest:progressEvent(49)
                    end
                end,
            },
            ['qm2'] =
            {
                onTrigger = function(player, npc)
                    if player:hasKeyItem(xi.keyItem.VAULT_QUIPUS) and not player:hasKeyItem(xi.keyItem.MAP_OF_X) then
                        npcUtil.popFromQM(player, npc, zones[xi.zone.ALTAR_ROOM].mob.DUU_MASA_THE_ONECUT, { hide = 0 })
                    end
                end,
            },
            ['Yagudo_Avatar'] =
            {
                onMobDeath = function(mob, player, optParams)
                    SpawnMob(altarRoomID.mob.YAGUDO_AVATAR + 1)
                end,
            },
            onZoneIn = function(player, prevZone)
                return 47
            end,
            onEventFinish =
            {
                [47] = function(player, csid, option, npc)
                    SpawnMob(altarRoomID.mob.KEE_TAW_THE_NIGHTINGALE)
                end,
                [48] = function(player, csid, option, npc)
                    npcUtil.popFromQM(player, npc, { altarRoomID.mob.YAGUDO_AVATAR, altarRoomID.mob.POO_YOZO + 2 }, { hide = 1 })
                end,
            },
        },
    },
}
return quest
"""
found = qp.calls_in(os.path.join("scripts", "quests", "otherAreas", "A_Moral_Manifest.lua"), quest)
got = sorted((c["zone"], c["key"], c["off"], c["npc"], tuple(c["items"]), tuple(c["kis"])) for c in found)
want = sorted([("ALTAR_ROOM", "YAGUDO_AVATAR", 0, "Stone_Lid", ("YAGUDO_HEADGEAR",), ()),
               ("ALTAR_ROOM", "POO_YOZO", 2, "Stone_Lid", ("YAGUDO_HEADGEAR",), ()),
               ("ALTAR_ROOM", "DUU_MASA_THE_ONECUT", 0, "qm2", (), ("VAULT_QUIPUS",))])
check(got == want, "the NMs an NPC calls: through the event its branch starts (with the worn item), in its own "
      "handler (with the key item it must hold, not the one it must not); not a monster's own handler, not an area "
      "event: %s" % got)
check(all(c["quest"] == ["quest", "A Moral Manifest"] for c in found), "the quest's title from its header: %s"
      % [c["quest"] for c in found][:1])
check(qp.title_of(os.path.join("scripts", "missions", "zilart", "helpers.lua"), quest) == ["mission", None],
      "a mission's helper file: a mission with no title")
check(qp.calls_in("x.lua", "local ID = zones[xi.zone.X]\nSpawnMob(ID.mob.A)\n") == [], "no area section: nothing")

print("== the card's words for a quest NM")
st = nms.parse_settings([""])
card = {"kind": "quest", "name": "Duu Masa the Onecut", "ids": [1],
        "time": {"quests": [["quest", "A Moral Manifest"]], "pops": [{"npc": "Stone_Lid", "items": ["yagudo_headgear"], "kis": []},
                                                                    {"npc": "qm2", "items": [], "kis": ["VAULT_QUIPUS"]}]}}
words = nms.describe(card, st)["retail"]
check(words == "during the quest A Moral Manifest, at Stone Lid or a ???", "quest and where: %s" % words)
plain = nms.describe({"kind": "quest", "name": "X", "ids": [1], "time": {}}, st)["retail"]
check(plain == "during a quest or mission", "a quest NM with no traced call keeps the old words: %s" % plain)
helper = nms.describe(dict(card, time={"quests": [["mission", None]], "pops": [{"npc": "_5i0"}]}), st)["retail"]
check(helper == "during a mission, at a door", "a helper file's mission, a door: %s" % helper)

# ----------------------------------------------------------------- the real nm_data.json against the server
print("== nm_data.json against the game server's zone data")
server = (sys.argv[1] if len(sys.argv) > 1 else wmp.server_dir()) or ""
skip = None
if not os.path.isfile(os.path.join(server, "data", "enums", "zone.yaml")):
    skip = "no game server folder at %r" % server
else:
    try:
        import yaml  # noqa: F401
    except ImportError:
        skip = "PyYAML is not installed (pip install pyyaml)"
    if not skip and not any(os.path.isfile(os.path.join(p, "build_mobdb_data.py")) for p in [wmp.KIT or ""] + sys.path):
        skip = "the kit's build_mobdb_data.py was not found"
if skip:
    print("  (%s: skipped)" % skip)
else:
    bad = chk.check_server(server)
    check(not bad, "%d NM(s) in nm_data.json differ from the server's zone data (run python tools/make_nm_data.py %s):\n  %s"
          % (len(bad), server, "\n  ".join(bad[:10])))

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
