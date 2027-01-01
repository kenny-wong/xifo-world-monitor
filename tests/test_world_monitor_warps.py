"""The atlas's teleporters (atlas/tools/extract_warps.py): reading where an event moves you from the game's event files, a
porter that lands at random, leaving out what the map has already, and the rows for the routes. No server, client or lupa needed.

Run: python tests/test_world_monitor_warps.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "atlas", "tools"))
import extract_warps as ew  # noqa: E402

passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL:", name)


# an event file with one block: event 3 moves you, event 4 does not
code = bytes([0x20, 0x01, 0x47, 0x00]) + struct.pack("<4H", 0x8000, 0x8001, 0x8002, 0x8003) + bytes([0x47, 0x01, 0x00, 0x21, 0x00])
block = (struct.pack("<II", ew.SELF, 2) + struct.pack("<2H", 0, len(code) - 2) + struct.pack("<2H", 3, 4)
         + struct.pack("<I4i", 4, -491411, -42058, -96029, 2560) + struct.pack("<I", len(code)) + code)
check("where an event moves you: x, height, z",
      ew.event_moves(struct.pack("<II", 1, len(block)) + block) == {(ew.SELF, 3): [(-491.411, -96.029, -42.058)]})
here = [2, 1.0, 1.0, "A-1"]
check("a random room: one way, its end left open",
      ew.one_each([[9, here, "warp", [3, 5, 5, "A-1"]], [9, here, "warp", [3, 80, 80, "C-3"]], [9, here, "warp", [4, 8, 8, "A-1"]]])
      == [[9, here, "warp", [3]], [9, here, "warp", [4, 8, 8, "A-1"]]])
check("an area without a map: no place there", ew.one_each([[5, here, "warp", None]]) == [[5, here, "warp", None]])
exits = [[5, 2, 10.0, 1.0, "A-1", "walk"]]
check("an exit the map has already", ew.is_known(9, [5, here, "walk1", None], exits, []))
check("not on another map, or to another area",
      not ew.is_known(9, [5, [3, 1.0, 1.0, "A-1"], "walk1", None], exits, []) and not ew.is_known(9, [6, here, "walk1", None], exits, []))
ways = [["walk", [4, 50, 50, "B-2"], [2, 3.0, 3.0, "A-1"]]]
check("a way the map has already, from either end", ew.is_known(9, [9, here, "warp", [4]], [], ways))
check("a way to another map is none", not ew.is_known(9, [9, here, "warp", [5]], [], ways))

# ----- the rows for the routes -----
class Ground:
    """Places less than 100 yalms apart are one room."""
    def joined(self, zone, a, b):
        return abs(a[0] - b[0]) < 100


def rides(zone, found, gates=()):
    return ew.rides_of(zone, found, Ground(), gates, lambda z, p: [1, p[0], p[2], "A-1"])


spot = (0, 0, 0.5)
ends = [[spot, 9, (x, 0, 0), "warp", True, False] for x in (500, 540, 580)]
got = rides(9, ends)
check("places a few steps apart are one room: its middle", [r["land"][0] for r in got] == [540] and "note" not in got[0])
got = rides(9, ends + [[spot, 9, (900, 0, 0), "warp", True, False]])
check("two rooms: it may be either", [(r["land"][0], r.get("note")) for r in got] == [(540, "random"), (900, "random")])
got = rides(9, [[spot, 9, (x, 0, 0), "warp", True, True] for x in (500, 540)])
check("a menu of floors: each of them, as you choose", [(r["land"][0], r.get("note")) for r in got] == [(500, None), (540, None)])
check("what a key is asked for", rides(184, [[spot, 158, (500, 0, 0), "walk1", False, False]])[0]["need"] == "delkfutt")
check("what anyone can do there", rides(30, [[spot, 30, (500, 0, 0), "warp", False, False]])[0]["note"] == "scale")
try:
    rides(9, [[spot, 9, (500, 0, 0), "warp", False, False]])
    check("one that asks for something nobody has looked at stops the run", False)
except SystemExit:
    check("one that asks for something nobody has looked at stops the run", True)
gate = [[5, 40, 0, "walk", 510, 0]]
check("the zone line beside it is the same way", rides(9, [[spot, 5, (500, 0, 0), "walk1", True, False]], gate) == [])
check("another zone line to that area is not", len(rides(9, [[spot, 5, (900, 0, 0), "walk1", True, False]], gate)) == 1)
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
