"""The walk graph of an area (atlas/tools/extract_walk.py): a made-up corridor of squares.

    python tests/test_walk_graph.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "atlas", "tools"))
import extract_walk as xw  # noqa: E402


def square(x, z, y=0.0, side=10):
    return [(x, y, z), (x + side, y, z), (x + side, y, z + side), (x, y, z + side)]


def corridor(n, y=0.0, z=0.0):
    """n squares in a row and the links between them."""
    polys = [square(i * 10, z, y) for i in range(n)]
    links = [(i, i + 1, ((i * 10 + 10, y, z), (i * 10 + 10, y, z + 10))) for i in range(n - 1)]
    return polys, links


def yalms(points, edges, a, b):
    """Shortest way between the points nearest a and b, or None."""
    near = [min(range(len(points)), key=lambda i: (points[i][0] - p[0]) ** 2 + (points[i][2] - p[1]) ** 2) for p in (a, b)]
    best = {near[0]: 0.0}
    for _ in points:
        for (i, j), (far, one_way) in edges.items():
            for one, two in ((i, j),) if one_way else ((i, j), (j, i)):
                if one in best and best[one] + far < best.get(two, 1e9):
                    best[two] = best[one] + far
    return best.get(near[1])


class WalkGraph(unittest.TestCase):
    def test_a_corridor_keeps_its_length_in_fewer_points(self):
        polys, links = corridor(20)
        points, edges = xw.make_graph(polys, links, [], [0] * 20)
        self.assertLess(len(points), 20)
        self.assertAlmostEqual(yalms(points, edges, (5, 5), (195, 5)), 190, delta=12)

    def test_a_jump_down_is_one_way(self):
        high, hl = corridor(10, y=-20.0)
        low, ll = corridor(10, y=0.0, z=30.0)
        polys = high + low
        links = hl + [(a + 10, b + 10, e) for a, b, e in ll]
        jumps = [((5, -20.0, 9), (5, 0.0, 31))]
        points, edges = xw.make_graph(polys, links, jumps, [0] * 20)
        self.assertIsNotNone(yalms(points, edges, (95, 5), (95, 35)))
        self.assertIsNone(yalms(points, edges, (95, 35), (95, 5)))

    def test_a_lift_joins_two_floors_both_ways(self):
        high, hl = corridor(10, y=-20.0)
        low, ll = corridor(10, y=0.0, z=30.0)
        links = hl + [(a + 10, b + 10, e) for a, b, e in ll]
        points, edges = xw.make_graph(high + low, links, [], [0] * 20, lifts=[((5, 0.0, 35), (5, -20.0, 5))])
        self.assertGreater(yalms(points, edges, (95, 35), (95, 5)), xw.LIFT)
        self.assertGreater(yalms(points, edges, (95, 5), (95, 35)), xw.LIFT)

    def test_a_ledge_joined_to_nothing_is_left_out(self):
        polys, links = corridor(5)
        points, _ = xw.make_graph(polys + [square(500, 500, side=5)], links, [], [0] * 6)
        self.assertTrue(all(p[0] < 100 for p in points))

    def test_the_file_reads_back(self):
        points, edges = xw.make_graph(*corridor(6), [], [2] * 6)
        data = b"WLK1" + (1).to_bytes(2, "little") + xw.pack(143, points, edges, [(1.0, -2.0, 3.0)])
        got, ways, spots = xw.unpack(data)[143]
        self.assertEqual(len(got), len(points))
        self.assertEqual({p[3] for p in got}, {2})

        def joined(at, links):      # the ways by where their ends are, as the numbers change
            return {frozenset((tuple(round(v) for v in at[a][:3]), tuple(round(v) for v in at[b][:3]))) for a, b in links}
        self.assertEqual(joined(got, ways), joined(points, edges))
        self.assertEqual(spots, [(1.0, -2.0, 3.0)])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=1)    # (run_tests.py passes the server folder)
