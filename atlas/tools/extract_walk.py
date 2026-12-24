"""Walking distances for the World map's routes: each area's walkable ground as a small graph.

A straight line is far too short in a mine or a tower (Palborough Mines: 180 yalms in a line, 870 on foot). This reads
each area's navigation mesh, with its jumps down, lifts, gates and the doors it stops at, and keeps one point for every
piece of joined ground about CELL yalms across, with the walking distance to the points beside it.

Writes public/game/walk.bin.gz (gzip), read by public/js/walk.js. Little endian:
    "WLK1", u16 areas, then for each area: u16 id, u32 points, u32 ways, u32 spots
        points: i16 x[n], i16 y[n], i16 z[n] (yalms, game coordinates: heights grow downwards), each less the one before;
                u8 map[n]
        ways:   i16 from[e], each less the one before; i16 to[e], less its from; u16 yalms[e]; u8 one_way[e]
        spots:  i16 x, y, z (yalms * 4) each: exits and crystals, so a place told without a height gets the right floor

    python tools/extract_walk.py [--server <server folder>] [--meshes <server folder>] [--zone <id> ...] [--out <folder>] [--jobs 6]

--meshes: where ximeshes/ and navmeshes/ are, when the server folder has none. Needs PyYAML.
"""
import argparse
import collections
import gzip
import heapq
import itertools
import math
import re
import struct
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(1, str(ROOT.parent / "tools"))
sys.path.insert(2, str(Path(__file__).resolve().parent))
import extract_points as xp  # noqa: E402
import extract_ways as ew  # noqa: E402
import make_nm_floors as mf  # noqa: E402
import world_monitor_maps as wm  # noqa: E402

CELL = 16           # yalms: ground this near that is joined is one point
LEVEL = 3           # yalms: how far from a polygon's height a jump or a lift's door may be
LIFT = 100          # yalms a lift counts for: the ride and the wait, as a walk
GATE = 10           # yalms a gate back into the area counts for
SCALE = 4           # spots are kept in quarter yalms; points and distances in whole ones
SPOTS = re.compile(r"script:\s+'?(?:HomePoint#\d+|Survival_Guide|Waypoint\w*)'?\s*\n(?:\s+display_name:.*\n)?\s+at:\s+\[([^\]]+)\]")


class Finder:
    """The polygon a spot is on."""

    def __init__(self, polys):
        self.polys, self.cells = polys, collections.defaultdict(list)
        for i, poly in enumerate(polys):
            if poly:
                xs, zs = [p[0] for p in poly], [p[2] for p in poly]
                for cx in range(int(min(xs) // 8), int(max(xs) // 8) + 1):
                    for cz in range(int(min(zs) // 8), int(max(zs) // 8) + 1):
                        self.cells[(cx, cz)].append(i)

    def at(self, p, reach=6):
        """The polygon under p, else the one whose middle is nearest within reach yalms, else None."""
        x, y, z = p
        near = []
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                near += self.cells.get((int(x // 8) + dx, int(z // 8) + dz), ())
        under = []
        for i in near:
            poly = self.polys[i]
            height = sum(v[1] for v in poly) / len(poly)
            turns = [(b[0] - a[0]) * (z - a[2]) - (b[2] - a[2]) * (x - a[0]) for a, b in zip(poly, poly[1:] + poly[:1])]
            if (min(turns) >= -0.01 or max(turns) <= 0.01) and abs(height - y) <= LEVEL + 3:
                under.append((abs(height - y), i))
        if under:
            return min(under)[1]
        best = min(((math.dist(p, ew.middle(self.polys[i])), i) for i in near), default=None)
        return best[1] if best and best[0] <= reach else None


class Mesh:
    """An area's polygons and the ways between them: ways[a] = [(b, leave a at, arrive in b at, yalms between)]."""

    def __init__(self, polys):
        self.polys = polys
        self.mids = [p and ew.middle(p) for p in polys]
        self.ways = collections.defaultdict(list)
        self.both = set()       # (a, b) that can be walked either way

    def join(self, a, b, p, q, extra=0.0, one_way=False):
        if a is None or b is None or a == b or not self.polys[a] or not self.polys[b]:
            return
        self.ways[a].append((b, p, q, extra))
        if not one_way:
            self.ways[b].append((a, q, p, extra))
            self.both.add((a, b))
            self.both.add((b, a))

    def walk(self, start, goal, inside):
        """Yalms from the middle of polygon start to the middle of goal through the polygons of inside, or None."""
        heap, best, order = [(0.0, 0, start, self.mids[start], False)], {}, 0
        while heap:
            d, _, i, at, done = heapq.heappop(heap)
            if done:
                return d
            if i == goal:
                order += 1
                heapq.heappush(heap, (d + math.dist(at, self.mids[goal]), order, goal, self.mids[goal], True))
            for j, p, q, extra in self.ways.get(i, ()):
                if j not in inside:
                    continue
                far = d + math.dist(at, p) + extra
                if far < best.get((j, q), 1e18):
                    best[(j, q)] = far
                    order += 1
                    heapq.heappush(heap, (far, order, j, q, False))
        return None


def clusters(mesh, floors, areas):
    """(the point of every polygon, or None; [(middle, map)] of the points): joined polygons of one map whose middles
    are in the same square are one point."""
    def key(i):
        x, _, z = mesh.mids[i]
        return math.floor(x / CELL), math.floor(z / CELL), floors[i]

    head = list(range(len(mesh.polys)))

    def top(i):
        while head[i] != i:
            head[i] = head[head[i]]
            i = head[i]
        return i

    keys = [key(i) if p else None for i, p in enumerate(mesh.polys)]
    for a, b in mesh.both:
        if keys[a] == keys[b]:
            head[top(a)] = top(b)
    groups = collections.defaultdict(list)
    for i, p in enumerate(mesh.polys):
        if p:
            groups[top(i)].append(i)
    of, nodes, members = [None] * len(mesh.polys), [], []
    for group in groups.values():
        total = sum(areas[i] for i in group) or 1
        mid = tuple(sum(mesh.mids[i][k] * (areas[i] or 1e-6) for i in group) / total for k in range(3))
        stand = min(group, key=lambda i: math.dist(mesh.mids[i], mid))
        for i in group:
            of[i] = len(nodes)
        nodes.append((stand, floors[stand]))
        members.append(set(group))
    return of, nodes, members


def make_graph(polys, links, jumps, floors, lifts=(), gates=(), doors=()):
    """([(x, y, z, map)] points, {(from, to): (yalms, one way)}) of an area's walkable ground. links, jumps: as
    extract_ways.read_nav gives them; lifts: [(low, high)]; gates: [(from, to)], one way; doors: [place]."""
    areas = [ew.area_of(p) if p else 0 for p in polys]
    mesh, find = Mesh(polys), Finder(polys)
    for a, b, edge in links:
        m = ew.middle(edge)
        mesh.join(a, b, m, m)
    for p, q in jumps:
        if p[1] > q[1]:     # from the high side: heights grow downwards
            p, q = q, p
        mesh.join(find.at(p), find.at(q), p, q, math.dist(p, q), one_way=q[1] - p[1] >= ew.DROP)
    for low, high in lifts:
        mesh.join(find.at(low, 10), find.at(high, 10), low, high, LIFT)
    for p, q in gates:
        mesh.join(find.at(p, 10), find.at(q, 10), p, q, GATE, one_way=True)
    ground = ew.grounds(polys, links)
    if len({ground[i] for i, p in enumerate(polys) if p}) > 1:
        # ground the mesh leaves apart though it is one step, or one door, away
        for _, p, _, q in ew.steps(polys, areas, [g if polys[i] else None for i, g in enumerate(ground)], links, doors):
            mesh.join(find.at(p, 2), find.at(q, 2), p, q, math.dist(p, q))
    of, nodes, members = clusters(mesh, floors, areas)

    # ledges and roofs joined to nothing are left out
    whole = ew.grounds(polys, [(a, b, None) for a, ways in mesh.ways.items() for b, *_ in ways])
    size = collections.Counter()
    for i, p in enumerate(polys):
        if p:
            size[whole[i]] += areas[i]
    kept = [k for k, (stand, _) in enumerate(nodes) if size[whole[stand]] >= ew.LEDGE]
    number = {k: n for n, k in enumerate(kept)}

    beside = {}     # (point, point): can any link between them be walked either way
    for a, ways in mesh.ways.items():
        for b, *_ in ways:
            one, two = of[a], of[b]
            if one != two and one in number and two in number:
                beside[(one, two)] = beside.get((one, two), False) or (b, a) in mesh.both

    edges = {}
    for (one, two), either in sorted(beside.items()):
        if either and one > two:    # a two-way pair is kept once
            continue
        far = mesh.walk(nodes[one][0], nodes[two][0], members[one] | members[two])
        if far is not None:
            edges[(number[one], number[two])] = (far, not either)
    points = [(*mesh.mids[nodes[k][0]], nodes[k][1]) for k in kept]
    return points, edges


def steps(values):
    """Each value less the one before it."""
    before, out = 0, []
    for v in values:
        out.append(v - before)
        before = v
    return out


def pack(zone, points, edges, spots):
    """One area's block of walk.bin. The points are numbered square by square, so those beside each other have numbers
    near each other: the differences kept are small and pack well."""
    n, e = len(points), len(edges)
    if n > 32767:
        raise ValueError("area %d: %d points are more than the file can number" % (zone, n))
    order = sorted(range(n), key=lambda i: (points[i][0] // 48, points[i][2] // 48 * (-1 if points[i][0] // 48 % 2 else 1),
                                             points[i][0], points[i][2]))
    number = {old: new for new, old in enumerate(order)}
    rows = []
    for (a, b), (far, one_way) in edges.items():
        a, b = number[a], number[b]
        if not one_way and a > b:
            a, b = b, a
        rows.append((a, b, min(65535, round(far)), int(one_way)))
    rows.sort()
    out = struct.pack("<HIII", zone, n, e, len(spots))
    for k in range(3):
        out += struct.pack("<%dh" % n, *steps(round(points[i][k]) for i in order))
    out += bytes(points[i][3] & 255 for i in order)
    out += struct.pack("<%dh" % e, *steps(r[0] for r in rows))
    out += struct.pack("<%dh" % e, *(r[1] - r[0] for r in rows))
    out += struct.pack("<%dH" % e, *(r[2] for r in rows))
    out += bytes(r[3] for r in rows)
    return out + b"".join(struct.pack("<3h", *(round(v * SCALE) for v in s)) for s in spots)


def unpack(data):
    """{area: (points, edges, spots)} of walk.bin's unpacked bytes (for tests and checks)."""
    if data[:4] != b"WLK1":
        raise ValueError("not a walk file")
    count, at, out = struct.unpack_from("<H", data, 4)[0], 6, {}
    for _ in range(count):
        zone, n, e, s = struct.unpack_from("<HIII", data, at)
        at += 14
        xyz = [list(itertools.accumulate(struct.unpack_from("<%dh" % n, data, at + k * n * 2))) for k in range(3)]
        at += n * 6
        maps = data[at:at + n]
        at += n
        first = list(itertools.accumulate(struct.unpack_from("<%dh" % e, data, at)))
        second = [a + d for a, d in zip(first, struct.unpack_from("<%dh" % e, data, at + e * 2))]
        far = struct.unpack_from("<%dH" % e, data, at + e * 4)
        at += e * 6
        one = data[at:at + e]
        at += e
        spots = [tuple(v / SCALE for v in struct.unpack_from("<3h", data, at + i * 6)) for i in range(s)]
        at += s * 6
        out[zone] = ([(xyz[0][i], xyz[1][i], xyz[2][i], maps[i]) for i in range(n)],
                     {(first[i], second[i]): (far[i], bool(one[i])) for i in range(e)}, spots)
    return out


def exits_to(server):
    """{area's folder: [(x, y, z)] where the zone lines of other areas come out in it}."""
    import yaml
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    out = collections.defaultdict(list)
    for path in sorted((server / "data" / "zones").glob("*/zone.yaml")):
        lines = (yaml.load(path.read_text(encoding="utf-8"), loader) or {}).get("zonelines") or {}
        for line in lines.values() if isinstance(lines, dict) else lines:
            if line and line.get("to") and line.get("at"):
                out[line["to"]].append(tuple(map(float, line["at"][:3])))
    return dict(out)


def make_zone(args):
    """(area, its block or None, a line of what was made)"""
    zone, server, mesh_file, nav_file, folder, arrivals = args
    polys, links, jumps = ew.read_nav(Path(nav_file).read_bytes())
    maps = {m["map"] for m in wm.load_table().get(zone, ())}
    floors = [0] * len(polys)
    if len(maps) > 1 and mesh_file:
        pieces, mesh = wm.load_pieces(), ew.Ground(zlib.decompress(Path(mesh_file).read_bytes()))

        def floor(i):
            x, y, z = ew.middle(polys[i])
            f = mesh.floor(x, y - 2, z)
            f = pieces.get((zone, f), f)
            return f if f in maps else None

        areas = [ew.area_of(p) if p else 0 for p in polys]
        floors = [f or 0 for f in ew.settle([floor(i) if p else None for i, p in enumerate(polys)], areas, links)]
    lifts, gates, doors, _ = ew.server_ways(Path(server), folder) if folder else ([], [], [], [])
    points, edges = make_graph(polys, links, jumps, floors, lifts, gates, doors)
    if not points:
        return zone, None, "%s %s: no walkable ground" % (zone, folder)
    spots = list(arrivals)
    if folder:
        about, npcs = Path(server) / "data" / "zones" / folder / "zone.yaml", Path(server) / "data" / "zones" / folder / "npcs.yaml"
        if npcs.exists():
            spots += [tuple(float(v) for v in found.split(",")[:3]) for found in SPOTS.findall(npcs.read_text(encoding="utf-8"))]
        if about.exists():
            text = about.read_text(encoding="utf-8")
            spots += [tuple(float(v) for v in found.split(",")[:3]) for found in re.findall(r"^\s+from:\s+\[([^\]]+)\]", text, re.M)]
    spots = sorted({tuple(round(v, 1) for v in s) for s in spots})
    return zone, pack(zone, points, edges, spots), "%s %s: %d points, %d ways, %d spots" % (zone, folder, len(points), len(edges), len(spots))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", type=Path, default=xp.SERVER_DEFAULT)
    ap.add_argument("--meshes", type=Path)
    ap.add_argument("--zone", type=int, nargs="*")
    ap.add_argument("--out", type=Path, default=ROOT / "public" / "game")
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args()
    started = time.time()
    meshes_at = args.meshes or args.server
    meshes, folders, arrivals = mf.mesh_files(str(meshes_at)), ew.zone_folders(args.server), exits_to(args.server)
    jobs = []
    for zone, mesh in sorted(meshes.items()):
        nav = meshes_at / "navmeshes" / (Path(mesh).stem + ".nav")
        if nav.exists() and (not args.zone or zone in args.zone):
            folder = folders.get(zone)
            jobs.append((zone, str(args.server), mesh, str(nav), folder, arrivals.get(folder, [])))
    jobs.sort(key=lambda j: -Path(j[3]).stat().st_size)  # the big areas first, so none is left waited for
    with ProcessPoolExecutor(args.jobs) as pool:
        done = sorted(pool.map(make_zone, jobs))
    blocks = [block for _, block, _ in done if block]
    for _, _, note in done:
        print(note)
    data = b"WLK1" + struct.pack("<H", len(blocks)) + b"".join(blocks)
    out = args.out / "walk.bin.gz"
    packed = gzip.compress(data, 9, mtime=0)
    out.write_bytes(packed)
    print("%d areas, %.1f MB, %.1f MB packed, %d s" % (len(blocks), len(data) / 1e6, len(packed) / 1e6, time.time() - started))


if __name__ == "__main__":
    main()
