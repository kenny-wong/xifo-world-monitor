"""The Bags page of My stats (world_monitor_bags.py, bags.js): the quests that make your bags bigger, from scripts that fill
in a shared class and furniture that counts for a quest (world_monitor_guide.ScriptIndex), which one is next, the fame
it needs, and the steps the page lists (in Node when it is installed). No game, server or screen; with a server folder,
its own thirteen quest scripts are read too.

    python tests/test_world_monitor_bags.py [<game server folder>]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import world_monitor_bags as bags        # noqa: E402
import world_monitor_fame as fame        # noqa: E402
import world_monitor_guide as guide      # noqa: E402

NODE = shutil.which("node")
SERVER = sys.argv[1] if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else ""

HELPERS = """
xi.jeuno.helpers.GobbiebagQuest = {}

function xi.jeuno.helpers.GobbiebagQuest:new(params)
    local quest = Quest:new(xi.questLog.JEUNO, params.questId)

    quest.reward = params.reward

    local getReqsMet = function(player)
        return player:getFameLevel(xi.fameArea.JEUNO) >= params.fame
    end

    quest.sections =
    {
        {
            [xi.zone.LOWER_JEUNO] =
            {
                ['Bluffnix'] =
                {
                    onTrade = function(player, npc, trade)
                        if
                            npcUtil.tradeHasExactly(trade, params.tradeItems) or
                            npcUtil.tradeHasExactly(trade, params.tradeStew)
                        then
                            return quest:progressEvent(73)
                        end
                    end,
                },
            },
        },
    }

    return quest
end
"""
PART_II = """-----------------------------------
--  Log ID: 3, Quest ID: 28
--  NPC: Bluffnix:  !pos -43 6 -115 245
-----------------------------------
local params =
{
    questId   = xi.quest.id.jeuno.THE_GOBBIEBAG_PART_II,
    fame      = 1, -- was 4
    tradeStew = xi.item.BOWL_OF_GOBLIN_STEW_880,

    tradeItems =
    {
        xi.item.TURQUOISE,
        xi.item.MYTHRIL_INGOT,
    },

    reward =
    {
        title = xi.title.GREEDALOX,
    },
}

local quest = xi.jeuno.helpers.GobbiebagQuest:new(params)

return quest
"""
PICNIC = """-----------------------------------
-- Moogle : (Mog House, Home Nation)
-----------------------------------
local quest = Quest:new(xi.questLog.OTHER_AREAS, xi.quest.id.otherAreas.THE_MOOGLE_PICNIC)
-- check: player:getFameLevel(player:getNation()) >= 9
if player:getFameLevel(player:getNation()) >= 5 then
    if npcUtil.tradeMatches(trade, { { xi.item.SHRIMP_LURE, 1 }, { xi.item.GIL, 300 } }) then
    end
end
"""
BED = """-----------------------------------
-- ID: 4
-----------------------------------
itemObject.onFurniturePlaced = function(player)
    xi.quest.setVar(player, xi.questLog.OTHER_AREAS, xi.quest.id.otherAreas.THE_MOOGLE_PICNIC, 'bedPlacedTime', GetSystemTime())
end
"""
QUESTS = """
xi.quest.area = { [xi.questLog.JEUNO] = 'jeuno', [xi.questLog.OTHER_AREAS] = 'otherAreas', }
xi.quest.id =
{
    [xi.quest.area[xi.questLog.JEUNO]] =
    {
        THE_GOBBIEBAG_PART_II = 28,
    },
    [xi.quest.area[xi.questLog.OTHER_AREAS]] =
    {
        THE_MOOGLE_PICNIC = 101,
    },
}
"""
SCRIPT = """
const m = await import(process.argv[1]);
const g = await import(process.argv[1].replace('bags.js', 'guide.js'));
const ways = ['drop', 'drop', 'shop', 'drop', 'craft'].map((kind) => ({ kind }));
const lines = JSON.parse(process.argv[2]);
console.log(JSON.stringify({ few: [g.fewerDrops(ways, 2), g.fewerDrops(ways, 0)].map(([w, more]) => [w.length, more]), midnight: m.japanMidnight(new Date(Date.UTC(2027, 0, 1, 3))),
  lines: lines.map((l) => [m.sizeNote(l), l.steps.map((s, i) => m.howTo(l, s, l.steps[i - 1]).map((h) => [h.ok, h.html.replace(/<[^>]+>/g, '')]))]) }));
"""


def item(name, have=0, **more):
    return dict({"type": "item", "id": 1, "name": name, "ja": "", "count": 1, "have": have, "owned": have > 0, "bags": [], "how": []}, **more)


def fake(done=(), current=()):
    """A stand-in for a monitor's own guide(): the quests done and accepted."""
    def one(log, qid):
        bag = log == 3
        needs = [item(n, i == 0) for i, n in enumerate("ABCD")] if bag else [item("Bed", place=True), item("E"), item("F", 1)]
        return {"name": "Quest %d" % qid, "ja": "", "state": {"done": qid in done, "current": qid in current}, "needs": needs,
                "instead": [item("Stew")] if bag else [], "where": [{"zone": 245, "area": "Lower Jeuno", "name": "Bluffnix"}] if bag else []}
    return one


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Scripts(unittest.TestCase):
    def test_a_shared_class_and_furniture(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            write(scripts / "globals" / "quests.lua", QUESTS)
            write(scripts / "quests" / "jeuno" / "helpers.lua", HELPERS)
            write(scripts / "quests" / "jeuno" / "Part_II.lua", PART_II)
            write(scripts / "quests" / "otherAreas" / "Picnic.lua", PICNIC)
            write(scripts / "items" / "mahogany_bed.lua", BED)
            found = guide.ScriptIndex(tmp).build().scripts
        self.assertEqual(set(found), {("q", 3, 28), ("q", 4, 101)})
        part, picnic = found[("q", 3, 28)], found[("q", 4, 101)]
        self.assertEqual(part["trade"], {"TURQUOISE": 1, "MYTHRIL_INGOT": 1})
        self.assertEqual((part["instead"], part["fame"]), ({"BOWL_OF_GOBLIN_STEW_880": 1}, 1))
        self.assertEqual(part["reward"], {"title": "GREEDALOX"})
        self.assertEqual(part["npcs"], [["LOWER_JEUNO", "Bluffnix"]])
        self.assertEqual(part["places"], [{"name": "Bluffnix", "x": -43, "y": 6, "z": -115, "zone": 245}])
        self.assertEqual((picnic["trade"], picnic["gil"], picnic["fame"]), ({"SHRIMP_LURE": 1}, 300, 5))
        self.assertEqual((picnic["placed"], picnic["who"]), ([4], [["Moogle", "Mog House, Home Nation"]]))
        self.assertEqual(guide.item_ids(picnic, {"SHRIMP_LURE": 17}), [4, 17])

    def test_places(self):
        text = "-- Qutiba, Whitegate, !pos 92 -7.5 -130 50\n-- Whitegate Region !pos 71 0 9.299 50\n-- qm1 : !pos -62.2 -7.9 -137.1\n" \
               "-- Halver : !pos: 600 40 -515 132\n-- Ghebi !pos 16 -.1 -5.2 245\n"
        self.assertEqual([(p["name"], p["y"], p["zone"]) for p in guide.places(text)], [("Qutiba", -8, 50), ("Halver", 40, 132), ("Ghebi", 0, 245)])

    @unittest.skipUnless(SERVER, "no server folder given")
    def test_the_real_ones(self):
        found = guide.ScriptIndex(SERVER).build().scripts
        for line in bags.LINES:
            for qid in line["quests"]:
                rec = found[("q", line["log"], qid)]
                self.assertEqual(len(rec["trade"]), 4 if line["key"] == "bag" else 2, rec["file"])
                self.assertTrue(rec["fame"], rec["file"])
                self.assertEqual(len(rec["instead"] if line["key"] == "bag" else rec["placed"]), 1, rec["file"])


class Page(unittest.TestCase):
    def page(self, sizes, done=(), current=(), ranks=None, nation=1, old=None):
        rows = fame.rows(ranks if ranks is not None else {"jeuno": {"rank": 4}, "bastok": {"rank": 2}})
        return bags.page(sizes, fake(done, current), lambda log, qid: 3 if log == 4 else 1, rows, nation, old)

    def test_what_is_next(self):
        bag, safe = self.page({0: 40, 1: 50}, done=(27, 28), current=(29,))
        self.assertEqual([s["state"] for s in bag["steps"]], ["done", "done", "now"] + ["later"] * 7)
        self.assertEqual([(s["from"], s["to"], s["adds"]) for s in bag["steps"]][1:4], [(35, 40, False), (40, 45, True), (45, 50, True)])
        self.assertEqual((bag["size"], bag["most"], bag["done"], len(bag["steps"])), (40, 80, 2, 10))
        self.assertEqual([s["state"] for s in safe["steps"]], ["next", "later", "later"])
        self.assertEqual((safe["most"], safe["waits"]), (80, {"bed": "minute", "gift": "minute"}))
        need = lambda s: [s["fame"][k] for k in ("need", "have", "en")]
        self.assertEqual(need(safe["steps"][0]), [3, 2, "Bastok"])
        self.assertEqual(need(bag["steps"][0]), [1, 4, "Jeuno"])

    def test_not_known(self):
        bag, safe = self.page({}, ranks={}, nation=None)
        self.assertEqual((bag["size"], bag["steps"][0]["adds"], bag["steps"][0]["fame"]["have"]), (None, True, None))
        self.assertEqual(safe["steps"][0]["fame"]["en"], "")

    def test_older_rules(self):
        found = bags.old_rules(["[xi.quest.id.jeuno.THE_GOBBIEBAG_PART_I   ] = 3,\n[xi.quest.id.jeuno.THE_GOBBIEBAG_PART_X] = 9, 'GobbiebagQuest.new'",
                                "xi.moghouse.moghouseZones section.onEventFinish = JstMidnight() bedPlacedTime < NextConquestTally()"])
        self.assertEqual(found, {"fame": {"THE_GOBBIEBAG_PART_I": 3, "THE_GOBBIEBAG_PART_X": 9}, "waits": {"bed": "tally", "gift": "midnight"}})
        bag, safe = self.page({0: 30}, old={"fame": {(3, 27): 3}, "waits": found["waits"]})
        self.assertEqual([bag["steps"][0]["fame"]["need"], bag["steps"][1]["fame"]["need"]], [3, 1])
        self.assertEqual(safe["waits"], {"bed": "tally", "gift": "midnight"})

    @unittest.skipUnless(NODE, "Node is not installed")
    def test_the_steps_in_words(self):
        lines = self.page({0: 30, 1: 50}, old={"fame": {(3, 27): 5}, "waits": {"gift": "midnight"}}) + self.page({0: 80, 1: 80}, done=(100,), ranks={})
        out = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT, (ROOT / "world_monitor" / "bags.js").as_uri(), json.dumps(lines)],
                             capture_output=True, text=True, timeout=30, encoding="utf-8", env=dict(os.environ, TZ="Europe/London"))
        self.assertTrue(out.stdout.strip(), out.stderr)
        got = json.loads(out.stdout)
        self.assertRegex(got["midnight"], r"^\d\d:\d\d$")
        self.assertEqual(got["few"], [[4, 1], [5, 0]])
        bag, safe, full, tried = got["lines"]
        self.assertEqual(bag[0], "")
        self.assertEqual([ok for ok, _ in bag[1][0]], [False, False, False, False])
        self.assertRegex(bag[1][0][0][1], r"^Have fame rank 5 or more in Jeuno .*Yours is 4\. \(rises with")
        self.assertIn("or only one Stew instead. You have 1 of 4.", bag[1][0][2][1])
        self.assertEqual(bag[1][1][0], [False, "Finish Quest 27 first."])
        self.assertIn("Place a Bed in the Mog House of your home nation, Bastok", safe[1][0][1][1])
        self.assertIn("Wait a minute, then talk", safe[1][0][2][1])
        self.assertIn("You have 1 of 2.", safe[1][0][3][1])
        self.assertIn("After midnight in Japan", safe[1][0][4][1])
        self.assertIn("already has 80 slots", full[0])
        self.assertTrue(all(ok for ok, _ in tried[1][0]))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
