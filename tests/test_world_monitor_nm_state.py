"""The Now column's order in the NMs tab (world_monitor/nm-state.js, run in Node). No server, database, game or screen.

    python tests/test_world_monitor_nm_state.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "world_monitor")


def url(name):
    return json.dumps("file:///" + os.path.join(PAGE, name).replace(os.sep, "/").lstrip("/"))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class NowOrder(unittest.TestCase):
    def test_up_first_then_by_time_left(self):
        script = """const { sortRows } = await import(%s);
const { stateRank } = await import(%s);
const st = [{ s: 'down' }, { s: 'respawn', left: 90 }, { s: 'up', hpp: 80 }, null, { s: 'ready' }, { s: 'up' }, { s: 'cooldown', left: 10 }, { s: 'waiting' }, { s: 'up', hpp: 5 }];
console.log(JSON.stringify(sortRows(st.map((v, k) => k), { key: 'x', dir: 1 }, (k) => stateRank(st[k]))));
""" % (url("nm-sort.js"), url("nm-state.js"))
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
        # up (lowest HP first), can pop, by time left, waiting, not up, unknown
        self.assertEqual(json.loads(res.stdout or "null"), [8, 2, 5, 4, 6, 1, 7, 0, 3], res.stderr)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])    # (run_tests.py passes the server folder)
