"""(2.99.0) Travel lines around walls: the way walked between two points of the travel history, along the walkable
ground of the server's navmesh (tested by tests/test_world_monitor_walk.py).

The travel log has a point every few seconds (more on older days), and a straight line between two of them can cut
through walls. The server's navmeshes/<Area>.nav (Detour, the meshes its monsters walk on) say where one can stand, so
where the straight line leaves that ground the line takes the shortest way round instead. It is a good guess at the way
taken, not a record of it: the points themselves are never changed, corners are only added between them when a trail
is sent to the page.

A mesh is read a tile at a time, only where someone walked (the big outdoor areas are over 10 MB). Without the mesh
(no server folder, an area with none) or without a way (a door, a warp, a lift) the line stays straight.

Coordinates: the mesh is Detour's (x, up, z) = game (x, -y, -z).
"""
import heapq
import math
import os
import re
import struct
import threading
import time

FASTEST = 20.0          # yalms a second: two points further apart than this (and SLACK) were not walked (a warp)
SLACK = 10.0
GAP_S = 90              # a longer time between two points (the add-on writes one a minute standing still): straight
SNAP = 6.0              # yalms: how far off the walkable ground a point may be and still be put on it
MOST_NODES = 4000       # polygons one search opens at most
BUDGET_S = 1.5          # seconds one trail request spends finding new ways; the rest stay straight until the next
CACHE_MOST = 100000     # ways remembered
MESHES = 8              # areas whose meshes are kept

_SET_MAGIC = 0x4D534554                 # "MSET"
_PORTAL = 0x8000                        # a polygon edge that goes on in the next tile
_SIDES = {0: (1, 0), 2: (0, 1), 4: (-1, 0), 6: (0, -1)}


class Poly:
    __slots__ = ("verts", "neis", "tile", "cx", "cy", "cz", "links")

    def __init__(self, verts, neis, tile):
        self.verts, self.neis, self.tile = verts, neis, tile
        n = len(verts)
        self.cx = sum(v[0] for v in verts) / n
        self.cy = sum(v[1] for v in verts) / n
        self.cz = sum(v[2] for v in verts) / n
        self.links = None               # [(edge, other Poly, end a, end b)] once asked for

    def inside(self, x, z, slack=0.01):
        v = self.verts
        sign = 0
        for i in range(len(v)):
            ax, _, az = v[i]
            bx, _, bz = v[(i + 1) % len(v)]
            cross = (bx - ax) * (z - az) - (bz - az) * (x - ax)
            if abs(cross) <= slack * (abs(bx - ax) + abs(bz - az)):
                continue
            if sign == 0:
                sign = 1 if cross > 0 else -1
            elif (cross > 0) != (sign > 0):
                return False
        return True

    def height(self, x, z):
        """The ground's height at (x, z) in this polygon (its triangles as a fan; else its middle height)."""
        a = self.verts[0]
        for i in range(1, len(self.verts) - 1):
            b, c = self.verts[i], self.verts[i + 1]
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-9:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            if u >= -0.01 and v >= -0.01 and u + v <= 1.01:
                return u * a[1] + v * b[1] + (1 - u - v) * c[1]
        return self.cy


def _lerp(a, b, f):
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)


class NavMesh:
    """A Detour navmesh set file as the server writes it. Tiles are read when first needed."""

    def __init__(self, data):
        magic, _version, count = struct.unpack_from("<iii", data, 0)
        if magic != _SET_MAGIC:
            raise ValueError("not a navmesh set")
        self.ox, _oy, self.oz, self.tw, self.th = struct.unpack_from("<5f", data, 12)
        self.data = data
        self.where = {}                 # (tx, tz) -> [offset of a tile's header]
        self.tiles = {}                 # (tx, tz) -> [Poly]
        self.climb = 1.0
        at = 40
        for _ in range(count):
            ref, size = struct.unpack_from("<Ii", data, at)
            at += 8
            if not ref or size <= 0:
                break
            tx, tz = struct.unpack_from("<ii", data, at + 8)
            self.climb = struct.unpack_from("<f", data, at + 68)[0]
            self.where.setdefault((tx, tz), []).append(at)
            at += size

    def tile(self, key):
        polys = self.tiles.get(key)
        if polys is None:
            polys = self.tiles[key] = []
            data = self.data
            for at in self.where.get(key, ()):
                head = struct.unpack_from("<15i", data, at)
                n_polys, n_verts = head[6], head[7]
                flat = struct.unpack_from("<%df" % (n_verts * 3), data, at + 100)
                p0 = at + 100 + n_verts * 12
                for i in range(n_polys):
                    o = p0 + i * 32
                    idx = struct.unpack_from("<6H", data, o + 4)
                    neis = struct.unpack_from("<6H", data, o + 16)
                    n = data[o + 30]
                    if data[o + 31] >> 6 != 0 or n < 3:     # (off-mesh links, degenerate polygons)
                        polys.append(None)
                        continue
                    verts = [(flat[j * 3], flat[j * 3 + 1], flat[j * 3 + 2]) for j in idx[:n]]
                    polys.append(Poly(verts, neis[:n], key))
                # (an edge's neighbour is named by its place in this tile's list)
                base = len(polys) - n_polys
                for p in polys[base:]:
                    if p is not None:
                        p.neis = tuple(v if v == 0 or v & _PORTAL else v + base for v in p.neis)
        return polys

    def links(self, poly):
        """Where one can go from a polygon: [(edge, other polygon, one end, other end of the way through)]."""
        if poly.links is None:
            out, own = [], self.tile(poly.tile)
            for i, nei in enumerate(poly.neis):
                a, b = poly.verts[i], poly.verts[(i + 1) % len(poly.verts)]
                if nei == 0:
                    continue
                if not nei & _PORTAL:
                    other = own[nei - 1] if nei - 1 < len(own) else None
                    if other is not None:
                        out.append((i, other, a, b))
                    continue
                out += self._across(poly, i, nei & 0xFF, a, b)
            poly.links = out
        return poly.links

    def _across(self, poly, edge, side, a, b):
        step = _SIDES.get(side)
        if step is None:
            return []
        fixed, along = (0, 2) if step[0] else (2, 0)
        span = b[along] - a[along]
        if abs(span) < 1e-4:
            return []
        out = []
        back = _PORTAL | ((side + 4) & 7)
        for other in self.tile((poly.tile[0] + step[0], poly.tile[1] + step[1])):
            if other is None:
                continue
            for j, nei in enumerate(other.neis):
                if nei != back:
                    continue
                c, d = other.verts[j], other.verts[(j + 1) % len(other.verts)]
                if abs(c[fixed] - a[fixed]) > 0.1 or abs(d[along] - c[along]) < 1e-4:
                    continue
                lo = max(min(a[along], b[along]), min(c[along], d[along]))
                hi = min(max(a[along], b[along]), max(c[along], d[along]))
                if hi - lo < 0.05:
                    continue
                mid = (lo + hi) / 2
                mine = _lerp(a, b, (mid - a[along]) / span)[1]
                theirs = _lerp(c, d, (mid - c[along]) / (d[along] - c[along]))[1]
                if abs(mine - theirs) > self.climb + 0.5:
                    continue
                out.append((edge, other, _lerp(a, b, (lo - a[along]) / span), _lerp(a, b, (hi - a[along]) / span)))
        return out

    def locate(self, x, y, z):
        """The polygon under a spot (mesh coordinates) and the spot on it: (Poly, (x, y, z)), or None."""
        tx, tz = int(math.floor((x - self.ox) / self.tw)), int(math.floor((z - self.oz) / self.th))
        best, best_off = None, None
        for p in self.tile((tx, tz)):
            if p is not None and p.inside(x, z):
                h = p.height(x, z)
                if best is None or abs(h - y) < best_off:
                    best, best_off = (p, (x, h, z)), abs(h - y)
        if best is not None and best_off <= SNAP:
            return best
        near, near_d = None, SNAP
        for dx in (0, -1, 1):
            for dz in (0, -1, 1):
                for p in self.tile((tx + dx, tz + dz)):
                    if p is None or math.hypot(p.cx - x, p.cz - z) > self.tw * 2:
                        continue
                    for i in range(len(p.verts)):
                        a, b = p.verts[i], p.verts[(i + 1) % len(p.verts)]
                        ex, ez = b[0] - a[0], b[2] - a[2]
                        f = max(0.0, min(1.0, ((x - a[0]) * ex + (z - a[2]) * ez) / ((ex * ex + ez * ez) or 1.0)))
                        q = _lerp(a, b, f)
                        d = math.hypot(q[0] - x, q[2] - z) + abs(q[1] - y) * 0.5
                        if d < near_d:
                            # (a little in from the edge, or the line from here starts on a wall)
                            near, near_d = (p, _lerp(q, (p.cx, p.cy, p.cz), 0.02)), d
        return near or best

    def straight(self, start, a, goal, b):
        """True when one can walk from a (in start) to b (in goal) in a straight line."""
        dx, dz = b[0] - a[0], b[2] - a[2]
        cur, seen = start, set()
        for _ in range(1000):
            if cur is goal:
                return True
            seen.add(cur)
            leave, edge = None, None
            v = cur.verts
            for i in range(len(v)):
                p, q = v[i], v[(i + 1) % len(v)]
                nx, nz = q[2] - p[2], p[0] - q[0]
                if nx * (cur.cx - p[0]) + nz * (cur.cz - p[2]) > 0:     # (the normal points out)
                    nx, nz = -nx, -nz
                toward = nx * dx + nz * dz
                if toward <= 1e-9:
                    continue
                t = (nx * (p[0] - a[0]) + nz * (p[2] - a[2])) / toward
                if leave is None or t < leave:
                    leave, edge = t, i
            if leave is None or leave > 1.0 + 1e-6:
                return cur.inside(b[0], b[2]) and abs(cur.height(b[0], b[2]) - b[1]) < 3.0
            x, z = a[0] + dx * leave, a[2] + dz * leave
            for i, other, c, d in self.links(cur):
                if i != edge or other in seen:
                    continue
                ex, ez = d[0] - c[0], d[2] - c[2]
                f = ((x - c[0]) * ex + (z - c[2]) * ez) / ((ex * ex + ez * ez) or 1.0)
                if -0.01 <= f <= 1.01:
                    cur = other
                    break
            else:
                return False
        return False

    def path(self, start, a, goal, b, most):
        """The ways through from start to goal, no longer than `most`: [(from polygon, one end, other end)], or None."""
        def far(p, q):
            return math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)

        cost, came, at = {start: 0.0}, {}, {start: a}
        todo, order, opened = [(far(a, b), 0, start)], 0, set()
        while todo and len(opened) < MOST_NODES:
            _, _, cur = heapq.heappop(todo)
            if cur is goal:
                steps = []
                while cur is not start:
                    prev, c, d = came[cur]
                    steps.append((prev, c, d))
                    cur = prev
                return steps[::-1]
            if cur in opened:
                continue
            opened.add(cur)
            for _edge, other, c, d in self.links(cur):
                if other in opened:
                    continue
                mid = _lerp(c, d, 0.5)
                g = cost[cur] + far(at[cur], mid)
                rest = far(mid, b)
                if other is goal:
                    g, rest = g + rest, 0.0
                if g + rest > most or g >= cost.get(other, math.inf):
                    continue
                cost[other], came[other], at[other] = g, (cur, c, d), mid
                order += 1
                heapq.heappush(todo, (g + rest, order, other))
        return None


def _area2(a, b, c):
    return (c[0] - a[0]) * (b[2] - a[2]) - (b[0] - a[0]) * (c[2] - a[2])


def _same(a, b):
    return abs(a[0] - b[0]) < 1e-4 and abs(a[2] - b[2]) < 1e-4


def funnel(a, b, steps):
    """The corners of the shortest line from a to b through a path's ways (the string pulled tight)."""
    portals = []
    for poly, c, d in steps:
        mx, mz = (c[0] + d[0]) / 2 - poly.cx, (c[2] + d[2]) / 2 - poly.cz       # the way out of the polygon
        portals.append((d, c) if mx * (d[2] - c[2]) - mz * (d[0] - c[0]) > 0 else (c, d))    # (left, right)
    portals.append((b, b))
    out = []
    apex = left = right = a
    apex_i = left_i = right_i = -1
    i = 0
    while i < len(portals) and len(out) < 200:
        new_left, new_right = portals[i]
        if _area2(apex, right, new_right) <= 0:
            if _same(apex, right) or _area2(apex, left, new_right) > 0:
                right, right_i = new_right, i
            else:                       # the right side crossed the left: turn at the left corner
                out.append(left)
                apex = right = left
                apex_i = right_i = left_i
                i = apex_i + 1
                continue
        if _area2(apex, left, new_left) >= 0:
            if _same(apex, left) or _area2(apex, right, new_left) < 0:
                left, left_i = new_left, i
            else:
                out.append(right)
                apex = left = right
                apex_i = left_i = right_i
                i = apex_i + 1
                continue
        i += 1
    # (a corner two ways through share comes out twice)
    return [p for n, p in enumerate(out) if not (_same(p, a) or _same(p, b) or (n and _same(p, out[n - 1])))]


def _squash(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


class Walker:
    """The ways between travel points, for the server in one folder (None: every line stays straight)."""

    def __init__(self, server_dir, budget=BUDGET_S):
        self.server, self.budget = server_dir, budget
        self.files = None               # zone -> navmesh file
        self.meshes = {}                # zone -> NavMesh or None, oldest used first
        self.cache = {}                 # (zone, a, b) -> [(x, y, z)] corners in game coordinates
        self.lock = threading.Lock()

    def _files(self):
        """{zone: its .nav file}: the area names of scripts/enum/zone.lua against the files in navmeshes/."""
        if self.files is None:
            self.files = {}
            folder = os.path.join(self.server or "", "navmeshes")
            try:
                navs = {_squash(f[:-4]): os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".nav")}
                enum = os.path.join(self.server, "scripts", "enum")
                for lua in ("zone.lua", "zone.codegen.lua"):    # (a server may generate the second one)
                    if not os.path.isfile(os.path.join(enum, lua)):
                        continue
                    with open(os.path.join(enum, lua), "r", encoding="utf-8", errors="replace") as f:
                        for name, zone in re.findall(r"^\s*(\w+)\s*=\s*(\d+)", f.read(), re.M):
                            path = navs.get(_squash(name)) or navs.get(zone)
                            if path:
                                self.files[int(zone)] = path
            except (OSError, TypeError):
                pass
        return self.files

    def _mesh(self, zone):
        if zone in self.meshes:
            mesh = self.meshes[zone] = self.meshes.pop(zone)
            return mesh
        mesh, path = None, self._files().get(zone)
        if path:
            try:
                with open(path, "rb") as f:
                    mesh = NavMesh(f.read())
            except (OSError, ValueError, struct.error):
                mesh = None
        self.meshes[zone] = mesh
        while len(self.meshes) > MESHES:
            del self.meshes[next(iter(self.meshes))]
        return mesh

    def _find(self, zone, a, b, most):
        mesh = self._mesh(zone)
        if mesh is None:
            return []
        try:
            start, goal = mesh.locate(a[0], -a[1], -a[2]), mesh.locate(b[0], -b[1], -b[2])
            if start is None or goal is None or mesh.straight(start[0], start[1], goal[0], goal[1]):
                return []
            steps = mesh.path(start[0], start[1], goal[0], goal[1], most)
            if steps is None:
                return []
            corners = funnel(start[1], goal[1], steps)
        except (IndexError, ValueError, struct.error):
            return []
        line = [start[1]] + corners + [goal[1]]
        length = sum(math.hypot(q[0] - p[0], q[2] - p[2]) for p, q in zip(line, line[1:]))
        if length > most or length - math.hypot(b[0] - a[0], b[2] - a[2]) < 0.5:
            return []                   # (too long to have been walked, or as good as straight)
        return [(p[0], -p[1], -p[2]) for p in corners]

    def way(self, zone, a, b, seconds, deadline=None):
        """The corners (game (x, y, z)) of the way from a to b walked in `seconds`, [] when the straight line does, or
        None when the deadline has passed and this way is not known yet."""
        flat = math.hypot(b[0] - a[0], b[2] - a[2])
        most = max(seconds, 1) * FASTEST + SLACK
        if seconds > GAP_S or flat > most or flat < 2:
            return []
        key = (zone,) + tuple(a) + tuple(b)
        found = self.cache.get(key)
        if found is None:
            if deadline is not None and time.monotonic() > deadline:
                return None
            # (searched as far as a slow walk goes, so the answer holds for any time between these two spots)
            found = self._find(zone, a, b, GAP_S * FASTEST)
            if len(self.cache) >= CACHE_MOST:
                self.cache.clear()
            self.cache[key] = found
        line = [a] + found + [b]
        if found and sum(math.hypot(q[0] - p[0], q[2] - p[2]) for p, q in zip(line, line[1:])) > most:
            return []
        return found

    def trail(self, segs, spot):
        """Adds the corners to a trail's segments. segs: [[[t, zone, x, z, map, px, py, y], ...]] (Store.trail with
        heights); gives them without y, the corners in between as points of their own, timed along the way. spot(zone,
        map, x, z) -> (px, py) on that floor's picture, or (None, None). The newest walks are done first."""
        with self.lock:
            deadline = time.monotonic() + self.budget
            out = [None] * len(segs)
            for n in range(len(segs) - 1, -1, -1):
                seg = segs[n]
                made = [seg[-1][:7]] if seg else []
                for i in range(len(seg) - 2, -1, -1):
                    made += self._between(seg, i, spot, deadline)[::-1]
                    made.append(seg[i][:7])
                out[n] = made[::-1]
        return out

    def _between(self, seg, i, spot, deadline):
        a, b = seg[i], seg[i + 1]
        zone = a[1]
        if b[1] != zone:
            return []
        c = seg[i + 2] if i + 2 < len(seg) else None
        if c is not None and c[1] != zone and abs(b[2] - c[2]) <= 2 and abs(b[3] - c[3]) <= 2:
            return []       # (b was written mid zone change: the page drops it, live.js dropZoningPoints)
        pa, pb = (a[2], a[7], a[3]), (b[2], b[7], b[3])
        corners = self.way(zone, pa, pb, b[0] - a[0], deadline)
        if not corners:
            return []
        line = [pa] + corners + [pb]
        done, total = 0.0, sum(math.hypot(q[0] - p[0], q[2] - p[2]) for p, q in zip(line, line[1:]))
        out = []
        for p, q in zip(line, line[1:-1]):
            done += math.hypot(q[0] - p[0], q[2] - p[2])
            f = done / total if total else 0.0
            floor = a[4] if f < 0.5 else b[4]
            px, py = spot(zone, floor, q[0], q[2]) if floor is not None else (None, None)
            out.append([round(a[0] + (b[0] - a[0]) * f, 2), zone, round(q[0], 1), round(q[2], 1),
                        floor if px is not None else None, px, py])
        return out
