"""My stats, Timeline, the skills' page: what is kept over time (world_monitor_skills.py) and the sums behind the small
graphs (world_monitor/skill-cards.js), run in Node."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import world_monitor_skills as skills

SCRIPT = """globalThis.localStorage = { getItem: () => null, setItem() {} };
const c = await import(process.argv[2]);
const DAY = 86400;
const pts = [[0, 0], [2 * DAY, 10], [5 * DAY, 20], [9 * DAY, 25.5]];
const p = c.plot({ pts, cap: 50 }, 4 * DAY, 0, 10 * DAY);
const live = c.plot({ pts: [[5 * DAY, 20]], cap: null }, 5 * DAY, 0, 10 * DAY);
console.log(JSON.stringify({
  at: [-1, 0, 2 * DAY, 3 * DAY, 99 * DAY].map((t) => c.valueAt(pts, t)),
  gain: [c.weekGain(pts, 10 * DAY), c.weekGain([[5 * DAY, 20]], 10 * DAY)],
  early: p.early, late: p.late, cap: p.cap, live: [live.early, live.late, live.cap], x: [p.x(0), p.x(10 * DAY)],
}));
"""


def points(log, key, char=1, **kw):
    return next((c["pts"] for c in log.of(char, **kw)["cards"] if c["key"] == key), None)


class SkillLogTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "skill_values.json")
        self.log = skills.SkillLog(self.path)

    def test_only_changes_are_kept(self):
        for t, v in ((1000, 5.0), (2000, 5.0), (3000, 5.4), (3100, 5.6), (9000, 6)):
            self.log.look(1, {"s3": v, "gil": 100, "s4": 0, "rank": None}, t)
        self.assertEqual(points(self.log, "s3"), [[1000, 5.0], [3100, 5.6], [9000, 6]])     # one point per ten minutes
        self.assertEqual(points(self.log, "gil"), [[1000, 100]])
        self.assertIsNone(points(self.log, "s4"))                                          # never used: not listed
        self.assertEqual(points(skills.SkillLog(self.path), "s3"), points(self.log, "s3"))  # the same after a restart

    def test_a_skill_never_falls_but_gil_and_a_craft_do(self):
        for t, v in ((1000, 50), (9000, 20)):
            self.log.look(1, {"s3": v, "gil": v, "s50": v}, t)
        self.assertEqual([len(points(self.log, k)) for k in ("s3", "gil", "s50")], [1, 2, 2])

    def test_backups_go_before_the_first_look(self):
        self.log.look(1, {"s3": 30}, 100000)
        self.log.add_past([(1, 40000, {"s3": 20}), (1, 20000, {"s3": 10}), (1, 200000, {"s3": 99})], ["a.zip"])
        self.assertEqual(points(self.log, "s3"), [[20000, 10], [40000, 20], [100000, 30]])
        self.assertEqual(points(self.log, "s3", since=5000)[0], [5000, 0])          # new characters begin at 0
        self.assertEqual(points(self.log, "s3", since=30000), [[30000, 0], [40000, 20], [100000, 30]])
        self.assertEqual(self.log.data["read"], ["a.zip"])

    def test_cards(self):
        self.log.look(1, {"s3": 30, "s48": 4.2}, 100000)
        cards = {c["key"]: c for c in self.log.of(1, {"s3": (40, "WAR12")})["cards"]}
        self.assertEqual((cards["s3"]["cap"], cards["s3"]["for"], cards["s3"]["group"]), (40, "WAR12", "combat"))
        crafts = [c for c in cards.values() if c["group"] == "craft"]
        self.assertEqual((len(crafts), sum(1 for c in crafts if c["pts"])), (9, 1))         # every craft, begun or not
        self.assertEqual([len(c["pts"]) for c in self.log.of(77)["cards"]], [0] * 9)        # a character never seen
        self.assertEqual([skills.craft_cap(r) for r in (None, 0, 3)], [10, 10, 40])

    def test_thin(self):
        pts = [[t, t] for t in range(5000)]
        few = skills.thin(pts, 100)
        self.assertLessEqual(len(few), 101)
        self.assertEqual((few[0], few[-1]), (pts[0], pts[-1]))


@unittest.skipUnless(shutil.which("node"), "needs Node")
class CardSumsTest(unittest.TestCase):
    def test_sums(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "run.mjs")
            with open(script, "w", encoding="utf-8") as f:
                f.write(SCRIPT)
            url = "file:///" + os.path.join(ROOT, "world_monitor", "skill-cards.js").replace(os.sep, "/")
            done = subprocess.run(["node", script, url], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        d = json.loads(done.stdout)
        self.assertEqual(d["at"], [None, 0, 10, 10, 25.5])
        self.assertEqual(d["gain"], [15.5, None])               # not known a week ago: no gain shown
        self.assertEqual(d["early"].count("L"), 1)              # straight from backup to backup
        self.assertEqual((d["late"].count("H"), d["late"].count("V"), d["late"][-4:]), (3, 2, "H100"))  # then steps, to now
        self.assertTrue(d["late"].startswith("M20 "))           # joined to the last backup
        self.assertAlmostEqual(d["cap"], 100 - 100 / 1.04, 1)
        self.assertEqual((d["live"][0], d["live"][1][-4:], d["live"][2]), ("", "H100", None))
        self.assertEqual(d["x"], [0, 100])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=2)
