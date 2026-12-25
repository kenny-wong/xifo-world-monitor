"""My stats, "How fast you level" (world_monitor/level-chart.js): the sums behind the graph, run in Node."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPT = """const c = await import(process.argv[2]);
const rows = [
  { job: 'WAR', play: 9000, steps: [[30, 10, 0], [31, 20, 600], [32, 30, 2400], [40, 40, 3000], [41, 50, 3600]] },
  { job: 'MNK', play: 500, steps: [[25, 5, 0], [60, 6, 100]] },
  { job: 'THF', play: 0, steps: [] }];
for (let i = 0; i < 9; i += 1) rows.push({ job: `J${i}`, play: 1, steps: [[5, i, 0]] });
const list = c.jobSeries(rows);
const at = c.layout(list, 520, 150);
const near = c.layout([list[0]], 520, 150);
console.log(JSON.stringify({
  war: list[0], mnk: list[1], jobs: list.map((j) => j.job), hues: list.map((j) => j.hue), none: c.jobSeries(undefined),
  path: c.linePath(list[0], near).replace(/[^ML]/g, ''),
  points: [0, 599, 600, 3600, 3601].map((s) => c.pointAt(list[0], s)?.lvl ?? null),
  heights: [300, 600, 2700, 3600].map((s) => c.heightAt(list[0], s)),
  ends: [near.x(0), near.x(3600), near.y(near.yt[0])], yt: near.yt, xt: near.xt, long: c.layout([{ pts: [{ lvl: 1, s: 0 }, { lvl: 75, s: 720000 }] }], 520, 150).xt,
  labels: c.endLabels(list, at).map((l) => l.job),
}));
"""


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class LevelChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            js = os.path.join(tmp, "check_levels.mjs")
            with open(js, "w") as f:
                f.write(SCRIPT)
            url = "file:///" + os.path.join(ROOT, "world_monitor", "level-chart.js").replace(os.sep, "/").lstrip("/")
            res = subprocess.run([shutil.which("node"), js, url], capture_output=True, text=True, timeout=30)
        if res.returncode:
            raise AssertionError(res.stderr[-600:])
        cls.o = json.loads(res.stdout)

    def test_time_per_level(self):
        war = self.o["war"]
        self.assertEqual([p["took"] for p in war["pts"]], [None, 600, 1800, None, 600])
        self.assertEqual((war["from"], war["to"], war["ups"], war["avg"]), (30, 41, 3, 1000))

    def test_a_level_cap_seen_first_is_left_out(self):
        self.assertEqual([p["lvl"] for p in self.o["mnk"]["pts"]], [60])
        self.assertIsNone(self.o["mnk"]["avg"])

    def test_jobs_and_colours(self):
        self.assertNotIn("THF", self.o["jobs"])
        self.assertEqual(self.o["none"], [])
        named = [h for h in self.o["hues"] if h != "#8b93a7"]
        self.assertEqual(len(named), len(set(named)), "no colour twice")
        self.assertEqual(self.o["hues"][-1], "#8b93a7", "more jobs than colours: grey")

    def test_line(self):
        self.assertEqual(self.o["path"], "MLLML", "broken where levels were not seen")
        self.assertEqual(self.o["points"], [30, 30, 31, 41, None])
        self.assertEqual(self.o["heights"], [30.5, 31, 32, 41])

    def test_axes(self):
        self.assertEqual(self.o["ends"], [26, 470, 130])
        self.assertEqual(self.o["yt"], [25, 30, 35, 40, 45])
        self.assertEqual((self.o["xt"][0], self.o["xt"][-1]), (0, 1))
        self.assertEqual(self.o["long"], [0, 50, 100, 150, 200])

    def test_names_that_would_overlap_are_left_out(self):
        self.assertEqual(self.o["labels"], ["MNK", "WAR", "J0"])


if __name__ == "__main__":
    sys.exit(0 if unittest.main(argv=sys.argv[:1], exit=False).result.wasSuccessful() else 1)
