"""World monitor's NM card, 2.30.0 (2026-12-07): what each drop is used for and the level of each piece of equipment.
tools/nm_item_uses.py reads the server's scripts (a ??? whose onTrade takes the item to call an NM, quests and missions
that take it, battlefields it opens, other NPCs that take it in a trade; never a reward), make_nm_data.py writes the
result into nm_data.json's "uses", world_monitor_nms.py puts it on the card (uses_of, detail) and the page writes it
under each drop (world_monitor/nms.js usesLines / usesHtml, run in Node when it is installed). No server, database,
game or screen needed: the scripts are made in a temporary folder.

    python tests/test_world_monitor_item_uses.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
sys.path.insert(1, os.path.join(ROOT, "tools"))
import world_monitor_nms as nms  # noqa: E402
import nm_item_uses as uses  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


print("== Lua blocks and trades")
src = """
local entity = {}
-- a comment with end and function in it
entity.onTrade = function(player, npc, trade)
    local s = "end if do"   --[[ a long comment: end end ]]
    for i = 1, 2 do
        if npcUtil.tradeHas(trade, xi.item.REMNANT_OF_A_CEREBRATOR) then
            player:confirmTrade()
        elseif npcUtil.tradeHas(trade, { 4373, { 1187, 3 } }) then
            repeat i = i + 1 until i > 3
        end
    end
end

entity.onTrigger = function(player, npc)
    npcUtil.giveItem(player, xi.item.BIRD_EGG)
end
return entity
"""
bodies = uses.trade_bodies(src)
check(len(bodies) == 1 and bodies[0].startswith("function(player") and bodies[0].endswith("end")
      and "BIRD_EGG" not in bodies[0] and "confirmTrade" in bodies[0],
      "trade_bodies: the whole onTrade, past strings, comments and nested blocks, and nothing after it: %r" % bodies)
enum = uses.enum_ids("xi.item = {\n    REMNANT_OF_A_CEREBRATOR = 1768,\n    BIRD_EGG                = 4570,\n"
                     "    CLOUDY_ORB = 1551,\n}\n")
check(enum == {"REMNANT_OF_A_CEREBRATOR": 1768, "BIRD_EGG": 4570, "CLOUDY_ORB": 1551}, "enum_ids: %s" % enum)
check(uses.items_in(bodies[0], enum) == [1768, 4373, 1187],
      "items_in: xi.item names and numbers in a trade check, not the count 3: %s" % uses.items_in(bodies[0], enum))
check(uses.items_in(bodies[0], enum, known_ids={1768, 4373}) == [1768, 4373], "items_in: only known item ids")
quest = "quest.sections = {\n  [xi.zone.X] = {\n    ['Baunise'] = {\n      onTrade = function(player, npc, trade)\n" \
        "        if npcUtil.tradeHasExactly(trade, xi.item.CLOUDY_ORB) then return quest:progressEvent(1) end\n      end,\n" \
        "      onTrigger = function(player, npc) return quest:event(2) end,\n    },\n  },\n}\n"
check(uses.items_in("\n".join(uses.trade_bodies(quest)), enum) == [1551], "trade_bodies: a quest section's onTrade")
check(uses.header("-----\n-- Area: Qu'Bia Arena\n-- Name: Shattering Stars (DRK)\n-----\n") == ["Shattering Stars (DRK)"],
      "header: a Name: line, without the Area: line")
check(uses.header("-----\n-- Welcome t'Norg\n-- Zilart M2\n-----\nlocal x\n") == ["Welcome t'Norg", "Zilart M2"], "header: title lines")
check(uses.required_items("requiredItems = { xi.item.CLOUDY_ORB, wearMessage = 1 },") == ["CLOUDY_ORB"], "required_items")
check([uses.npc_name(n) for n in ("qm_deviator", "qm2", "_4e2", "Rabbit_Footprint", "relic")]
      == ["???", "???", "a door", "Rabbit Footprint", "Relic"], "npc_name")

print("== scan a server's scripts")
tmp = tempfile.mkdtemp(prefix="wm_uses_")
server = os.path.join(tmp, "server")


def write(rel, text):
    path = os.path.join(server, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


write("scripts/zones/Promyvion-Vahzl/npcs/qm_deviator.lua",
      "entity.onTrade = function(player, npc, trade)\n  if npcUtil.tradeHas(trade, xi.item.REMNANT_OF_A_CEREBRATOR) and"
      " npcUtil.popFromQM(player, npc, ID.mob.DEVIATOR) then player:confirmTrade() end\nend\n")
write("scripts/zones/La_Theine_Plateau/npcs/FallenEgg.lua",
      "entity.onTrigger = function(player, npc)\n  npcUtil.giveItem(player, xi.item.BIRD_EGG)\nend\n")
for zone in ("Metalworks", "Cape_Teriggan"):
    write("scripts/zones/%s/npcs/relic.lua" % zone,
          "entity.onTrade = function(player, npc, trade)\n  if trade:hasItemQty(xi.item.BIRD_EGG, 1) then end\nend\n")
write("scripts/quests/sandoria/A_Knights_Test.lua", "-----------------------------------\n-- A Knight's Test\n"
      "-----------------------------------\n" + quest + "quest.reward = { item = xi.item.BIRD_EGG }\n")
write("scripts/missions/rotz/02_Welcome_to_Norg.lua", "-----------------------------------\n-- Welcome t'Norg\n-- Zilart M2\n"
      "-----------------------------------\nmission.sections = { onTrade = function(p, n, trade)\n"
      "  return npcUtil.tradeHas(trade, xi.item.REMNANT_OF_A_CEREBRATOR)\nend }\n")
write("scripts/battlefields/Balgas_Dais/charming_trio.lua", "-----------------------------------\n-- Charming Trio\n"
      "-- Balga's Dais BCNM20, Cloudy Orb\n-----------------------------------\n"
      "local content = Battlefield:new({\n    requiredItems = { xi.item.CLOUDY_ORB, wearMessage = 1 },\n})\n")
area = lambda folder: folder.replace("_", " ")
found = uses.scan(server, enum, area, {("Promyvion-Vahzl", "qm_deviator"): [("Deviator", 22)]})
check(found.get(1768) == [["pop", "Deviator", 22, "???"], ["mission", "Welcome t'Norg", "Zilart M2"]],
      "scan: the ??? that calls Deviator, then the mission: %s" % found.get(1768))
check(found.get(4570) == [["trade", "Relic", "Cape Teriggan"], ["trade", "Relic", "Metalworks"]],
      "scan: the egg the ??? only gives out and the quest's reward are not uses; the relic NPCs take it: %s" % found.get(4570))
check(found.get(1551) == [["battle", "Charming Trio", "Balgas Dais"], ["quest", "A Knight's Test", "San d'Oria"]],
      "scan: a battlefield's entry item and a quest's trade: %s" % found.get(1551))

print("== trade summaries (2.79.0)")
vola = """
local ID = zones[xi.zone.LOWER_JEUNO]
local entity = {}
entity.onTrade = function(player, npc, trade)
    if
        player:getQuestStatus(xi.questLog.JEUNO, xi.quest.id.jeuno.FISTFUL_OF_FURY) == xi.questStatus.QUEST_ACCEPTED and
        trade:hasItemQty(xi.item.NUE_FANG, 1) and
        trade:hasItemQty(xi.item.MORBOLGER_VINE, 1) and
        trade:getItemCount() == 2
    then
        player:startEvent(213) -- "then end" in a comment
    elseif npcUtil.tradeHas(trade, xi.item.BIRD_EGG) then
        player:startEvent(99)
    end
end
entity.onEventFinish = function(player, csid, option, npc)
    if csid == 216 and option == 1 then
        player:addQuest(xi.questLog.JEUNO, xi.quest.id.jeuno.FISTFUL_OF_FURY)
    elseif csid == 213 then
        if player:getFreeSlotsCount() == 0 then
            player:messageSpecial(ID.text.ITEM_CANNOT_BE_OBTAINED, xi.item.BROWN_BELT)
        else
            player:addItem(xi.item.BROWN_BELT)
            player:completeQuest(xi.questLog.JEUNO, xi.quest.id.jeuno.FISTFUL_OF_FURY)
        end
    elseif csid == 99 then
        npcUtil.giveCurrency(player, 'gil', xi.settings.main.GIL_RATE * 800)
        if option == 1 then
            npcUtil.giveCurrency(player, 'gil', 3000)
        end
        player:addKeyItem(xi.keyItem.MAP_OF_THE_JEUNO_AREA)
    end
end
"""
ienum = {"NUE_FANG": 1052, "MORBOLGER_VINE": 1013, "BIRD_EGG": 4570, "BROWN_BELT": 13202}
quests = uses.quest_table("xi.quest.area =\n{\n    [xi.questLog.JEUNO]       = 'jeuno',\n}\n"
                          "xi.quest.id =\n{\n    [xi.quest.area[xi.questLog.JEUNO]] =\n    {\n        CANDLE_MAKING = 40,\n"
                          "        FISTFUL_OF_FURY = 41, -- +\n    },\n}\n")
check(quests == {("jeuno", "CANDLE_MAKING"): (3, 40), ("jeuno", "FISTFUL_OF_FURY"): (3, 41)}, "quest_table: %s" % quests)
br = uses.branches(uses.trade_bodies(vola)[0])
check(len(br) == 2 and "MORBOLGER_VINE" in br[0][0] and "startEvent(213)" in br[0][1] and "BIRD_EGG" in br[1][0],
      "branches: the if and the elseif, each with its condition and body: %s" % [b[0][-40:] for b in br])
vb = uses.trade_details(vola, uses.trade_bodies(vola), 1013, ienum, quests=quests)
check(vb == [{"q": [3, 41, "Fistful of Fury"], "w": [1052], "r": [13202]}],
      "trade_details: the quest, the item traded with it, the belt its event gives (not the message's): %s" % vb)
egg = uses.trade_details(vola, uses.trade_bodies(vola), 4570, ienum, quests=quests)
check(egg == [{"g": [800, 3000], "ki": ["Map of the Jeuno Area"]}],
      "trade_details: gil (lowest and highest when it pays by option) and a key item, no quest: %s" % egg)
iq = ("local quest = Quest:new(xi.questLog.JEUNO, xi.quest.id.jeuno.CANDLE_MAKING)\n"
      "quest.reward = { item = xi.item.BROWN_BELT, title = xi.title.X }\n"
      "quest.sections = { { [xi.zone.LOWER_JEUNO] = { ['Vola'] = {\n"
      "    onTrade = function(player, npc, trade)\n"
      "        if npcUtil.tradeHasExactly(trade, { xi.item.NUE_FANG, xi.item.BIRD_EGG }) then\n"
      "            return quest:progressEvent(300)\n        end\n    end,\n},\n"
      "    onEventFinish = { [300] = function(player, csid, option, npc)\n"
      "        if quest:complete(player) then player:confirmTrade() end\n    end, },\n} } }\n")
qd = uses.trade_details(iq, uses.trade_bodies(iq), 1052, ienum, quest_reward=True, quests=quests)
check(qd == [{"w": [4570], "r": [13202]}], "trade_details: a quest file's trade gives its quest.reward when it completes: %s" % qd)
# (2.80.1) gil traded with it (A Moral Manifest's Ponono: velvet cloth, rainbow cloth and 10,000 gil) is no item
gq = iq.replace("{ xi.item.NUE_FANG, xi.item.BIRD_EGG }", "{ { xi.item.NUE_FANG, 1 }, { xi.item.BIRD_EGG, 1 }, { xi.item.GIL, 10000 } }")
gd = uses.trade_details(gq, uses.trade_bodies(gq), 1052, dict(ienum, GIL=65535), quest_reward=True, quests=quests)
check(gd == [{"w": [4570], "r": [13202]}], "trade_details: gil traded with it is not listed as an item: %s" % gd)
check(uses.enum_title("A_FEATHER_IN_ONES_CAP") == "A Feather in Ones Cap", "enum_title")

print("== nm_data.json")
real = nms.load_data()
gear = [(k, v) for k, v in real["items"].items() if v[2] in ("equip", "weapon")]
check(gear and all(v[5] > 0 for _, v in gear),
      "every piece of equipment has its level (item_equipment matched by id, not its short name): %s"
      % [k for k, v in gear if not v[5]][:5])
check(real["items"]["katayama_ichimonji"][5] > 0, "Katayama Ichimonji has a level (its equipment row says katayama)")
check(["pop", "Deviator", 22, "???"] in real["uses"].get("remnant_of_a_cerebrator", []), "the Cerebrator's remnant calls Deviator")
check(not real["uses"].get("bird_egg"), "a bird egg is not a pop item (the Fallen Egg only gives it out)")
lee = next(n for n in real["nms"] if n["name"] == "Aroma Leech")
check(lee["time"]["pops"][0]["items"] == [], "Aroma Leech's ??? takes no item (the sachets are its reward)")

print("== the card")
data_file = os.path.join(tmp, "nm_data.json")
with open(data_file, "w") as f:
    json.dump({"zones": {"22": {"name": "Promyvion - Vahzl"}},
               "items": {"remnant_of_a_cerebrator": [1768, "", "item", 0, 0, 0, 0, 0],
                         "bounding_boots": [15351, "", "equip", 1, 1, 7, 2473969, 256]},
               "uses": {"remnant_of_a_cerebrator": [["pop", "Deviator", 22, "???"], ["pop", "Nobody", 22, "???"],
                                                    ["quest", "A Knight's Test", "San d'Oria"]]},
               "nms": [{"zone": 22, "name": "Cerebrator", "kind": "timed", "drops": [["remnant_of_a_cerebrator", 1000],
                                                                                      ["bounding_boots", 100]], "time": {}},
                       {"zone": 22, "name": "Deviator", "kind": "forcepop", "drops": [], "time": {}}]}, f)
os.makedirs(os.path.join(server, "settings"), exist_ok=True)
book = nms.Nms(server, None, None, data_path=data_file, checklist_path=os.path.join(tmp, "nm_checklist.json"))
dt = book.detail(0)
rem = next(d for d in dt["drops"] if d["slug"] == "remnant_of_a_cerebrator")
check(rem["uses"] == [{"k": "pop", "nm": "Deviator", "zone": 22, "area": "Promyvion - Vahzl", "npc": "???", "i": 1},
                      {"k": "pop", "nm": "Nobody", "zone": 22, "area": "Promyvion - Vahzl", "npc": "???", "i": None},
                      {"k": "quest", "name": "A Knight's Test", "area": "San d'Oria"}],
      "card: a drop's uses, a pop with the NM's index for its link: %s" % rem["uses"])
boots = next(d for d in dt["drops"] if d["slug"] == "bounding_boots")
check("uses" not in boots and boots["lvl"] == 7, "card: an item with no use has none; the boots' level")
summary = book._trade_summary({"q": [3, 41, "Fistful of Fury"], "w": [[15351, "bounding_boots"]], "r": [[13202, "brown_belt"]],
                               "g": 800, "ki": ["Map of Jeuno"]})
boots_s, belt_s = summary["with"][0], summary["get"][0]
check(summary["quest"] == {"name": "Fistful of Fury", "ja": ""} and summary["gil"] == 800 and summary["ki"] == ["Map of Jeuno"]
      and boots_s["name"] == "Bounding Boots" and boots_s["lvl"] == 7 and boots_s["slug"] == "bounding_boots"
      and belt_s["name"] == "Brown Belt" and belt_s["id"] == 13202 and "uses" not in boots_s
      and "bg-wiki.com" in belt_s["link"] and "Brown+Belt" in belt_s["link"],
      "card: a trade's summary, its items as item cards (gear, wiki link, no uses), names from the slugs: %s" % summary)
book.quest_name = lambda log, qid: ("Fistful of Fury!", "JQ") if (log, qid) == (3, 41) else ("", "")
check(book._trade_summary({"q": [3, 41, "Fistful of Fury"]}) == {"quest": {"name": "Fistful of Fury!", "ja": "JQ"}},
      "card: the quest's name from the client when the monitor gives one")

print("== nms.js helpers")
node = shutil.which("node")
if not node:
    print("(Node is not installed: nms.js helpers not checked)")
else:
    js = os.path.join(tmp, "uses.mjs")
    with open(js, "w") as f:
        f.write(r"""
globalThis.location = { hash: '' };
const page = await import(process.argv[2]);
const u = [
  { k: 'pop', nm: 'Deviator', zone: 22, area: 'Promyvion - Vahzl', npc: '???', i: 7 },
  { k: 'pop', nm: 'Nobody', zone: 22, area: '', npc: 'Stone Lid', i: null },
  { k: 'battle', name: 'Charming Trio', area: "Balga's Dais" },
  { k: 'trade', name: 'Relic', area: 'Metalworks' },
  { k: 'quest', name: '<b>Q</b>', area: 'Jeuno' },
  { k: 'trade', name: 'Relic', area: 'Cape Teriggan' },
  { k: 'mission', name: "Welcome t'Norg", area: 'Zilart M2' },
  { k: 'trade', name: '???', area: 'Promyvion-Holla' },
];
console.log(JSON.stringify({ lines: page.usesLines(u), html: page.usesHtml(u), none: page.usesHtml(undefined),
  tip: page.itemTipHtml({ name: 'Remnant', kind: 'item', uses: u.slice(0, 1) }),
  sum: page.tradeSummary({ quest: { name: 'Fistful of Fury', ja: 'JQ' }, with: [{ name: 'Nue Fang', ja: 'JN' }, { name: 'Dodo Skin', ja: '' }],
    get: [{ name: 'Brown Belt', ja: 'JB' }] }, 'en'),
  sumJa: page.tradeSummary({ quest: { name: 'Fistful of Fury', ja: 'JQ' }, with: [{ name: 'Nue Fang', ja: 'JN' }, { name: 'Dodo Skin', ja: '' }],
    get: [{ name: 'Brown Belt', ja: 'JB' }] }, 'ja'),
  sumGil: page.tradeSummary({ gil: 3000, ki: ['Map of Jeuno'] }, 'en'),
  sumRange: page.tradeSummary({ quest: { name: 'Cargo' }, gil: [800, 3000] }, 'en'),
  sumQ: page.tradeSummary({ quest: { name: 'Cargo', ja: '' } }, 'en'),
  sumNone: page.tradeSummary({}, 'en'),
  sumHtml: page.tradeSummaryHtml({ quest: { name: 'Fistful of Fury', ja: 'JQ' }, with: [{ name: 'Nue <Fang>', ja: '' }],
    get: [{ slug: 'brown_belt', id: 13202, icon: true, name: 'Brown Belt', ja: 'JB', link: 'https://www.bg-wiki.com/x' }] }, 'ja'),
  relic: page.usesLines([{ k: 'trade', name: 'Relic', area: 'A', with: [{ name: 'X' }] }, { k: 'trade', name: 'Relic', area: 'B', with: [{ name: 'Y' }] },
    { k: 'trade', name: 'Relic', area: 'C', with: [{ name: 'X' }] }, { k: 'quest', name: 'Q', area: 'Jeuno', with: [{ name: '<i>' }] }]) }));
""")
    url = "file:///" + os.path.join(ROOT, "world_monitor", "nms.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "nms.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        lines = o["lines"]
        check(len(lines) == 7, "usesLines: the two Relic trades on one line: %s" % lines)
        check('data-goto-zone="22" data-goto-i="7">Deviator</a> at ??? (Promyvion - Vahzl)' in lines[0] and "Pops" in lines[0],
              "usesLines: a pop links to the NM's card: %s" % lines[0])
        check("<a" not in lines[1] and "Nobody</span>" not in lines[1] and lines[1].endswith("Nobody at Stone Lid"),
              "usesLines: an NM not in the list is plain text, no empty area: %s" % lines[1])
        check(lines[2].endswith("Opens</span> Charming Trio (Balga&#39;s Dais)") or "Charming Trio (Balga" in lines[2],
              "usesLines: a battlefield: %s" % lines[2])
        check("Trade</span> to Relic" in lines[3] and "in 2 areas" in lines[3] and "Metalworks, Cape Teriggan" in lines[3],
              "usesLines: one NPC in two areas, the areas in its title: %s" % lines[3])
        check("&lt;b&gt;Q&lt;/b&gt;" in lines[4] and "<b>Q" not in lines[4], "usesLines: names are escaped: %s" % lines[4])
        check("Mission</span> Welcome t" in lines[5] and "(Zilart M2)" in lines[5], "usesLines: a mission: %s" % lines[5])
        check(lines[6].endswith("Trade</span> at a ??? (Promyvion-Holla)"), "usesLines: a trade at a ??? that calls no NM: %s" % lines[6])
        check(o["html"].count('class="iuse"') == 3 and "+4 more" in o["html"], "usesHtml: three lines, then +4 more: %s" % o["html"])
        check(o["none"] == "", "usesHtml: nothing for an item with no use")
        check("Used for" in o["tip"] and "Deviator" in o["tip"], "itemTipHtml: the uses in the hover tip")
        check(o["sum"] == "Quest Fistful of Fury: with Nue Fang + Dodo Skin, gives Brown Belt", "tradeSummary: %s" % o["sum"])
        check(o["sumJa"] == "Quest JQ: with JN + Dodo Skin, gives JB", "tradeSummary in Japanese, English where none: %s" % o["sumJa"])
        check(o["sumGil"] == "Gives Map of Jeuno (key item), 3,000 gil", "tradeSummary: key item and gil: %s" % o["sumGil"])
        check(o["sumRange"] == "Quest Cargo: gives 800-3,000 gil", "tradeSummary: a gil range: %s" % o["sumRange"])
        check(o["sumQ"] == "Quest Cargo" and o["sumNone"] == "", "tradeSummary: a quest alone, nothing: %r %r" % (o["sumQ"], o["sumNone"]))
        h = o["sumHtml"]
        check(h.startswith("Quest JQ: with Nue &lt;Fang&gt;, gives <a class=\"iuse-item iuse-get\" data-item=\"brown_belt\" href=\"https://www.bg-wiki.com/x\"")
              and 'target="_blank"' in h and '/api/item/icon?id=13202' in h and h.endswith(">JB</a>"),
              "tradeSummaryHtml: what you get is a highlighted link with its icon, in the chosen language: %s" % h)
        r = o["relic"]
        check(len(r) == 3 and "in 2 areas" in r[0] and 'title="A, C"' in r[0] and "iuse-sum\">With X<" in r[0] and "(B)" in r[1],
              "usesLines: one NPC shares a line only where its summaries match: %s" % r)
        check("&lt;i&gt;" in r[2] and "With &lt;i&gt;" in r[2], "usesLines: a quest's summary, escaped: %s" % r[2])

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
