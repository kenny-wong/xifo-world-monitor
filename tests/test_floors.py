"""The floor of a walk in an area with several maps (world_monitor_maps.Walks) and how the travel history uses it: a
walk on one floor stays on it though single spots look like another floor's, so its travel line is not broken.

    python tests/test_floors.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
import world_monitor_atlas as atlas
import world_monitor_maps as wm

ZONE, NAME, START = 143, "Mithrin", 1_700_000_000


def ranked(one, two):
    return sorted([(1, one), (2, two)], key=lambda r: -r[1])


def floors(path):
    return [p[3] for p in path]


class WalksTest(unittest.TestCase):
    def walk(self, spots, heights=None, step=1):
        """spots: [(floor 1's score, floor 2's score, height)], 5 yalms apart. The path after the last one."""
        walks, path = wm.Walks(), []
        for i, (one, two, y) in enumerate(spots):
            path = walks.add(NAME, START + i * step, ZONE, (i * 5, y, 0), [1, 2], ranked(one, two), heights or {})
        return path

    def test_a_single_spot_takes_the_floor_the_picture_prefers(self):
        self.assertEqual(floors(self.walk([(10, 40, 0)])), [2])

    def test_spots_that_look_like_another_floor_do_not_move_the_walk(self):
        spots = [(30, 0, 0), (20, 60, 0), (30, 1, 0), (10, 70, 0), (1, 50, 0), (40, 20, 0)]
        self.assertEqual(floors(self.walk(spots)), [1] * 6)

    def test_a_wrong_first_guess_is_put_right_by_what_follows(self):
        spots = [(10, 40, 0)] + [(30, 0, 0)] * 4
        self.assertEqual(floors(self.walk(spots)), [1] * 5)

    def test_leaving_a_floor_s_drawing_moves_the_walk_from_there(self):
        spots = [(30, 0, 0)] * 5 + [(0, 30, 0)] * 6
        self.assertEqual(floors(self.walk(spots)), [1] * 5 + [2] * 6)

    def test_a_new_level_chooses_its_floor_afresh(self):
        spots = [(30, 8, 0)] * 4 + [(1, 30, -16)] * 2
        self.assertEqual(floors(self.walk(spots)), [1] * 4 + [2] * 2)

    def test_the_heights_rule_a_floor_out(self):
        self.assertEqual(floors(self.walk([(20, 60, 0)], heights={2: [-32, -31, -32]})), [1])

    def test_one_spawn_s_height_does_not_rule_a_floor_out(self):
        self.assertEqual(floors(self.walk([(40, 20, 0)], heights={1: [-32], 2: [-32, -31, -32]})), [1])

    def test_a_long_gap_starts_a_new_walk(self):
        path = self.walk([(30, 0, 0), (0, 30, 0)], step=600)
        self.assertEqual(floors(path), [2])


class Maps:
    """Two floors: floor 1 is drawn under the walk everywhere, floor 2 is preferred at every other spot."""

    def available(self):
        return True

    def maps_of(self, zone):
        return [{"map": n, "scale": 2, "offX": -256, "offY": -256} for n in (1, 2)]

    def scores(self, zone, points):
        x = points[0][0]
        return ranked(20, 60 if (x // 10) % 2 else 0)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "log"))
        with open(os.path.join(self.root, "log", "player_trail.jsonl"), "w", encoding="utf-8") as f:
            for i in range(8):
                f.write(json.dumps({"t": START + i, "e": "m", "n": NAME, "zone": ZONE, "x": i * 10, "y": 0,
                                    "z": 0}) + "\n")

    def store(self, maps):
        s = atlas.Store(self.root, folder=os.path.join(self.root, "store"), maps=maps)
        self.addCleanup(s.release)
        return s

    def floors_of(self, store):
        return [p[4] for seg in store.trail(NAME, 0, START + 100)["segs"] for p in seg]

    def test_new_points_follow_the_walk(self):
        s = self.store(Maps())
        s.ingest()
        self.assertEqual(self.floors_of(s), [1] * 8)

    def test_days_kept_before_are_put_right_once(self):
        s = self.store(Maps())
        s.ingest()
        for key in s.index["days"]:
            doc = s._day_key(key)[1]
            doc["p"][NAME][1][5] = 2
        s.dirty = True
        s.index.pop("floors", None)
        s.release()
        again = self.store(Maps())
        self.assertEqual(self.floors_of(again), [1] * 8)
        self.assertEqual(again.index["floors"], atlas.FLOORS_V)
        self.assertEqual({k.split(",")[0] for k in again.heat["names"][NAME]["m"][str(ZONE)]}, {"1"})

    def test_a_long_history_is_put_right_a_bit_at_a_time(self):
        s = self.store(Maps())
        s.ingest()
        key = next(iter(s.index["days"]))
        s._day_key(key)[1]["p"][NAME][1][5] = 2
        s.dirty = True
        s.index.pop("floors", None)
        s.release()
        before, atlas.MEND_S = atlas.MEND_S, 0
        self.addCleanup(setattr, atlas, "MEND_S", before)
        again = self.store(Maps())
        self.assertNotIn("floors", again.index)         # no time this go: the program goes on
        self.assertEqual(self.floors_of(again)[1], 2)
        atlas.MEND_S = before
        again.ingest()
        self.assertEqual(self.floors_of(again), [1] * 8)
        self.assertEqual(again.index["floors"], atlas.FLOORS_V)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])    # (run_tests.py passes the server folder)
