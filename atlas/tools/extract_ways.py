"""The ways between the maps of one area: the slopes, stairs, lifts, drops and gates where the game changes from
"Map 1" to "Map 2" of a dungeon.

Every piece of ground in an area's collision mesh carries the number of the map the game shows on it, and the area's
navigation mesh says which pieces of ground can be walked from one to the next. Where a walk goes from one number to
another is a way between two maps, and so is a door or a step the navigation mesh stops at. Lifts, doors and the gates inside an area are in the server's data
(data/zones/<zone>/npcs.yaml "elevator", zone.yaml "zonelines" that lead back into the same area).

Writes public/game/ways.json:
    {zone: [[kind, [map, px, py, grid], [map, px, py, grid]], ...]}
        kind: "walk", "lift" and "gate" go both ways; "drop" (a jump down) and "gate1" only from the first to the second.

    python tools/extract_ways.py [--server <server folder>] [--meshes <server folder>] [--zone <id> ...] [--out <folder>] [--jobs 6]

--meshes: where ximeshes/ and navmeshes/ are, when the server folder has none. Needs PyYAML and the FFXI client (the
kit's config.json ffxi_client_dir): a crossing where neither map has anything drawn is on a roof or a hilltop.
"""
import argparse
import collections
import functools
import json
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
import make_nm_floors as mf  # noqa: E402
import world_monitor_maps as wm  # noqa: E402

UNSURE = {164: {(1, 2), (1, 4), (2, 4)}}  # the mesh of Garlaige Citadel [S] numbers these maps' ground at random
INK = (2, 8, 25)    # how much both maps must have drawn at a crossing: where somebody stands on that ground, elsewhere, and out of doors
SMALL = 40          # square yalms: a piece of ground smaller than this with a number of its own is no map change
NEAR = 14           # yalms: crossings between the same two maps this near each other are one way
MANY = 9            # more ways than this between two maps of a dungeon: only those where somebody stands count
FAR = 40            # yalms: the same as NEAR out of doors, where two maps share a long border
STEP = 1.5          # yalms of height two tiles' edges may differ by and still join
DROP = 2            # yalms: a link this much lower at its end is a jump down
APART = 40          # yalms: a jump down nearer than this to a walk between the same maps is not worth a mark
LEDGE = 60          # square yalms: ground of its own smaller than this is a ledge or a table top, not a place to go to
SPOT = re.compile(r"\[ *(-?\d+\.\d+), *(-?\d+\.\d+), *(-?\d+\.\d+)")
GAP = (1.2, 3)      # yalms across and in height: ground this near is one step away, though the navigation mesh stops
DOOR = (9, 3)       # the same with a door between the two
PAIR = 25           # yalms: a gate that comes out this near another one's start is the same gate


class Ground(mf.Mesh):
    """The mesh, quicker for many questions: each grid cell keeps only the triangles that reach into it."""

    def __init__(self, data):
        super().__init__(data)
        self.kept = {}

    def around(self, cx, cz):
        if (cx, cz) not in self.kept:
            x0, z0 = (cx - self.wide // 2) * mf.CELL - 0.01, (cz - self.high // 2) * mf.CELL - 0.01
            x1, z1 = x0 + mf.CELL + 0.02, z0 + mf.CELL + 0.02
            rows = self.kept[(cx, cz)] = []
            for entry in sorted({e for dz in (-1, 0, 1) for dx in (-1, 0, 1) for e in self.cell(cx + dx, cz + dz)}):
                floor, sides = self.piece(*entry)
                for a, b, c in sides:
                    if (max(a[0], b[0], c[0]) < x0 or min(a[0], b[0], c[0]) > x1
                            or max(a[2], b[2], c[2]) < z0 or min(a[2], b[2], c[2]) > z1):
                        continue
                    area = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
                    if abs(area) >= 1e-9:
                        rows.append((floor, a, b, c, area))
        return self.kept[(cx, cz)]

    def floor(self, x, y, z):
        best, found = None, 0
        for floor, a, b, c, area in self.around(math.floor(x / mf.CELL) + self.wide // 2, math.floor(z / mf.CELL) + self.high // 2):
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / area
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / area
            if u < -1e-4 or v < -1e-4 or u + v > 1.0001:
                continue
            ground = u * a[1] + v * b[1] + (1 - u - v) * c[1]
            if ground >= y - 0.01 and (best is None or ground < best):
                best, found = ground, floor
        return found


def read_nav(data):
    """(polygons [[(x, y, z), ...] or None], links [(a, b, edge)], jumps [(from, to)]) of a Detour navmesh, in game
    coordinates."""
    tiles, = struct.unpack_from("<i", data, 8)
    at, polys, links, outer, jumps = 40, [], [], [], []
    for _ in range(tiles):
        ref, size = struct.unpack_from("<Ii", data, at)
        at += 8
        if not ref or not size:
            break
        head = struct.unpack_from("<15i", data, at)
        n_poly, n_vert, n_link, n_mesh, n_dvert, n_tri, n_bv, n_jump = head[6:14]
        verts = [(x, -y, -z) for x, y, z in struct.iter_unpack("<3f", data[at + 100:at + 100 + n_vert * 12])]
        first, base = at + 100 + n_vert * 12, len(polys)
        for i in range(n_poly):
            o = first + i * 32
            idx, beside = struct.unpack_from("<6H", data, o + 4), struct.unpack_from("<6H", data, o + 16)
            count, kind = data[o + 30], data[o + 31] >> 6
            if kind or count < 3:
                polys.append(None)
                continue
            polys.append([verts[k] for k in idx[:count]])
            for k in range(count):
                edge = (verts[idx[k]], verts[idx[(k + 1) % count]])
                if beside[k] & 0x8000:
                    outer.append((base + i, beside[k] & 7, edge))
                elif beside[k] and beside[k] - 1 > i:
                    links.append((base + i, base + beside[k] - 1, edge))
        o = first + n_poly * 32 + n_link * 12 + n_mesh * 12 + n_dvert * 12 + n_tri * 4 + n_bv * 16
        for i in range(n_jump):
            p = struct.unpack_from("<6f", data, o + i * 36)
            jumps.append(((p[0], -p[1], -p[2]), (p[3], -p[4], -p[5])))
        at += size
    links = [e for e in links if polys[e[0]] and polys[e[1]]]
    return polys, links + join_tiles(outer), jumps


def join_tiles(outer):
    """The links across the tiles' borders: outer edges on the same border line that overlap at about one height."""
    lines, links = collections.defaultdict(lambda: ([], [])), []
    for poly, side, edge in outer:
        axis = 0 if side in (0, 4) else 2
        for key in {round(edge[0][axis] + d, 1) for d in (0, 0.05)}:
            lines[(axis, key)][side in (4, 6)].append((poly, edge))
    seen = set()
    for (axis, _), (ones, others) in lines.items():
        o = 2 - axis

        def high(e, t):
            return e[0][1] + (e[1][1] - e[0][1]) * ((t - e[0][o]) / ((e[1][o] - e[0][o]) or 1))

        for p, e in ones:
            lo, hi = sorted((e[0][o], e[1][o]))
            for q, f in others:
                l2, h2 = sorted((f[0][o], f[1][o]))
                a, b = max(lo, l2), min(hi, h2)
                if b - a < 0.3 or (p, q) in seen or abs(high(e, (a + b) / 2) - high(f, (a + b) / 2)) > STEP:
                    continue
                seen.add((p, q))
                ends = []
                for t in (a, b):
                    spot = [0, high(e, t), 0]
                    spot[axis], spot[o] = e[0][axis], t
                    ends.append(tuple(spot))
                links.append((p, q, tuple(ends)))
    return links


def area_of(poly):
    return abs(sum(a[0] * b[2] - b[0] * a[2] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def middle(points):
    return tuple(sum(p[k] for p in points) / len(points) for k in range(3))


def settle(floors, areas, links):
    """The map of every polygon: those the mesh does not tell take their neighbours', and so does a patch too small to
    be a change of map. floors: [map or None]."""
    beside = collections.defaultdict(list)
    for a, b, _ in links:
        beside[a].append(b)
        beside[b].append(a)

    def spread(floors):
        floors, todo = list(floors), collections.deque(i for i, f in enumerate(floors) if f is not None)
        while todo:
            i = todo.popleft()
            for j in beside[i]:
                if floors[j] is None:
                    floors[j] = floors[i]
                    todo.append(j)
        return floors

    floors = spread(floors)
    seen, small = set(), []
    for i, f in enumerate(floors):
        if i in seen or f is None:
            continue
        patch, todo = [i], [i]
        seen.add(i)
        while todo:
            for j in beside[todo.pop()]:
                if j not in seen and floors[j] == f:
                    seen.add(j)
                    patch.append(j)
                    todo.append(j)
        if sum(areas[k] for k in patch) < SMALL:
            small.extend(patch)
    kept = list(floors)
    for i in small:
        kept[i] = None
    return [k if k is not None else f for k, f in zip(spread(kept), floors)]


def crossing(a, edge, b, fa, fb, floor):
    """Where the walk from the middle of one polygon over their shared edge to the middle of the next changes maps."""
    mid = middle(edge)
    path = []
    for p, q in ((a, mid), (mid, b)):
        n = max(1, int(math.dist(p, q)))
        path += [tuple(p[k] + (q[k] - p[k]) * i / n for k in range(3)) for i in range(n)]
    path.append(b)
    told = [floor(p) for p in path]
    for i in range(len(path) - 1):
        if told[i] == fa and told[i + 1] == fb:
            return middle(path[i:i + 2])
    return mid


def gather(spots, near, ink):
    """One spot for each group of spots that hang together: the one nearest the group's middle, or the one with the
    most drawn round it where that has much more (the road, not the hill beside it)."""
    left, out = list(spots), []
    while left:
        group = [left.pop()]
        for p in group:
            beside = [q for q in left if math.dist(p, q) < near]
            left = [q for q in left if q not in beside]
            group += beside
        mid = middle(group)
        here = min(group, key=lambda p: (math.dist(p, mid), p))
        best = max(group, key=lambda p: (ink(p), p))
        out.append(best if ink(best) > 2 * ink(here) + 5 else here)
    return out


def grounds(polys, links):
    """The piece of joined ground every polygon belongs to, as a number."""
    group = list(range(len(polys)))

    def head(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for a, b, _ in links:
        group[head(a)] = head(b)
    return [head(i) for i in range(len(polys))]


def used(polys, ground, places):
    """The pieces of ground somebody stands on: a hilltop or a roof nobody gets to has no NPC, monster or exit."""
    cells = collections.defaultdict(list)
    for i, poly in enumerate(polys):
        if poly:
            xs, zs = [p[0] for p in poly], [p[2] for p in poly]
            for cx in range(int(min(xs) // 8), int(max(xs) // 8) + 1):
                for cz in range(int(min(zs) // 8), int(max(zs) // 8) + 1):
                    cells[(cx, cz)].append(i)
    out = set()
    for x, y, z in places:
        for i in cells.get((int(x // 8), int(z // 8)), ()):
            poly = polys[i]
            if ground[i] in out or min(abs(p[1] - y) for p in poly) > 3:
                continue
            turns = [(b[0] - a[0]) * (z - a[2]) - (b[2] - a[2]) * (x - a[0]) for a, b in zip(poly, poly[1:] + poly[:1])]
            if min(turns) >= 0 or max(turns) <= 0:
                out.add(ground[i])
    return out


def steps(polys, areas, floors, links, doors):
    """[(map, place, map, place)]: ground of two maps that no link joins, a small step or a closed door apart."""
    ground = grounds(polys, links)
    wide = collections.Counter()
    for i, poly in enumerate(polys):
        if poly:
            wide[ground[i]] += areas[i]
    edges = []  # (place, map, group) along the edges of all ground that is more than a ledge
    for i, poly in enumerate(polys):
        if not poly or floors[i] is None or wide[ground[i]] < LEDGE:
            continue
        for a, b in zip(poly, poly[1:] + poly[:1]):
            n = max(1, int(math.dist(a, b)))
            edges += [(tuple(a[t] + (b[t] - a[t]) * k / n for t in range(3)), floors[i], ground[i]) for k in range(n)]
    found = {}

    def look(points, others, reach, door):
        cells = collections.defaultdict(list)
        for e in others:
            cells[(e[0][0] // reach[0], e[0][2] // reach[0])].append(e)
        for p, f, i in points:
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for q, g, j in cells.get((p[0] // reach[0] + dx, p[2] // reach[0] + dz), ()):
                        if f >= g or i == j or abs(p[1] - q[1]) > reach[1]:
                            continue
                        far = math.dist((p[0], p[2]), (q[0], q[2]))
                        if far > reach[0] or (door and not side(p, door, q)):
                            continue
                        key = (i, j, f, g)
                        if key not in found or far < found[key][0]:
                            found[key] = (far, f, p, g, q)

    look(edges, edges, GAP, None)
    for door in doors:
        near = [e for e in edges if math.dist(e[0], door) < DOOR[0]]
        if len({f for _, f, _ in near}) > 1:
            look(near, near, DOOR, door)
    return [row[1:] for row in found.values()]


def side(p, door, q):
    """Is the door between the two?"""
    return (p[0] - door[0]) * (q[0] - door[0]) + (p[2] - door[2]) * (q[2] - door[2]) < 0


def blocked(mesh, p, q):
    """Does a wall stand between p and q? Looked for a yalm above p, straight across to over q."""
    a, b = (p[0], p[1] - 1, p[2]), (q[0], p[1] - 1, q[2])
    way = [b[k] - a[k] for k in range(3)]
    cells = {(math.floor((a[0] + way[0] * t / 8) / mf.CELL) + mesh.wide // 2 + i, math.floor((a[2] + way[2] * t / 8) / mf.CELL) + mesh.high // 2 + j)
             for t in range(9) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    for entry in {e for c in cells for e in mesh.cell(*c)}:
        for v0, v1, v2 in mesh.piece(*entry)[1]:
            e1, e2 = [v1[k] - v0[k] for k in range(3)], [v2[k] - v0[k] for k in range(3)]
            h = (way[1] * e2[2] - way[2] * e2[1], way[2] * e2[0] - way[0] * e2[2], way[0] * e2[1] - way[1] * e2[0])
            det = sum(e1[k] * h[k] for k in range(3))
            if abs(det) < 1e-9:
                continue
            s = [a[k] - v0[k] for k in range(3)]
            u = sum(s[k] * h[k] for k in range(3)) / det
            c = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
            v = sum(way[k] * c[k] for k in range(3)) / det
            t = sum(e2[k] * c[k] for k in range(3)) / det
            if u >= 0 and v >= 0 and u + v <= 1 and 0 <= t <= 1:
                return True
    return False


def server_ways(server, folder):
    """([(low door, high door)] of the lifts, [(from, to)] of the gates back into the area, [place] of the doors, [place]
    of everybody and every exit) of the server's data."""
    import yaml
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    lifts, gates, shut, places = [], [], [], []
    zone = server / "data" / "zones" / folder
    for name in ("npcs.yaml", "mobs.yaml"):
        if (zone / name).exists():
            places += [tuple(map(float, p)) for p in SPOT.findall((zone / name).read_text(encoding="utf-8"))]
    if (zone / "npcs.yaml").exists():
        text = (zone / "npcs.yaml").read_text(encoding="utf-8")
        if re.search(r"script: '?_|elevator:", text):
            npcs = [n for n in (yaml.load(text, loader).get("npcs") or {}).values() if n]
            shut = [tuple(n["at"][:3]) for n in npcs if str(n.get("script", "")).startswith("_") and n.get("at")]
            doors = {n.get("script"): n.get("at") for n in npcs}
            for n in npcs:
                e = n.get("elevator")
                ends = [doors.get(e.get(k)) for k in ("lower_door", "upper_door")] if e else [None]
                if all(ends):
                    lifts.append(tuple((n["at"][0], end[1], n["at"][2]) for end in ends))
    if (zone / "zone.yaml").exists():
        lines = (yaml.load((zone / "zone.yaml").read_text(encoding="utf-8"), loader) or {}).get("zonelines") or {}
        for line in lines.values() if isinstance(lines, dict) else lines:
            if line and line.get("from"):
                places.append((line["from"][0], line["from"][1] + 2, line["from"][2]))
            if line and line.get("to") == folder and line.get("from") and line.get("at"):
                gates.append((tuple(line["from"][:3]), tuple(line["at"][:3])))
    return lifts, gates, shut, places


def zone_folders(server):
    """{zone id: the name of its folder in data/zones}, by the areas' names without their punctuation."""
    def plain(name):
        return re.sub(r"[^a-z0-9]", "", name.lower())

    folders = {plain(p.name): p.name for p in (server / "data" / "zones").iterdir() if p.is_dir()}
    text = (server / "sql" / "zone_settings.sql").read_text(encoding="utf-8", errors="ignore")
    names = re.findall(r"VALUES \((\d+),'[^']*',\d+,'((?:[^'\\]|\\.)*)'", text)
    return {int(z): folders[plain(n)] for z, n in names if plain(n) in folders}


def client_maps():
    """The World monitor's map reader, over the kit's client."""
    cfg = json.loads((Path(xp.KIT_DEFAULT) / "config.json").read_text(encoding="utf-8-sig"))
    return wm.Maps(cfg.get("ffxi_client_dir") or "", cache_dir=str(xp.CACHE), overlays=wm.pivot_overlays(cfg.get("ashita_dir") or ""))


def make_zone(args):
    """(zone, its rows, a line of what was found)"""
    zone, server, mesh_file, nav_file, folder = args
    maps = {m["map"]: m for m in wm.load_table()[zone]}
    pictures = client_maps()
    about = Path(server) / "data" / "zones" / (folder or "-") / "zone.yaml"
    indoors = not about.exists() or bool(re.search(r"^type: *\[[^]]*(dungeon|instanced|dynamis|battlefield)", about.read_text(encoding="utf-8"), re.M))
    pieces = wm.load_pieces()
    mesh = Ground(zlib.decompress(Path(mesh_file).read_bytes()))

    def floor(p):
        f = mesh.floor(p[0], p[1] - 2, p[2])
        f = pieces.get((zone, f), f)
        return f if f in maps else None

    @functools.lru_cache(None)
    def ink(f, p):
        """How much map f has drawn at a place."""
        return max(0, dict(pictures.scores(zone, [(p[0], p[2])])).get(f, 0))

    def spot(f, p):
        px, py = wm.to_pixel(maps[f], p[0], p[2])
        return [f, round(px, 1), round(py, 1), wm.grid(px, py)] if 0 <= px < 512 and 0 <= py < 512 else None

    def floor_near(p):
        """The map most ground round a lift's door belongs to."""
        told = collections.Counter(floor((p[0] + dx, p[1], p[2] + dz)) for dx in (-5, -3, 0, 3, 5) for dz in (-5, -3, 0, 3, 5))
        told.pop(None, None)
        return told.most_common(1)[0][0] if told else None

    lifts, gates, doors, places = server_ways(Path(server), folder) if folder else ([], [], [], [])
    found = []  # (kind, map, place, map, place)

    def add(kind, a, p, b, q, near):
        """Unless one between the same two maps is as near as that."""
        if tuple(sorted((a, b))) in UNSURE.get(zone, ()):
            return
        if not any({a, b} == {c, d} and min(math.dist(p, x), math.dist(p, y)) < near for _, c, x, d, y in found):
            found.append((kind, a, p, b, q))

    if nav_file:
        polys, links, jumps = read_nav(Path(nav_file).read_bytes())
        mids = [p and middle(p) for p in polys]
        areas = [area_of(p) if p else 0 for p in polys]
        floors = settle([floor(p) if p else None for p in mids], areas, links)
        ground = grounds(polys, links)
        trod = used(polys, ground, places) or set(ground)
        size = collections.Counter()
        for i, a in enumerate(areas):
            size[ground[i]] += a
        polys = [p if ground[i] in trod or size[ground[i]] >= SMALL else None for i, p in enumerate(polys)]
        links = [e for e in links if polys[e[0]]]
        at = collections.defaultdict(list)
        for a, b, edge in links:
            if floors[a] != floors[b] and None not in (floors[a], floors[b]):
                if floors[a] > floors[b]:
                    a, b = b, a
                at[(floors[a], floors[b])].append((crossing(mids[a], edge, mids[b], floors[a], floors[b], floor), ground[a] in trod))
        for (a, b), spots in sorted(at.items()):
            known = dict(spots)
            if (a, b) in UNSURE.get(zone, ()):
                continue

            def both(p):
                return ink(a, p) + ink(b, p)
            every = gather(known, NEAR if indoors else FAR, both)
            ends = [p for p in every if both(p) >= INK[2 if not indoors else 0 if known[p] else 1]]
            if not ends and not indoors:
                ends = [p for p in every if p == max(every, key=both) and both(p) >= INK[1]]
            if len(ends) > MANY:
                ends = [p for p in ends if known[p]]
            found += [("walk", a, p, b, p) for p in sorted(ends)]
        for a, p, b, q in sorted(steps(polys, areas, floors, links, doors)):
            add("walk", a, p, b, q, NEAR)
        falls = collections.defaultdict(list)
        for p, q in jumps:
            a, b = floor(p), floor(q)
            if a == b or None in (a, b):
                continue
            if p[1] > q[1]:  # heights grow downwards: always from the high side
                p, q, a, b = q, p, b, a
            if q[1] - p[1] >= DROP:
                falls[(a, b)].append((p, q))
            elif not blocked(mesh, p, q) and ink(a, p) + ink(b, q) >= INK[1 if indoors else 2]:
                add("walk", *((a, p, b, q) if a < b else (b, q, a, p)), NEAR)
        for (a, b), ends in sorted(falls.items()):
            ends = dict(ends)
            for p in sorted(gather(ends, NEAR, lambda p: 0)):
                if not blocked(mesh, p, ends[p]) and ink(a, p) + ink(b, ends[p]) >= INK[1 if indoors else 2]:
                    add("drop", a, p, b, ends[p], APART)
    for low, high in lifts:
        a, b = floor_near(low), floor_near(high)
        if a != b and None not in (a, b):
            found.append(("lift", a, low, b, high))
    done = set()
    for i, (p, q) in enumerate(gates):
        a, b = floor(p), floor(q)
        if i in done or a == b or None in (a, b):
            continue
        back = next((j for j, (r, s) in enumerate(gates) if j != i and j not in done and math.dist(r, q) < PAIR
                     and math.dist(s, p) < PAIR), None)
        done.add(back)
        found.append(("gate1" if back is None else "gate", a, p, b, q if back is None else gates[back][0]))
    rows = []
    for kind, a, p, b, q in found:
        one, two = spot(a, p), spot(b, q)
        if one and two:
            rows.append([kind, one, two])
    counts = collections.Counter((r[0], r[1][0], r[2][0]) for r in rows)
    joined = {f for r in rows for f in (r[1][0], r[2][0])}
    note = "%s %s: %s%s" % (zone, folder, ", ".join("%s %s-%s x%d" % (*k, n) for k, n in sorted(counts.items())) or "none",
                            "  (no way found: %s)" % sorted(set(maps) - joined) if set(maps) - joined else "")
    return zone, rows, note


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
    meshes, folders = mf.mesh_files(str(meshes_at)), zone_folders(args.server)
    jobs = []
    for zone, maps in sorted(wm.load_table().items()):
        if zone < 0 or len(maps) < 2 or zone not in meshes or (args.zone and zone not in args.zone):
            continue
        mesh = meshes[zone]
        nav = meshes_at / "navmeshes" / (Path(mesh).stem + ".nav")
        jobs.append((zone, str(args.server), mesh, str(nav) if nav.exists() else None, folders.get(zone)))
    out_file = args.out / "ways.json"
    ways = json.loads(out_file.read_text(encoding="utf-8")) if args.zone and out_file.exists() else {}
    jobs.sort(key=lambda j: -Path(j[3] or j[2]).stat().st_size)  # the big areas first, so none is left waited for
    with ProcessPoolExecutor(args.jobs) as pool:
        for zone, rows, note in sorted(pool.map(make_zone, jobs)):
            print(note, flush=True)
            ways.pop(str(zone), None)
            if rows:
                ways[str(zone)] = rows
    ways = dict(sorted(ways.items(), key=lambda kv: int(kv[0])))
    out_file.write_text(json.dumps(ways, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print("%d ways in %d areas, %d s" % (sum(map(len, ways.values())), len(ways), time.time() - started))


if __name__ == "__main__":
    main()
