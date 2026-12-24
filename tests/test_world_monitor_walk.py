"""World monitor 2.99.0: travel lines around walls (world_monitor_walk.py), on a made-up navmesh.

The ground is a U across two tiles: two corridors going north, joined along the south, with a wall between them.

    python tests/test_world_monitor_walk.py
"""
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor_walk as walk  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def rect(x0, z0, x1, z1, neis, turn=False):
    """A square of ground in mesh coordinates. neis: {side: neighbour}, sides south, east, north, west."""
    corners = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    edges = [neis.get(side, 0) for side in ("south", "east", "north", "west")]
    if turn:        # (the other way round: the walker must not care)
        corners = corners[::-1]
        edges = [edges[2], edges[1], edges[0], edges[3]]
    return corners, edges


def tile(tx, polys, height=0.0):
    verts = [v for corners, _ in polys for v in corners]
    head = [0x444E4156, 7, tx, 0, 0, 0, len(polys), len(verts)] + [0] * 7
    data = struct.pack("<15i10f", *head, 2.0, 0.0, 1.0, 0, 0, 0, 0, 0, 0, 1.0)
    for x, z in verts:
        data += struct.pack("<3f", x, height, z)
    at = 0
    for corners, edges in polys:
        n = len(corners)
        data += struct.pack("<I6H6HHBB", 0, *([at + i for i in range(n)] + [0] * (6 - n)),
                            *(edges + [0] * (6 - n)), 1, n, 0)
        at += n
    return data


def nav(joined=True):
    east, west = (0x8000 | 0, 0x8000 | 4) if joined else (0, 0)
    tiles = [
        tile(0, [rect(0, 0, 10, 5, {"east": 3, "north": 2}), rect(0, 5, 10, 20, {"south": 1}, turn=True),
                 rect(10, 0, 20, 5, {"west": 1, "east": east})]),
        tile(1, [rect(20, 0, 30, 5, {"west": west, "east": 2}), rect(30, 0, 40, 5, {"west": 1, "north": 3}),
                 rect(30, 5, 40, 20, {"south": 2})]),
    ]
    data = struct.pack("<iii5f2i", 0x4D534554, 1, len(tiles), 0, 0, 0, 20, 20, 16, 64)
    for i, one in enumerate(tiles):
        data += struct.pack("<Ii", i + 1, len(one)) + one
    return data


def near(got, want):
    return len(got) == len(want) and all(abs(a - b) < 0.3 for g, w in zip(got, want) for a, b in zip(g, w))


# ---- the mesh itself (mesh coordinates: x, up, z)
mesh = walk.NavMesh(nav())
a, b = mesh.locate(5, 0, 18), mesh.locate(35, 0, 18)
check(a is not None and b is not None, "both corridors are found")
check(mesh.locate(20, 0, 15) is None, "the middle of the wall is no ground")
off = mesh.locate(11, 0, 15)
check(off is not None and abs(off[1][0] - 10) < 0.5, "a spot just off the ground is put on it")
check(not mesh.straight(a[0], a[1], b[0], b[1]), "no straight line through the wall")
low = mesh.locate(35, 0, 2)
west = mesh.locate(5, 0, 2)
check(mesh.straight(west[0], west[1], low[0], low[1]), "a straight line along the south, over the tile edge")
steps = mesh.path(a[0], a[1], b[0], b[1], 500)
check(steps is not None and near(walk.funnel(a[1], b[1], steps), [(10, 0, 5), (30, 0, 5)]), "round the two corners")
check(mesh.path(a[0], a[1], b[0], b[1], 40) is None, "no way when it would be longer than allowed")
back = mesh.path(b[0], b[1], a[0], a[1], 500)
check(back is not None and near(walk.funnel(b[1], a[1], back), [(30, 0, 5), (10, 0, 5)]), "and the other way round")
cut = walk.NavMesh(nav(joined=False))
a, b = cut.locate(5, 0, 18), cut.locate(35, 0, 18)
check(cut.path(a[0], a[1], b[0], b[1], 500) is None, "no way between tiles that do not join")

# ---- the walker, with a server folder (game coordinates: z is the mesh's z turned round)
with tempfile.TemporaryDirectory() as server:
    os.makedirs(os.path.join(server, "navmeshes"))
    os.makedirs(os.path.join(server, "scripts", "enum"))
    with open(os.path.join(server, "navmeshes", "Test_Area.nav"), "wb") as f:
        f.write(nav())
    with open(os.path.join(server, "scripts", "enum", "zone.codegen.lua"), "w", encoding="utf-8") as f:
        f.write("xi.zone =\n{\n    TEST_AREA                      = 7,\n    NO_MESH                        = 8,\n}\n")

    walker = walk.Walker(server)
    west, east = (5, 0, -18), (35, 0, -18)
    check(near(walker.way(7, west, east, 20), [(10, 0, -5), (30, 0, -5)]), "the way, in game coordinates")
    check(walker.way(7, west, (5, 0, -2), 5) == [], "straight up one corridor needs no corners")
    check(walker.way(7, west, east, 1) == [], "too far to walk in that time: a warp stays straight")
    check(walker.way(7, west, east, 600) == [], "a long time away: straight")
    check(walker.way(8, west, east, 20) == [], "an area without a mesh: straight")

    spots = []

    def spot(zone, floor, x, z):
        spots.append((zone, floor))
        return x + 100, z + 100

    seg = [[1000, 7, 5, -18, 0, 105, 82, 0], [1010, 7, 35, -18, 0, 135, 82, 0], [1015, 8, 1, 1, None, None, None, 0]]
    got = walker.trail([seg], spot)[0]
    check([len(p) for p in got] == [7] * 5, "two corners added, the height left out: %s" % got)
    check(got[0] == seg[0][:7] and got[3] == seg[1][:7] and got[4] == seg[2][:7], "the recorded points are not changed")
    check(1000 < got[1][0] < got[2][0] < 1010, "the corners are timed along the way")
    check(got[1][1:] == [7, 10, -5, 0, 110, 95] and got[2][1:] == [7, 30, -5, 0, 130, 95], "their spots on the map")
    check(spots == [(7, 0), (7, 0)], "placed on the walk's floor")
    plain = walker.trail([[p[:4] + [None, None, None, 0] for p in seg]], spot)[0]
    check(len(plain) == 5 and plain[1][4:] == [None, None, None], "without area maps the corners have no floor")

    # a point written mid zone change (the next area's spot under the old area) gets no way to it: the page drops it
    bogus = [[1000, 7, 5, -18, 0, 1, 1, 0], [1005, 7, 35, -18, 0, 1, 1, 0], [1008, 8, 35, -18, 0, 1, 1, 0]]
    check(len(walker.trail([bogus], spot)[0]) == 3, "no way to a mid zone change point")

    later = walk.Walker(server, budget=-1)
    check(len(later.trail([seg], spot)[0]) == 3, "out of time: straight for now")
    later.budget = 5
    check(len(later.trail([seg], spot)[0]) == 5, "and found at the next request")
    check(walker.trail([], spot) == [] and walker.trail([[]], spot) == [[]], "an empty trail")

    none = walk.Walker(os.path.join(server, "nowhere"))
    check(len(none.trail([seg], spot)[0]) == 3, "no server folder: every line stays straight")
    check(len(walk.Walker(None).trail([seg], spot)[0]) == 3, "no server at all: the same")

print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
