"""Fame on the Character page: ranks from points (world_monitor_fame.py) and the page's own sums (fame.js, in Node when it
is installed). No game, server or screen.

    python tests/test_world_monitor_fame.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import world_monitor_fame as fame        # noqa: E402

NODE = shutil.which("node")
SCRIPT = """
const { fameNote, steps } = await import(process.argv[1]);
console.log(JSON.stringify(JSON.parse(process.argv[2]).map((r) => [fameNote(r), steps(r)])));
"""


class Fame(unittest.TestCase):
    def test_ranks(self):
        self.assertEqual([fame.rank_of(p) for p in (0, 49, 50, 124, 125, 324, 325, 612, 613, 2500)], [1, 1, 2, 2, 3, 4, 5, 8, 9, 9])
        self.assertEqual(fame.rank_of(613, (0, 200, 500, 900, 1300, 1700, 1950, 2200, 2450)), 3)
        self.assertEqual(fame.shared({"sandoria": 100, "bastok": 51, "windurst": 30}), {"jeuno": 90, "selbina": 100})
        self.assertEqual(fame.shared({"sandoria": 2500, "bastok": 2500, "windurst": 2500}), {"jeuno": 2500, "selbina": 2500})

    def test_rows(self):
        rows = fame.rows({"bastok": {"rank": 4, "at": 9}, "jeuno": {"points": 162}, "norg": {"points": 0}, "windurst": {"points": 700}},
                         more={"norg": {"who": 1}}, skip=("adoulin",))
        by = {r["key"]: r for r in rows}
        self.assertEqual([r["key"] for r in rows], ["sandoria", "bastok", "windurst", "jeuno", "selbina", "norg"])
        part = lambda k: [by[k][f] for f in ("rank", "points", "start", "next", "at")]
        self.assertEqual(part("sandoria"), [None] * 5)
        self.assertEqual(part("bastok"), [4, None, None, None, 9])
        self.assertEqual(part("jeuno"), [3, 162, 125, 225, None])
        self.assertEqual(part("norg") + [by["norg"]["who"]], [1, 0, 0, 50, None, 1])
        self.assertEqual(part("windurst"), [9, 700, 613, None, None])

    @unittest.skipUnless(NODE, "Node is not installed")
    def test_the_page(self):
        rows = fame.rows({"bastok": {"rank": 4}, "jeuno": {"points": 175}, "norg": {"points": 700}, "windurst": {"rank": 9}})
        out = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT, (ROOT / "world_monitor" / "fame.js").as_uri(), json.dumps(rows)],
                             capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertTrue(out.stdout.strip(), out.stderr)
        got = dict(zip((r["key"] for r in rows), json.loads(out.stdout)))
        self.assertEqual(got["sandoria"], ["", [0] * 9])
        self.assertEqual(got["bastok"], ["", [1] * 4 + [0] * 5])
        self.assertEqual(got["jeuno"], ["175 points, 50 more to rank 4", [1, 1, 1, .5, 0, 0, 0, 0, 0]])
        self.assertEqual(got["norg"], ["700 points, the highest rank", [1] * 9])
        self.assertEqual(got["windurst"], ["the highest rank", [1] * 9])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
