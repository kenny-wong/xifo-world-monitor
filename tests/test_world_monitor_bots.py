"""The Bots tab's Watch view and Your team on the NMs tab (world_monitor_bots.py): the bots' stories read on as they grow,
the day's boards, who grew while you were away, what they catch and make, the monsters' names and pictures, and who was in
your party from a map log that starts again. Made-up files only; no game, server or screen.

    python tests/test_world_monitor_bots.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import world_monitor as wm              # noqa: E402
import world_monitor_bots as bots       # noqa: E402

T = 1800000000


def write(path, text, mode="w"):
    with open(path, mode, encoding="utf-8", newline="\n") as f:
        f.write(text)


def story(*rows):
    return "".join("%d\t%s\t%s\n" % r for r in rows)


def stamp(t):
    return time.strftime("[%m/%d/%y %H:%M:%S:123]", time.localtime(t))


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def path(self, name):
        return os.path.join(self.dir, name)


class Stories(Folder):
    def test_read_on_and_from_the_start(self):
        p = self.path("story.txt")
        s = bots.Story(p, wm.parse_story)
        self.assertEqual(s.read().rows, [])
        write(p, story((T, "Anna", "hit level 5 on WAR")) + "%d\tBob\thit lev" % (T + 1))
        self.assertEqual([r[1] for r in s.read().rows], ["Anna"])           # (a line still being written waits)
        write(p, "el 6 on MNK\n", "a")
        self.assertEqual([r[2] for r in s.read().rows], ["hit level 5 on WAR", "hit level 6 on MNK"])
        self.assertEqual(s.of["Bob"], [(T + 1, "hit level 6 on MNK")])
        write(p, story((T + 9, "Cara", "hit level 2 on WHM")))              # (a new, shorter file)
        self.assertEqual([r[1] for r in s.read().rows], ["Cara"])
        self.assertEqual(list(s.of), ["Cara"])

    def test_boards_of_the_last_day(self):
        rows = [(T - 90000, "Old", "got killed in Xarcabard"), (T - 100, "Anna", "got killed in Xarcabard"),
                (T - 90, "Anna", "got killed in East Ronfaure"), (T - 80, "Bob", "got killed in Xarcabard"),
                (T - 50, "Bob", "hit level 9 on THF"), (T, "Bob", "reached level 12 on THF while you were away (from 9)")]
        b = bots.boards(rows)
        self.assertEqual((b["dead"], b["deaths"], b["ko"], b["gain"]), ([["Xarcabard", 2], ["East Ronfaure", 1]], 3, {"Anna": 2, "Bob": 1}, {"Bob": 4}))
        self.assertEqual((b["from"], b["to"]), (T - 86400, T))
        self.assertEqual(bots.boards([])["dead"], [])
        self.assertEqual([r["n"] for r in bots.news(rows, 2)], ["Bob", "Bob"])

    def test_while_you_were_away(self):
        far = lambda a, b: "reached level %d on WAR while you were away (from %d)" % (b, a)
        rows = [(T, "Anna", far(1, 30)), (T + 5000, "Anna", far(30, 33)), (T + 5001, "Bob", far(10, 20)), (T + 5060, "Cara", "hit level 4 on WHM")]
        got = bots.away(rows)
        self.assertEqual((got["left"], got["back"], got["n"], got["lv"]), (T, T + 5000, 2, 13))      # (only the last time)
        self.assertEqual(got["top"][0], {"n": "Bob", "j": "WAR", "a": 10, "b": 20})
        self.assertIsNone(bots.away([(T, "Cara", "hit level 4 on WHM")]))
        self.assertIsNone(bots.away([]))

    def test_one_life(self):
        rows = [(T - 200000, "hit level 3 on WAR"), (T - 90, "hit level 4 on WAR"), (T - 80, "hit level 9 on THF"), (T - 70, "got killed in Xarcabard"),
                (T - 60, "finished the quest Starting a Flame"), (T, "reached level 8 on WAR while you were away (from 4)")]
        got = bots.life(rows, "WAR", T)
        self.assertEqual(got["curve"], [[T - 200000, 3], [T - 90, 4], [T, 8]])
        self.assertEqual((got["ko"], got["quests"], got["up"], len(got["last"])), (1, 1, 4, 4))
        self.assertEqual(got["last"][0]["t"], T)
        self.assertEqual(bots.life([], None, None)["last"], [])


class Work(Folder):
    def test_catches_and_crafts(self):
        p = self.path("bot_work.jsonl")
        line = lambda **k: json.dumps(k) + "\n"
        craft = dict(e="craft", id=7, n="Anna", zone=230, craft=8, skill=12, need=12, item=4380, q=1, crystal=4096, parts="4376,4378,4378", left=3)
        write(p + ".1", line(t=T, e="fish", id=5, n="Bob", zone=249, item=4401, c=1, skill=21))
        write(p, line(t=T + 10, e="fish", id=5, n="Bob", zone=249, item=65535, c=2, skill=21) + line(t=T + 20, **craft)
              + line(t=T + 30, e="made", id=7, s=T + 20, item=4380, k=1) + line(t=T + 40, e="made", id=7, s=T + 20, item=4380, k=2)
              + line(t=T + 41, e="made", id=7, s=T, item=4380, k=9) + line(t=T + 50, **dict(craft, id=8, n="Cara")))
        w = bots.Work(p)
        got = w.report(T + 60)
        self.assertEqual(got["fish"], {"5": [[T + 10, 65535, 2], [T, 4401, 1]]})
        self.assertEqual([(r["n"], r["made"], r["last"], r["parts"]) for r in got["crafts"]], [("Anna", 3, T + 40, [[4376, 1], [4378, 2]])])
        now = w.report(T + 60, busy=[8, 7, 99])["crafts"]           # (who crafts now comes first, with nothing made yet too)
        self.assertEqual([(r["n"], r["made"]) for r in now], [("Cara", 0), ("Anna", 3)])
        self.assertEqual([r["n"] for r in w.report(T + 60, busy=[8])["crafts"]], ["Cara", "Anna"])
        self.assertEqual((got["caught"], got["made"]), (2, 3))
        self.assertEqual(got["items"], {4401, 4380, 4096, 4376, 4378})      # (gil is no item)
        write(p, line(t=T + 70, e="fish", id=5, n="Bob", zone=249, item=4443, c=1, skill=21), "a")
        self.assertEqual(w.report(T + 80)["fish"]["5"], [[T + 70, 4443, 1]])    # (a new trip starts a new bag)
        self.assertEqual(w.report(T + 200000)["caught"], 0)
        self.assertEqual(bots.Work(self.path("none.jsonl")).report(T)["crafts"], [])


class Monsters(Folder):
    def test_name_and_picture(self):
        write(self.path("mobs.json"), json.dumps({"zones": {"100": {"m": [["Forest Hare", 1, 3, "Rabbit"], ["Goblin's Bee", 1, 2, None]]}}}))
        write(self.path("pics.json"), json.dumps({"nm": {"Forest Hare": ["hare.webp"]}}))
        m = bots.Monsters(None, self.dir)
        rows = m.dress([{"zone": 100, "mob": {"id": 1, "name": "Forest_Hare", "lvl": 2, "hpp": 50}}, {"zone": 101, "mob": {"id": 2, "name": "Forest_Hare"}},
                        {"zone": 100, "mob": {"id": 3, "name": "Goblins_Bee"}}, {"zone": 9, "mob": {"id": 4, "name": "Who_Knows"}}, {"zone": 9}])
        self.assertEqual(rows[0]["mob"], {"id": 1, "name": "Forest Hare", "lvl": 2, "hpp": 50, "pic": "/atlas/game/pics/hare.webp"})
        self.assertEqual([r["mob"]["name"] for r in rows[1:4]], ["Forest Hare", "Goblin's Bee", "Who Knows"])
        self.assertNotIn("mob", rows[4])


class YourTeam(Folder):
    def joins(self, *rows, head="start"):
        return "%s %s\n" % (stamp(T), head) + "".join("%s[map][info] [bots] %s joins %s's party (EnsureJoined:1)\n" % (stamp(t), a, b) for t, a, b in rows)

    def team(self):
        return bots.Team(self.path("bots"), self.path("map-server.log"), self.path("nm_events.jsonl"), lambda: ["Kenny"], None)

    def test_joins_over_a_new_log(self):
        log = self.path("map-server.log")
        write(log, self.joins((T, "Anna", "Kenny"), (T + 1, "Bob", "Cara"), (T + 2, "Kenny", "Dora"), head="one"))
        t = self.team()
        t.ingest()
        self.assertEqual(t.data["joins"], [[T, "Kenny", "Anna"], [T + 2, "Kenny", "Dora"]])     # (a party of bots is not yours)
        write(log, self.joins((T + 50, "Anna", "Kenny")).split("\n", 1)[1], "a")
        os.replace(log, self.path("map-server.old.log"))            # the server starts its log again
        write(log, self.joins((T + 99, "Eve", "Kenny"), head="two"))
        t = self.team()                                             # and so does the monitor
        t.ingest()
        t.ingest()
        self.assertEqual([j[0] - T for j in t.data["joins"]], [0, 2, 50, 99])
        self.assertEqual(t.data["since"], T)
        kept = json.loads(Path(self.path("bots"), "team.json").read_text(encoding="utf-8"))
        self.assertEqual(len(kept["joins"]), 4)

    def test_who_was_there(self):
        write(self.path("map-server.log"), self.joins((T, "Anna", "Kenny"), (T, "Bob", "Kenny")))
        write(self.path("nm_events.jsonl"), json.dumps({"t": T + 900, "e": "death", "id": 11, "zone": 1, "name": "X", "mine": 1, "with": "Anna,Cara"}) + "\n")
        t = self.team()
        t.ingest()
        history = {"1:x": {"kills": [[T + 900, "Anna", "bot", 1], [T + 100, "Kenny", "you", 1], [T + 200, "Zed", "bot", 0]]},
                   "1:y": {"kills": [[T + 90000, "Dora", "bot", 1, 0]]}}
        got = t.report(history, {"1:x": [10, 11], "1:y": [12]}, "Kenny", {"Eve": 3})
        self.assertEqual([(k["t"] - T, k["by"], k["with"], k["sure"]) for k in got["kills"]],
                         [(90000, "Dora", ["Dora"], False), (900, "Anna", ["Anna", "Cara"], True), (100, None, ["Anna", "Bob"], False)])
        self.assertEqual([(b["n"], b["joins"], b["with"], b["hits"], b["met"]) for b in got["bots"]],
                         [("Anna", 1, 2, 1, 0), ("Bob", 1, 1, 0, 0), ("Cara", 0, 1, 0, 0), ("Dora", 0, 1, 1, 0), ("Eve", 0, 0, 0, 3)])

    def test_many_pages_ask_at_once(self):
        # (2.138.1) one asker could get a reading that another had made but not started yet: "cannot join thread"
        b = bots.Bots.__new__(bots.Bots)
        b.reading, b.reading_lock, failed = None, threading.Lock(), []
        b._ingest = lambda: time.sleep(0.001)
        slow = threading.Thread.start

        def ask():
            try:
                for _ in range(20):
                    b.ingest_team().join(1)
            except RuntimeError as e:
                failed.append(str(e))

        def start(thread):
            if thread.name == "bot-team":
                time.sleep(0.002)           # (room for the others between making it and starting it)
            slow(thread)

        threading.Thread.start = start
        try:
            askers = [threading.Thread(target=ask) for _ in range(6)]
            [t.start() for t in askers]
            [t.join() for t in askers]
        finally:
            threading.Thread.start = slow
        self.assertEqual(failed, [])

    def test_no_logs_yet(self):
        t = self.team()
        t.ingest()
        self.assertTrue(t.ready)
        self.assertEqual(t.report({}, {}, "Kenny")["bots"], [])


class TheLiveFile(unittest.TestCase):
    def test_fight_and_work_go_to_the_page(self):
        row = {"id": wm.BOT_ID_BASE + 1, "name": "Anna", "zone": 100, "lvl": 5, "job": "WAR", "mob": {"id": 9, "name": "Bee"}, "work": {"caught": 2}}
        rows = wm.merge([{"id": row["id"], "name": "Anna", "lvl": 5, "job": "WAR", "zone": 100}], {"ok": True, "bots": [row]})
        rows = rows[0] if isinstance(rows, tuple) else rows
        anna = next(r for r in rows if r["name"] == "Anna")
        self.assertEqual((anna["mob"], anna["work"]), (row["mob"], row["work"]))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
