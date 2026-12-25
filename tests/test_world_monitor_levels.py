"""My stats, "How fast you level" (world_monitor/level-chart.js) and the Timeline page (level-timeline.js): the sums
behind the graphs, run in Node."""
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
TIMELINE = """const c = await import(process.argv[2]);
const at = (day, hour = 0) => new Date(2026, 11, day, hour).getTime() / 1000;
const rows = [{ job: 'MNK', play: 9, steps: [[24, at(9, 12), 0], [25, at(10), 60]] }, { job: 'WAR', play: 9, steps: [[30, at(11), 0], [31, at(12), 60]] }];
const early = [[at(2), { WAR: 8, MNK: 1 }], [at(6), { WAR: 28, MNK: 1, WHM: 9 }], [at(7), { WAR: 30, MNK: 13, WHM: 9 }]];
const line = { start: at(1), early, days: [['2026-12-09', { MNK: 60 }]] };
const full = c.jobDates(rows, line, at(20));
const brief = (d) => Object.fromEntries(d.jobs.map((j) => [j.job, j.early.map((p) => [Math.round((p.t - at(1)) / 86400), p.lvl])]));
const none = c.jobDates(rows, { start: at(1), early: [], days: [] }, at(20));
const unknown = c.jobDates(rows, { start: null, early: [], days: [['2026-12-09', { MNK: 60 }]] }, at(20));
const fresh = c.jobDates([{ job: 'WAR', play: 1, steps: [[1, at(9), 0], [2, at(10), 9]] }], { start: at(1), early: [], days: [] }, at(20));
const war = full.jobs.find((j) => j.job === 'WAR');
console.log(JSON.stringify({
  full: brief(full), none: brief(none), unknown: brief(unknown), fresh: brief(fresh), hues: full.jobs.map((j) => j.hue),
  starts: [full.start === at(1), unknown.start === at(9), full.logged === at(9)],
  levels: [at(1), at(3), at(11, 5), at(19)].map((t) => c.levelAt(war, t)).map((p) => p && [p.lvl, p.about]), before: c.levelAt(full.jobs[0], at(3)),
  ticks: [c.dateTicks(at(1, 5), at(4), 9), c.dateTicks(at(1), at(29), 5)].map((l) => l.map((t) => new Date(t * 1000).getDate())),
  months: c.dateTicks(at(5), at(5) + 86400 * 200, 7).map((t) => new Date(t * 1000).getMonth()),
  path: c.stepPath([{ t: 0, lvl: 1 }, { t: 5, lvl: 2 }], 9, (t) => t, (l) => l),
}));
"""


def run(script, module):
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "check_levels.mjs")
        with open(js, "w") as f:
            f.write(script)
        url = "file:///" + os.path.join(ROOT, "world_monitor", module).replace(os.sep, "/").lstrip("/")
        res = subprocess.run([shutil.which("node"), js, url], capture_output=True, text=True, timeout=30)
    if res.returncode:
        raise AssertionError(res.stderr[-600:])
    return json.loads(res.stdout)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class Timeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = run(TIMELINE, "level-timeline.js")

    def test_before_the_travel_log(self):
        self.assertEqual(self.o["full"], {"MNK": [[5, 1], [6, 13]], "WAR": [[0, 1], [1, 8], [5, 28], [6, 30]], "WHM": [[0, 1], [5, 9]]},
                         "each job from the last time it was level 1; a job levelled only then is there too")
        self.assertEqual(self.o["none"], {"MNK": [[0, 1]], "WAR": [[0, 1]]}, "no backups: from the first day")
        self.assertEqual(self.o["unknown"], {"MNK": [], "WAR": []}, "no first day known: from the log")
        self.assertEqual(self.o["fresh"], {"WAR": []}, "a job seen at level 1 needs nothing before it")
        self.assertEqual(self.o["starts"], [True, True, True])
        self.assertEqual(self.o["hues"][:2], ["#338ced", "#e76624"], "the overview's colours")

    def test_level_at_a_time(self):
        self.assertEqual(self.o["levels"], [[1, True], [8, True], [30, False], [31, False]])
        self.assertIsNone(self.o["before"])

    def test_axis_and_line(self):
        self.assertEqual(self.o["ticks"], [[2, 3, 4], [1, 8, 15, 22, 29]])
        self.assertEqual(self.o["months"], [0, 1, 2, 3, 4, 5])
        self.assertEqual(self.o["path"], "M0.0 1.0H5.0V2.0H9.0")


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class LevelChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = run(SCRIPT, "level-chart.js")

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
