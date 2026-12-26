"""World monitor 2.73.0: the quest guide (world_monitor_guide.py, Monitor.guide, GET /api/guide*). Checks: a quest
script read for its places, NPCs, trades, gil, key items checked / handed out / taken, items made of key items and
its reward; a script's quest or mission found from its Quest:new / Mission:new line; NPC positions from the zone data;
the script index over a stand-in server (key item sources, shops); the client's key item names and the key item bits;
the wiki HTML cut down to safe tags with pictures through the monitor; the wiki store (cached, kept when the wiki does
not answer, search fallback, FF11用語辞典's article); one guide built for a character; and the routes on a stand-in
database. No network.

    python tests/test_world_monitor_guide.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
import world_monitor_guide as gd  # noqa: E402
import world_monitor_stats as st  # noqa: E402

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


SCRIPT = """-----------------------------------
-- In Defiant Challenge
-----------------------------------
-- Maat : !pos 8 3 118 243
-- qm10 : !pos -83.391 -8.222 79.065 197
-----------------------------------
local quest = Quest:new(xi.questLog.JEUNO, xi.quest.id.jeuno.IN_DEFIANT_CHALLENGE)

local keyItemTable =
{
    [xi.zone.CRAWLERS_NEST] = { xi.item.CLUMP_OF_EXORAY_MOLD, 1, 2, xi.keyItem.EXORAY_MOLD_CRUMB1, xi.keyItem.EXORAY_MOLD_CRUMB2 },
}

quest.reward =
{
    item  = xi.item.LIGHT_AXE,
    gil   = 500,
    title = xi.title.HORIZON_BREAKER,
}

quest.sections =
{
    {
        check = function(player, status, vars)
            return status == xi.questStatus.QUEST_ACCEPTED -- { not a brace that counts }
        end,

        [xi.zone.RULUDE_GARDENS] =
        {
            ['Maat'] =
            {
                onTrade = function(player, npc, trade)
                    if npcUtil.tradeHasExactly(trade, { xi.item.CLUMP_OF_EXORAY_MOLD, { xi.item.LIZARD_SKIN, 3 }, { 'gil', 200 } }) then
                        return quest:progressEvent(81)
                    end
                end,

                onTrigger = function(player, npc)
                    if player:hasKeyItem(xi.keyItem.RANK_REPORT) and player:hasItem(xi.item.SILVER_RING) then
                        return quest:event(80)
                    end
                end,
            },

            onEventFinish =
            {
                [81] = function(player, csid, option, npc)
                    player:delKeyItem(xi.keyItem.EXORAY_MOLD_CRUMB1)
                end,
            },
        },

        [xi.zone.CRAWLERS_NEST] =
        {
            ['qm10'] =
            {
                onTrigger = function(player, npc)
                    handleQMTrigger(player, xi.zone.CRAWLERS_NEST, xi.keyItem.EXORAY_MOLD_CRUMB1)
                end,
            },
            ['qm11'] =
            {
                onTrigger = function(player, npc)
                    if not player:hasKeyItem(xi.keyItem.EXORAY_MOLD_CRUMB2) then
                        npcUtil.giveKeyItem(player, xi.keyItem.EXORAY_MOLD_CRUMB2)
                    end
                end,
            },
        },
    },
}

return quest
"""

tmp = tempfile.mkdtemp(prefix="xifo-wm-guide-")
try:
    print("== a quest script")
    r = gd.read_script(SCRIPT)
    check(r["places"] == [{"name": "Maat", "x": 8, "y": 3, "z": 118, "zone": 243},
                          {"name": "qm10", "x": -83, "y": -8, "z": 79, "zone": 197}], "the places at its top (%s)" % r["places"])
    check(r["npcs"] == [["RULUDE_GARDENS", "Maat"], ["CRAWLERS_NEST", "qm10"], ["CRAWLERS_NEST", "qm11"]],
          "the NPCs of each area's block (%s)" % r["npcs"])
    check(r["trade"] == {"CLUMP_OF_EXORAY_MOLD": 1, "LIZARD_SKIN": 3} and r["gil"] == 200, "trades and gil (%s)" % r["trade"])
    check(r["items_checked"] == ["SILVER_RING"] and r["ki_checked"] == ["RANK_REPORT"], "items and key items checked")
    check(r["ki_given"] == {"EXORAY_MOLD_CRUMB1": [["CRAWLERS_NEST", "qm10"]], "EXORAY_MOLD_CRUMB2": [["CRAWLERS_NEST", "qm11"]]},
          "key items handed out at an NPC, also through a helper; a 'not hasKeyItem' check is no need (%s)" % r["ki_given"])
    check(r["ki_taken"] == ["EXORAY_MOLD_CRUMB1"], "key items taken back")
    check(r["made_from"] == {"CLUMP_OF_EXORAY_MOLD": ["EXORAY_MOLD_CRUMB1", "EXORAY_MOLD_CRUMB2"]}, "an item made of key items")
    check(r["reward"] == {"items": ["LIGHT_AXE"], "gil": 500, "title": "HORIZON_BREAKER"}, "the reward (%s)" % r["reward"])
    check(gd.npc_label("qm10") == "???" and gd.npc_label("_6t2") == "???" and gd.npc_label("Hanaa_Punaa") == "Hanaa Punaa",
          "NPC labels")

    server = os.path.join(tmp, "server")
    write(os.path.join(server, "scripts", "globals", "quests.lua"), """
xi.quest.area =
{
    [xi.questLog.SANDORIA]    = 'sandoria',
    [xi.questLog.JEUNO]       = 'jeuno',
}
xi.quest.id =
{
    [xi.quest.area[xi.questLog.JEUNO]] =
    {
        IN_DEFIANT_CHALLENGE = 128,
    },
}
""")
    write(os.path.join(server, "scripts", "globals", "missions.lua"), """
xi.mission.area =
{
    [xi.mission.log_id.SANDORIA]    = 'sandoria',
}
xi.mission.id =
{
    [xi.mission.area[xi.mission.log_id.SANDORIA]] =
    {
        THE_RESCUE_DRILL = 3,
    },
}
""")
    qn, mn = gd.log_ids(server)
    check(qn == ({"sandoria": 0, "jeuno": 3}, {3: {"IN_DEFIANT_CHALLENGE": 128}}) and mn[1] == {0: {"THE_RESCUE_DRILL": 3}},
          "log areas and enum names (%s / %s)" % (qn, mn))
    check(gd.script_owner(SCRIPT, qn, mn) == ("q", 3, 128), "a quest script's owner")
    check(gd.script_owner("local mission = Mission:new(xi.mission.log_id.SANDORIA, xi.mission.id.sandoria.THE_RESCUE_DRILL)",
                          qn, mn) == ("m", 0, 3), "a mission script's owner")
    check(gd.script_owner("return {}", qn, mn) is None, "another script: none")

    print("== the server's scripts and zone data")
    write(os.path.join(server, "scripts", "quests", "jeuno", "LB01.lua"), SCRIPT)
    write(os.path.join(server, "scripts", "missions", "sandoria", "2_1.lua"),
          "local mission = Mission:new(xi.mission.log_id.SANDORIA, xi.mission.id.sandoria.THE_RESCUE_DRILL)\n"
          "mission.sections =\n{\n    {\n        [xi.zone.LA_THEINE_PLATEAU] =\n        {\n            ['Vicorpasse'] =\n"
          "            {\n                onTrigger = function(player, npc)\n"
          "                    npcUtil.giveKeyItem(player, xi.keyItem.RESCUE_TRAINING_CERTIFICATE)\n"
          "                end,\n            },\n        },\n    },\n}\n")
    write(os.path.join(server, "scripts", "zones", "Lower_Jeuno", "npcs", "Adelflete.lua"),
          "entity.onTrigger = function(player, npc)\n    local stock =\n    {\n        { xi.item.SILVER_RING, 1250 },\n    }\n"
          "    xi.shop.general(player, stock)\nend\n")
    write(os.path.join(server, "scripts", "zones", "Port_Jeuno", "npcs", "Gate.lua"),
          "entity.onEventFinish = function(player, csid)\n    npcUtil.giveKeyItem(player, xi.ki.RANK_REPORT) -- here\nend\n")
    write(os.path.join(server, "data", "zones", "rulude_gardens", "npcs.yaml"), """npcs:
  17772561:
    script:       Maat
    display_name: Maat
    at:           [11.2, 3.0, 118.9, 64]
  17772562:
    script:       qm_hidden
    display_name: ???
    at:           [0, 0, 0, 0]
""")
    write(os.path.join(server, "scripts", "enum", "item.lua"), "xi.item =\n{\n    CLUMP_OF_EXORAY_MOLD = 1089,\n"
          "    LIZARD_SKIN = 852,\n    SILVER_RING = 13465,\n    LIGHT_AXE = 16667,\n}\n")
    write(os.path.join(server, "scripts", "enum", "key_item.codegen.lua"), "xi.keyItem =\n{\n    RANK_REPORT = 30,\n"
          "    EXORAY_MOLD_CRUMB1 = 2137,\n    EXORAY_MOLD_CRUMB2 = 2138,\n}\n")
    write(os.path.join(server, "scripts", "enum", "zone.codegen.lua"), "xi.zone =\n{\n    RULUDE_GARDENS = 243,\n"
          "    CRAWLERS_NEST = 197,\n}\n")
    check(gd.enum_ids(os.path.join(server, "scripts", "enum", "zone.codegen.lua")) == {"RULUDE_GARDENS": 243, "CRAWLERS_NEST": 197},
          "an enum file read")
    npcs = gd.read_npcs(open(os.path.join(server, "data", "zones", "rulude_gardens", "npcs.yaml"), encoding="utf-8").read())
    check(npcs == {(243, "Maat"): {"name": "Maat", "pos": [11, 3, 119]}, (243, "qm_hidden"): {"name": "???", "pos": None}},
          "NPCs from the zone data, the zone from the id, 0,0,0 is no place (%s)" % npcs)
    idx = gd.ScriptIndex(server).build()
    check(set(idx.scripts) == {("q", 3, 128), ("m", 0, 3)} and idx.scripts[("q", 3, 128)]["file"] == "scripts/quests/jeuno/LB01.lua",
          "the index holds both scripts (%s)" % list(idx.scripts))
    check({"kind": "m", "log": 0, "id": 3, "zone": "LA_THEINE_PLATEAU", "npc": "Vicorpasse"} in idx.ki_sources["RESCUE_TRAINING_CERTIFICATE"],
          "a key item a mission hands out")
    check(idx.ki_sources["RANK_REPORT"] == [{"kind": "npc", "zone": "Port_Jeuno", "npc": "Gate"}], "a key item an NPC hands out")
    check(idx.shops == {"SILVER_RING": [{"zone": "Lower_Jeuno", "npc": "Adelflete", "price": 1250}]}, "shops (%s)" % idx.shops)
    check(idx.npc_at[(243, "Maat")]["pos"] == [11, 3, 119], "the zone data read")
    check(idx.build() is idx, "built once")

    print("== key items")
    blob = bytearray(8 * 128)
    for ki in (1, 2137, 513):
        blob[(ki // 512) * 128 + (ki % 512) // 8] |= 1 << (ki % 8)
    check(gd.has_key_item(bytes(blob), 2137) and gd.has_key_item(bytes(blob), 513) and not gd.has_key_item(bytes(blob), 2138),
          "owned key items from chars.keyitems (tables of 512)")
    check(not gd.has_key_item(b"", 5) and not gd.has_key_item(None, 5), "no blob: none")

    def dmsg(entries):
        body = b""
        for eid, texts in entries:
            n = 1 + len(texts)
            head = struct.pack("<I", n)
            off = 4 + 8 * n
            fields, data = [struct.pack("<II", off, 1)], struct.pack("<I", eid)
            off += 4
            for t in texts:
                raw = b"\0" * 28 + t.encode("shift_jis") + b"\0"
                fields.append(struct.pack("<II", off, 0))
                data += raw
                off += len(raw)
            body += (head + b"".join(fields) + data).ljust(700, b"\0")
        body = bytes(b ^ 0xFF for b in body)
        return (b"d_msg\0\0\0" + struct.pack("<HHIIIIIIII", 1, 1, 3, 3, 64 + len(body), 64, 0, 700, len(body), len(entries))).ljust(64, b"\0") + body

    game = os.path.join(tmp, "game")
    os.makedirs(game)
    files = {}
    for fid, entries in ((55594, [(1, ["鉱山労働報告書", "鉱山の報告。"]), (2, ["だいじなもの2"])]),
                         (55714, [(1, ["", "", "Zeruhn report", "Zeruhn reports", "\"The Galka...\""]), (2, ["", "", "x", "x", "d"])])):
        files[fid] = os.path.join(game, "%d.DAT" % fid)
        with open(files[fid], "wb") as f:
            f.write(dmsg(entries))
    kn = gd.key_item_names(game, dat_path=lambda g, fid: files.get(fid))
    check(kn[1] == {"en": "Zeruhn report", "ja": "鉱山労働報告書", "desc_en": "\"The Galka...\"", "desc_ja": "鉱山の報告。"},
          "key item names and descriptions, the English after its empty texts (%s)" % kn.get(1))
    check(kn[2]["ja"] == "", "a placeholder is no Japanese name")
    check(gd.log_text(["A Sentry's Peril", "Client: Glenne\nSummary: ..."]) == "Client: Glenne\nSummary: ..."
          and gd.log_text(["SDクエスト13", "依頼者"]) == "" and gd.log_text(None) == "", "a quest log's text")

    print("== wiki HTML")
    raw = ('<div class="mw-parser-output"><h2>Walkthrough<span class="mw-editsection">[edit]</span></h2>'
           '<p onclick="x()">Talk to <a href="/ffxi/Maat" style="color:red">Maat</a>.<script>alert(1)</script></p>'
           '<img src="/images/a/ab/Map.png" width="300" height="200" onerror="x()">'
           '<img src="https://evil.example/x.png"><iframe src="https://x"></iframe>'
           '<table><tr><td colspan="2" style="x">A&amp;B</td></tr></table><a href="javascript:alert(1)">bad</a>'
           '<div class="row h2"><div class="col-auto me-auto">攻略</div><div class="col-auto">'
           '<a href="/wiki.cgi?Command=Write&amp;id=5">edit</a></div></div><div class="bd-callout bd-callout-info">log</div></div>')
    out = gd.clean_html(raw, "https://www.bg-wiki.com/ffxi/In_Defiant_Challenge")
    check("<script" not in out and "alert" not in out and "onclick" not in out and "onerror" not in out and "style=" not in out
          and "<iframe" not in out, "scripts, handlers, styles and frames gone (%s)" % out)
    check('<a href="https://www.bg-wiki.com/ffxi/Maat" target="_blank" rel="noopener noreferrer">Maat</a>' in out,
          "links made absolute, in a new tab")
    check('<img src="/api/guide/img?u=https%3A%2F%2Fwww.bg-wiki.com%2Fimages%2Fa%2Fab%2FMap.png" alt="" loading="lazy" width="300" height="200">' in out,
          "a wiki picture goes through the monitor (%s)" % out)
    check("evil.example" not in out, "a picture from another site is left out")
    check('<td colspan="2">A&amp;B</td>' in out and "[edit]" not in out and "edit</a>" not in out,
          "table spans kept, text escaped, edit links gone")
    check("<h3>攻略</h3>" in out and "<blockquote>log</blockquote>" in out, "FF11用語辞典's headings and quoted log")
    raw = ('<h2>Walkthrough</h2><span id="250px&#124;thumb&#124;Davoi&#95;Map&#124;link=" class="tooltip-source">'
           '<figure><span><img src="/images/thumb/0/00/Davoi-map.jpg/250px-Davoi-map.jpg" width="250" height="250"></span>'
           '<figcaption>Davoi Map</figcaption></figure></span><p><span id="250px&#124;thumb&#124;Davoi&#95;Map&#124;link=-tooltip"'
           ' class="hidden" style="display: none;"><span><img src="/images/0/00/Davoi-map.jpg" width="512" height="512">'
           '</span></span></p><img src="/images/a/ab/Icon.png" width="20" height="20">'
           '<span id="t" class="tooltip-source">Maat</span><span id="t-tooltip" class="hidden">words only</span>'
           '<div style="display:none">secret</div><p class="mw-hidden-x">shown</p>')
    out = gd.clean_html(raw, "https://www.bg-wiki.com/ffxi/San_d%27Oria_Mission_3-1")
    check(out.count("<img") == 2 and "images%2F0%2F00%2FDavoi-map.jpg" in out and "250px-Davoi-map" not in out
          and "Icon.png" in out and "Davoi Map" in out,
          "BG Wiki's hover box: its full-size map shown, the thumbnail left out (%s)" % out)
    check("words only" not in out and "secret" not in out and "shown" in out,
          "other hidden parts left out (%s)" % out)
    page = '<div class="my-3"><ins class="adsbygoogle"></ins></div>\n<div class="col">本文</div><hr class="comment">コメント'
    check(gd.ffo_article(page) == '<div class="col">本文</div>' and gd.ffo_article("nothing") == "", "FF11用語辞典's article")

    print("== the wiki store")
    calls = []
    answers = {}

    def fetch(url):
        calls.append(url)
        if "fail" in answers:
            raise OSError("offline")
        for key, value in answers.items():
            if key in url:
                return value
        raise OSError("no answer for %s" % url)

    now = [1000]
    wiki = gd.Wiki(os.path.join(tmp, "wiki"), fetch=fetch, now=lambda: now[0])
    answers["page=In+Defiant"] = ("u", json.dumps({"parse": {"title": "In Defiant Challenge", "text": "<p>Go</p>"}}).encode(), "application/json")
    w = wiki.page("en", "In Defiant Challenge")
    check(w["title"] == "In Defiant Challenge" and w["html"] == "<p>Go</p>" and w["url"] == "https://www.bg-wiki.com/ffxi/In_Defiant_Challenge",
          "a BG Wiki page (%s)" % w)
    n = len(calls)
    check(wiki.page("en", "In Defiant Challenge")["html"] == "<p>Go</p>" and len(calls) == n, "kept: not fetched again")
    now[0] += gd.WIKI_KEEP_S + 1
    answers["fail"] = True
    w = wiki.page("en", "In Defiant Challenge")
    check(w.get("stale") and w["html"] == "<p>Go</p>", "old and the wiki does not answer: the kept copy, marked")
    check("error" in wiki.page("en", "Nothing Kept"), "nothing kept and no answer: an error")
    del answers["fail"]
    answers.clear()
    answers["page=Magicite&"] = ("u", json.dumps({"error": {"code": "missingtitle"}}).encode(), "")
    answers["list=search"] = ("u", json.dumps({"query": {"search": [{"title": "Magicite (San d'Oria)"}]}}).encode(), "")
    answers["page=Magicite+%28San"] = ("u", json.dumps({"parse": {"title": "Magicite (San d'Oria)", "text": "<p>M</p>"}}).encode(), "")
    check(wiki.page("en", "Magicite")["title"] == "Magicite (San d'Oria)", "no page of that name: the first search hit")
    answers.clear()
    answers["search.cgi"] = ("https://wiki.ffo.jp/html/5.html",
                             '<title>限界への挑戦/FF11用語辞典</title><div class="my-3"></div><div class="col">攻略</div><hr class="comment">'.encode(), "")
    w = wiki.page("ja", "限界への挑戦")
    check(w == {"title": "限界への挑戦", "url": "https://wiki.ffo.jp/html/5.html", "html": "<div>攻略</div>", "t": now[0], "v": gd.WIKI_CLEAN_V},
          "a FF11用語辞典 page through its title search (%s)" % w)
    check("error" in wiki.page("ja", ""), "no name: an error")
    kept_path = wiki._path("ja", "限界への挑戦|")
    with open(kept_path, "w", encoding="utf-8") as f:
        json.dump(dict(w, v=1, html="<div>old</div>"), f)
    n = len(calls)
    check(wiki.page("ja", "限界への挑戦")["html"] == "<div>攻略</div>" and len(calls) > n,
          "a page kept by an older cleaner is fetched again")
    answers["images/a.png"] = ("u", b"PNG", "image/png")
    check(wiki.image("https://www.bg-wiki.com/images/a.png") == (b"PNG", "image/png"), "a picture fetched")
    answers.clear()
    check(wiki.image("https://www.bg-wiki.com/images/a.png") == (b"PNG", "image/png"), "and kept")
    check(wiki.image("https://evil.example/a.png") is None and wiki.image("http://www.bg-wiki.com/a.png") is None
          and wiki.image("https://www.bg-wiki.com/a.svg") is None, "only https pictures of the wikis")

    print("== one guide")
    enums = {"item": {"CLUMP_OF_EXORAY_MOLD": 1089, "LIZARD_SKIN": 852, "SILVER_RING": 13465, "LIGHT_AXE": 16667},
             "ki": {"EXORAY_MOLD_CRUMB1": 2137, "EXORAY_MOLD_CRUMB2": 2138, "RANK_REPORT": 30},
             "zone": {"RULUDE_GARDENS": 243, "CRAWLERS_NEST": 197, "PORT_JEUNO": 246, "LOWER_JEUNO": 245}}
    names = {"item": lambda i: ({1089: "Exoray Mold", 852: "Lizard Skin", 13465: "Silver Ring", 16667: "Light Axe"}[i], "粘菌"),
             "ki": lambda k: {"en": "ki%d" % k, "ja": "だいじ%d" % k, "desc_en": "", "desc_ja": ""},
             "story": lambda k, l, i: ("Story", "物語")}
    g = gd.build_guide("q", 3, 128, rec=idx.scripts[("q", 3, 128)], title=("In Defiant Challenge", "限界への挑戦"),
                       state={"done": False, "current": True, "at": None}, texts=("依頼者", "Client"), enums=enums, names=names,
                       owned={852: {0: 2, 1: 1}, 13465: {0: 1}}, gil=150, ki_owned=lambda k: k == 2137,
                       item_sources=lambda i: {"drops": [{"mob": "Exoray", "zone": 197, "rate": 10.0, "kind": "drop"}] if i == 1089 else [],
                                               "crafts": [], "ah": {"count": 2, "min": 900} if i == 852 else {}},
                       ki_sources=idx.ki_sources, shops=idx.shops,
                       zone_names={243: "Ru'Lude Gardens", 197: "Crawlers Nest", 246: "Port Jeuno", 245: "Lower Jeuno"},
                       npc_at=idx.npc_at)
    by = {(n["type"], n.get("id")): n for n in g["needs"]}
    check(by[("gil", None)]["count"] == 200 and not by[("gil", None)]["owned"], "gil needed, not enough")
    mold = by[("item", 1089)]
    check(not mold["owned"] and [h["kind"] for h in mold["how"]] == ["combine", "drop"]
          and [p["id"] for p in mold["parts"]] == [2137, 2138], "an item made of key items: its parts, then drops (%s)" % mold["how"])
    check(mold["parts"][0]["owned"] and not mold["parts"][1]["owned"]
          and mold["parts"][0]["how"][0] == {"zone": 197, "area": "Crawlers Nest", "kind": "here", "npc": "???", "pos": [-83, -8, 79]},
          "its key items: yours or not, and the ??? with its place (%s)" % mold["parts"][0]["how"])
    skin = by[("item", 852)]
    check(skin["count"] == 3 and skin["have"] == 3 and skin["owned"] and skin["bags"] == [{"bag": "Inventory", "count": 2}, {"bag": "Mog Safe", "count": 1}]
          and skin["how"] == [{"count": 2, "min": 900, "kind": "ah"}], "three wanted, three in two bags; the auction house")
    ring = by[("item", 13465)]
    check(ring["owned"] and ring["how"] == [{"zone": 245, "area": "Lower Jeuno", "kind": "shop", "npc": "Adelflete", "price": 1250}],
          "an item checked for: a shop sells it")
    rank = by[("ki", 30)]
    check(not rank["owned"] and rank["how"] == [{"zone": 246, "area": "Port Jeuno", "kind": "npc", "npc": "Gate"}],
          "a key item from elsewhere: the NPC that hands it out")
    check(("ki", 2137) not in by, "a part is not listed twice")
    check(g["where"][0] == {"zone": 243, "area": "Ru'Lude Gardens", "name": "Maat", "pos": [11, 3, 119]},
          "where to go: an NPC where the zone data puts it (%s)" % g["where"][0])
    check(sum(1 for w in g["where"] if w["name"] == "???" and w["zone"] == 197) == 2
          and not any(w["name"] == "qm10" for w in g["where"]), "the ??? spots, the script's own place not twice (%s)" % g["where"])
    check(g["reward"] == {"items": [{"name": "Light Axe", "ja": "粘菌", "id": 16667}], "gil": 500, "title": "Horizon Breaker"},
          "the reward (%s)" % g["reward"])
    check(g["log_text"] == {"en": "Client", "ja": "依頼者"} and g["scripted"] and g["name"] == "In Defiant Challenge", "texts and names")
    drill = gd.build_guide("m", 0, 3, rec={"ki_given": {"RANK_REPORT": [["CRAWLERS_NEST", "qm10"], ["CRAWLERS_NEST", None],
                                                                     ["RULUDE_GARDENS", None]]}},
                           title=("x", ""), state={}, texts=("", ""), enums=enums, names=names, owned={}, gil=0,
                           ki_owned=lambda k: False, item_sources=lambda i: {}, ki_sources={}, shops={},
                           zone_names={197: "Crawlers Nest", 243: "Ru'Lude Gardens"}, npc_at={})
    check([(h["zone"], h["npc"]) for h in drill["needs"][0]["how"]] == [(197, "???"), (243, "")],
          "an event's end is no extra place where an NPC is named in that area (%s)" % drill["needs"][0]["how"])
    empty = gd.build_guide("m", 6, 101, rec=None, title=("Ancient Flames Beckon", ""), state={}, texts=("", ""), enums=enums,
                           names=names, owned={}, gil=0, ki_owned=lambda k: False, item_sources=lambda i: {},
                           ki_sources={}, shops={}, zone_names={})
    check(empty["needs"] == [] and empty["where"] == [] and not empty["scripted"], "no script: an empty guide")

    placed = gd.build_guide("q", 3, 128, rec=idx.scripts[("q", 3, 128)], title=("x", ""), state={}, texts=("", ""), enums=enums,
                            names=names, owned={}, gil=0, ki_owned=lambda k: False, item_sources=lambda i: {},
                            ki_sources=idx.ki_sources, shops=idx.shops, zone_names={243: "Ru'Lude Gardens"}, npc_at=idx.npc_at,
                            place=lambda zone, pos: {"map": 0, "c": [1.0, 2.0], "grid": "H-8"} if zone == 243 else {})
    check(placed["where"][0]["grid"] == "H-8" and placed["where"][0]["c"] == [1.0, 2.0]
          and all("grid" not in w for w in placed["where"] if w["zone"] != 243), "a place's map square, where a map has it")

    print("== the routes")
    import world_monitor as wm

    class FakeDb:
        def players(self):
            return [{"id": 1, "name": "Kenny", "gm": 0}]

        def zones(self):
            return {243: "Ru'Lude Gardens", 197: "Crawlers Nest"}

        def char_stats(self, cid):
            quests = bytearray(64 * 11)
            quests[3 * 64 + (128 // 8)] |= 1 << (128 % 8)
            return {"quests": bytes(quests), "missions": None, "zones": b""}

        def owned_items(self, cid, ids):
            return {1089: {0: 1}}

        def gil_and_keys(self, cid):
            return 300, bytes(blob)

        def item_sources(self, iid, zone_ok=None):
            return {"drops": [], "crafts": [], "ah": {}}

    mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"),
                     stats_dir=os.path.join(tmp, "mon-stats"))
    mon.db = FakeDb()
    check(mon.guide_parts is None, "nothing read for the guide yet")
    mon.warm_guide(0)
    check(mon.guide_parts is not None and mon.quest_ids is not None, "read ahead: the guide's data and the names")
    g = mon.guide(1, "q", 3, 128)
    by = {(n["type"], n.get("id")): n for n in g["needs"]}
    check(g["state"]["current"] and not g["state"]["done"], "its state from the character's quests")
    check(by[("item", 1089)]["owned"] and by[("gil", None)]["owned"], "owned items and gil from the database")
    check(g["file"] == "scripts/quests/jeuno/LB01.lua", "the script found")
    calls.clear()
    mon.guide_data()["wiki"].fetch = fetch
    answers["page=In+Defiant"] = ("u", json.dumps({"parse": {"title": "In Defiant Challenge", "text": "<p>Go</p>"}}).encode(), "")
    w = mon.guide_wiki("q", 3, 128, "en")
    check(w.get("html") == "<p>Go</p>", "the English walkthrough by the quest's name (%s)" % w)

    print("== guide.js: width, text size, Google (Node)")
    import subprocess
    page = "file:///" + os.path.join(ROOT, "world_monitor", "guide.js").replace(os.sep, "/").lstrip("/")
    script = ("import(%s).then((m) => console.log(JSON.stringify([m.widthAt(640, 1920), m.widthAt(1900, 1920), "
              "m.widthAt(-50, 1920), m.nextZoom(1, 1), m.nextZoom(1, -1), m.nextZoom(1.7, 1), m.nextZoom(0.7, -1), "
              "m.nextZoom(1.35, 0), m.googleLinks(\"A Sentry's Peril\", '警備兵は傷だらけ', 'q'), m.googleLinks('Bat Hunt', '', 'm'), "
              "m.spotLink({zone: 237, map: 0, c: [246.2, 254], grid: 'H-8'}, 'Cid'), m.spotLink({zone: 237, pos: [1, 2, 3]}, 'x'), m.guideLangs('en', false), m.guideLangs('ja', false), "
              "m.guideLangs('ja', true), m.guideLangs('en', true), m.guideLangs('x', false)])))" % json.dumps(page))
    try:
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
        o = json.loads(res.stdout.strip() or "null")
        if o is None:
            print(res.stderr[-800:])
        check(o and o[0] == 0.667 and o[1] == 0.188 and o[2] == 1, "a drag: two thirds; 360 px at least; all the window at most (%s)" % (o and o[:3]))
        check(o and o[3:8] == [1.1, 0.9, 1.7, 0.7, 1], "text size steps, kept within 70-170%%, back to 100%% (%s)" % (o and o[3:8]))
        check(o and o[8] == [{"label": "A Sentry's Peril", "url": "https://www.google.com/search?q=%22A%20Sentry's%20Peril%22%20FFXI%20quest"},
                             {"label": "警備兵は傷だらけ", "url": "https://www.google.com/search?q=" + "%E8%AD%A6%E5%82%99%E5%85%B5%E3%81%AF%E5%82%B7%E3%81%A0%E3%82%89%E3%81%91%20FF11"}],
              "Google by the English name (quoted, FFXI quest) and the Japanese one (FF11) (%s)" % (o and o[8]))
        check(o and o[9] == [{"label": "Bat Hunt", "url": "https://www.google.com/search?q=%22Bat%20Hunt%22%20FFXI%20mission"}],
              "a mission; no Japanese name: one link")
        check(o and ">(H-8)</a>" in o[10] and 'data-zone="237" data-map="0" data-x="246.2" data-y="254"' in o[10] and o[11] == "",
              "a map square linking to the spot; nothing without a map (%s)" % (o and o[10:12]))
        check(o and o[12:17] == [["en"], ["ja"], ["ja", "en"], ["en", "ja"], ["en"]],
              "the guide's languages: the chosen one only; with the other added, the chosen one first (%s)" % (o and o[12:]))
        pop = "file:///" + os.path.join(ROOT, "world_monitor", "map-pop.js").replace(os.sep, "/").lstrip("/")
        res = subprocess.run(["node", "--input-type=module", "-e", (
            "const m = await import(%s); const v = m.zoomAt({ s: 1, x: 0, y: 0 }, 2, 0.5, 0.5); "
            "console.log(JSON.stringify([v, m.panBy(v, 9, -9), m.zoomAt(v, 100, 0.5, 0.5).s, m.zoomAt(v, 0.01, 0.9, 0.1)]));")
            % json.dumps(pop)], capture_output=True, text=True, timeout=30, encoding="utf-8")
        z = json.loads(res.stdout.strip() or "null")
        check(z == [{"s": 2, "x": -0.5, "y": -0.5}, {"s": 2, "x": 0, "y": -1}, 6, {"s": 1, "x": 0, "y": 0}],
              "the map popup's zoom: about a point, never past the map's edges, at most six times (%s %s)" % (z, res.stderr[-300:]))
        print("== guide-pics.js: a walkthrough's maps big, its pictures ready to open (Node)")
        pics = "file:///" + os.path.join(ROOT, "world_monitor", "guide-pics.js").replace(os.sep, "/").lstrip("/")
        wiki = "https://www.bg-wiki.com/images/"

        def img(path, w, h, alt=""):
            return ('<img src="/api/guide/img?u=%s" alt="%s" loading="lazy" width="%d" height="%d">'
                    % (urllib.parse.quote(wiki + path, safe=""), alt, w, h))
        cases = [
            "<li><a>" + img("thumb/6/63/Palborough_Mines-map1.jpg/120px-Palborough_Mines-map1.jpg", 120, 120, "Palborough Mines Map 1") + "</a></li>",
            img("thumb/1/1f/Key_Item.png/20px-Key_Item.png", 20, 20) + img("2/22/Delkfutt_Key_description.png", 366, 88),
            img("thumb/a/ab/Shot_1.png/180px-Shot_1.png", 180, 140) + "</a></span>\n<div>Davoi map</div>",
            img("thumb/a/ab/Guard.jpg/180px-Guard.jpg", 180, 240) + "<br>See the map below",
            "<td>" + img("thumb/0/00/Davoi-map.jpg/100px-Davoi-map.jpg", 100, 100) + "</a>Davoi<span><a>"
            + img("0/00/Davoi-map.jpg", 600, 600) + "</a></span></td><td>" + img("0/00/Davoi-map.jpg", 600, 600) + "</td>",
            img("thumb/8/86/UtsuIchiMap.jpg/300px-UtsuIchiMap.jpg", 300, 150) + "<br>",
            img("thumb/4/4e/Crawlers_Nest_Full.png/300px-Crawlers_Nest_Full.png", 300, 300) + "<br>",
            img("thumb/7/71/HumeMA1.jpg/90px-HumeMA1.jpg", 90, 79),
            img("thumb/1/12/Throne_Room_Path.png/900px-Throne_Room_Path.png", 900, 252),
        ]
        res = subprocess.run(["node", "--input-type=module", "-e", "const m = await import(%s); console.log(JSON.stringify([%s.map(m.bigPictures), "
                              "m.pictureName('https://x/images/thumb/3/31/Fei%%27Yin-map1.jpg/99px-a.jpg')]))" % (json.dumps(pics), json.dumps(cases))],
                             capture_output=True, text=True, timeout=30, encoding="utf-8")
        o, name = json.loads(res.stdout.strip() or "[[], null]")
        o = o or [""] * 9
        full = urllib.parse.quote(wiki + "6/63/Palborough_Mines-map1.jpg", safe="")
        check('<img src="/api/guide/img?u=%s"' % full in o[0] and 'width="560" height="560"' in o[0] and "g-bigmap" in o[0]
              and "120px-" in o[0].split("data-small")[1] and 'data-name="Palborough Mines Map 1"' in o[0],
              "a map's thumbnail: its full-size file, big, the thumbnail kept for when that cannot be read (%s %s)" % (o[0], res.stderr[-300:]))
        check(o[1] == cases[1], "icons and item descriptions stay as they are")
        check("g-bigmap" in o[2] and 'data-name="Davoi map"' in o[2] and 'width="560" height="436"' in o[2], "a map known by its caption (%s)" % o[2])
        check("g-bigmap" not in o[3] and 'class="g-pic"' in o[3] and 'width="180" height="240"' in o[3],
              "another picture keeps its size and opens with a click (%s)" % o[3])
        check(o[4].count("<img") == 2, "a hover box's second copy is left out, the next cell's is not (%s)" % o[4])
        check('width="560" height="280"' in o[5] and "g-bigmap" in o[6] and "g-bigmap" not in o[7] and 'class="g-pic"' in o[8],
              "a map by its file's name or its square shape; a page of small portraits stays small; a wide route picture opens (%s)" % o[5:])
        check(name == "Fei'Yin map 1", "a name from the file's (%s)" % name)
    except FileNotFoundError:
        print("  (no Node: skipped)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
