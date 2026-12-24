"""Makes world_monitor/nm_floors.json: the map (floor) each NM spawn of nm_data.json is on, in the areas with several maps.

    python tools/make_nm_floors.py <server folder>

The areas' collision meshes (<server folder>/ximeshes) hold a floor number for every piece of ground, the one the game
itself picks its map by. Run it after nm_data.json was made. A spawn the meshes cannot tell is listed as 0: the program
then goes by the map pictures. Python standard library only.
"""
import collections
import json
import math
import os
import re
import struct
import sys
import zlib

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT_DIR)
import world_monitor_maps as wm  # noqa: E402

NM_DATA = os.path.join(ROOT_DIR, "world_monitor", "nm_data.json")
OUT = os.path.join(ROOT_DIR, "world_monitor", "nm_floors.json")
CELL = 4            # yalms: the mesh's grid
ABOVE = 2           # yalms above a spawn's height the ground under it is looked for from


class Mesh:
    """An area's collision mesh: which floor the ground under a position belongs to. data: the unpacked file. Heights
    grow downwards, as in the game."""

    def __init__(self, data):
        self.data = data
        self.wide, self.high = struct.unpack_from("<HH", data, 0)
        self.pieces = {}

    def piece(self, block, place):
        """(floor, [triangle]) of one block of ground where it stands in the area."""
        if (block, place) not in self.pieces:
            flags, = struct.unpack_from("<I", self.data, place)
            r = struct.unpack_from("<12f", self.data, place + 4)
            points, sides = struct.unpack_from("<HH", self.data, block)
            v = struct.unpack_from("<%df" % (points * 3), self.data, block + 8)
            i = struct.unpack_from("<%dH" % (sides * 3), self.data, (block + 8 + points * 12 + 3) & ~3)
            at = [tuple(r[k] * a + r[3 + k] * b + r[6 + k] * c + r[9 + k] for k in range(3))
                  for a, b, c in zip(v[::3], v[1::3], v[2::3])]
            floor = (flags >> 26 & 3) << 3 | (flags >> 3 & 7)
            self.pieces[(block, place)] = floor, [(at[i[k]], at[i[k + 1]], at[i[k + 2]]) for k in range(0, len(i), 3)]
        return self.pieces[(block, place)]

    def cell(self, cx, cz):
        if not (0 <= cx < self.wide and 0 <= cz < self.high):
            return
        at, = struct.unpack_from("<I", self.data, 20 + (cz * self.wide + cx) * 4)
        if at:
            count, = struct.unpack_from("<H", self.data, at + 4)
            for k in range(count):
                yield struct.unpack_from("<II", self.data, at + 6 + k * 8)

    def floor(self, x, y, z):
        """The floor of the nearest ground under (x, y, z), 0 when there is none."""
        cx, cz = math.floor(x / CELL) + self.wide // 2, math.floor(z / CELL) + self.high // 2
        near = {e for dz in (-1, 0, 1) for dx in (-1, 0, 1) for e in self.cell(cx + dx, cz + dz)}
        best, found = None, 0
        for entry in sorted(near):
            floor, sides = self.piece(*entry)
            for a, b, c in sides:
                area = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
                if abs(area) < 1e-9:
                    continue
                u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / area
                v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / area
                if u < -1e-4 or v < -1e-4 or u + v > 1.0001:
                    continue
                ground = u * a[1] + v * b[1] + (1 - u - v) * c[1]
                if ground >= y - 0.01 and (best is None or ground < best):
                    best, found = ground, floor
        return found


def spawn_floor(mesh, spawn):
    """The floor most of a spawn's points stand on (its middle counts three times), 0 when the mesh has none."""
    pts = [tuple(p) for p in spawn.get("area") or [spawn["at"]]]
    middle = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    floors = collections.Counter(mesh.floor(x, spawn["y"] - ABOVE, z) for x, z in pts + [middle] * 3)
    floors.pop(0, None)
    return min(floors, key=lambda f: (-floors[f], f)) if floors else 0


def mesh_files(server):
    """{zone id: its mesh file}, by the areas' names without their punctuation."""
    def plain(name):
        return re.sub(r"[^a-z0-9]", "", name.lower())

    folder = os.path.join(server, "ximeshes")
    files = {plain(f[:-7]): os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".ximesh")}
    with open(os.path.join(server, "sql", "zone_settings.sql"), encoding="utf-8", errors="ignore") as f:
        names = re.findall(r"VALUES \((\d+),'[^']*',\d+,'((?:[^'\\]|\\.)*)'", f.read())
    return {int(z): files[plain(name)] for z, name in names if plain(name) in files}


def make(server, nms):
    """{"<zone>": {"<spawn id>": map}} for the areas with several maps."""
    maps, pieces, files = wm.load_table(), wm.load_pieces(), mesh_files(server)
    spawns = collections.defaultdict(dict)
    for nm in nms:
        if len(maps.get(nm["zone"]) or []) > 1:
            for sp in nm.get("spawn") or []:
                spawns[nm["zone"]].setdefault(sp["id"], sp)
    out = {}
    for zone in sorted(spawns):
        mesh = None
        if zone in files:
            with open(files[zone], "rb") as f:
                mesh = Mesh(zlib.decompress(f.read()))
        known = {m["map"] for m in maps[zone]}
        row = out[str(zone)] = {}
        for ident, sp in sorted(spawns[zone].items()):
            floor = spawn_floor(mesh, sp) if mesh is not None and sp.get("y") is not None else 0
            floor = pieces.get((zone, floor), floor)
            row[str(ident)] = floor if floor in known else 0
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    with open(NM_DATA, encoding="utf-8") as f:
        zones = make(argv[1], json.load(f)["nms"])
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write('{"note": "Made by tools/make_nm_floors.py from the areas\' collision meshes. Do not edit.",\n "zones": {\n')
        f.write(",\n".join('  "%s": %s' % (z, json.dumps(row, separators=(",", ":"))) for z, row in zones.items()))
        f.write("\n }}\n")
    every = [floor for row in zones.values() for floor in row.values()]
    print("%d spawns in %d areas, %d not known" % (len(every), len(zones), every.count(0)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
