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
import world_monitor_nms as nms_info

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

    def test_the_floor_the_game_said_wins_over_every_guess(self):
        walks, path = wm.Walks(), []
        for i in range(6):
            path = walks.add(NAME, START + i, ZONE, (i * 5, 0, 0), [1, 2], ranked(90, 0), {2: [-90] * 3}, 2)
        self.assertEqual(floors(path), [2] * 6)
        path = walks.add(NAME, START + 6, ZONE, (30, 0, 0), [1, 2], ranked(90, 0), {}, 1)
        self.assertEqual(floors(path), [2] * 6 + [1])


class SaidFloorTest(unittest.TestCase):
    """A player's "m", the floor the game gave, in an area whose pictures would say another one."""

    def setUp(self):
        self.maps = wm.Maps("")
        self.maps.scores = lambda zone, points: [(3, 50.0), (2, 5.0), (1, 1.0)]

    def place(self, **row):
        return wm.place_players([dict({"name": NAME, "zone": ZONE, "x": 180, "y": -16, "z": 256}, **row)], self.maps)[0]

    def test_it_is_used_as_it_is(self):
        self.assertEqual([self.place(m=m)["map"] for m in (1, 2, 3)], [1, 2, 3])
        self.assertEqual(self.place(m=2)["c"], [280.0, 185.6])

    def test_without_one_the_pictures_say(self):
        self.assertEqual([self.place(m=m)["map"] for m in (0, None, 9)], [3, 3, 3])
        self.assertEqual(self.place()["map"], 3)

    def test_a_piece_of_a_floor_is_that_floor(self):
        self.assertEqual(self.maps.said_floor(190, 14), 2)
        self.assertEqual(len(self.maps.pieces), len(wm.SAME_FLOOR))


class NmFloorsTest(unittest.TestCase):
    """world_monitor/nm_floors.json (tools/make_nm_floors.py) fits nm_data.json and the maps."""

    def test_every_spawn_in_an_area_with_several_maps_is_listed(self):
        table = wm.load_table()
        with open(nms_info.FLOORS_FILE, encoding="utf-8") as f:
            zones = json.load(f)["zones"]
        want = {}
        for nm in nms_info.load_data(nms_info.DATA_FILE)["nms"]:
            if len(table.get(nm["zone"]) or []) > 1 and nm.get("spawn"):
                want.setdefault(str(nm["zone"]), set()).update(str(sp["id"]) for sp in nm["spawn"])
        self.assertEqual({z: set(row) for z, row in zones.items()}, want,
                         "run python tools/make_nm_floors.py <server folder>")
        for zone, row in zones.items():
            self.assertLessEqual(set(row.values()), {m["map"] for m in table[int(zone)]} | {0})
        every = [m for row in zones.values() for m in row.values()]
        self.assertLess(every.count(0), len(every) / 50)

    def test_the_world_map_has_the_nms_on_the_same_floors(self):
        with open(nms_info.FLOORS_FILE, encoding="utf-8") as f:
            zones = json.load(f)["zones"]
        known, off = {}, []
        for nm in nms_info.load_data(nms_info.DATA_FILE)["nms"]:
            for sp in nm.get("spawn") or []:
                floor = zones.get(str(nm["zone"]), {}).get(str(sp["id"]))
                if floor:
                    known.setdefault((str(nm["zone"]), nm["name"]), set()).add(floor)
        points = os.path.join(wm.HERE, "atlas", "public", "game", "points")
        for zone in zones:
            path = os.path.join(points, zone + ".json")
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)["nm"]
            off += [(zone, r["n"], at) for r in rows for at in r.get("at") or []
                    if (zone, r["n"]) in known and at[0] not in known[(zone, r["n"])]]
        self.assertEqual(off, [])

    def test_a_spawn_goes_on_its_known_floor(self):
        maps = wm.Maps("", cache_dir=tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, maps.cache_dir, True)
        maps.scores = lambda zone, points: [(1, 50.0), (2, 5.0), (3, 1.0)]
        nms = nms_info.Nms("", None, maps)
        known = nms.known_floors(ZONE)
        self.assertEqual({sp["id"]: sp["map"] for sp in nms.area(ZONE)["spawns"]}, known)
        self.assertEqual(set(known.values()), {2, 3})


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
