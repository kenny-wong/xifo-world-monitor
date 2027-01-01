"""World monitor 2.70.0: the My stats tab's figures (world_monitor_stats.py) and its route (Monitor.me, GET /api/me).
Checks: quest and mission names from the server's Lua tables, the database's quest / mission / area bit fields, which
missions count as done, the dates Progress keeps, the kill log counted once (also when read again from its start or
after its rename), time on the move and first visits from the travel history, the limit breaks with "by" dates, the
NMs merged from the NM history and the kill log, and the whole route on a stand-in database.

    python tests/test_world_monitor_stats.py [<game server folder>]

Needs nothing else. With a game server folder (argv[1] or XIFO_SERVER) it also reads that server's real quests.lua
and missions.lua.
"""
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_stats as st  # noqa: E402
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


def bits(*ids, size=32):
    out = bytearray(size)
    for i in ids:
        out[i >> 3] |= 1 << (i & 7)
    return bytes(out)


tmp = tempfile.mkdtemp(prefix="xifo-wm-stats-")
try:
    print("== names")
    check(st.pretty("A_SQUIRES_TEST_II") == "A Squires Test II", st.pretty("A_SQUIRES_TEST_II"))
    check(st.pretty("JOURNEY_TO_BASTOK2") == "Journey to Bastok 2", st.pretty("JOURNEY_TO_BASTOK2"))
    check(st.pretty("THE_RUINS_OF_FEI_YIN") == "The Ruins of Fei Yin", st.pretty("THE_RUINS_OF_FEI_YIN"))
    check(st.pretty("IN_DEFIANT_CHALLENGE") == "In Defiant Challenge", st.pretty("IN_DEFIANT_CHALLENGE"))
    check(st.mob_name("Leaping_Lizzy") == "Leaping Lizzy", "monster names lose their underscores")

    server = os.path.join(tmp, "server")
    write(os.path.join(server, "scripts", "globals", "quests.lua"), """
xi.quest.id =
{
    [xi.quest.area[xi.questLog.SANDORIA]] =
    {
        A_SENTRYS_PERIL   = 0,  -- + Converted
        -- OLD_ONE        = 1,
        LIZARD_SKINS      = 15,
    },

    [xi.quest.area[xi.questLog.JEUNO]] =
    {
        IN_DEFIANT_CHALLENGE       = 128,
        ATOP_THE_HIGHEST_MOUNTAINS = 129,
        SAME_ID_AGAIN              = 129,
    },

    [xi.quest.area[xi.questLog.AHT_URHGAN]] =
    {
        AN_EMPTY_VESSEL = 5,
    },
}
""")
    write(os.path.join(server, "scripts", "globals", "missions.lua"), """
xi.mission.id =
{
    ['nation'] =
    {
        RANK2 = 6,
    },
    [xi.mission.area[xi.mission.log_id.SANDORIA]] =
    {
        SMASH_THE_ORCISH_SCOUTS = 0,
        BAT_HUNT                = 1,
        SAVE_THE_CHILDREN       = 2,
        NONE                    = 65535,
    },
    [xi.mission.area[xi.mission.log_id.COP]] =
    {
        ANCIENT_FLAMES_BECKON = 101, -- Category
        THE_RITES_OF_LIFE     = 110, -- +
        -- THE_ISLE_OF_FORGOTTEN_SAINTS =     -- Category
        -- EMERALD_WATERS               =     -- Sub-category
        BELOW_THE_ARKS        = 118,
    },
    [xi.mission.area[xi.mission.log_id.SOA]] =
    {
        RUMORS_FROM_THE_WEST = 0,
        THE_GEOMAGNETRON     = 70,
    },
}
""")
    chapters = {}
    qn, mn = st.quest_names(server), st.mission_names(server, chapters)
    check(qn == {0: {0: "A Sentrys Peril", 15: "Lizard Skins"}, 3: {128: "In Defiant Challenge",
                                                                    129: "Atop the Highest Mountains"},
                 6: {5: "An Empty Vessel"}},
          "quests by log, commented lines left out, the first name of an id kept (%s)" % qn)
    check(mn.get(0) == {0: "Smash the Orcish Scouts", 1: "Bat Hunt", 2: "Save the Children"} and 65535 not in mn[0],
          "missions by log, NONE left out (%s)" % mn.get(0))
    check(set(mn) == {0, 6, 12}, "the 'nation' table is not a log (%s)" % sorted(mn))
    check(chapters == {6: {101: "Ancient Flames Beckon", 118: "The Isle of Forgotten Saints"}},
          "chapters: a marked line starts one, a commented one starts at the next id, sub-categories are not (%s)" % chapters)
    check(list(mn[6]) == [101, 110, 118], "missions in the file's order")
    check(st.quest_names(os.path.join(tmp, "none")) == {}, "no server: no names")

    real = (sys.argv[1] if len(sys.argv) > 1 else server_dir()) or ""
    if os.path.isfile(os.path.join(real, "scripts", "globals", "quests.lua")):
        rq, rm = st.quest_names(real), st.mission_names(real)
        check(rq.get(3, {}).get(128) == "In Defiant Challenge" and rq[3].get(132) == "Shattering Stars",
              "the real server: the limit break quests are where LIMIT_BREAKS says")
        check(all(rq.get(3, {}).get(qid) for qid, _, _, _ in st.LIMIT_BREAKS), "the real server: every limit break id is a quest")
        check(rm.get(6, {}).get(101) == "Ancient Flames Beckon" and len(rm.get(0, {})) >= 20, "the real server: missions read")
    else:
        print("  (no game server folder: the real quests.lua skipped)")

    print("== names from the game client")

    def dmsg(entries, invert=True, size=640):
        """A d_msg table as the client keeps its quest and mission logs: entries [(id, text)] (text None: no text)."""
        body = b""
        for eid, t in entries:
            raw = (t or "").encode("shift_jis")
            e = struct.pack("<I", 2) + struct.pack("<II", 0x14, 1) + struct.pack("<II", 0x18, 0) + struct.pack("<I", eid)
            e = e + b"\0" * 28 + raw + b"\0" if t is not None else struct.pack("<I", 1) + struct.pack("<II", 0x0C, 1) + struct.pack("<I", eid)
            body += e.ljust(size, b"\0")
        if invert:
            body = bytes(b ^ 0xFF for b in body)
        head = b"d_msg\0\0\0" + struct.pack("<HHIIIIIIII", 1, 1 if invert else 0, 3, 3, 64 + len(body), 64, 0, size,
                                                len(body), len(entries))
        return head.ljust(64, b"\0") + body

    game = os.path.join(tmp, "game")
    files = {}

    def put(fid, entries, **kw):
        path = os.path.join(game, "%d.DAT" % fid)
        os.makedirs(game, exist_ok=True)
        with open(path, "wb") as f:
            f.write(dmsg(entries, **kw))
        files[fid] = path

    # the two languages skip different ids, so an entry's place is not its id (as in the real San d'Oria log)
    put(55586, [(0, "警備兵は傷だらけ"), (1, "シュヴァル川の水"), (13, "SDクエスト13"), (15, "トカゲの皮"), (16, None)])
    put(55706, [(0, "A Sentry's Peril"), (1, "Waters of the Cheval"), (15, "Lizard Skins")], invert=False)
    put(55589, [(128, "+限界への挑戦"), (129, "SDクエスト129")])
    put(55709, [(128, "In Defiant Challenge"), (129, "JNクエスト129")])
    put(55599, [(101, "第1章＜誘うは古のほむら＞"), (110, "__命の洗礼"), (117, "第2章＜忘らるる聖者の島＞"),
                (118, "__楼閣の下に"), (1000, "「プロマシアの呪縛」を始めるには……")])
    put(55719, [(101, "Ancient Flames Beckon"), (110, "__The Rites of Life"), (117, "The Isle of Forgotten Saints"),
                (118, "__Below the Arks"), (1000, "To Begin CoP...")])
    check(st.read_dmsg(files[55706]) == {0: "A Sentry's Peril", 1: "Waters of the Cheval", 15: "Lizard Skins"},
          "a plain table read by each entry's own id (%s)" % st.read_dmsg(files[55706]))
    check(st.read_dmsg(files[55586])[15] == "トカゲの皮" and 16 not in st.read_dmsg(files[55586]),
          "an inverted one in Shift JIS; an entry without a text left out")
    check(st.read_dmsg(os.path.join(tmp, "nothing.DAT")) == {} and st.read_dmsg(None) == {}, "no file: nothing")
    check(st.read_dmsg(files[55706], every=True)[0] == ["A Sentry's Peril"], "every text of each entry when asked")
    lists = st.client_lists(game, dat_path=lambda g, fid: files.get(fid))
    check(set(lists["q"]) == {0, 3} and set(lists["m"]) == {6}, "the logs the client has (%s)" % lists.keys())
    check(st.client_lists("", dat_path=lambda g, fid: files.get(fid)) == {"q": {}, "m": {}}, "no client: nothing")
    lq = st.localize(qn, lists["q"])
    lists_m = lists["m"]
    check(lq[0] == {0: ("A Sentry's Peril", "警備兵は傷だらけ"), 15: ("Lizard Skins", "トカゲの皮")},
          "quests by id in both languages, the client's own English (%s)" % lq.get(0))
    check(lq[3] == {128: ("In Defiant Challenge", "限界への挑戦")}, "a placeholder is no name; a '+' mark goes (%s)" % lq.get(3))
    lm = st.localize(mn, lists["m"])
    check(lm[6] == {101: ("Ancient Flames Beckon", "誘うは古のほむら"), 110: ("The Rites of Life", "命の洗礼"),
                    118: ("Below the Arks", "楼閣の下に")}, "Promathia by id, a chapter's own mission named without "
          "its chapter mark (%s)" % lm.get(6))
    check(st.chapter_ja(chapters, lists["m"]) == {6: {101: "第1章 誘うは古のほむら", 118: "第2章 忘らるる聖者の島"}},
          "chapter titles in Japanese, found by their English title")

    print("== where quests start")
    zones = {80: "Southern San d'Oria [S]", 105: "Batallia Downs", 84: "Batallia Downs [S]", 107: "South Gustaberg", 50: "Aht Urhgan Whitegate",
             165: "Throne Room", 175: "The Eldieme Necropolis [S]", 195: "The Eldieme Necropolis", 230: "Southern San d'Oria",
             231: "Northern San d'Oria", 234: "Bastok Mines", 235: "Bastok Markets", 15: "Abyssea-Konschtat", 1: "?"}
    keys = st.zone_keys(zones)

    def starts(text, past=False):
        return st.start_zone(text, keys, past)

    check(starts("Client: Elki (Bat's Lair Inn,\n Bastok Mines)\nSummary:\n Go to South Gustaberg and") == 234,
          "the area in the client's line, not one in the summary")
    check(starts("Client: Olbergieut (Cathedral Manuscript\n Room, N. San d'Oria)\nSummary:\n x") == 231, "a shortened name")
    check(starts("Client: Nashmeira (Throne Room,\n Imperial Ward)\nSummary:\n x") == 50, "the Imperial Ward's Throne Room")
    check(starts("Client: Rashid (Camp Courage,\n Abyssea - Konschtat)\nSummary:\n x") == 15, "other spaces and dashes")
    check(starts("Client: Erlene (Eldieme Necropolis,\n Batallia Downs)\nSummary:\n x", True) == 175,
          "the first area named counts; in the past's log its [S] one")
    check(starts("Client: Romualdo (Cannon Battery\n Batallia Downs)\nSummary:\n x", True) == 84, "a comma left out")
    check(starts("Mission Orders:\n Go to Bastok Mines") is None and starts("Summary:\n Bastok Mines") is None
          and starts("") is None and starts(None) is None, "no client: not known")
    items = [{"zone": z} for z in (107, 235, None, 107, 234, 230, 107)]
    check(st.start_areas(1, items, zones) == [[234, "Bastok Mines"], [235, "Bastok Markets"], [107, "South Gustaberg"],
                                              [230, "Southern San d'Oria"], [None, ""]],
          "its own towns first, then by number of quests, the unknown last (%s)" % st.start_areas(1, items, zones))
    check(st.start_areas(4, [{"zone": 0}], zones) == [[0, "Mog House"]] and st.start_areas(10, [{"zone": None}], zones) == [],
          "the Mog House; no areas when none is known")
    check(st.quest_starts("", zones)[1][82] == 245 and 0 not in st.quest_starts("", zones)[1], "no client: only those by hand")

    print("== the database's bit fields")
    quests = bytearray(64 * 11)
    quests[3 * 64:3 * 64 + 32] = bits(129, 128)              # current: 128 also done (done wins), 129
    quests[3 * 64 + 32:4 * 64] = bits(128)
    quests[0 * 64 + 32:1 * 64] = bits(0, 15)
    dq = st.decode_quests(bytes(quests))
    check(dq == {0: {"done": [0, 15], "current": []}, 3: {"done": [128], "current": [129]}}, "quests decoded (%s)" % dq)
    check(st.decode_quests(None) == {}, "no quests (NULL)")

    def mission_blob(logs):
        out = b""
        for log in range(15):
            cur, flags = logs.get(log, (0xFFFF, []))
            out += struct.pack("<HHH", cur, 0, 0) + bytes(1 if i in flags else 0 for i in range(64))
        return out

    dm = st.decode_missions(mission_blob({0: (2, [0, 1]), 6: (118, []), 12: (0xFFFF, [0])}))
    check(dm[0] == {"current": 2, "flags": [0, 1]} and dm[6]["current"] == 118, "missions decoded (%s)" % dm.get(0))
    check(st.decode_missions(None) == {}, "no missions (NULL until the first save)")
    check(st.missions_done(0, dm[0], mn[0]) == [0, 1], "a nation log: by the complete flags")
    check(st.missions_done(6, dm[6], mn[6]) == [101, 110], "Promathia: every mission before the current one")
    check(st.missions_done(6, {"current": 101, "flags": []}, mn[6]) == [], "Promathia at its start: none")
    check(st.missions_done(12, dm[12], mn[12]) == [0], "past id 64 a log not started (0xFFFF) has none done")
    check(st.missions_done(12, {"current": 80, "flags": [0]}, mn[12]) == [0, 70], "past id 64: before the current one")
    check(st.decode_zones(bits(100, 230, 9, size=38)) == [9, 100, 230], "areas visited")

    print("== the lists")
    progress = st.Progress(os.path.join(tmp, "stats", "progress.json"))
    q, m = st.done_keys(dq, dm, mn)
    check(sorted(q) == ["0:0", "0:15", "3:128"] and "6:101" in m and "0:2" not in m, "done keys (%s / %s)" % (q, m))
    rec = progress.update(1, q, m, [100, 230], now=1000)
    check(rec["since"] == 1000 and rec["q"]["3:128"] == 0 and rec["z"]["100"] == 0, "the first look: all done before it (0)")
    rec = progress.update(1, q + ["3:129"], m, [100, 230, 101], now=2000)
    check(rec["q"]["3:129"] == 2000 and rec["z"]["101"] == 2000 and rec["q"]["3:128"] == 0, "later: the time it showed")
    again = st.Progress(os.path.join(tmp, "stats", "progress.json"))
    check(again.of(1)["q"]["3:129"] == 2000 and again.of(2) is None, "kept in its file")

    lists = st.quest_lists(dq, qn, rec, enabled=lambda k: k != "toau", local=lq)
    check(lists[0]["items"][0]["name"] == "A Sentry's Peril" and lists[0]["items"][0]["ja"] == "警備兵は傷だらけ",
          "quest rows carry both names")
    check([l["name"] for l in lists] == ["San d'Oria", "Jeuno"], "quest logs, an expansion that is off left out (%s)" % lists)
    jeuno = lists[1]
    check([(i["name"], i["done"], i["current"]) for i in jeuno["items"]]
          == [("In Defiant Challenge", True, False), ("Atop the Highest Mountains", False, True)]
          and jeuno["done_n"] == 1 and jeuno["of"] == 2, "every quest of a log with done and current (%s)" % jeuno)
    check([l["log"] for l in st.quest_lists(dq, qn, rec)] == [0, 3, 6], "all on: the Aht Urhgan log too, nothing done")
    placed = st.quest_lists(dq, qn, rec, starts={0: {0: 230, 15: 231}}, zone_names=zones)
    check(placed[0]["areas"] == [[230, "Southern San d'Oria"], [231, "Northern San d'Oria"]]
          and [i["zone"] for i in placed[0]["items"]][:1] == [230] and placed[1]["areas"] == [], "each quest with the area it starts in")
    check(6 in [l["log"] for l in st.quest_lists({6: {"done": [5], "current": []}}, qn, None, lambda k: k != "toau")],
          "a log of an expansion that is off still shows when you did any of it")

    ml = st.mission_lists(dm, mn, rec, nation=0, enabled=lambda k: k == "cop", chapters=chapters, local=lm,
                          chapters_ja=st.chapter_ja(chapters, lists_m))
    check([l["log"] for l in ml] == [0, 6, 12], "your nation, the expansions on, and one that is off but begun (%s)"
          % [l["log"] for l in ml])
    sandy = ml[0]
    check([l["other"] for l in ml] == [False, False, False], "none of them is another nation's")
    check(sandy["groups"][0]["name"] == "Rank 1" and [(i["no"], i["done"], i["current"]) for i in sandy["groups"][0]["items"]]
          == [("1-1", True, False), ("1-2", True, False), ("1-3", False, True)], "a nation by rank, numbered (%s)" % sandy["groups"])
    cop = ml[1]
    three = {0: mn[0], 1: {0: "The Zeruhn Report"}, 2: {0: "The Horutoto Ruins Experiment"}, 6: mn[6]}
    order = st.mission_lists({}, three, None, nation=2, enabled=lambda k: True, chapters=chapters)
    check([(l["log"], l["other"], l["done_n"]) for l in order] == [(2, False, 0), (0, True, 0), (1, True, 0), (6, False, 0)],
          "your nation first, then the other two, then the expansions (%s)" % [(l["log"], l["other"]) for l in order])
    check(not any(i["current"] for l in order for g in l["groups"] for i in g["items"]), "nothing current in any")
    check([g["name"] for g in cop["groups"]] == ["Chapter 1: Ancient Flames Beckon", "Chapter 2: The Isle of Forgotten Saints"],
          "Promathia by chapter (%s)" % [g["name"] for g in cop["groups"]])
    check([g["ja"] for g in cop["groups"]] == ["第1章 誘うは古のほむら", "第2章 忘らるる聖者の島"]
          and cop["groups"][0]["items"][1]["ja"] == "命の洗礼", "chapters and missions in Japanese too")
    lb = st.limit_breaks({3: {"done": [128], "current": []}}, None, [], 55, lq)
    check(lb[0]["ja"] == "限界への挑戦" and lb[1]["ja"] == "", "limit breaks in Japanese where the client has them")
    check([(i["id"], i["done"], i["current"]) for g in cop["groups"] for i in g["items"]] == [(101, True, False), (110, True, False), (118, False, True)]
          and cop["done_n"] == 2 and cop["of"] == 3, "every mission ticked or not, the current one marked")
    soa = ml[2]
    check([(i["no"], i["done"]) for i in soa["groups"][0]["items"]] == [("1", True), ("2", False)] and soa["groups"][0]["name"] == "",
          "no chapters: numbered in order")
    none = st.mission_lists({}, mn, None, nation=0, enabled=lambda k: True, chapters=chapters)
    check([l["log"] for l in none] == [0, 6, 12] and not any(i["current"] for l in none for g in l["groups"] for i in g["items"]),
          "nothing begun: every mission listed, none ticked or current")
    off = st.mission_lists({}, mn, None, nation=1, enabled=lambda k: False)
    check([(l["log"], l["other"]) for l in off] == [(0, True)],
          "another nation's story is listed; the expansions that are off are left out (%s)" % off)
    check(st.expansions_off(lambda k: k in ("rotz", "cop", "toau"))[:2] == ["Wings of the Goddess", "A Crystalline Prophecy"],
          "the expansions that are off, by name")
    g = st.nation_groups(list(range(24)))
    check(len(g) == 9 and [n for n, _ in g[1][1]] == ["2-1", "2-2", "2-3", None, None, None, None] and g[3][1] == [("4-1", 13)],
          "the nation layout: rank 2's journey legs, rank 4 one mission (%s)" % (g[1],))

    full = {log: {i: "M%d" % i for i in range(24)} for log in (0, 1, 2)}

    def rank2(missions, log=0):
        story = next(x for x in st.mission_lists(missions, full, None, nation=log) if x["log"] == log)
        return story["done_n"], story["of"], [(i["id"], i["no"], i["route"], i["done"], i["current"])
                                              for i in story["groups"][1]["items"] if i["leg"]]

    both = [(6, "1st", "Bastok"), (9, "2nd", "Bastok"), (7, "1st", "Windurst"), (8, "2nd", "Windurst")]
    n, of, legs = rank2({0: {"current": 5, "flags": [0, 1, 2, 3, 4]}})
    check((n, of) == (5, 22) and [x[:3] for x in legs] == both, "2-3 before you pick: both routes, named (%s)" % legs)
    check([x[2] for x in rank2({}, 1)[2]] == ["San d'Oria"] * 2 + ["Windurst"] * 2
          and [x[2] for x in rank2({}, 2)[2]] == ["San d'Oria"] * 2 + ["Bastok"] * 2, "the other nations' routes")
    n, of, legs = rank2({0: {"current": 5, "flags": [0, 1, 2, 3, 4, 6]}})
    check((n, of) == (6, 22) and legs == [(6, "1st", None, True, False), (9, "2nd", None, False, False)],
          "Bastok first: only that route (%s)" % legs)
    legs = rank2({0: {"current": 7, "flags": [0, 1, 2, 3, 4]}})[2]
    check(legs == [(7, "1st", None, False, True), (8, "2nd", None, False, False)], "Windurst first, on its way (%s)" % legs)
    n, of, legs = rank2({0: {"current": 65535, "flags": [i for i in range(24) if i not in (7, 8)]}})
    check(n == of == 22 and all(x[3] for x in legs), "a finished story counts full (%d / %d)" % (n, of))
    n, of, legs = rank2({0: {"current": 5, "flags": [6, 7]}})
    check(of == 24 and len(legs) == 4, "both routes begun: all four stay")

    lv = [[500, 50, "WAR"], [900, 51, "WAR"], [950, 52, "WAR"]]
    lb = st.limit_breaks({3: {"done": [128], "current": [129]}}, {"q": {"3:128": 0}}, lv, 55)
    check(len(lb) == 5 and lb[0]["done"] and lb[0]["at"] is None and lb[0]["by"] == 900, "LB1 done before: by the first level above 50")
    check(lb[1]["current"] and not lb[1]["done"] and lb[2]["by"] is None, "LB2 in progress, LB3 not yet")
    lb = st.limit_breaks({3: {"done": [128, 133], "current": []}}, {"q": {"3:128": 777}}, lv, 80)
    check(lb[0]["at"] == 777 and len(lb) == 6 and lb[5]["name"] == "New Worlds Await", "a time seen; a later one shown once done")

    print("== the kill log")
    log = os.path.join(server, "log", "kill_log.jsonl")
    lines = [{"t": 100, "e": "kill", "n": "Kenny", "mob": "Forest_Hare", "id": 1, "zone": 100, "l": 3, "nm": 0, "me": 1, "pl": 5, "j": "WAR"},
             {"t": 100, "e": "kill", "n": "Kenny", "mob": "Forest_Hare", "id": 2, "zone": 100, "l": 5, "nm": 0, "me": 0, "pl": 5, "j": "WAR"},
             {"t": 160, "e": "kill", "n": "Kenny", "mob": "Bloodtear_Baldurf", "id": 3, "zone": 101, "l": 33, "nm": 1, "me": 1, "pl": 30, "j": "WAR"},
             {"t": 170, "e": "kill", "n": "Other", "mob": "Forest_Hare", "id": 4, "zone": 100, "l": 4, "nm": 0, "me": 1}]
    write(log, "".join(json.dumps(x) + "\n" for x in lines[:2]) + '{"broken\n')
    kills = st.Kills(server, os.path.join(tmp, "stats", "kills.json"), day_of=lambda t: "d%d" % (t // 1000))
    check(kills.ingest() and kills.of("Kenny")["total"] == 2, "two kills counted, a bad line skipped")
    with open(log, "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(x) + "\n" for x in lines[2:]))
    kills.ingest()
    k = kills.of("Kenny")
    check(k["total"] == 3 and k["me"] == 2 and k["first"] == 100 and k["last"] == 160, "counted per player (%s)" % k)
    check(k["mobs"]["100|Forest_Hare"] == [2, 3, 5, 100, 100, 0, 1], "per monster: count, levels, times, nm, yours")
    check(k["mobs"]["101|Bloodtear_Baldurf"][5] == 1 and k["days"] == {"d0": 3}, "NM flag; per day")
    check(kills.of("Other")["total"] == 1, "another player has their own")
    check(not kills.ingest(), "nothing new: nothing counted")

    fresh = st.Kills(server, os.path.join(tmp, "stats", "kills2.json"))
    fresh.data = json.loads(json.dumps(kills.data))
    fresh.data["st"] = {}                                     # the read position lost: the log is read from its start
    fresh.ingest()
    check(fresh.of("Kenny")["total"] == 3, "read again from its start: nothing counted twice")
    same_second = {"t": 170, "e": "kill", "n": "Kenny", "mob": "Forest_Hare", "id": 5, "zone": 100, "l": 4, "nm": 0, "me": 1}
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(same_second) + "\n")
    kills.ingest()
    check(kills.of("Kenny")["total"] == 4, "a second kill in the newest second still counts")
    os.replace(log, log + ".1")
    write(log, json.dumps(dict(same_second, t=200)) + "\n")
    kills.ingest()
    check(kills.of("Kenny")["total"] == 5, "after the rename: the new file read from its start, the old one not again")
    kept = st.Kills(server, os.path.join(tmp, "stats", "kills.json"))
    check(kept.of("Kenny")["total"] == 5 and kept.log_exists(), "kept in its file")

    names = {100: "West Ronfaure", 101: "East Ronfaure"}
    ks = st.kill_summary(kills.of("Kenny"), names)
    check(ks["mobs"][0]["name"] == "Forest Hare" and ks["mobs"][0]["count"] == 4 and ks["mobs"][0]["area"] == "West Ronfaure",
          "the most killed first, with its area (%s)" % ks["mobs"][0])
    check(ks["recent"][0]["t"] == 200 and ks["kinds"] == 2 and st.kill_summary(None, names) is None, "newest first; none without a log")

    hist = {"nms": {"101:Bloodtear_Baldurf": {"kills": [[50, "Kenny", "you", 1], [60, "Bot", "bot", 0]]},
                    "102:Jaggedy-Eared_Jack": {"kills": [[70, "Kenny", "you", 1], [80, "Kenny", "you", 1]]},
                    "103:Not_Mine": {"kills": [[90, "Bot", "bot", 0]]}}}
    nmk = st.nm_kills(hist, kills.of("Kenny"), names)
    by = {r["name"]: r for r in nmk}
    check(set(by) == {"Bloodtear Baldurf", "Jaggedy-Eared Jack"}, "only your NMs (%s)" % sorted(by))
    check(by["Bloodtear Baldurf"]["count"] == 1 and by["Bloodtear Baldurf"]["first"] == 50 and by["Bloodtear Baldurf"]["last"] == 160,
          "in both: the larger count, the earliest and latest times (%s)" % by["Bloodtear Baldurf"])
    check(nmk[0]["name"] == "Bloodtear Baldurf", "the latest first")

    print("== the travel history")
    pts = [[0, 100, 0, 0, 0], [5, 100, 10, 0, 0], [10, 100, 20, 0, 0], [70, 100, 20, 0, 0], [75, 100, 21, 0, 0],
           [80, 101, 50, 0, 50], [85, 101, 60, 0, 50], [400, 101, 70, 0, 50]]
    doc = {"p": {"Kenny": pts, "Other": [[0, 9, 0, 0, 0]]}, "lv": {"Kenny": [[0, 30, "WAR"], [80, 30, "WAR"], [85, 31, "WAR"]]},
           "ko": [[75, "Kenny", 100, 21, 0, 0, None, None, None, 30, "WAR", "Forest_Hare"], [76, "Other", 9]]}
    ds = st.day_summary(doc, "Kenny")
    check(ds["move"] == 15, "on the move: close steps of 3 yalms or more in one area (%s)" % ds["move"])
    check(ds["play"] == 85, "play: gaps up to 90 s (%s)" % ds["play"])
    check(ds["first"] == {"100": 0, "101": 80} and ds["lv"] == [[0, 30, "WAR"], [85, 31, "WAR"]], "first visits; each level once")
    check(ds["ko"] == [[75, 100, 30, "WAR", "Forest_Hare"]], "your knockouts only (%s)" % ds["ko"])

    print("== how fast each job levels")
    check(ds["jobs"] == {"WAR": [85, [[30, 0, 0], [31, 85, 85]]]}, "a day: seconds played on the job, and at each level (%s)" % ds["jobs"])
    jt = st.job_time([[0], [60], [120], [180], [1000], [1060]],
                     [[0, 30, "WAR"], [60, 0, ""], [120, 5, "MNK"], [180, 6, "MNK"], [1000, 6, "MNK"], [1060, 30, "WAR"]])
    check(jt == {"WAR": [120, [[30, 0, 0]]], "MNK": [120, [[5, 120, 0], [6, 180, 60]]]},
          "each job its own time; a long gap and a line without a level count for nothing new (%s)" % jt)
    jl = st.job_levels([{"MNK": [100, [[5, 50, 0]]], "WAR": [600, [[30, 1, 0], [31, 9, 300]]]},
                        {"WAR": [50, [[10, 90, 0], [31, 95, 20]]]}, {"WAR": [400, [[31, 100, 0], [32, 110, 200], [30, 120, 300]]]}])
    check(jl == [{"job": "WAR", "play": 1050, "steps": [[30, 1, 0], [31, 9, 300], [32, 110, 850]]},
                 {"job": "MNK", "play": 100, "steps": [[5, 50, 0]]}],
          "added up over the days, first job first; a level cap is no step (%s)" % jl)

    class FakeStore:
        def __init__(self, days):
            import threading
            self.lock = threading.Lock()
            self.docs = days
            self.read = []
            self.index = {"days": {k: {"n": {n: [len(v["p"][n]), 0] for n in v["p"]}} for k, v in days.items()}}

        def _doc_of(self, key):
            self.read.append(key)
            return self.docs[key]

    doc2 = {"p": {"Kenny": [[1000, 102, 0, 0, 0], [1005, 102, 9, 0, 0]]}, "lv": {"Kenny": [[1000, 31, "WAR"], [1005, 32, "WAR"]]}}
    store = FakeStore({"2026-12-01": doc, "2026-12-02": doc2})
    ts = st.TrailStats(os.path.join(tmp, "stats", "trail_days.json"))
    s1 = ts.summary(store, "Kenny")
    check(s1["move"] == 20 and s1["play"] == 90 and s1["days"] == 2 and s1["since"] == 0, "summed over the days (%s)" % s1)
    check(s1["lv"] == [[0, 30, "WAR"], [85, 31, "WAR"], [1005, 32, "WAR"]], "each level once over the days (%s)" % s1["lv"])
    check(s1["jobs"] == [{"job": "WAR", "play": 90, "steps": [[30, 0, 0], [31, 85, 85], [32, 1005, 90]]}],
          "levels by hours played over the days (%s)" % s1["jobs"])
    check(s1["job_days"] == [["2026-12-01", {"WAR": 85}], ["2026-12-02", {"WAR": 5}]], "each day's play by job (%s)" % s1["job_days"])
    store.read.clear()
    ts.summary(store, "Kenny")
    check(store.read == [], "unchanged days are not read again")
    del ts.data["days"]["2026-12-01"]["names"]["Kenny"]["jobs"]
    check(ts.summary(store, "Kenny")["jobs"] == s1["jobs"] and store.read == ["2026-12-01"],
          "a day an older version summed up is read again, once (%s)" % store.read)
    store.read.clear()
    doc2["p"]["Kenny"].append([1010, 102, 30, 0, 0])
    store.index["days"]["2026-12-02"]["n"]["Kenny"] = [3, 0]
    s2 = st.TrailStats(os.path.join(tmp, "stats", "trail_days.json")).summary(store, "Kenny")
    check(store.read == ["2026-12-02"] and s2["move"] == 25, "a changed day is read again, from the kept file (%s)" % store.read)

    pl = st.places([100, 230], {"z": {"230": 0}}, s1, {"zones": {"100": [3600, 2], "101": [60, 1]}},
                   {100: "West Ronfaure", 101: "East Ronfaure", 230: "Southern San d'Oria"})
    check([p["zone"] for p in pl] == [100, 101, 102, 230], "every area visited, the most played first (%s)" % pl)
    check(pl[0]["seconds"] == 3600 and pl[0]["first"] == 0 and pl[1]["first"] == 80 and pl[3]["first"] is None
          and pl[2]["area"] == "Area 102",
          "time, first visit, unknown dates and names")

    print("== the route on a stand-in database")
    import world_monitor as wm

    class FakeDb:
        def players(self):
            return [{"id": 1, "name": "Kenny", "gm": 0}, {"id": 2, "name": "Alt", "gm": 0}]

        def progress_bits(self, cid):
            return (bytes(quests), mission_blob({0: (2, [0, 1])}), bits(100, 101, size=38)) if cid == 1 else (None, None, None)

        def zones(self):
            return names

        def job_levels(self, cid):
            return {"WAR": 52}

        def skill_values(self, cid):
            return {"s3": 100.5, "s48": 12.0, "gil": 700}, {48: 1}

        def query(self, sql, args=()):
            return [(0,)]

        def char_stats(self, cid):
            if cid != 1:
                return {"id": 2, "name": "Alt", "nation": "Bastok", "nation_id": 1, "zone": 0, "playtime": 0, "created": None,
                        "job": "WAR", "lvl": 1, "sub": "", "slvl": 0, "quests": None, "missions": None, "zones": None,
                        "history": {}, "genkai": 50, "rank": 1}
            return {"id": 1, "name": "Kenny", "nation": "San d'Oria", "nation_id": 0, "zone": 100, "playtime": 7200,
                    "created": 10, "job": "WAR", "lvl": 52, "sub": "MNK", "slvl": 26, "quests": bytes(quests),
                    "missions": mission_blob({0: (2, [0, 1])}), "zones": bits(100, 101, size=38),
                    "history": {"enemies_defeated": 9, "times_knocked_out": 2}, "genkai": 55, "rank": 2}

    mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"),
                     stats_dir=os.path.join(tmp, "mon-stats"))
    mon.db = FakeDb()
    mon.nms.sync_history = lambda: None
    mon.nms.history = hist
    out = mon.me()
    check(out["char"]["name"] == "Kenny" and [c["id"] for c in out["chars"]] == [1, 2], "the first character by default")
    check(out["kills"]["total"] == 5 and out["kill_log"]["file"], "its kills: a new store reads the renamed log too (%s)"
          % (out["kills"] or {}).get("total"))
    check(out["limit"][0]["done"] and out["limit"][1]["current"], "its limit breaks")
    check(out["quests"][1]["items"][0]["name"] == "In Defiant Challenge" and out["quests"][1]["items"][0]["done"]
          and out["missions"][0]["name"] == "San d'Oria" and "expansions_off" in out,
          "its quests and missions with names")
    check(len(out["nms"]) == 2 and out["time"]["online"] == 7200 and out["tracking_since"], "NMs, time online, tracking started")
    check(sorted(p["zone"] for p in out["places"]) == [100, 101], "its areas")
    check(out["timeline"] == {"start": 10, "days": [], "early": []} and out["job_levels"] == [], "its timeline (%s)" % out["timeline"])
    check(out["skills"]["live"] is None and not any(c["pts"] for c in out["skills"]["cards"]), "no skills before the first look")
    mon.backups_dir = os.path.join(tmp, "no-backups")
    mon.track_skills(5000)
    cards = {c["key"]: c for c in mon.me()["skills"]["cards"]}
    check(cards["s3"]["pts"] == [[10, 0], [5000, 100.5]] and cards["gil"]["v"] == 700, "then its skills and gil (%s)" % cards["s3"])
    check(cards["s48"]["cap"] == 20 and cards["s49"]["pts"] == [], "a craft's cap goes by its rank; one not begun is listed")
    check(mon.me(2)["char"]["name"] == "Alt" and mon.me(99)["char"]["name"] == "Kenny", "another character; an unknown id: the first")
    check(os.path.isfile(os.path.join(tmp, "mon-stats", "progress.json")), "its files in its own stats folder")
    mon.db.players = lambda: []
    check(mon.me() == {"chars": [], "char": None}, "no character of yours: empty")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
