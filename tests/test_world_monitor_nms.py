"""World monitor's NMs tab (2026-12-03): world_monitor_maps.py (the game's area maps from the client's DAT files, the
position formula, which floor a spawn area is on, the expansions' logos) and world_monitor_nms.py (settings, how an NM spawns in words, the
live file from nm_status.lua, the timers nm_timers.lua saves, each NM's state), the /api/nms routes, and the page's
helpers in world_monitor/nms.js, nms-own.js and nm-state.js (run in Node when it is installed), and the NM checklist (nm_checklist.json, kept in
the temporary folder here). No server, database, game or screen needed: the
game folder is a small one made in a temporary folder.

    python tests/test_world_monitor_nms.py
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zlib
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_paths as wmp  # noqa: E402  (finds the kit: launcher_core, launcher_world, config.json)
import world_monitor as wm  # noqa: E402
import world_monitor_maps as maps  # noqa: E402
import world_monitor_nms as nms  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


tmp = tempfile.mkdtemp(prefix="wm-nms-")

# ----------------------------------------------------------------- maps
print("== map pictures")
m = {"map": 0, "scale": 1, "offX": -312, "offY": -248}
check(maps.to_pixel(m, -460, -277) == (220.0, 303.4), "position formula: px = x * n / 5 - offX, py = -z * n / 5 - offY")
check(maps.grid(220, 303.4) == "G-9", "grid square as the game names it")
check(maps.grid(-5, 10) == "", "no grid square off the map")

table_file = os.path.join(tmp, "map_table.json")
with open(table_file, "w") as f:
    json.dump({"maps": [[100, 0, 1, 0, 1, 1, -312, -248], [2, 1, 1, 0, 1, 430, -272, -216],
                        [2, 0, 0, 0, 1, 372, -272, -216], [7, 0, 1, 3, 2, 5, 0, 0],
                        [3, 0, 0, 0, 1, 378, -272, -216], [3, 1, 1, 0, 1, 379, -272, -504]]}, f)
table = maps.load_table(table_file)
check(table[100][0]["file"] == 0x14C0 + 1, "picture file id = base (category 0) + picture index")
check(table[7][0]["file"] == 0x1592 + 5, "another category uses the other base")
check([x["map"] for x in table[2]] == [0, 1], "an area's maps in map order")
check(maps.load_table(os.path.join(tmp, "missing.json")) == {}, "no table file: no maps")
# (2.60.2) the client's placeholder "Dummy Map" pictures are left out of the table
dummy_file = os.path.join(tmp, "map_table_dummy.json")
with open(dummy_file, "w") as f:
    json.dump({"maps": [[147, 1, 1, 0, 2, 39, -272, -256], [147, 16, 0, 0, 2, 0x14E9 - 0x14C0, -272, -256],
                        [171, 0, 0, 0, 2, 0x1520 - 0x14C0, 0, 0], [171, 1, 1, 0, 2, 7, -256, -248]]}, f)
no_dummy = maps.load_table(dummy_file)
check([x["map"] for x in no_dummy[147]] == [1] and [x["map"] for x in no_dummy[171]] == [1],
      "placeholder maps (Beadeaux 16, area 171 map 0) are not in the table")
shipped = maps.load_table()
check([x["map"] for x in shipped.get(147, [])] == [1, 15], "shipped table: Beadeaux keeps its two real maps only")
check([x["map"] for x in shipped.get(171, [])] == [1, 2, 3], "shipped table: area 171 keeps its three real maps only")
check(not any(x["file"] in maps.DUMMY_FILES for ms in shipped.values() for x in ms), "shipped table: no placeholder map")
# (2.65.0) pieces of a floor are folded into it, and each map carries the number its picture shows
check([(x["map"], x["label"]) for x in shipped.get(197, [])] == [(15, "1"), (16, "2"), (17, "3")],
      "shipped table: Crawlers' Nest has Maps 1-3, its map 14 piece folded into Map 3 (17)")
check([x["map"] for x in shipped.get(196, [])] == [1, 15, 16, 17], "shipped table: Gusgen Mines without its map 14 piece")
check(not any(x["file"] in maps.SAME_FLOOR for ms in shipped.values() for x in ms), "shipped table: no folded piece")
check(all(any(x["file"] == f for x in ms) for ms in [sum(shipped.values(), [])] for f in maps.SAME_FLOOR.values()),
      "every folded piece's floor is in the table")
check([x["map"] for x in shipped.get(54, [])] == [1, 10, 11, 2, 3, 4, 5, 6, 7, 8, 9]
      and [x["label"] for x in shipped[54]] == [str(n) for n in range(1, 12)],
      "shipped table: Arrapago Reef listed by the numbers on its maps (map 10 is Map #2)")
check([x["label"] for x in shipped.get(9, [])][:7] == ["1", "3", "5", "6", "8", "9", "10"]
      and [x["label"] for x in shipped[9]][-5:] == ["16a", "16b", "16c", "16d", "16e"],
      "shipped table: Pso'Xja's numbers, its five Map #16 maps told apart by a letter")
check([(x["map"], x["label"]) for x in shipped.get(193, [])] == [(15, "1"), (1, "2"), (2, "3"), (14, "4")],
      "shipped table: Ordelle's Caves numbered as players know it (K-3 exit, H-2 exit, G-10 exit, the small piece)")
check([[x["map"] for x in shipped.get(z, [])] for z in (2, 34, 62, 204, 208)]
      == [[1, 2], [15, 16, 1], [1, 2, 4, 3], [1, 15, 14], [1, 2, 3, 8, 4, 7, 5, 6]],
      "shipped table: Carpenters' Landing, Hu'Xzoi, Halvung, Fei'Yin and Quicksand Caves numbered as players know them")
check([x["label"] for x in shipped.get(158, [])] == ["1", "2", "3", "4", "5a", "5b"], "shipped table: Delkfutt's two stairs maps")
check(all([x["label"] for x in ms] == [str(k + 1) for k in range(len(ms))] for z, ms in shipped.items()
          if z not in (9, 54, 158)),
      "everywhere else a map's number is its place in the list")
fake = [{"map": 1, "file": 1}, {"map": 2, "file": 53304}, {"map": 3, "file": 3}]
check([(x["map"], x["label"]) for x in maps.label_maps(fake)] == [(1, "1"), (3, "3"), (2, "4")],
      "label_maps: a known number (MAP_LABELS) sorts the map by it")


def bmp_header(w, h):
    return struct.pack("<IiiHHIIiiII", 40, w, h, 1, 8, 0, 0, 0, 0, 0, 0)


B1_KIND = bytes([10, 0, 0, 0])   # (2.67.2) a palette picture's 4-byte kind, before its palette


def map_b1(w, h, colour_at):
    """A palette map: palette entry 0 = parchment, 1 = ink; colour_at(x, y) -> 0/1 (rows stored bottom-up)."""
    pal = bytes([180, 220, 240, 128]) + bytes([20, 60, 90, 128]) + bytes(4 * 254)
    pix = b"".join(bytes(colour_at(x, y) for x in range(w)) for y in reversed(range(h)))
    return bytes(0x30) + b"\xB1" + b"menumap m_100_00" + bmp_header(w, h) + B1_KIND + pal + pix


ink_left = map_b1(16, 16, lambda x, y: 1 if x < 8 else 0)
w, h, rgba = maps.decode_map(ink_left)
check((w, h) == (16, 16), "palette map: size")
check(rgba[0:4] == bytes([90, 60, 20, 255]), "palette map: BGRA palette to RGBA, alpha doubled")
check(rgba[(0 * 16 + 12) * 4: (0 * 16 + 12) * 4 + 3] == bytes([240, 220, 180]), "palette map: right half is parchment")
check(maps.decode_map(ink_left[:-1] + b"\x00", 2)[2][:3] == bytes([90, 60, 20]) and len(ink_left) == 0x41 + 40 + 4 + 1024 + 256,
      "(2.67.2) the palette starts after the picture's 4-byte kind and the pixels after the palette (Remapster's maps "
      "came out grainy when read 4 bytes early)")
no_kind = bytes(0x30) + b"\x91" + ink_left[0x31:0x41 + 40] + ink_left[0x41 + 44:]
check(maps.decode_map(no_kind) == maps.decode_map(ink_left) and maps.MapPixels(no_kind).rgb(0, 0) == (90, 60, 20),
      "(2.67.2) an item icon's flag 0x91 has no kind: its palette follows the header at once")


def map_a1():
    """A DXT3 map of 16 x 16: 16 blocks, colour 0 = pure red (565), every pixel index 0, alpha 15."""
    block = b"\xff" * 8 + struct.pack("<HHI", 0xF800, 0x0000, 0)
    return bytes(0x30) + b"\xA1" + b"menumap m_230_00" + bmp_header(16, 16) + b"3TXD" + bytes(8) + block * 16


w, h, rgba = maps.decode_map(map_a1())
check((w, h) == (16, 16) and rgba[:4] == bytes([255, 0, 0, 255]) and rgba[-4:] == bytes([255, 0, 0, 255]),
      "DXT3 map: colour and alpha of every block")
half = bytes(0x30) + bytes([0xA1]) + b"menumap m_230_00" + bmp_header(16, 16) + b"3TXD" + bytes(8) + (
    bytes([0x48] * 8) + struct.pack("<HHI", 0xF800, 0, 0)) * 16
_, _, rgba = maps.decode_map(half)
check(rgba[3] == 255 and rgba[7] == 136, "DXT3 alpha: 8 is solid (as the palette maps' 128), 4 is about half")
try:
    maps.decode_map(bytes(0x30) + b"\xC3" + bytes(80))
    check(False, "an unknown format is refused")
except ValueError:
    check(True, "an unknown format is refused")
# (2.16.0) small copies of big pictures: every step-th pixel, read without decoding the rest
w, h, rgba = maps.decode_map(ink_left, 2)
check((w, h) == (8, 8) and rgba[0:4] == bytes([90, 60, 20, 255]) and rgba[(0 * 8 + 6) * 4 + 2] == 180,
      "palette map, step 2: 8 x 8, ink on the left, parchment on the right")
w, h, rgba = maps.decode_map(map_a1(), 4)
check((w, h) == (4, 4) and rgba == bytes([255, 0, 0, 255]) * 16, "DXT3 map, step 4: one pixel per block")
w, h, rgba = maps.decode_map(half, 4)
check(rgba[3] == 204, "(2.18.1) DXT3 map, step 4: the block's average alpha (8 and 4 -> 6)")
check(maps.shrink(4, 2, bytes(range(32)), 2) == (2, 1, bytes([10, 11, 12, 13, 18, 19, 20, 21])),
      "(2.18.1) shrink: the average of each 2 x 2 square")
# (2.18.1) a block half colour 0 (white) and half colour 1 (black): its small pixel is the grey in between, not
# whichever pixel happened to be picked (the HD maps' parchment grain came out as dark specks)
mixed = bytes(0x30) + bytes([0xA1]) + b"menumap m_230_00" + bmp_header(16, 16) + b"3TXD" + bytes(8) + (
    bytes([0xFF] * 8) + struct.pack("<HHI", 0xFFFF, 0x0000, 0x00005555)) * 16   # (pixels 0-7 colour 1, 8-15 colour 0)
w, h, rgba = maps.decode_map(mixed, 4)
check((w, h) == (4, 4) and all(120 <= v <= 135 for v in rgba[:3]) and rgba[3] == 255,
      "(2.18.1) DXT3 map, step 4: a block's average colour: %s" % list(rgba[:4]))
w, h, rgba = maps.decode_map(mixed, 8)
check((w, h) == (2, 2) and all(120 <= v <= 135 for v in rgba[:3]), "  and step 8: the average of 2 x 2 blocks")


def same_pixels(data):
    """MapPixels gives decode_map's colour at every pixel."""
    w, h, rgba = maps.decode_map(data)
    pix = maps.MapPixels(data)
    return (pix.width, pix.height) == (w, h) and all(
        pix.rgb(x, y) == tuple(rgba[(y * w + x) * 4:(y * w + x) * 4 + 3]) for y in range(h) for x in range(w))


# (2.40.1) one pixel at a time, for finding floors: every shade of a DXT3 block, a ragged edge, a palette map
shades = bytes(0x30) + bytes([0xA1]) + b"menumap m_230_00" + bmp_header(16, 16) + b"3TXD" + bytes(8) + b"".join(
    bytes([0xFF] * 8) + struct.pack("<HHI", 0x1234 + 977 * i, 0xFEDC - 613 * i, 0x1B1BE4E4 ^ (i * 0x01010101)) for i in range(16))
ragged = bytes(0x30) + bytes([0xA1]) + b"menumap m_230_00" + bmp_header(18, 17) + b"3TXD" + bytes(8) + b"".join(
    bytes([0xFF] * 8) + struct.pack("<HHI", 0xF800 + i, 0x07E0, 0x9C9C9C9C) for i in range(16))
check(same_pixels(shades) and same_pixels(ragged) and same_pixels(half) and same_pixels(map_a1()),
      "(2.40.1) MapPixels: the same colours as decode_map at every pixel of a DXT3 map (all four shades, ragged edge)")
check(same_pixels(ink_left) and same_pixels(map_b1(24, 20, lambda x, y: (x * 7 + y * 3) % 2)),
      "(2.40.1) MapPixels: the same at every pixel of a palette map (rows stored bottom-up)")
_, _, rgba = maps.decode_map(shades)
pix = maps.MapPixels(shades)
check(maps.background(16, 16, rgba) == maps.background_of(16, 16, pix.rgb)
      and all(maps.ink_at(16, 16, rgba, (40, 50, 60), px, py, 16) == maps.ink_of(16, 16, pix.rgb, (40, 50, 60), px, py, 16)
              for px in range(16) for py in range(16)),
      "(2.40.1) background and ink: the same from single pixels as from the decoded picture")
for bad, why in ((shades[:-20], "cut short"), (bytes(0x30) + b"\xC3" + bytes(80), "unknown format"),
                 (shades[:0x41 + 39], "too short")):
    try:
        maps.MapPixels(bad)
        check(False, "(2.40.1) MapPixels refuses a picture %s" % why)
    except ValueError:
        check(True, "(2.40.1) MapPixels refuses a picture %s" % why)

data = maps.png(2, 1, bytes([1, 2, 3, 4, 5, 6, 7, 8]))
check(data.startswith(b"\x89PNG\r\n\x1a\n") and b"IHDR" in data and b"IEND" in data, "PNG file made without a library")
idat = data[data.index(b"IDAT") + 4:]
check(zlib.decompress(idat[:idat.index(b"IEND") - 8]) == b"\x00" + bytes([1, 2, 3, 4, 5, 6, 7, 8]), "PNG rows")

# a game folder: VTABLE / FTABLE and two map pictures (floor 0 inked on the left, floor 1 inked on the right)
game = os.path.join(tmp, "game")
os.makedirs(os.path.join(game, "ROM", "3"))
vt, ft = bytearray(0x14C0 + 500), bytearray((0x14C0 + 500) * 2)
for file_id, name in ((0x14C0 + 372, 1), (0x14C0 + 430, 2), (0x14C0 + 378, 3), (0x14C0 + 379, 4)):
    vt[file_id] = 1
    struct.pack_into("<H", ft, file_id * 2, 3 * 128 + name)
with open(os.path.join(game, "VTABLE.DAT"), "wb") as f:
    f.write(bytes(vt))
with open(os.path.join(game, "FTABLE.DAT"), "wb") as f:
    f.write(bytes(ft))
with open(os.path.join(game, "ROM", "3", "1.DAT"), "wb") as f:
    f.write(map_b1(64, 64, lambda x, y: 1 if x < 24 else 0))
with open(os.path.join(game, "ROM", "3", "2.DAT"), "wb") as f:
    f.write(map_b1(64, 64, lambda x, y: 1 if x >= 40 else 0))
# (2.50.4) area 3: two floors on one parchment, both with a title ribbon (rows 8-15); floor 1 also draws a small room
# (walls at 46 and 50, so a spot in the middle has parchment under it and the walls 16 px of the 512 map away)
ribbon = lambda x, y: 1 if 8 <= y < 16 and 10 <= x < 54 else 0
room = lambda x, y: 1 if (x in (46, 50) and 46 <= y <= 50) or (y in (46, 50) and 46 <= x <= 50) else 0
with open(os.path.join(game, "ROM", "3", "3.DAT"), "wb") as f:
    f.write(map_b1(64, 64, ribbon))
with open(os.path.join(game, "ROM", "3", "4.DAT"), "wb") as f:
    f.write(map_b1(64, 64, lambda x, y: ribbon(x, y) or room(x, y)))
logo_block = bytes([0x88] * 8) + struct.pack("<HHI", 0x07E0, 0, 0)    # green, solid
os.makedirs(os.path.join(game, "ROM", "0"))
with open(os.path.join(game, "ROM", "0", "2.DAT"), "wb") as f:
    f.write(bytes(48) + bytes([0xA1]) + b"menu    ex1jp   " + bmp_header(256, 256) + b"3TXD" + bytes(8) + logo_block * 4096)
tex = maps.find_texture(open(os.path.join(game, "ROM", "0", "2.DAT"), "rb").read(), "ex1jp")
check(tex is not None and tex[:2] == (256, 256) and tex[2][:4] == bytes([0, 255, 0, 255]), "a named texture found in a DAT")
check(maps.find_texture(b"nothing here", "ex1jp") is None, "a missing texture")
check(maps.crop(4, bytes(range(64)), 1, 2, 2, 1) == bytes(range(36, 44)), "cropping a picture")
check(maps.dat_path(game, 0x14C0 + 372).endswith(os.path.join("ROM", "3", "1.DAT")), "file id to DAT path")
check(maps.dat_path(game, 0x14C0 + 10) is None, "a file the client does not have")

mp = maps.Maps(game, cache_dir=os.path.join(tmp, "cache"), table=table)
check(mp.available(), "maps available with a table and a game folder")
png0 = mp.png(0x14C0 + 372)
check(png0 and png0.startswith(b"\x89PNG") and os.path.isfile(os.path.join(tmp, "cache", "%d-%s.png" % (0x14C0 + 372, maps.DECODE_MARK))),
      "a picture is made once and kept on disk")
# zone 2: offX -272 -> px = x / 5 + 272. x = -1000 -> px 72 (left half), x = 600 -> px 392 (right half)
check(mp.place(2, [(-1000, -100), (-990, -110)]) == 0, "a spawn area on the inked part of floor 0 is on floor 0")
check(mp.place(2, [(600, -100), (610, -110)]) == 1, "one on the inked part of floor 1 is on floor 1")
check(mp.place(2, [(9000, 9000)]) is None, "one off every map is on none")
check(mp.place(100, [(-460, -277)]) == 0, "an area with one map: that map")

print("== HD map packs (XIPivot)")
ashita = os.path.join(tmp, "ashita")
check(maps.pivot_overlays(ashita) == [] and maps.pivot_overlays("") == [], "no Ashita: no packs")
os.makedirs(os.path.join(ashita, "polplugins", "DATs", "Maps HD", "ROM", "3"))
os.makedirs(os.path.join(ashita, "polplugins", "DATs", "Other", "ROM", "3"))
os.makedirs(os.path.join(ashita, "polplugins", "DATs", "Never"))
os.makedirs(os.path.join(ashita, "config", "pivot"))
with open(os.path.join(ashita, "config", "pivot", "pivot.ini"), "w") as f:
    f.write("[settings]\r\nroot_path=C:\\gone\\polplugins\\DATs\r\n[overlays]\r\n0=Maps HD\r\n1=Gone\r\n2=Other\r\n4=Never\r\n[cache]\r\nsize=1\r\n")
check(maps.pivot_overlays(ashita) == [], "packs listed but no XIPivot (pivot.dll): none")
open(os.path.join(ashita, "polplugins", "pivot.dll"), "wb").close()
check(maps.pivot_overlays(ashita) == [], "a root_path that is gone: XIPivot loads no pack from it, nor do we")
with open(os.path.join(ashita, "config", "pivot", "pivot.ini"), "w") as f:
    f.write("[settings]\r\ndebug_log=false\r\n[overlays]\r\n0=Maps HD\r\n1=Gone\r\n2=Other\r\n4=Never\r\n[cache]\r\nsize=1\r\n")
packs = maps.pivot_overlays(ashita)
dats = os.path.join(ashita, "polplugins", "DATs")
check(packs == [os.path.join(dats, "Maps HD"), os.path.join(dats, "Other")],
      "pivot.ini: packs in order under polplugins/DATs without a root_path, a missing folder skipped, none after a gap: %s" % packs)
# the pack has a 1024 x 1024 copy of floor 0 (ink on the left half) and a file that is not a map for floor 1
with open(os.path.join(dats, "Maps HD", "ROM", "3", "1.DAT"), "wb") as f:
    f.write(bytes(0x30) + b"\xB1" + b"menumap m_100_00" + bmp_header(1024, 1024) + B1_KIND + bytes([180, 220, 240, 128, 20, 60, 90, 128])
            + bytes(4 * 254) + (bytes([1]) * 512 + bytes(512)) * 1024)
with open(os.path.join(dats, "Other", "ROM", "3", "2.DAT"), "wb") as f:
    f.write(b"not a map")
hd = maps.Maps(game, cache_dir=os.path.join(tmp, "cache-hd"), table=table, overlays=packs)
check(hd.source(0x14C0 + 372) == (os.path.join(dats, "Maps HD", "ROM", "3", "1.DAT"), os.path.join(dats, "Maps HD")),
      "a map picture a pack has comes from the pack")
check(hd.source(0x14C0 + 10) == (None, None), "a file the client does not have: none, packs or not")
png_w = lambda data: struct.unpack(">II", data[16:24])
big = hd.shown_png(0x14C0 + 372)
small = hd.shown_png(0x14C0 + 372, 512)
check(big and png_w(big) == (1024, 1024) and small and png_w(small) == (512, 512),
      "the pack's picture, whole and as a 512 copy for the small maps")
check(len([n for n in os.listdir(os.path.join(tmp, "cache-hd")) if n.startswith("%d-" % (0x14C0 + 372))]) == 2,
      "both kept on disk under names of their own")
check(hd.shown_png(0x14C0 + 430) == mp.png(0x14C0 + 430), "a pack file that is not a map: the game's own picture")
check(hd.shown_png(0x14C0 + 430, 512) == mp.png(0x14C0 + 430), "a game picture already small enough is not copied")
hd.decoded.clear()
placed = hd.place(2, [(-1000, -100), (-990, -110)])
check(placed == 0 and not hd.decoded and hd.pixels(0x14C0 + 372) is not None,
      "(2.40.1) finding a floor reads single pixels: no whole picture decoded")
check(hd.place(2, [(-1000, -100), (-990, -110)]) == 0 and hd.picture(0x14C0 + 372)[0] == 64,
      "floors are still found on the game's own pictures")
check(hd.version() != mp.version() == "game" and len(hd.version()) == 8, "a mark of the packs in use for the page's addresses")
# (2026-12-03) the frame (outer 16 px, grid letters) is ink on every floor: it does not count. x = -1320 -> px 8
check([sc for _, sc in mp.scores(2, [(-1320, -100)])] == [-0.5, -0.5], "a spawn area only on the frame: last resort on every floor")
check(mp.scores(2, [(-1000, -100)])[0][0] == 0 and mp.scores(2, [(-1000, -100)])[0][1] > 0, "scores: best floor first")
# (2.50.4) x 580, z 580 is on floor 0's ribbon (px 388, py 100) and in the middle of floor 1's room (px 388, py 388)
sc = mp.scores(3, [(580, 580)])
check(sc[0][0] == 1 and sc[0][1] > 0 and dict(sc)[0] == 0,
      "(2.50.4) ink every floor draws (the ribbon) does not count, the walls round a spot in a room do: %s" % sc)
# the heights put right what the pictures got wrong (Gusgen Mines: floors at about -58, -20 and 0)
S = lambda y, *order: {"y": y, "scores": [(m, 10.0 - k) for k, m in enumerate(order)]}
fl = maps.by_height([S(-58, 1), S(-60, 1), S(-57, 1), S(-20, 16), S(-20, 16), S(-11, 16), S(-5, 16), S(-20, 16), S(2, 1, 16, 17), S(-1, 1, 17, 16)])
check(fl == [1, 1, 1, 16, 16, 16, 16, 16, 17, 17], "a spawn far from its floor's height goes on a floor that matches or has none yet: %s" % fl)
fl = maps.by_height([S(-58, 1), S(-60, 1), S(0, 1, 16), S(-30, 16), S(-31, 16), S(-30, 16), {"y": None, "scores": [(1, 5.0)]}, {"y": 3, "scores": []}])
check(fl == [1, 1, 1, 16, 16, 16, 1, None], "no floor fits better: kept; no height: the picture's choice; on no map: None: %s" % fl)
check(maps.by_height([S(-58, 1, 16), S(0, 1, 16)]) == [1, 1], "a floor's height is the median, so with two spawns neither is out of place")
# (2.15.0) the real players placed on their area's maps for the NMs tab's "you" mark
pl = maps.place_players([{"name": "Kenny", "zone": 2, "x": 600, "z": -100}, {"name": "Off", "zone": 2, "x": 9000, "z": 9000},
                         {"name": "Old", "zone": 2}], mp)
check(pl[0]["map"] == 1 and pl[0]["c"] == [392.0, list(maps.to_pixel(mp.maps_of(2)[1], 600, -100))[1]] and pl[0]["grid"],
      "a player is put on the floor its spot is drawn on, with its pixel and grid square: %s" % pl[0])
check("map" not in pl[1] and "map" not in pl[2] and pl[2] == {"name": "Old", "zone": 2}, "a player off every map, or with no spot, is kept as it was")
check(maps.place_players([{"zone": 2, "x": 600, "z": -100}], None) == [{"zone": 2, "x": 600, "z": -100}], "no client: the players unchanged")
src = [{"zone": 100, "x": -460, "z": -277}]
check(maps.place_players(src, mp)[0]["c"] == [220.0, 303.4] and "map" not in src[0], "one map: that map; the live rows are not changed")
# (2.17.0) the player's height puts right a floor the picture got wrong, by the heights of the area's NM spawns
check(maps.pick_floor([(1, 9.0), (16, 2.0)], -20, {1: [-58, -60, -57], 16: [-20, -21, -19]}) == 16,
      "pick_floor: a spot far from its picture floor's height goes on the floor whose height it fits")
check(maps.pick_floor([(1, 9.0), (16, 2.0)], -58, {1: [-58, -60, -57], 16: [-20, -21, -19]}) == 1, "pick_floor: a spot at its floor's height stays")
check(maps.pick_floor([(1, 9.0), (16, 2.0)], -20, {1: [-58, -60], 16: [-20]}) == 1, "pick_floor: under three spawns a floor's height cannot say")
check(maps.pick_floor([(1, 9.0), (16, -0.5)], -20, {1: [-58, -60, -57]}) == 1, "pick_floor: a floor the spot is only on the frame of is never taken")
check(maps.pick_floor([], -20, {}) is None and maps.pick_floor([(3, 1.0)], None, {3: [0, 0, 0]}) == 3, "pick_floor: no floor, no height")
# zone 2: the picture puts x = 600 on floor 1 (as above); floor 1's spawns are 40 yalms lower, floor 0's at the player's height
asked = []
floors = lambda z: asked.append(z) or {0: [-5, -6, -4], 1: [-45, -44, -46]}
check(maps.place_players([{"zone": 2, "x": 600, "z": -100, "y": -5}], mp, floors)[0]["map"] == 0 and asked == [2],
      "a player's height moves them to the floor whose spawns are at that height")
check(maps.place_players([{"zone": 2, "x": 600, "z": -100, "y": -45}], mp, floors)[0]["map"] == 1, "at the picture floor's height: kept")
check(maps.place_players([{"zone": 2, "x": 600, "z": -100}], mp, floors)[0]["map"] == 1, "no height (an older add-on): the picture's floor")
asked.clear()
check(maps.place_players([{"zone": 100, "x": -460, "z": -277, "y": 99}], mp, floors)[0]["map"] == 0 and asked == [],
      "one map: no heights asked for")
bad = lambda z: 1 / 0
check(maps.place_players([{"zone": 2, "x": 600, "z": -100, "y": -5}], mp, bad)[0]["map"] == 1, "heights that fail: the picture's floor")

print("== grid lines and the patch a spot is in (2.60.3)")


def map_pal(w, h, colours, colour_at):
    """A palette map with its own colours [(r, g, b), ...]; colour_at(x, y) -> palette index."""
    pal = b"".join(bytes([b, g, r, 128]) for r, g, b in colours) + bytes(4 * (256 - len(colours)))
    pix = b"".join(bytes(colour_at(x, y) for x in range(w)) for y in reversed(range(h)))
    return bytes(0x30) + b"\xB1" + b"menumap m_100_00" + bmp_header(w, h) + B1_KIND + pal + pix


PARCH, STAIN, FILL, LINE, GRIDC = (232, 200, 136), (218, 185, 109), (236, 210, 150), (200, 160, 80), (190, 150, 90)
# a grid like the client's: 1 px lines every 32 px, columns from 20, rows from 16
gridded = maps.MapPixels(map_pal(512, 512, [PARCH, GRIDC], lambda x, y: 1 if x % 32 == 20 or y % 32 == 16 else 0))
gl = maps.grid_lines(512, 512, gridded.rgb, PARCH)
check(gl == ({20}, {16}), "grid lines found in the picture, where they start on it: %s" % (gl,))
plain = maps.MapPixels(map_pal(512, 512, [PARCH, STAIN], lambda x, y: 1 if 100 <= x < 140 and 200 <= y < 260 else 0))
check(maps.grid_lines(512, 512, plain.rgb, PARCH) == (set(), set()), "a picture without a grid: no lines")

# area 4, two floors on one parchment with a darker stain in the middle (both floors). Floor 1 draws a small room over
# it: outline and a fill near the parchment's usual colour, so by ink alone floor 2's stain looked a little more drawn
# (40 to 32 here, 28 to 23 for Nickel Quadav NM in Beadeaux). Area 5: the same with a room too big for its walls to
# count and a darker stain, so the ink clearly prefers floor 2 (76 to 0) and the patch test does not overrule it
game2 = os.path.join(tmp, "game2")
os.makedirs(os.path.join(game2, "ROM", "3"))
vt, ft = bytearray(0x14C0 + 500), bytearray((0x14C0 + 500) * 2)
for file_id, name in ((0x14C0 + 1, 1), (0x14C0 + 2, 2), (0x14C0 + 3, 3), (0x14C0 + 4, 4)):
    vt[file_id] = 1
    struct.pack_into("<H", ft, file_id * 2, 3 * 128 + name)
with open(os.path.join(game2, "VTABLE.DAT"), "wb") as f:
    f.write(bytes(vt))
with open(os.path.join(game2, "FTABLE.DAT"), "wb") as f:
    f.write(bytes(ft))
stain = lambda x, y: 20 <= x < 44 and 20 <= y < 44


def room_floor(lo, hi, stain_colour):
    in_room = lambda x, y: lo <= x <= hi and lo <= y <= hi
    on_wall = lambda x, y: in_room(x, y) and (x in (lo, hi) or y in (lo, hi))
    return map_pal(64, 64, [PARCH, stain_colour, FILL, LINE],
                   lambda x, y: 3 if on_wall(x, y) else 2 if in_room(x, y) else 1 if stain(x, y) else 0)


for name, data in ((1, room_floor(30, 34, STAIN)), (2, map_pal(64, 64, [PARCH, STAIN], lambda x, y: 1 if stain(x, y) else 0)),
                   (3, room_floor(24, 39, (216, 182, 104))),
                   (4, map_pal(64, 64, [PARCH, (216, 182, 104)], lambda x, y: 1 if stain(x, y) else 0))):
    with open(os.path.join(game2, "ROM", "3", "%d.DAT" % name), "wb") as f:
        f.write(data)
two = {z: [{"map": 1, "order": 1, "scale": 1, "file": 0x14C0 + first, "offX": -256, "offY": -256},
           {"map": 2, "order": 2, "scale": 1, "file": 0x14C0 + first + 1, "offX": -256, "offY": -256}]
       for z, first in ((4, 1), (5, 3))}
m2 = maps.Maps(game2, cache_dir=os.path.join(tmp, "cache2"), table=two)
check(m2.place(4, [(0, 0)]) == 1, "a spot in a room one floor draws over a stain the floors share is on that floor: %s"
      % m2.scores(4, [(0, 0)]))
check(m2.place(4, [(150, 150), (160, 150), (150, 160)]) is not None, "a spot where the floors agree still gets a floor")
check(m2.place(5, [(0, 0)]) == 2, "a floor the ink clearly prefers is not overruled by the patch test: %s" % m2.scores(5, [(0, 0)]))

# ----------------------------------------------------------------- settings and words
print("== settings and how NMs spawn")
local = "xi.settings.main = {\n    NM_TIMED_RESPAWN = 0.05,\n    ENABLE_WOTG      = 0,\n}\n"
default = "    NM_TIMED_RESPAWN = 1.0,\n    NM_LOTTERY_CHANCE = 1.0,\n    NM_LOTTERY_COOLDOWN = 0.25,\n    NM_TIMER_MODE = 1,\n"
st = nms.parse_settings([local, default])
check(st["NM_TIMED_RESPAWN"] == 0.05 and st["NM_LOTTERY_COOLDOWN"] == 0.25, "local setting first, then the default")
check(st["ENABLE_WOTG"] == 0 and st["ENABLE_COP"] == 1, "expansion switches (missing = on)")
check(nms.zone_on({"exp": "Wings of the Goddess", "open": True}, st) is False, "an area of a switched-off expansion is off")
check(nms.zone_on({"exp": "Original", "open": True}, st) is True, "an open original area is on")
check(nms.zone_on({"exp": "Original", "open": False}, st) is False, "a closed area is off")
check(nms.zone_on({"exp": "Rise of the Zilart", "open": True}, dict(st, ENABLE_ROTZ=0)) is False,
      "Rise of the Zilart has its own switch (ENABLE_ROTZ)")
check([e[0] for e in nms.EXPANSIONS] == ["orig", "rotz", "cop", "toau", "wotg", "acp", "amk", "asa", "abyssea", "soa",
                                         "rov", "tvr"],
      "releases in order, the original game and Rise of the Zilart apart, the add-on scenarios too")
check(nms.EXPANSIONS[1][4] == "17 Apr 2003" and nms.EXPANSIONS[0][4] == "16 May 2002", "release dates (Japan)")
check(nms.content_on("wotg", dict(st, RESTRICT_CONTENT=1, ENABLE_WOTG=0)) is False,
      "content switched off with RESTRICT_CONTENT on: the server leaves the monster out")
check(nms.content_on("wotg", dict(st, RESTRICT_CONTENT=0, ENABLE_WOTG=0)) is True, "without RESTRICT_CONTENT it is loaded")
check(nms.content_on(None, dict(st, RESTRICT_CONTENT=1)) is True, "a monster with no content tag is always loaded")
check(nms.EXPANSIONS[1][2] == "\u30b8\u30e9\u30fc\u30c8\u306e\u5e7b\u5f71", "Japanese name of Rise of the Zilart")

st["NM_LOTTERY_CHANCE"] = 50.0
lotto = {"kind": "lottery", "name": "Jaggedy-Eared Jack", "ids": [17187111], "cond": [],
         "time": {"slots": [{"chance": 15, "cooldown": 2400, "ph": ["Forest_Hare"]}], "calls": []}}
d = nms.describe(lotto, st)
check(d["retail"] == "15% a kill, cooldown 40 min", "lottery, retail: %s" % d["retail"])
check(d["yours"] == "100% a kill, cooldown 10 min", "lottery, your RULES (x50 chance, x0.25 cooldown): %s" % d["yours"])
check(d["ph"] == [{"name": "Forest Hare", "lvl": None}] and d["kept"], "lottery: placeholder named, cooldown kept on restart")
check(not any(x.startswith("placeholder") for x in d["notes"]), "the placeholder is its own field, not a note")
d = nms.describe(dict(lotto, ph_lvl={"Forest_Hare": [3, 5]}), st)
check(d["ph"] == [{"name": "Forest Hare", "lvl": [3, 5]}], "lottery: the placeholder's level: %s" % d["ph"])
check(nms.describe({"kind": "timed", "name": "Argus", "ids": [1], "time": {"timer": [600, 600]}}, st)["ph"] == [],
      "a timed NM has no placeholder")
# (2026-12-05) when the roll comes: only a kill opens it, when the spot respawns after the killed monster's wait
emperor = {"kind": "lottery", "name": "Valkurm Emperor", "ids": [17199438], "cond": [],
           "time": {"slots": [{"chance": 15, "cooldown": 3600, "ph": ["Damselfly"], "wait": [300, 300], "respawn": 300}],
                    "calls": []}}
fast = dict(st, NM_LOTTERY_CHANCE=50.0, NM_LOTTERY_COOLDOWN=0.01)
d = nms.describe(emperor, fast)
check(d["retail"] == "15% a kill, cooldown 1 h" and d["yours"] == "100% a kill, cooldown 36 s",
      "lottery with a module's cooldown: %s / %s" % (d["retail"], d["yours"]))
# (2026-12-24, user: "repeat the same word") short, and nothing the card's other rows already say
check(d["notes"] == ["after you kill a placeholder, the NM can come in its place",
                     "once beaten, it stays away until its cooldown is over"],
      "lottery: what each kill does, one short line each: %s" % d["notes"])
check(d["notes"] == nms.describe(emperor, dict(st, NM_LOTTERY_CHANCE=1.0, NM_LOTTERY_COOLDOWN=1.0))["notes"]
      and not any(c.isdigit() for n in d["notes"] for c in n),
      "lottery notes don't change with your RULES, and leave the numbers to their own rows: %s" % d["notes"])
# (2026-12-14) the respawn waits are their own field, not repeated in the notes
check(d["respawn"] == "5 min after each kill, placeholder or NM" and not any("5 min" in n for n in d["notes"]),
      "lottery: one respawn wait for both, in its own field: %r %s" % (d["respawn"], d["notes"]))
slow_ph = dict(emperor, time={"slots": [dict(emperor["time"]["slots"][0], wait=[960, 1080])], "calls": []})
check(nms.describe(slow_ph, st)["respawn"] == "16 min to 18 min after a placeholder's kill; 5 min after the NM's kill",
      "lottery: different waits each named: %r" % nms.describe(slow_ph, st)["respawn"])
check(nms.describe(lotto, st)["respawn"] == "", "lottery without known waits: no respawn field")
sure = {"kind": "lottery", "name": "Sure Thing", "ids": [1], "cond": [],
        "time": {"slots": [{"chance": 100, "cooldown": 60, "ph": ["Bat"], "wait": [300, 300], "respawn": 300}],
                 "calls": []}}
check("once beaten, it is back at every respawn" in nms.describe(sure, st)["notes"],
      "lottery at 100%% on retail: back every respawn")
check("once beaten, it is back at every respawn"
      in nms.describe(dict(sure, time={"slots": [dict(sure["time"]["slots"][0], cooldown=0)], "calls": []}), st)["notes"],
      "lottery at 100%% without a cooldown")
# (2.66.1) two spawn points in one shared slot: the slot is listed once per id, its notes only once
twin = dict(emperor, ids=[1, 2], time=dict(emperor["time"], slots=emperor["time"]["slots"] * 2))
d = nms.describe(twin, fast)
check(len(d["notes"]) == len(set(d["notes"])) and "2 spawn points" in d["notes"],
      "one slot listed twice: each note once: %s" % d["notes"])
d = nms.describe(dict(emperor, time={"slots": [dict(emperor["time"]["slots"][0], cooldown=0)], "calls": []}), st)
check("once beaten, it can be back at the next respawn" in d["notes"],
      "lottery without a cooldown: rolls again: %s" % d["notes"])
# (2026-12-05) drop chances as the map server rolls them: Treasure Hunter bracket, times Monster item drops
check(nms.drop_chance(150) == 15.0 and nms.drop_chance(150, 2.0) == 30.0, "drop chance: common 15%, x2 = 30%")
check(nms.drop_chance(150, 2.0, 1) == 60.0 and nms.drop_chance(150, 2.0, 2) == 80.0 and nms.drop_chance(150, 1.0, 4) == 45.0,
      "drop chance with Treasure Hunter: TH1 30% x2, TH2 40% x2, TH4 45%")
check(nms.drop_chance(1000) == 100.0 and nms.drop_chance(1000, 20.0, 4) == 100.0 and nms.drop_chance(0, 9) == 0.0,
      "an 'always' drop stays always at x1 and more, none stays none")
check(nms.drop_chance(1000, 0.5) == 50.0 and nms.drop_chance(1000, 0.0) == 0.0,
      "below x1 an 'always' drop is multiplied too, as the server rolls it; x0 = no drops")
# (2.58.1) the rate a drop is multiplied by: notorious monsters can have their own
with tempfile.TemporaryDirectory() as rate_dir:
    def rates(default, local=None):
        """(a notorious monster's, another monster's) rate with these lines in default/map.lua and settings/map.lua"""
        os.makedirs(os.path.join(rate_dir, "settings", "default"), exist_ok=True)
        for name, lines in (("default/map.lua", default), ("map.lua", local or [])):
            with open(os.path.join(rate_dir, "settings", name), "w") as f:
                f.write("xi.settings.map = {" + chr(10) + "".join("    %s,%s" % (x, chr(10)) for x in lines) + "}" + chr(10))
        return nms.drop_multiplier(rate_dir, True), nms.drop_multiplier(rate_dir)

    ALL, OWN = "Monster item drops", "Notorious monster drops"
    both = ["DROP_RATE_MULTIPLIER = 1.0", "NM_DROP_RATE_MULTIPLIER = -1.0"]
    check(rates(both, ["DROP_RATE_MULTIPLIER = 2.0", "NM_DROP_RATE_MULTIPLIER = 20.0"]) == ((20.0, OWN), (2.0, ALL)),
          "drop rate: an NM takes its own x20, other monsters x2")
    check(rates(both, ["NM_DROP_RATE_MULTIPLIER = 20.0", "DROP_RATE_MULTIPLIER = 2.0"]) == ((20.0, OWN), (2.0, ALL)),
          "drop rate: in either order in the file")
    check(rates(both, ["DROP_RATE_MULTIPLIER = 2.0", "NM_DROP_RATE_MULTIPLIER = -1.0"]) == ((2.0, ALL), (2.0, ALL)),
          "drop rate: below 0 = the same as other monsters")
    check(rates(both, ["DROP_RATE_MULTIPLIER = 2.0", "NM_DROP_RATE_MULTIPLIER = 0.0"])[0] == (0.0, OWN), "drop rate: 0 = NMs drop nothing")
    check(rates(both) == ((1.0, ALL), (1.0, ALL)), "drop rate: the defaults when nothing is set")
    check(rates(both[:1], ["DROP_RATE_MULTIPLIER = 2.0", "NM_DROP_RATE_MULTIPLIER = 20.0"])[0] == (2.0, ALL),
          "drop rate: a server without the NM setting uses the one rate for all")
check(nms.drop_chance(240, 5.0) == 100.0, "never over 100%")
check(nms.drop_chance(200) == 15.0, "a chance between brackets takes its bracket's (20% rolls as 15%), as the server")
timed = {"kind": "timed", "name": "Argus", "ids": [1, 2], "cond": [], "time": {"timer": [64800, 75600], "first": None}}
d = nms.describe(timed, st)
check(d["retail"] == "18 h to 21 h" and d["yours"] == "54 min to 1 h 3 min", "timed: scaled by Timed NM wait: %s" % d["yours"])
check("2 spawn points" in d["notes"], "several spawn points noted")
# (2026-12-24) the first spawn after a fresh start: its time only when it is not the wait the card already shows
def first_note(first, **more):
    return nms.describe(dict(timed, ids=[1], time={"timer": [64800, 75600], "first": first}, **more), st)["notes"]
check(first_note([64800, 75600]) == ["same wait after a fresh start"], "timed: the same first wait is not written out again")
check(first_note([900, 10800]) == ["first spawn after a fresh start: 15 min to 3 h"], "timed: another first wait is given")
check(first_note([64800, 75600], how="comes in a storm") == ["first spawn after a fresh start: 18 h to 21 h"],
      "timed with words of its own: the first wait is given")
check(nms.describe({"kind": "timed", "name": "x", "ids": [1], "time": {"timer": [600, 600]}}, st)["yours"] == "1 min",
      "a scaled wait is never under a minute")
void = {"kind": "voidwalker", "name": "Yilbegan", "ids": [1], "time": {}}
check("Abyssite" in nms.describe(void, st)["yours"], "Voidwalker NM: called with an Abyssite and /heal")
check(nms.describe(void, dict(st, ENABLE_VOIDWALKER=0))["yours"].startswith("never spawns"),
      "Voidwalker NM with Voidwalker off: never spawns")
check("voidwalker" in nms.KINDS and "voidwalker" not in nms.OPEN_WORLD, "Voidwalker is its own kind, hidden at first")
king = nms.describe({"kind": "king", "name": "Fafnir", "ids": [1], "time": {}}, st)
check("???" in king["yours"] and not king["kept"], "Land Kings with the timer switch off: called at the ???")
# (2026-12-08) the item its ??? takes, from nm_data.json's pops
kb = {"kind": "king", "name": "King Behemoth", "ids": [1],
      "time": {"pops": [{"npc": "qm_behemoth", "items": ["SAVORY_SHANK"], "kis": []}]}}
check(nms.describe(kb, st)["yours"] == "trade Savory Shank to its ??? (Land Kings on a timer is off)",
      "Land King: names the item to trade to its ???: %s" % nms.describe(kb, st)["yours"])
kbt = nms.describe(kb, dict(st, LAND_KINGS_TIMED=1))
check(kbt["yours"] == "every 21 to 24 h" and "its ??? takes Savory Shank" in kbt["notes"],
      "Land King on a timer: the ??? item stays in the notes")
# (2026-12-03) a linked NM: the hand-written words first, then what in the area's script calls it
silk = {"kind": "linked", "name": "Silk Caterpillar", "ids": [1], "time": {"by": [], "zoneScript": True, "zoneFns": ["onGameHour"]}}
check(nms.describe(silk, st)["yours"] == "spawned by its area's script, checked every game hour",
      "linked NM without words: the area script function that calls it: %s" % nms.describe(silk, st)["yours"])
check(nms.describe(dict(silk, how="Appears at 03:00."), st)["yours"] == "Appears at 03:00.", "linked NM: its words win")
pad = nms.describe(dict(silk, how="Back {wait:75600-86400} later."), dict(st, NM_TIMED_RESPAWN=0.1))
check(pad["retail"] == "Back 21 h to 1 d later." and pad["yours"] == "Back 2 h 6 min to 2 h 24 min later.",
      "a setRespawnTime wait in the words is scaled by Timed NM wait in yours only: %s / %s" % (pad["retail"], pad["yours"]))
check(nms.describe({"kind": "linked", "name": "x", "ids": [1], "time": {"by": [], "zoneScript": False}}, st)["yours"]
      .startswith("spawned by another script"), "linked NM called from elsewhere: not 'its area's script'")
check("leaves unless it is in a fight" in nms.describe(dict(timed, note="leaves unless it is in a fight"), st)["notes"],
      "an NM's note is added to its notes")
# (2026-12-05) the era module's timers from before the November 2013 update: they run while their expansion is
# restricted; its lottery cooldown follows Lottery cooldown only where the server's module reads that setting
era_st = dict(st, NM_LOTTERY_CHANCE=50.0, NM_LOTTERY_COOLDOWN=0.01, NM_TIMED_RESPAWN=0.1, RESTRICT_CONTENT=1,
              ENABLE_SOA=0, ERA_COOLDOWN_SCALED=1)
ram = {"kind": "lottery", "name": "Rampaging Ram", "ids": [1], "cond": [], "era": {"pre": "soa", "cooldown": 3600},
       "time": {"slots": [], "calls": [{"ph": "Tremor_Ram", "chance": [10, 10], "cooldown": [1200, 1200]}]}}
d = nms.describe(ram, era_st)
check(d["retail"] == "10% a kill, cooldown 20 min" and d["yours"] == "100% a kill, cooldown 36 s",
      "era lottery cooldown: one hour, scaled by Lottery cooldown: %s / %s" % (d["retail"], d["yours"]))
check("era timers: a 1 h cooldown, as before the November 2013 update" in d["notes"], "era cooldown noted: %s" % d["notes"])
d = nms.describe(ram, dict(era_st, ERA_COOLDOWN_SCALED=0))
check(d["yours"] == "100% a kill, cooldown 1 h" and not any("scale" in n for n in d["notes"]),
      "an era module that ignores Lottery cooldown keeps the hour; the notes say nothing of the setting: %s %s"
      % (d["yours"], d["notes"]))
d = nms.describe(ram, dict(era_st, ENABLE_SOA=1))
check(d["yours"] == "100% a kill, cooldown 12 s" and not d["notes"], "era module off (SoA on): the script's cooldown")
check(not nms.era_active(ram, dict(era_st, RESTRICT_CONTENT=0)), "era module off without RESTRICT_CONTENT")
roc = {"kind": "timed", "name": "Roc", "ids": [1], "cond": [], "era": {"pre": "soa", "timer": [75600, 86400]},
       "time": {"timer": [3600, 7200], "first": [3600, 7200]}}
d = nms.describe(roc, era_st)
check(d["retail"] == "1 h to 2 h" and d["yours"] == "back 2 h 6 min to 2 h 24 min after its death",
      "era window, scaled by Timed NM wait: %s / %s" % (d["retail"], d["yours"]))
check(d["notes"] == ["era timers: 21 h to 1 d after its death and after a fresh start, as before the November 2013 update"],
      "era window: one note, the first spawn too, not the script's, at retail's wait (not Timed NM wait): %s" % d["notes"])
tmp_era = tempfile.mkdtemp()
try:
    check(nms.read_settings(tmp_era)["ERA_COOLDOWN_SCALED"] == 0, "no era module: not scaled")
    os.makedirs(os.path.join(tmp_era, os.path.dirname(nms.ERA_TIMERS_FILE)))
    with open(os.path.join(tmp_era, nms.ERA_TIMERS_FILE), "w", encoding="utf-8") as f:
        f.write("local rate = xi.settings.main.NM_LOTTERY_COOLDOWN or 1\n")
    check(nms.read_settings(tmp_era)["ERA_COOLDOWN_SCALED"] == 1, "an era module that reads Lottery cooldown: scaled")
finally:
    shutil.rmtree(tmp_era, ignore_errors=True)

# ----------------------------------------------------------------- an NM's details
print("== details")
items = {"bounding_boots": [15351, "JA", "equip", 1, 1, 7, 2473969, 256], "lizard_tail": [926, "JA2", "item", 0, 0, 0, 0, 0],
         "ice_shield": [12345, "", "equip", 0, 0, 40, 0x3FFFF, 2]}
it = nms.item_info("bounding_boots", items)
check(it["name"] == "Bounding Boots" and it["key"] and it["rare"] and it["ex"] and it["slot"] == "feet",
      "item line: name, Rare / Ex, slot, and a key drop (Rare equipment)")
check(it["jobs"].startswith("WAR / RDM / THF"), "item line: the jobs that can wear it")
check(nms.item_info("ice_shield", items)["jobs"] == "All jobs", "every job of the era: All jobs")
check(not nms.item_info("lizard_tail", items)["key"], "a crafting material is not a key drop")
check(nms.item_info("mystery_thing", items)["name"] == "Mystery Thing", "an item missing from the tables still has a name")

calls = []


class Res:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(answer):
    def open_url(url):
        calls.append(url)
        return Res(json.dumps(answer).encode())
    return open_url


now = 1800000000
cache = os.path.join(tmp, "photos.json")
good = {"query": {"pages": {"1": {"thumbnail": {"source": "https://static.wikia.nocookie.net/ffxi/images/a/LL.jpg"}}}}}
got = nms.photo_source("Leaping Lizzy", cache, opener(good), now=now)
check(got and got["src"].endswith("LL.jpg") and got["page"].endswith("/wiki/Leaping_Lizzy"), "photo: the wiki's page picture")
check(len(calls) == 1 and "Leaping_Lizzy" in calls[0] and "ffxiclopedia.fandom.com/api.php" in calls[0],
      "photo: only the wiki's API is asked, with the NM's name")
nms.photo_source("Leaping Lizzy", cache, opener(good), now=now)
check(len(calls) == 1, "photo: the answer is kept, not asked again")
check(nms.photo_source("Nobody", cache, opener({"query": {"pages": {"-1": {}}}}), now=now) is None, "photo: none on the wiki")
calls.clear()
nms.photo_source("Nobody", cache, opener(good), now=now + 3600)
check(not calls, "photo: a missing one is not asked again within a week")
bad = {"query": {"pages": {"1": {"thumbnail": {"source": "https://elsewhere.example/x.jpg"}}}}}
check(nms.photo_source("Elsewhere", cache, opener(bad), now=now) is None, "photo: only from the wiki's own picture server")


def offline(url):
    raise OSError("no internet")


check(nms.photo_source("Offline One", cache, offline, now=now) is None, "photo: offline, nothing (and asked again later)")
check("Offline One" not in json.load(open(cache)), "photo: an offline miss is not kept")

# ----------------------------------------------------------------- live and saved states
print("== states")
now = 1800000000
live = nms.parse_live(json.dumps({"time": now - 4, "every": 10, "nms": [[1, 1, 64, -300, 150, 0, 0, 52, 4200],
                                                                       [2, 0, 0, 0, 0, 900, 0, 0],
                                                                       [3, 0, 0, 0, 0, 0, 600, 0],
                                                                       [4, 0, 0, 0, 0, 0, 0, 0]]}), now)
check(live["ok"] and live["age"] == 4 and not live["stale"], "live file read, 4 s old")
check(nms.parse_live("{broken", now)["ok"] is False, "a broken live file is reported")
saved = nms.parse_saved([("[NMT]beat", now - 600), ("[NMT]2", now + 5000), ("[NMT]5", -1), ("[NMT]6", -2),
                         ("[NMC]3", now + 300), ("[NML]7", now + 1200), ("other", 4)])
check(saved["beat"] == now - 600 and saved["timer"] == {2: now + 5000, 5: -1, 6: -2}, "saved timers read")
check(saved["cooldown"] == {3: now + 300, 7: now + 1200}, "saved lottery cooldowns read")

s = nms.id_state(1, live, saved, now, 2, True)
check(s["s"] == "up" and s["hpp"] == 64 and s["x"] == -300 and s["src"] == "live", "live: up, with HP and position")
check(s["maxhp"] == 4200, "live: its max HP (nm_status.lua 2026-12-03)")
old = nms.parse_live(json.dumps({"time": now, "nms": [[1, 1, 50, 0, 0, 0, 0, 30]]}), now)
check(nms.id_state(1, old, saved, now, 2, True)["maxhp"] == 0, "live: a file from before max HP still reads")
check(nms.id_state(2, live, saved, now, 2, True) == {"s": "respawn", "left": 900, "src": "live"}, "live: respawn time")
check(nms.id_state(3, live, saved, now, 2, True)["s"] == "cooldown", "live: lottery cooldown")
check(nms.id_state(4, live, saved, now, 2, True)["s"] == "down", "live: nothing running")
check(nms.id_state(2, live, saved, now, 2, False)["src"] == "saved", "server stopped: the live file is not used")
s = nms.id_state(2, {"ok": False}, saved, now, 2, False)
check(s["s"] == "respawn" and s["left"] == 5000 and not s["paused"], "real time, server off: the saved due time counts down")
s = nms.id_state(2, {"ok": False}, saved, now, 1, False)
check(s["left"] == 5600 and s["paused"], "paused, server off: what was left at the last save")
check(nms.id_state(5, {"ok": False}, saved, now, 2, False)["s"] == "waiting", "saved -1: waiting its turn")
check(nms.id_state(6, {"ok": False}, saved, now, 2, False)["s"] == "up", "saved -2: up at the last save")
check(nms.id_state(7, {"ok": False}, saved, now, 2, False)["left"] == 1200, "saved script lottery cooldown")
check(nms.id_state(99, {"ok": False}, saved, now, 2, False)["s"] == "unknown", "nothing known")
stale = dict(live, stale=True)
check(nms.id_state(1, stale, saved, now, 2, True)["src"] == "saved", "a stale live file is not used")

check(nms.nm_state(timed, [{"s": "respawn", "left": 300}, {"s": "up", "hpp": 10}])["s"] == "up",
      "an NM with one of its mobs up is up")
check(nms.nm_state(timed, [{"s": "respawn", "left": 300}, {"s": "respawn", "left": 100}])["left"] == 100,
      "else the one coming first")
check(nms.nm_state(lotto, [{"s": "down", "src": "live"}])["s"] == "ready", "a lottery NM with no cooldown can pop")
# (2.67.0) the game clock: a game day is 3456 s from the Vana'diel epoch, a game hour 144 s
day0 = nms.VANA_EPOCH + 3456 * 1000   # 00:00 game time
check(nms.vana_clock(day0) == (0, 0) and nms.vana_clock(day0 + 144 * 7 + 108) == (7, 45), "game clock: 00:00, 07:45")
check(nms.vana_clock(1797188973) == (7, 58), "game clock: 07:58 at Earth 1797188973 (25 times as fast from the epoch)")
check(nms.in_hours(5, [18, 6]) and nms.in_hours(18, [18, 6]) and not nms.in_hours(6, [18, 6]) and not nms.in_hours(7, [18, 6]),
      "game hours past midnight: [18, 6) holds 05 and 18, not 06 or 07")
check(nms.in_hours(12, [10, 16]) and not nms.in_hours(16, [10, 16]), "game hours in one day: [10, 16)")
check(nms.until_hour(day0 + 144 * 7, 18) == 144 * 11 and nms.until_hour(day0 + 144 * 18, 18) == 0
      and nms.until_hour(day0 + 144 * 20, 6) == 144 * 10, "time until a game hour, past midnight too")
bts = dict(lotto, name="Black Triple Stars", hours=[18, 6])
st7 = nms.nm_state(bts, [{"s": "down", "src": "live"}], day0 + 144 * 7)
check(st7["s"] == "hours" and st7["left"] == 144 * 11 and st7["hours"] == [18, 6] and st7["src"] == "live",
      "07:00, a lottery NM out 18:00-06:00: out of its hours, 11 game hours to go: %s" % st7)
check(nms.nm_state(bts, [{"s": "cooldown", "left": 5000, "src": "live"}], day0 + 144 * 7)["s"] == "cooldown",
      "a cooldown ending after its hours start stays a cooldown")
check(nms.nm_state(bts, [{"s": "cooldown", "left": 60, "src": "live"}], day0 + 144 * 7)["s"] == "hours",
      "a cooldown ending before its hours start: out of its hours")
st20 = nms.nm_state(bts, [{"s": "down", "src": "live"}], day0 + 144 * 20)
check(st20["s"] == "ready" and st20["closes"] == 144 * 10, "20:00: can pop, its hours end in 10 game hours: %s" % st20)
check(nms.nm_state(bts, [{"s": "up", "hpp": 50, "src": "live"}], day0 + 144 * 7)["s"] == "up", "up stays up out of its hours")
check("closes" not in nms.nm_state(lotto, [{"s": "down", "src": "live"}], day0), "an NM without hours: no clock")
d = nms.describe(dict(bts, ph_hours=[[18, 4], [20, 6]]), st)
check(any(n.startswith("its placeholders are out only Vana'diel 18:00-04:00 or 20:00-06:00") for n in d["notes"]),
      "placeholders out only part of the NM's hours: a note: %s" % d["notes"])
check(not any(n.startswith("its placeholders") for n in nms.describe(dict(bts, ph_hours=[[18, 6]]), st)["notes"]),
      "placeholders out in the NM's own hours: no note")

server = os.path.join(tmp, "server")
os.makedirs(os.path.join(server, "log"))
nms.ask_live(server, now)
with open(os.path.join(server, "log", "nm_status.want")) as f:
    check(f.read().strip() == str(now), "asking for the live file writes the time into log/nm_status.want")
# (2026-12-06) placeholders: their ids on the second line, their live state back in "ph"
nms.ask_live(server, now, [17219885, 17219987])
with open(os.path.join(server, "log", "nm_status.want")) as f:
    check(f.read().split("\n")[:2] == [str(now), "17219885,17219987"], "the placeholder ids on the second line")
phl = nms.parse_live(json.dumps({"time": now - 4, "nms": [], "ph": [[17219885, 1, -100, 120, "Tremor_Ram"], [17219987, 0, 0, 0]]}), now)
check(phl["ph_by_id"] == {17219885: [1, -100, 120, "Tremor_Ram"], 17219987: [0, 0, 0, ""]}, "placeholders read: %s" % phl["ph_by_id"])
ram_nms = [{"name": "Stray Mary", "ph_ids": [5]}, {"name": "Rampaging Ram", "ph_ids": [17219885, 17219987]}, {"name": "Roc"}]
check(nms.ph_positions(ram_nms, phl) == {1: [[-100, 120, "Tremor Ram"]]}, "placeholder positions: only the spawned ones, by NM index, named")
check(nms.ph_positions(ram_nms, dict(phl, stale=True)) == {}, "a stale live file: no placeholder positions")
check(nms.ph_positions(ram_nms, live) == {}, "an add-on too old to send placeholders: none")
check(live["every"] == 10 and nms.parse_live(json.dumps({"time": now, "nms": []}), now)["every"] == 10,
      "live file: how often the server writes it (10 s when it does not say)")

print("== the NM log")
lines = "\n".join([json.dumps({"t": now - 30, "e": "spawn", "id": 17, "zone": 2, "name": "Orctrap", "lvl": 51}),
                   '{"t": %d, "e": "death", "id": 17' % (now - 20),            # (a line torn in half)
                   json.dumps({"t": now - 10, "e": "death", "id": 17, "zone": 2, "name": "Orctrap", "by": "Kenny", "who": "you"}),
                   json.dumps({"t": now - 5, "e": "weird", "id": 17}),
                   json.dumps({"t": now - 2, "e": "ph", "id": 500, "zone": 2, "name": "Orc_Grunt", "nm": 17,
                               "nmname": "Orctrap", "roll": "miss"}),
                   json.dumps({"t": now - 1, "e": "spawn", "id": 4242, "zone": 9, "name": "Some_Instance_NM"})])
evs = nms.parse_events(lines)
check([e["e"] for e in evs] == ["spawn", "death", "ph", "spawn"], "the NM log: known events, a torn line skipped")
check([e["t"] for e in nms.parse_events(lines, since=now - 10)] == [now - 2, now - 1], "the NM log: only after `since`")
check(len(nms.parse_events(lines, limit=2)) == 2 and nms.parse_events(lines, limit=2)[-1]["t"] == now - 1,
      "the NM log: the newest few")
check(nms.read_events(server) == ([], "no NM log yet: it starts when the map server runs with nm_events.lua (restart the server once)"),
      "no log file yet: why")
with open(os.path.join(server, "log", "nm_events.jsonl"), "w", encoding="utf-8") as f:
    f.write(lines + "\n")
check(len(nms.read_events(server)[0]) == 4, "the log file is read")
old_tail = nms.EVENTS_TAIL_BYTES
nms.EVENTS_TAIL_BYTES = len(lines) - 20   # (only the end is read: the first, cut line is dropped)
tail = nms.read_events(server)[0]
nms.EVENTS_TAIL_BYTES = old_tail
check(tail and tail[0]["t"] > now - 30, "a big log: only its end is read, the cut first line dropped")

# ----------------------------------------------------------------- kill and drop history (2026-12-05)
print("== kill and drop history")
evs2 = [{"t": 100, "e": "death", "id": 17, "by": "Kenny", "who": "you"},                    # (an old line: no mine)
        {"t": 200, "e": "death", "id": 17, "by": "Botty", "who": "bot", "mine": 0},
        {"t": 200, "e": "drop", "id": 17, "item": 926, "to": "Botty", "mine": 0},
        {"t": 300, "e": "death", "id": 17, "by": "Shantotto", "who": "squad", "mine": 1},
        {"t": 300, "e": "drop", "id": 17, "item": 15351, "to": "Kenny", "mine": 1},
        {"t": 300, "e": "drop", "id": 17, "item": 926, "to": "Kenny", "mine": 1},
        {"t": 300, "e": "drop", "id": 17, "item": 926, "to": "Kenny", "mine": 1},           # (two of one item at once)
        {"t": 300, "e": "spawn", "id": 17},
        {"t": 310, "e": "death", "id": 4242, "by": "Kenny", "who": "you", "mine": 1}]      # (not an NM of the list)
key_of = {17: "2:Orctrap"}.get
hist = {"t": 0, "nms": {}}
new = nms.add_history(hist, evs2, key_of)
check([(k, row[0]) for k, kind, row in new if kind == "kill"] == [("2:Orctrap", 100), ("2:Orctrap", 200), ("2:Orctrap", 300)],
      "history: every kill of an NM of the list, in order")
check(hist["nms"]["2:Orctrap"]["kills"][0] == [100, "Kenny", "you", 1], "history: an old death line by you counts as yours")
check(len(hist["nms"]["2:Orctrap"]["drops"]) == 4 and hist["t"] == 300, "history: drops kept, two of one item at once both kept")
check(nms.add_history(hist, evs2, key_of) == [], "history: the same log read again adds nothing")
more = evs2 + [{"t": 300, "e": "drop", "id": 17, "item": 926, "to": "Kenny", "mine": 1},
               {"t": 400, "e": "death", "id": 17, "by": "Kenny", "who": "you", "mine": 1}]
new2 = nms.add_history(hist, more, key_of)
check([(kind, row[0]) for _, kind, row in new2] == [("drop", 300), ("kill", 400)],
      "history: a third drop in the newest second and a later kill are new: %s" % new2)

nm_by = {"2:Orctrap": {"zone": 2, "name": "Orctrap", "drops": [["lizard_tail", 240], ["bounding_boots", 150]]}}
slug_of = {926: "lizard_tail", 15351: "bounding_boots"}.get
entries = {}
changed = nms.mark_from_history(entries, new, nm_by.get, slug_of, backfill=True)
e = entries.get("2:Orctrap") or {}
check(changed == ["2:Orctrap"] and e.get("kills") == 2, "auto mark: your 2 kills (you, your squad), not the bot's: %s" % e)
check(e.get("drops") == ["lizard_tail", "bounding_boots"], "auto mark: drops to you ticked, in the NM's order")
check(e.get("first") == nms.kill_day(100) and e.get("last") == nms.kill_day(300), "auto mark: first and last kill days")
entries = {"2:Orctrap": {"kills": 5, "drops": [], "first": "1960-01-01", "last": "1960-01-02"}}
nms.mark_from_history(entries, new, nm_by.get, slug_of, backfill=True)
check(entries["2:Orctrap"]["kills"] == 5 and entries["2:Orctrap"]["first"] == "1960-01-01"
      and entries["2:Orctrap"]["last"] == nms.kill_day(300),
      "auto mark, first read of the whole log: your own count kept when it is larger (no double count)")
entries = {"2:Orctrap": {"kills": 1, "drops": [], "first": "1960-01-01", "last": "1960-01-02"}}
nms.mark_from_history(entries, new, nm_by.get, slug_of, backfill=True)
check(entries["2:Orctrap"]["kills"] == 2, "auto mark, first read: the log's count when it is larger")
nms.mark_from_history(entries, new2, nm_by.get, slug_of)
check(entries["2:Orctrap"]["kills"] == 3 and entries["2:Orctrap"]["last"] == nms.kill_day(400),
      "auto mark after that: each new kill of yours adds one")
bot_only = [("2:Orctrap", "kill", [500, "Botty", "bot", 0])]
check(nms.mark_from_history({}, bot_only, nm_by.get, slug_of) == [], "a bot's kill marks nothing")
check(nms.mark_from_history({}, [("9:Nobody", "kill", [1, "Kenny", "you", 1])], nm_by.get, slug_of) == [],
      "an NM no longer in the list: nothing")
# (2026-12-06) your deaths to an NM: kept as "deaths", never marking the checklist
died = [{"t": 500, "e": "slain", "id": 17, "zone": 2, "name": "Orctrap", "player": "Kenny", "mine": 1},
        {"t": 520, "e": "slain", "id": 17, "zone": 2, "name": "Orctrap", "player": "Kenny", "mine": 1}]
hist3 = json.loads(json.dumps(hist))   # (a copy: the history file checks below expect the one without them)
new3 = nms.add_history(hist3, more + died, key_of)
check([(kind, row) for _, kind, row in new3] == [("slain", [500, "Kenny", 1]), ("slain", [520, "Kenny", 1])]
      and hist3["nms"]["2:Orctrap"]["deaths"] == [[500, "Kenny", 1], [520, "Kenny", 1]], "history: your deaths kept: %s" % new3)
check(nms.add_history(hist3, more + died, key_of) == [], "history: your deaths read again add nothing")
check(nms.mark_from_history({}, new3, nm_by.get, slug_of) == [], "your deaths do not mark the checklist")
check(nms.your_deaths(hist3) == {"2:Orctrap": 2} and nms.your_deaths(None) == {} and nms.your_deaths(hist) == {},
      "your deaths per NM, for the red cross: %s" % nms.your_deaths(hist3))
# (2.84.0, user 2026-12-22) your jobs and levels at your kills and deaths, kept beside the rows
check(nms.jobs_of({"me": "Kenny", "j": "WAR", "l": 75, "sj": "NIN", "sl": 37}) == ["Kenny", "WAR", 75, "NIN", 37]
      and nms.jobs_of({"player": "Kenny", "j": "BLM", "l": 12, "sj": "", "sl": 0}) == ["Kenny", "BLM", 12, "", 0]
      and nms.jobs_of({"by": "Kenny"}) is None, "jobs from a log line: kill (me), death (player), none on an old line")
check([nms.your_name("kill", [1, "Kenny", "you", 1]), nms.your_name("kill", [1, "Kenny (Carbuncle)", "pet", 1]),
       nms.your_name("kill", [1, "Shantotto", "squad", 1]), nms.your_name("slain", [1, "Kenny", 1])] == ["Kenny", "Kenny", None, "Kenny"],
      "your name in a row: your kill, your pet's master, none for a squad kill, the dead player")
withjobs = [{"t": 600, "e": "death", "id": 17, "by": "Chungy", "who": "bot", "mine": 1, "me": "Kenny", "j": "WAR", "l": 75, "sj": "NIN", "sl": 37},
            {"t": 610, "e": "slain", "id": 17, "player": "Kenny", "mine": 1, "j": "WAR", "l": 74, "sj": "NIN", "sl": 37},
            {"t": 620, "e": "death", "id": 17, "by": "Botty", "who": "bot", "mine": 0}]
hist4 = json.loads(json.dumps(hist3))
new4 = nms.add_history(hist4, more + died + withjobs, key_of)
rec4 = hist4["nms"]["2:Orctrap"]
check([(kind, row) for _, kind, row in new4] == [("kill", [600, "Chungy", "bot", 1]), ("slain", [610, "Kenny", 1]), ("kill", [620, "Botty", "bot", 0])],
      "history: rows keep their old shape with jobs on the line: %s" % new4)
check(rec4.get("jobs") == {"k|600|Chungy": ["Kenny", "WAR", 75, "NIN", 37], "d|610|Kenny": ["Kenny", "WAR", 74, "NIN", 37]},
      "history: jobs kept beside the rows, by kind, time and name: %s" % rec4.get("jobs"))
check(nms.add_history(hist4, more + died + withjobs, key_of) == [] and len(rec4["jobs"]) == 2, "history: jobs read again add nothing")
check(nms.your_deaths(hist4) == {"2:Orctrap": 3}, "your deaths still counted with jobs kept")
hfile = os.path.join(tmp, "hist", "nm_history.json")
check(nms.load_history(hfile) is None, "no history file: None (the first run reads the whole log)")
os.makedirs(os.path.dirname(hfile))
nms.save_history(hfile, hist)
check(nms.load_history(hfile) == {"t": 400, "nms": json.loads(json.dumps(hist["nms"]))}, "the history file is written and read back")

# a server with no NM log writes no history (so a later real log is counted against your marks, not on top)
bare = os.path.join(tmp, "bare-server")
os.makedirs(os.path.join(bare, "log"))
bare_ck = os.path.join(tmp, "bare-kit", "nm_checklist.json")
os.makedirs(os.path.dirname(bare_ck))
nms.save_checklist(bare_ck, {"2:Orctrap": {"kills": 3, "drops": [], "first": "1960-01-01", "last": "1960-01-01"}})
orc_data = os.path.join(tmp, "orc_data.json")
with open(orc_data, "w") as f:
    json.dump({"zones": {}, "items": items, "nms": [{"zone": 2, "name": "Orctrap", "kind": "timed", "ids": [17],
                                                     "drops": [["lizard_tail", 240]], "time": {}}]}, f)
bn = nms.Nms(bare, None, None, data_path=orc_data, checklist_path=bare_ck)
bn.sync_history()
check(not os.path.exists(os.path.join(tmp, "bare-kit", "nm_history.json")), "no NM log: no history file written")
nms.save_history(os.path.join(tmp, "bare-kit", "nm_history.json"), {"t": 0, "nms": {}})   # (as an older copy left it)
with open(os.path.join(bare, "log", "nm_events.jsonl"), "w", encoding="utf-8") as f:
    for t in (1000, 2000, 3000):
        f.write(json.dumps({"t": t, "e": "death", "id": 17, "by": "Kenny", "who": "you"}) + chr(10))
bn.sync_history()
check(nms.load_checklist(bare_ck)["2:Orctrap"]["kills"] == 3,
      "an empty history counts as none: your 3 marks and the log's 3 kills are the same 3, not 6")
# (2.84.0) the card's history: your jobs from the log line, else (older lines) the travel history's level and main job
orc = {"zone": 2, "name": "Orctrap"}
h0 = bn.history_of(orc)
check(all("you" not in k for k in h0["kills"]), "no travel history asked for (levels_at unset): no jobs, no error")
asked = []
def fake_levels(asks):
    asked.extend(asks)
    return [{"name": "Kenny", "lvl": 30, "job": "THF"} if t == 3000 else None for _, t, _ in asks]
bn.levels_at = fake_levels
with open(os.path.join(bare, "log", "nm_events.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"t": 4000, "e": "death", "id": 17, "by": "Shantotto", "who": "squad", "mine": 1, "me": "Kenny",
                        "j": "WAR", "l": 75, "sj": "NIN", "sl": 37}) + chr(10))
    f.write(json.dumps({"t": 4100, "e": "slain", "id": 17, "player": "Kenny", "mine": 1, "j": "WAR", "l": 75, "sj": "", "sl": 0}) + chr(10))
    f.write(json.dumps({"t": 4200, "e": "death", "id": 17, "by": "Botty", "who": "bot", "mine": 0}) + chr(10))
h1 = bn.history_of(orc)
you_of = {k["t"]: k.get("you") for k in h1["kills"]}
check(you_of[4000] == {"name": "Kenny", "job": "WAR", "lvl": 75, "sub": "NIN", "slvl": 37, "from": "log"},
      "card: a kill with jobs on its line: %s" % you_of[4000])
check(you_of[3000] == {"name": "Kenny", "job": "THF", "lvl": 30, "sub": "", "slvl": 0, "from": "trail"} and you_of[2000] is None
      and you_of[4200] is None, "card: older kills from the travel history (none when it has nothing), a bot's kill none: %s" % you_of)
check(h1["deaths"][0]["you"] == {"name": "Kenny", "job": "WAR", "lvl": 75, "sub": "", "slvl": 0, "from": "log"},
      "card: your death with its jobs: %s" % h1["deaths"])
check(sorted(asked) == [("Kenny", 1000, False), ("Kenny", 2000, False), ("Kenny", 3000, False)],
      "only your kills without jobs are asked for, with your name: %s" % asked)
bn.levels_at = lambda asks: 1 / 0
check(all("you" not in k for k in bn.history_of(orc)["kills"] if k["t"] < 4000), "the travel history failing: the history still shows")
del bn.levels_at

# ----------------------------------------------------------------- the whole thing and its routes
print("== the NM checklist")
jack = {"zone": 100, "name": "Jaggedy-Eared Jack",
        "drops": [["lizard_tail", 240], ["bounding_boots", 150], [None, 100, [["lizard_tail", 3], ["ice_shield", 1]]]]}
check(nms.nm_key(jack) == "100:Jaggedy-Eared Jack", "checklist key: zone and name")
check(nms.drop_slugs(jack) == ["lizard_tail", "bounding_boots", "ice_shield"], "every item an NM drops, groups too, once each")
e1 = nms.clean_entry({"kills": 1, "drops": []}, jack, None, today="2026-12-01")
check(e1 == {"kills": 1, "drops": [], "first": "2026-12-01", "last": "2026-12-01"}, "first kill: its day is first and last")
e2 = nms.clean_entry({"kills": 3, "drops": ["ice_shield", "bounding_boots"]}, jack, e1, today="2026-12-03")
check(e2["first"] == "2026-12-01" and e2["last"] == "2026-12-03", "more kills: last moves, first stays")
check(e2["drops"] == ["bounding_boots", "ice_shield"], "drops kept in the NM's own order")
e3 = nms.clean_entry({"kills": 3, "drops": []}, jack, e2, today="2026-12-05")
check(e3["last"] == "2026-12-03", "unticking a drop does not move the last kill's day")
check(nms.clean_entry({"kills": 0, "drops": ["lizard_tail"]}, jack, None)["kills"] == 1, "a drop got means beaten once at least")
check(nms.clean_entry({"kills": 0, "drops": []}, jack, e2) is None, "no kills, no drops: nothing kept")
for bad, why in (({"kills": -1}, "negative kills"), ({"kills": 1.5}, "a fraction"), ({"kills": True}, "true is not a number"),
                 ({"kills": 1, "drops": ["scorpion_harness"]}, "an item it does not drop"), ({"kills": 1, "drops": "x"}, "drops not a list"),
                 ([], "not an object")):
    try:
        nms.clean_entry(bad, jack, None)
        check(False, "refused: %s" % why)
    except ValueError:
        check(True, "refused: %s" % why)
ck_file = os.path.join(tmp, "ck", "nm_checklist.json")
check(nms.load_checklist(ck_file) == {}, "no checklist file: nothing beaten")
os.makedirs(os.path.dirname(ck_file))
nms.save_checklist(ck_file, {"100:Jaggedy-Eared Jack": e2})
check(nms.load_checklist(ck_file) == {"100:Jaggedy-Eared Jack": e2} and not os.path.exists(ck_file + ".tmp"),
      "the checklist file is written whole and read back")
with open(ck_file, "w") as f:
    f.write("{broken")
check(nms.load_checklist(ck_file) == {}, "an unreadable checklist file: nothing beaten (no crash)")

print("== pop items (2026-12-08)")
fp = {"kind": "forcepop", "name": "Chaos Elemental", "ids": [1],
      "time": {"pops": [{"npc": "qm1", "items": ["glowstone"], "kis": []}]}}
check(nms.describe(fp, st)["yours"] == "trade Glowstone to its ???", "force pop: trade the item to its ???: %s"
      % nms.describe(fp, st)["yours"])
fk = {"kind": "forcepop", "name": "X", "ids": [1], "time": {"pops": [{"npc": "Rabbit_Footprint", "items": [],
                                                                          "kis": ["MOONLIGHT_ORE"]}]}}
check(nms.describe(fk, st)["yours"] == "examine Rabbit Footprint with the key item Moonlight Ore", "force pop with a key item: %s"
      % nms.describe(fk, st)["yours"])
check(nms.title_case("early bird catches the wyrm") == "Early Bird Catches the Wyrm", "battlefield names in title case")
check("search=Red+Pondweed" in nms.item_link("Red Pondweed") and nms.item_link("x").startswith("https://www.bg-wiki.com/"),
      "an item's link: its BG-Wiki page through the wiki's search")
pop_file = os.path.join(tmp, "nm_data_pops.json")
with open(pop_file, "w") as f:
    json.dump({"zones": {"127": {"name": "Behemoth's Dominion", "exp": "Original", "open": True}},
               "items": {"savory_shank": [3342, "JA", "item", 1, 1, 0, 0, 0], "beastly_shank": [3341, "", "item", 1, 1, 0, 0, 0]},
               "uses": {"savory_shank": [["pop", "King Behemoth", 127, "???"]]},
               "sources": {"savory_shank": [["drop", "Behemoth", 127, 100.0, "Behemoth's Dominion"],
                                            ["drop", "Wild Sheep", 9, 50, "Far Away"], ["more", "drop", 3]],
                           "beastly_shank": [["battle", "horns of war", "Horlais Peak"],
                                             ["zeni", [2000, 5000], ["maroon seal"]],
                                             ["craft", "Cooking", 41, [[4509, "distilled_water"], [9, ""]]],
                                             ["shop", "Bajahb", "Aht Urhgan Whitegate", 120], ["fish", "Lake"],
                                             ["box", [26955, "behemoth_suit_+1"]]]},
               "nms": [{"zone": 127, "name": "Behemoth", "kind": "king", "ids": [1], "spawn": [],
                        "time": {"pops": [{"npc": "qm_behemoth", "items": ["beastly_shank"], "kis": []}]}},
                       {"zone": 127, "name": "King Behemoth", "kind": "king", "ids": [2], "spawn": [],
                        "time": {"pops": [{"npc": "qm_behemoth", "items": ["savory_shank"], "kis": ["SOME_KEY"]}]}}]}, f)
pn = nms.Nms(server, None, mp, data_path=pop_file, checklist_path=os.path.join(tmp, "ck_pops.json"))
pd = pn.detail(1)
pop = pd["pops"][0]
check(pop["npc"] == "???" and [i["name"] for i in pop["items"]] == ["Savory Shank"]
      and pop["items"][0]["uses"][0]["nm"] == "King Behemoth", "detail: the pop item with its own hover details")
src = pop["items"][0]["sources"]
check(src[0] == {"k": "drop", "mob": "Behemoth", "zone": 127, "rate": 10.0, "area": "Behemoth's Dominion", "i": 0}
      and src[1]["i"] is None and src[1]["area"] == "Far Away" and src[2] == {"k": "more", "n": 3},
      "detail: where to get it: monsters that drop it (an NM opens its card), then how many more")
check("search=Savory+Shank" in pop["items"][0]["link"], "detail: the pop item's wiki link")
check(pop["kis"] == [{"name": "Some Key", "link": nms.item_link("Some Key")}], "detail: a key item it needs, with its link")
bs = pn.sources_of("beastly_shank")
check([x["k"] for x in bs] == ["battle", "zeni", "craft", "shop", "fish", "box"], "every kind of source read back")
check(bs[0]["name"] == "Horns of War" and bs[1] == {"k": "zeni", "price": [2000, 5000], "seals": ["Maroon Seal"]}
      and bs[2]["with"] == ["Distilled Water", "Item #9"] and bs[3]["price"] == 120 and bs[5]["item"] == "Behemoth Suit +1",
      "sources: battlefield in title case, Zeni with seals, recipe ingredients by name, shop price, box item")
check(pn.detail(0)["pops"][0]["items"][0]["sources"][0]["k"] == "battle" and pn.sources_of("nothing") == [],
      "an item with no source: an empty list")

# (2.58.1) the card's chances: a notorious monster's own rate, and the common one for one listed only for its long timer
rate_server = os.path.join(tmp, "rate-server")
os.makedirs(os.path.join(rate_server, "settings", "default"))
with open(os.path.join(rate_server, "settings", "default", "map.lua"), "w") as f:
    f.write(chr(10).join(["xi.settings.map = {", "    DROP_RATE_MULTIPLIER = 2.0,", "    NM_DROP_RATE_MULTIPLIER = 20.0,", "}"]))
rate_file = os.path.join(tmp, "nm_rates.json")
with open(rate_file, "w") as f:
    json.dump({"zones": {}, "items": {}, "nms": [
        {"zone": 100, "name": "Marked", "kind": "timed", "ids": [1], "spawn": [], "time": {}, "drops": [["ice_shield", 10]]},
        {"zone": 100, "name": "Unmarked", "kind": "timed", "ids": [2], "spawn": [], "time": {}, "big": True, "drops": [["ice_shield", 10]]}]}, f)
rn = nms.Nms(rate_server, None, mp, data_path=rate_file, checklist_path=os.path.join(tmp, "ck_rates.json"))
marked, unmarked = rn.detail(0), rn.detail(1)
check((marked["drop_rule"], marked["drop_rate"], marked["drops"][0]["yours"]) == ("Notorious monster drops", 20.0, 20.0),
      "detail: a notorious monster's 1% drop at x20 = 20%")
check((unmarked["drop_rule"], unmarked["drop_rate"], unmarked["drops"][0]["yours"]) == ("Monster item drops", 2.0, 2.0),
      "detail: a monster not marked notorious keeps the common rate, 1% at x2 = 2%")

print("== the wide lists' drops, HP and behaviour")
list_file = os.path.join(tmp, "nm_lists.json")
with open(list_file, "w") as f:
    row = lambda i, **more: dict({"zone": 100, "name": "N%d" % i, "kind": "timed", "ids": [i], "spawn": [], "time": {}}, **more)
    many = [["thing_%d" % k, 10 + k] for k in range(12)]
    json.dump({"zones": {}, "items": {"ice_shield": items["ice_shield"], "bounding_boots": items["bounding_boots"]}, "nms": [
        row(1, hp=900, behave=["links"], drops=[["hide", 500], ["bounding_boots", 20], ["hide", 100],
                                                [None, 100, [["ice_shield", 1], ["hide", 3]]]]),
        row(2), row(3, drops=many, big=True)]}, f)
ln = nms.Nms(rate_server, None, mp, data_path=list_file, checklist_path=os.path.join(tmp, "ck_lists.json"))
got = ln.lists()
check(got["nms"][0] == {"hp": 900, "behave": ["links"], "drops": [["bounding_boots", 2.0, 20.0], ["ice_shield", 2.5, 25.0], ["hide", 50.0, 100.0]]},
      "equipment first, the rarest of it first; an item once, at its best chance; retail's chance and here: %s" % got["nms"][0])
check(1 not in got["nms"], "an NM with nothing to say is left out")
check([d[0] for d in got["nms"][2]["drops"]] == ["thing_%d" % k for k in range(11, 3, -1)] and got["nms"][2]["drops"][0][2] == 2.0,
      "other drops by their chance, no more than %d; a monster not marked notorious has the common rate" % ln.LIST_DROPS)
check(set(got["items"]) >= {"hide", "ice_shield", "thing_0"} and got["items"]["ice_shield"]["key"] and not got["items"]["hide"]["key"],
      "every item is described once")

print("== routes")
os.makedirs(os.path.join(server, "settings", "default"))
with open(os.path.join(server, "settings", "default", "main.lua"), "w") as f:
    f.write(default + "".join("    %s,%s" % (kv, chr(10)) for kv in ("RESTRICT_CONTENT = 1", "ENABLE_WOTG = 0")))
with open(os.path.join(server, "settings", "default", "map.lua"), "w") as f:
    f.write("xi.settings.map = {%s    DROP_RATE_MULTIPLIER = 2.0,%s}%s" % (chr(10), chr(10), chr(10)))
data_file = os.path.join(tmp, "nm_data.json")
with open(data_file, "w") as f:
    json.dump({"zones": {"2": {"name": "Carpenters' Landing", "exp": "Chains of Promathia", "open": True},
                         "100": {"name": "West Ronfaure", "exp": "Original", "open": True}},
               "items": items,
               "nms": [dict(lotto, zone=100, lvl=[9, 10], species="rabbit", jobs=["thf", "thf"], hp=230, behave=["links"],
                            drops=[["lizard_tail", 240], ["bounding_boots", 150], [None, 100, [["lizard_tail", 3], ["ice_shield", 1]]],
                                   [None, 100, [["lizard_tail", 3], ["ice_shield", 1]]], [None, 50, [["lizard_tail", 3], ["ice_shield", 1]]]],
                            steal=["lizard_tail"],
                            spawn=[{"id": 17187111, "area": [[-461, -277], [-455, -291], [-407, -223]], "y": -20}]),
                       {"zone": 100, "name": "Amanita", "kind": "timed", "ids": [99], "lvl": [5, 6], "content": "wotg",
                        "time": {"timer": None, "data": 3600}, "spawn": []},
                       {"zone": 2, "name": "Orctrap", "kind": "timed", "ids": [17], "lvl": [50, 52],
                        "time": {"timer": [3600, 3600]}, "spawn": [{"id": 17, "at": [600, -100], "y": 0}]}]}, f)
mon = wm.Monitor({"server_dir": server, "ffxi_client_dir": game}, perf_csv=os.path.join(tmp, "perf.csv"), atlas_dir=os.path.join(tmp, "atlas"))
mon.maps = mp
checklist_file = os.path.join(tmp, "nm_checklist.json")
mon.nms = nms.Nms(server, None, mp, data_path=data_file, checklist_path=checklist_file)
mon.status.server = lambda: {"up": True, "programs": {}, "all": True}
with open(os.path.join(server, "log", "nm_status.json"), "w") as f:
    json.dump({"time": int(time.time()), "every": 10, "nms": [[17187111, 1, 80, -440, -260, 0, 0, 10]]}, f)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]


def get(path):
    with urllib.request.urlopen(base + path, timeout=5) as res:
        return res.status, res.headers.get("Content-Type"), res.read()


nms.UPDATES["t1"] = ("7 Oct 2004", "the three wyrms", "https://example.org/history")
nms.UPDATES["t2"] = ("26 Feb 2004", "Dynamis", "https://example.org/area")
nms.NM_ADDED["2:Orctrap"] = "t1"
nms.AREA_ADDED[100] = "t2"   # West Ronfaure: its untagged NM takes the area's update, Amanita (wotg) keeps its own
_, _, body = get("/api/nms")
cat = json.loads(body)
check(len(cat["nms"]) == 3 and cat["maps_ok"], "/api/nms: every NM, maps available")
# (2.37.0) the World map's NM card: how it comes up with your rules, the same words as the NMs tab
_, _, body = get("/api/atlas/nm?zone=2&name=Orctrap")
an = json.loads(body)
orc = next(n for n in cat["nms"] if n["name"] == "Orctrap")
check(an["how"] and an["how"] == orc["yours"] and an["on"] is True and isinstance(an["notes"], list) and "kills" in an,
      "the atlas NM card gets how it comes up beside its history (%s)" % an.get("how"))
check(cat["nms"][2].get("added") == {"date": "7 Oct 2004", "update": "the three wyrms", "source": "https://example.org/history"}
      and cat["nms"][2]["exp"] == "cop" and cat["nms"][2]["need"] == "cop",
      "/api/nms: an NM's own date from a version update, filed under the expansion out by then")
check(cat["nms"][0].get("added", {}).get("date") == "26 Feb 2004" and cat["nms"][0]["exp"] == "rotz"
      and cat["nms"][0]["need"] == "orig" and "added" not in cat["nms"][1],
      "/api/nms: an area's update dates its untagged NMs (Feb 2004: Zilart's time, still needing no expansion), "
      "not one tagged with later content")
check(cat["nms"][1]["need"] == "wotg" and cat["nms"][2]["area_exp"] == "cop", "/api/nms: each NM's expansion ids")
check(cat["nms"][1]["exp"] == "wotg" and cat["nms"][1]["area_exp"] == "orig",
      "/api/nms: a monster tagged with later content counts as added then, in its older area")
check(cat["nms"][1]["on"] is False and "content is off" in cat["nms"][1]["yours"],
      "/api/nms: content switched off (RESTRICT_CONTENT): not on your server")
exps = {e["id"]: e for e in cat["expansions"]}
check(exps["rotz"]["logo"] and not exps["orig"]["logo"], "/api/nms: which logos the client has")
check(exps["wotg"]["on"] is False and exps["orig"]["on"] and exps["cop"]["on"], "/api/nms: releases on the server")
check(exps["toau"]["date"] == "20 Apr 2006", "/api/nms: each release's date")
check(cat["world_file"] is None, "/api/nms: no world map picture in this game folder")
check(cat["nms"][0]["yours"].startswith("1") and "spawn" not in cat["nms"][0], "/api/nms: words, no spawn areas")
_, _, body = get("/api/nms/live")
lv = json.loads(body)
check(lv["states"]["0"]["s"] == "up" and lv["states"]["0"]["hpp"] == 80, "/api/nms/live: the live state of an NM")
check(lv["counts"]["up"] == 1, "/api/nms/live: counts by state")
check(lv["settings"] == cat["settings"] and set(lv["settings"]) >= {"NM_TIMED_RESPAWN", "NM_TIMER_MODE"},
      "/api/nms/live: the RULES behind the times, as the list has them (the page asks for the list again when they change)")
_, _, body = get("/api/nms/events?since=0")
ev = json.loads(body)["events"]
check([e["e"] for e in ev] == ["spawn", "death", "ph", "spawn"], "/api/nms/events: the log, oldest first")
check(ev[0]["i"] == 2 and ev[0]["name"] == "Orctrap" and ev[0]["lvl"] == 51, "/api/nms/events: an NM of the list, by its index")
check(ev[1]["by"] == "Kenny" and ev[1]["who"] == "you", "/api/nms/events: who killed it")
check(ev[2]["i"] == 2 and ev[2]["ph"] == "Orc Grunt" and ev[2]["roll"] == "miss", "/api/nms/events: a placeholder names its NM")
check(ev[3]["i"] is None and ev[3]["name"] == "Some Instance NM", "/api/nms/events: a mob not on the list keeps its own name")
_, _, body = get("/api/nms/events?since=%d" % (now - 3))
check(len(json.loads(body)["events"]) == 2, "/api/nms/events?since=: only newer events")
# (2026-12-05) the history: the log's kill by you marked Orctrap beaten by itself, and its card shows the kill
check(json.loads(body)["history"], "/api/nms/events: the history stamp")
_, _, body = get("/api/nms/checklist")
check(json.loads(body)["nms"].get("2:Orctrap", {}).get("kills") == 1, "your kill in the log marked Orctrap beaten by itself")
check(os.path.isfile(os.path.join(tmp, "nm_history.json")), "the history is kept beside the checklist")
with open(os.path.join(server, "log", "nm_events.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"t": now + 5, "e": "death", "id": 17, "zone": 2, "name": "Orctrap", "by": "Kenny", "who": "you", "mine": 1}) + "\n")
    f.write(json.dumps({"t": now + 5, "e": "drop", "id": 17, "zone": 2, "name": "Orctrap", "item": 926, "to": "Kenny", "mine": 1}) + "\n")
_, _, body = get("/api/nms/events?since=%d" % now)
evd = json.loads(body)["events"]
check([x["e"] for x in evd] == ["death", "drop"] and evd[1]["item"] == "Lizard Tail" and evd[1]["to"] == "Kenny",
      "/api/nms/events: a drop with the item's name and whose pool: %s" % evd)
_, _, body = get("/api/nms/checklist")
check(json.loads(body)["nms"]["2:Orctrap"]["kills"] == 2, "a new kill of yours: one more")
_, _, body = get("/api/nms/detail?i=2")
hh = json.loads(body)["history"]
check(hh["kill_count"] == 2 and hh["mine_count"] == 2 and hh["kills"][0]["t"] == now + 5 and hh["kills"][0]["by"] == "Kenny",
      "/api/nms/detail: the NM's kills, newest first: %s" % hh["kills"])
check(hh["drop_count"] == 1 and hh["drops"][0]["name"] == "Lizard Tail" and hh["drops"][0]["mine"],
      "/api/nms/detail: the NM's drops with names")
try:
    get("/api/nms/events?since=soon")
    check(False, "/api/nms/events: a bad since is refused")
except urllib.error.HTTPError as e:
    check(e.code == 400, "/api/nms/events: a bad since is refused")
_, _, body = get("/api/nms/area?zone=2")
ar = json.loads(body)
check(ar["spawns"][0]["map"] == 1 and ar["spawns"][0]["poly"] is None, "/api/nms/area: a fixed spot placed on its floor")
check(mon.nms.floor_heights(2) == {1: [0]} and mon.nms.floor_heights(100) == {} and mon.nms.floor_heights(55) == {},
      "floor_heights: the spawn heights by floor; none for an area with one map or no NMs (2.17.0)")
# (2.11.1) placements are kept on disk: a fresh start reads them back instead of decoding and scoring the floors
places_file = os.path.join(tmp, "cache", "places.json")
check(os.path.isfile(places_file) and "2" in json.load(open(places_file, encoding="utf-8"))["zones"],
      "the area's placements are kept in the cache folder")
again = nms.Nms(server, None, mp, data_path=data_file, checklist_path=checklist_file)
orig_scores = mp.scores
mp.scores = lambda *a: (_ for _ in ()).throw(AssertionError("worked out again"))
try:
    check(again.area(2) == ar, "a fresh start takes the kept placements, nothing worked out again")
finally:
    mp.scores = orig_scores
with open(places_file, encoding="utf-8") as f:
    kept = json.load(f)
kept["key"] = "made from other data"
with open(places_file, "w", encoding="utf-8") as f:
    json.dump(kept, f)
worked = []
mp.scores = lambda *a: worked.append(1) or orig_scores(*a)
try:
    other = nms.Nms(server, None, mp, data_path=data_file, checklist_path=checklist_file)
    check(other.area(2) == ar and worked, "placements kept from other data are worked out again")
finally:
    mp.scores = orig_scores
# (2.40.1) only the spawns are in the key: a card's text changing (2.38.1, 2.39.0) keeps the placements
with open(data_file, encoding="utf-8") as f:
    nm_data = json.load(f)


def key_of(change):
    d = json.loads(json.dumps(nm_data))
    change(d)
    path = os.path.join(tmp, "nm_data_key.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return nms.Nms(server, None, mp, data_path=path, checklist_path=checklist_file).places_signature()


base_key = key_of(lambda d: None)
spawned = next(nm for nm in nm_data["nms"] if nm.get("spawn"))
check(key_of(lambda d: d["nms"][nm_data["nms"].index(spawned)].update({"notes": ["a new line on the card"], "pops": ["x"]})) == base_key
      and key_of(lambda d: d.setdefault("items", {}).update({"new_item": {"id": 1}})) == base_key,
      "(2.40.1) the placements' key is the same after a change to the cards' text or the items")
check(key_of(lambda d: d["nms"][nm_data["nms"].index(spawned)]["spawn"][0].update({"y": 12345})) != base_key
      and key_of(lambda d: d["nms"].insert(0, {"zone": 1, "name": "first", "spawn": []})) != base_key,
      "(2.40.1) and different after a spawn changes or the NMs' order (placements name an NM by its index)")
# (2.63.0) inner areas: a dungeon or battlefield whose zone lines all lead to one dungeon is listed after it
inner = nms.inner_areas({"147": [[109, 1], [148, 15], [148, 15]], "148": [[147, 0]], "139": [[142, 0]], "193": [[102, 0]],
                         "1": [[2, 0]], "2": [[1, 0]], "23": [[22, 0]], "142": [[100, 0], [139, 0]]},
                        {147: "dungeon", 148: "dungeon", 109: "field", 139: "battlefield", 142: "dungeon", 193: "dungeon",
                         102: "field", 1: "dungeon", 2: "dungeon", 22: "dungeon", 23: "battlefield", 100: "field"})
check(inner == {148: 147, 139: 142, 23: 22},
      "(2.63.0) inner_areas: Qulun Dome after Beadeaux, a battlefield after its dungeon; not a dungeon off a field, not two "
      "dungeons that only lead to each other, not a dungeon whose one way out is a battlefield: %s" % inner)
real = nms.load_inner_areas()
check(real.get(148) == 147 and real.get(150) == 149 and 193 not in real,
      "(2.63.0) from the atlas's own files: Qulun Dome after Beadeaux, Monastic Cavern after Davoi, Ordelle's Caves by name")
# (2.63.0) Za'Dha Adamantking (Qulun Dome) runs a script named after it, not its template: shown, with the other kings
kings = {(n["zone"], n["name"]): n for n in nms.load_data()["nms"]}
zadha = kings.get((148, "ZaDha Adamantking QD")) or {}
check(zadha.get("kind") == "timed" and "Diamond Quadav" in zadha.get("how", "")
      and all("Takes the place of" in (kings.get(k) or {}).get("how", "") for k in ((150, "Overlord Bakgodek"), (151, "Tzee Xicu the Manifest"))),
      "(2.63.0) Za'Dha Adamantking is in the open-world lists, and the three beastman kings say how they take their placeholder's place")
# (2.60.4) a change to the floor rules (world_monitor_maps.py) works the placements out again: 2.60.3 kept the old ones
orig_digest = nms.Nms.__dict__["floor_rules_digest"]   # (the staticmethod itself)
try:
    nms.Nms.floor_rules_digest = staticmethod(lambda: "other floor rules")
    check(key_of(lambda d: None) != base_key, "(2.60.4) the placements' key changes with the floor rules' code")
finally:
    nms.Nms.floor_rules_digest = orig_digest
check(len(nms.Nms.floor_rules_digest()) == 40 and key_of(lambda d: None) == base_key,
      "(2.60.4) and stays the same while that code does")
warm = nms.Nms(server, None, mp, data_path=data_file, checklist_path=checklist_file)
warm.places_key = None
os.remove(places_file)
mp.decoded.clear()      # (the pictures decoded above: only the run's own are let go)
n_warm = warm.warm_places(pause=0)
check(n_warm >= 1 and os.path.isfile(places_file) and not mp.decoded,
      "the start's background run works out every area, keeps them, and lets go of the decoded pictures")
status, ctype, body = get("/api/map?file=%d" % (0x14C0 + 372))
check(status == 200 and ctype == "image/png" and body.startswith(b"\x89PNG"), "/api/map: the picture as a PNG")
try:
    get("/api/map?file=99")
    check(False, "/api/map: a file that is not a map is refused")
except urllib.error.HTTPError as e:
    check(e.code == 404, "/api/map: a file that is not a map is refused")
status, ctype, body = get("/api/map?file=%d&size=512&v=game" % (0x14C0 + 372))
check(status == 200 and body.startswith(b"\x89PNG"), "/api/map: size=512 for the small maps")
try:
    get("/api/map?file=%d&size=4000" % (0x14C0 + 372))
    check(False, "/api/map: another size is refused")
except urllib.error.HTTPError as e:
    check(e.code == 400, "/api/map: another size is refused")
_, _, body = get("/")
check(b'data-view="nms"' in body and b'id="nm-map"' in body, "the page has the NMs tab")
status, ctype, body = get("/api/logo?exp=rotz")
check(status == 200 and ctype == "image/png" and struct.unpack(">II", body[16:24]) == (240, 48),
      "/api/logo: Rise of the Zilart's strip of the Japanese logo texture, 240 x 48")
try:
    get("/api/logo?exp=nope")
    check(False, "/api/logo: an unknown expansion is refused")
except urllib.error.HTTPError as e:
    check(e.code == 404, "/api/logo: an unknown expansion is refused")
# (2.10.8) a logo made once is kept on disk: a fresh start serves it from there, without the client's file
kept = os.path.join(tmp, "cache", "logo-rotz-ja.png")
check(os.path.isfile(kept) and open(kept, "rb").read() == body, "/api/logo: the logo is kept in the cache folder")
check(not os.path.exists(os.path.join(tmp, "cache", "logo-orig-ja.png")), "a logo the client does not have is not kept")
fresh = maps.Maps(os.path.join(tmp, "no-client"), cache_dir=os.path.join(tmp, "cache"), table=table)
check(fresh.logo("rotz") == body, "a fresh start takes the kept logo, with no client file read")
_, _, body = get("/api/nms/detail?i=0")
dt = json.loads(body)
check(dt["hp"] == 230 and dt["behave"] == ["links"] and dt["steal"][0]["name"] == "Lizard Tail", "/api/nms/detail: HP, behaviour, steal")
check(dt["drops"][0]["slug"] == "bounding_boots" and dt["drops"][0]["rate"] == 15.0, "/api/nms/detail: key drops first, rate in %")
check(dt["drop_rule"] == "Monster item drops" and dt["drop_rate"] == 2.0 and dt["drops"][0]["yours"] == 30.0 and dt["drops"][0]["th"] == [60.0, 80.0, 85.0, 90.0],
      "/api/nms/detail: your chance (Monster item drops x2) and with TH1 to TH4: %s" % dt["drops"][0])
grp = [x for x in dt["drops"] if x.get("group")][0]
check(abs(grp["items"][0]["rate"] - 7.5) < 0.01 and abs(grp["items"][1]["rate"] - 2.5) < 0.01,
      "/api/nms/detail: a 'one of' group shares its chance by weight")
check(grp["yours"] == 20.0 and abs(grp["items"][0]["yours"] - 15.0) < 0.01,
      "/api/nms/detail: a group's own chance and its items' shares on your world")
grps = [x for x in dt["drops"] if x.get("group")]
check(len(grps) == 1 and [r["rate"] for r in grps[0]["rolls"]] == [10.0, 10.0, 5.0] and grps[0]["key"]
      and [r["rate"] for r in grps[0]["items"][0]["rolls"]] == [7.5, 7.5, 3.75],
      "/api/nms/detail: the same set listed again, at any rate, is one row with each roll's chances: %s" % grps[0].get("rolls"))
check("rolls" not in dt["drops"][0], "/api/nms/detail: an entry listed once has no rolls")
check("bg-wiki.com" in dt["links"]["bgwiki"], "/api/nms/detail: wiki links")
mon.nms.photo = lambda i: {"src": "https://static.wikia.nocookie.net/x.jpg", "page": "p"} if i == 0 else None
_, _, body = get("/api/nms/photo?i=0")
check(json.loads(body)["src"].endswith("x.jpg"), "/api/nms/photo: where the photo is")
_, _, body = get("/api/nms/photo?i=1")
check(json.loads(body)["src"] is None, "/api/nms/photo: no photo")
status, _, _ = get("/nms.js")
check(status == 200, "the page's nms.js is served")
for name in ("nms-own.js", "nm-state.js", "nm-text.js"):
    check(get("/" + name)[0] == 200, "the page's %s is served" % name)

host = "127.0.0.1:%d" % httpd.server_address[1]


def post(path, body, headers):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers=dict({"Content-Type": "application/json"}, **headers))
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


page = {"X-World-Monitor": "checklist", "Origin": "http://" + host}
check(cat["nms"][0]["key"] == "100:Jaggedy-Eared Jack", "/api/nms: each NM's checklist key")
check(set(json.loads(get("/api/nms/checklist")[2])["nms"]) == {"2:Orctrap"},
      "/api/nms/checklist: only what the log marked by itself (your kills of Orctrap)")
code, out = post("/api/nms/checklist", {"key": "100:Jaggedy-Eared Jack", "kills": 2, "drops": ["bounding_boots"]}, page)
check(code == 200 and out["entry"]["kills"] == 2 and out["entry"]["drops"] == ["bounding_boots"], "POST: an NM marked beaten with a drop")
check(json.loads(get("/api/nms/checklist")[2])["nms"]["100:Jaggedy-Eared Jack"]["kills"] == 2, "GET: the mark is read back")
with open(checklist_file, encoding="utf-8") as f:
    check(json.load(f)["nms"]["100:Jaggedy-Eared Jack"]["drops"] == ["bounding_boots"], "the mark is in nm_checklist.json")
code, _ = post("/api/nms/checklist", {"key": "100:Jaggedy-Eared Jack", "kills": 1}, {"Origin": "http://" + host})
check(code == 403, "POST: refused without the page's header")
code, _ = post("/api/nms/checklist", {"key": "100:Jaggedy-Eared Jack", "kills": 1}, dict(page, Origin="http://evil.example"))
check(code == 403, "POST: refused from another site")
code, out = post("/api/nms/checklist", {"key": "100:Nobody", "kills": 1}, page)
check(code == 400 and "no such NM" in out["error"], "POST: an unknown NM is refused")
code, out = post("/api/nms/checklist", {"key": "2:Orctrap", "kills": 1, "drops": ["bounding_boots"]}, page)
check(code == 400, "POST: a drop of another NM is refused")
code, out = post("/api/nms/checklist", {"key": "100:Jaggedy-Eared Jack", "kills": 0, "drops": []}, page)
check(code == 200 and out["entry"] is None and "100:Jaggedy-Eared Jack" not in json.loads(get("/api/nms/checklist")[2])["nms"],
      "POST: unticked, the NM leaves the list")
httpd.shutdown()

# ----------------------------------------------------------------- the page's helpers (Node)
print("== nms.js helpers")
node = shutil.which("node")
if not node:
    print("(Node is not installed: nms.js helpers not checked)")
else:
    script = r"""
globalThis.location = { hash: '' };
const page = Object.assign({}, ...await Promise.all(process.argv.slice(2).map((url) => import(url))));
const out = {
  clock: [page.clock(42), page.clock(600), page.clock(3900), page.clock(200000)],
  lvl: [page.levelText([9, 10]), page.levelText([75, 75]), page.levelText(null)],
  up: page.stateText({ s: 'up', hpp: 64, count: 2 }, 'timed'),
  soon: page.stateText({ s: 'respawn', left: 120 }, 'timed'),
  paused: page.stateText({ s: 'cooldown', left: 7200, paused: true }, 'lottery'),
  none: page.stateText(null, 'lottery'),
  hours: page.stateText({ s: 'hours', left: 1584, hours: [18, 6] }, 'lottery'),
  readyUntil: page.stateText({ s: 'ready', closes: 1440, hours: [18, 6] }, 'lottery'),
  vclock: [page.vanaClock(1797188973).text, page.vanaClock(1009810800 + 3456 * 1000 + 144 * 23).text],
  keep: [
    page.keepNm({ exp: 'orig', kind: 'timed', name: 'Argus', species: 'bat', i: 0 }, { exps: new Set(['orig']), kinds: new Set(['timed']), q: 'arg' }),
    page.keepNm({ exp: 'wotg', kind: 'timed', name: 'Argus', i: 0 }, { exps: new Set(['orig']), kinds: new Set(['timed']), q: '' }),
    page.keepNm({ exp: 'orig', kind: 'quest', name: 'Argus', i: 0 }, { exps: new Set(['orig']), kinds: new Set(['timed']), q: '' }),
  ],
  rates: [page.rateText(24), page.rateText(1.5), page.rateText(0.1), page.rateText(0.25)],
  rolls: [page.rollsMark({ rolls: [{}, {}] }), page.rollsMark({}), Math.round(page.atLeastOnce([10, 10]) * 10) / 10, page.atLeastOnce([25, 2.5]),
    page.chanceCells({ rate: 100, yours: 100, th: [100, 100, 100, 100],
      rolls: [{ rate: 100, yours: 100, th: [100, 100, 100, 100] }, { rate: 10, yours: 20, th: [12, 15, 16.5, 18] }] }),
    page.chanceCells({ rate: 4.5, yours: 4.5, th: [], rolls: [{ rate: 4.5, yours: 4.5, th: [] }, { rate: 4.5, yours: 4.5, th: [] }] })],
  drop: [page.eventView({ e: 'drop', item: 'Empress Hairpin', to: 'Naruto', mine: 1 }), page.eventView({ e: 'drop', item: 'Insect Wing', to: 'Botty', mine: 0 })],
  hist: page.historyHtml({ kills: [{ t: 1800000000, by: 'Naruto', who: 'you', mine: true }, { t: 1799990000, by: 'Botty', who: 'bot', mine: false }],
    drops: [{ t: 1800000000, item: 13916, name: 'Empress Hairpin', to: 'Naruto', mine: true }], kill_count: 12, mine_count: 11, drop_count: 1 }, 1),
  histNone: page.historyHtml({ kills: [], drops: [], kill_count: 0, drop_count: 0 }),
  histDied: page.historyHtml({ kills: [], drops: [], deaths: [{ t: 1800000000, player: 'Naruto', mine: true }], kill_count: 0, drop_count: 0, death_count: 3 }, 1),
  histJobs: page.historyHtml({ kills: [{ t: 1800000000, by: 'Chungy', who: 'bot', mine: true, you: { name: 'Naruto', job: 'WAR', lvl: 75, sub: 'NIN', slvl: 37, from: 'log' } }],
    drops: [], deaths: [{ t: 1800000000, player: 'Naruto', mine: true, you: { name: 'Naruto', job: 'BLM', lvl: 30, sub: '', slvl: 0, from: 'trail' } }],
    kill_count: 1, mine_count: 1, drop_count: 0, death_count: 1 }),
  jobs: [page.jobsHtml({ name: 'Naruto', job: 'WAR', lvl: 75, sub: 'NIN', slvl: 37, from: 'log' }, 'Naruto'),
    page.jobsHtml({ name: 'Naruto', job: 'WAR', lvl: 75, sub: '', slvl: 0, from: 'log' }, 'Naruto'),
    page.jobsHtml({ name: 'Naruto', job: 'THF', lvl: 30, sub: '', slvl: 0, from: 'trail' }, 'Naruto'), page.jobsHtml(null), page.jobsHtml({})],
  deaths: [page.deathsText(null), page.deathsText({ death_count: 0 }), page.deathsText({ death_count: 3, deaths: [{ t: 1800000000, player: 'Naruto' }] }), page.deathsText({ death_count: 1, deaths: [] })],
  slain: page.eventView({ e: 'slain', player: 'Naruto', name: 'Rampaging Ram' }),
  tally: [page.tallyHtml({ kills: 2 }, 1), page.tallyHtml({ kills: 1 }, 0), page.tallyHtml(null, 3), page.tallyHtml(null, 0), page.tallyHtml({ kills: 0 }, undefined)],
  lost: [page.isLost(null, 2), page.isLost({ kills: 1 }, 2), page.isLost(null, 0), page.isLost(null, undefined)],
  ph: [page.phText({ ph: [{ name: 'Damselfly', lvl: [21, 22] }, { name: 'Bogy', lvl: null }] }), page.phText({ ph: [{ name: 'Damselfly', lvl: [21, 22] }] }, true), page.phText({})],
  chance: [page.chanceCells({ rate: 15, yours: 30, th: [60, 80, 85, 90] }), page.chanceCells({ rate: 15, yours: 15, th: [] }), page.chanceCells({})],
  labels: page.placeLabels([{ x: 200, y: 200, text: 'Amanita' }, { x: 202, y: 201, text: 'Fungus Beetle' }, { x: 300, y: 400, text: 'Lone' }, { x: 505, y: 100, text: 'Near the edge' }]),
  avoid: page.placeLabels([{ x: 100, y: 100, text: 'Argus' }], 512, 6.6, 13, [{ x: 105, y: 90, w: 80, h: 20 }]),
  spots: page.markSpots([{ i: 1, c: [10, 10] }, { i: 2, c: [20, 20] }, { i: 1, c: [30, 30] }, { i: 3, c: [40, 40] }], { 1: [99, 98] })
    .map((s) => [s.sp.i, s.c, s.live]),
  pixel: page.mapPixel({ scale: 2, offX: 10, offY: -20 }, 100, 50),
  phLabel: [page.phLabel({ name: 'Rampaging Ram', ph: [{ name: 'Tremor Ram' }] }, 'Tremor Ram'), page.phLabel({ name: 'Rampaging Ram', ph: [{ name: 'Tremor Ram' }] }, ''),
    page.phLabel({ name: 'Leaping Lizzy', ph: [{ name: 'Rock Lizard' }, { name: 'Ice Lizard' }] }, '')],
  bubble: [page.bubbleText(page.countText(4, 45), 18, 9.5), page.bubbleText(page.countText(0, 45), 18, 9.5), page.bubbleText(page.countText(1, 61), 8, 9.5)],
  next: [page.nextEntry(null, 'toggle'), page.nextEntry({ kills: 2, drops: ['a'] }, 'toggle'), page.nextEntry({ kills: 2, drops: ['a'] }, 'more'),
    page.nextEntry({ kills: 1, drops: [] }, 'less'), page.nextEntry(null, 'drop', 'a'), page.nextEntry({ kills: 3, drops: ['a', 'b'] }, 'drop', 'a')],
  doneText: [page.doneText(null), page.doneText({ kills: 1, first: '2026-12-01', last: '2026-12-01' }), page.doneText({ kills: 4, first: '2026-12-01', last: '2026-12-03' })],
  doneKeep: ['all', 'todo', 'beaten'].map((done) => [{ key: 'a', exp: 'orig', kind: 'timed', name: 'A', i: 0 }, { key: 'b', exp: 'orig', kind: 'timed', name: 'B', i: 1 }]
    .filter((n) => page.keepNm(n, { exps: new Set(['orig']), kinds: new Set(['timed']), q: '', done }, { a: { kills: 1 } })).map((n) => n.key).join('')),
  addedWhen: [page.addedWhen({ added: { date: '7 Oct 2004', update: 'the three wyrms', source: 's' } }, { date: '16 May 2002' }),
    page.addedWhen({}, { date: '16 May 2002' }), page.addedWhen({}, undefined)],
  beaten: page.beatenCount([{ key: 'a' }, { key: 'b' }, { key: 'c' }], { a: { kills: 2 }, c: { kills: 0 } }),
  evView: [page.eventView({ e: 'spawn', lvl: 51 }), page.eventView({ e: 'death', by: 'Kenny', who: 'you' }),
    page.eventView({ e: 'death', by: 'Botty', who: 'bot' }), page.eventView({ e: 'death' }), page.eventView({ e: 'despawn' }),
    page.eventView({ e: 'despawn', why: 'dawn' }),
    page.eventView({ e: 'ph', ph: 'Orc Grunt', name: 'Orctrap', roll: 'pop' }), page.eventView({ e: 'ph', ph: 'Orc Grunt', name: 'Orctrap', roll: 'miss' }),
    page.eventView({ e: 'ph', ph: 'Orc Grunt', name: 'Orctrap', roll: 'cooldown' }), page.eventView({ e: 'ph', ph: 'Orc Grunt', name: 'Orctrap', roll: 'up' })],
  evWhy: [page.eventView({ e: 'despawn', why: 'idle', idle: 180, up: 180 }), page.eventView({ e: 'despawn', why: 'weather', up: 60 }),
    page.eventView({ e: 'despawn', up: 600 })],
  evSpawn: [page.eventView({ e: 'spawn', lvl: 51 }, { kind: 'timed' }),
    page.eventView({ e: 'spawn', lvl: 30 }, { kind: 'lottery' }, { ph: 'Rock Lizard' }),
    page.eventView({ e: 'spawn', lvl: 28 }, { kind: 'linked', yours: 'Appears at 03:00 and 15:00. Leaves after 3.5 minutes.' }),
    page.eventView({ e: 'spawn' }, { kind: 'forcepop', yours: 'at the ???: a pot of honey' }), page.eventView({ e: 'spawn', lvl: 9 }, { kind: 'quest' }),
    page.eventView({ e: 'spawn', lvl: 80 }, { kind: 'timed', has_how: true, yours: 'Once 1 min has passed, it comes out in sand storms. Leaves when it ends.' })],
  now: (() => {
    const list = [0, 1, 2, 3, 4].map((i) => ({ i }));
    page.S.live = { states: { 0: { s: 'up' }, 1: { s: 'respawn', left: 60 }, 2: { s: 'respawn', left: 9000 }, 3: { s: 'ready' }, 4: { s: 'cooldown' } }, counts: { up: 3 } };
    const out = [page.numbers(list).map((x) => [x.key, x.n]), page.numbers(list)[0].title, page.isNow('up', { i: 9 }), list.map(page.rank), page.upCount(list)];
    page.S.live = null;
    return [...out, page.numbers(list).map((x) => x.n), page.stateNote({ i: 0, kind: 'timed' })];
  })(),
  pops: (() => {
    const pop = { t: 100, e: 'ph', i: 7, roll: 'pop', ph: 'Rock Lizard' };
    const late = { t: 200, e: 'spawn', i: 7 };
    const again = { t: 300, e: 'spawn', i: 7 };
    const miss = { t: 400, e: 'ph', i: 8, roll: 'miss' };
    const other = { t: 410, e: 'spawn', i: 8 };
    const old = { t: 500, e: 'ph', i: 9, roll: 'pop' };
    const tooLate = { t: 5000, e: 'spawn', i: 9 };
    const m = page.popsBySpawn([pop, late, again, miss, other, old, tooLate]);
    return [m.get(late) === pop, m.has(again), m.has(other), m.has(tooLate)];
  })(),
  merge: (() => {
    const list = [{ t: 5, e: 'spawn', i: 1, zone: 2, name: 'A' }];
    const added = page.mergeEvents(list, [{ t: 5, e: 'spawn', i: 1, zone: 2, name: 'A' }, { t: 4, e: 'death', i: 1, zone: 2, name: 'A' }, { t: 9, e: 'ph', i: 1, zone: 2, name: 'A', ph: 'P', roll: 'miss' }], 2);
    return { added: added.length, ts: list.map((e) => e.t) };
  })(),
  deltas: [page.worldDeltas(null, { R: { up: 1, nms: 3 } }), page.worldDeltas({ R: { up: 1, nms: 3 }, S: { up: 2, nms: 2 }, T: { up: 0, nms: 1 } },
    { R: { up: 2, nms: 3 }, S: { up: 0, nms: 2 }, T: { up: 0, nms: 1 }, U: { up: 1, nms: 1 } })],
  nextIn: [page.nextUpdateIn({ ok: true, time: 100, every: 10 }, 104), page.nextUpdateIn({ ok: true, time: 100, every: 10 }, 112),
    page.nextUpdateIn({ ok: true, time: 100 }, 140), page.nextUpdateIn({ ok: false }, 100), page.nextUpdateIn(null, 100)],
  you: [page.playersOn([{ zone: 1, map: 0, c: [1, 2] }, { zone: 1, map: 1, c: [3, 4] }, { zone: 2, map: 0, c: [5, 6] }, { zone: 1, map: 0 }], 1, 0).length,
    page.youText({ name: 'Kenny', grid: 'G-8' }, false, 'La Theine Plateau'), page.youText({ name: 'Kenny', grid: '' }, true, 'Ghelsba'),
    page.youText({ name: 'Kenny', grid: 'G-8', seen: 1000 }, false, 'La Theine Plateau', 1000 + 7300)],
  upNow: page.upNow([{ i: 0, zone: 2, name: 'Bo', exp: 'orig' }, { i: 1, zone: 1, name: 'Cy', exp: 'wotg' }, { i: 2, zone: 1, name: 'Al', exp: 'orig' },
    { i: 3, zone: 3, name: 'Di', exp: 'orig' }], { 0: { s: 'up' }, 1: { s: 'up', hpp: 50 }, 2: { s: 'up' }, 3: { s: 'respawn', left: 9 } },
    (n) => n.exp === 'orig', (z) => (z === 2 ? 'Bastok' : 'Ronfaure'), (z) => `Z${z}`).map((u) => [u.nm.name, u.region, u.area, u.hidden]),
  upSince: [page.upSince([{ t: 1, e: 'spawn', i: 5 }, { t: 2, e: 'death', i: 5 }, { t: 3, e: 'spawn', i: 5 }, { t: 4, e: 'spawn', i: 6 }], 5),
    page.upSince([{ t: 1, e: 'spawn', i: 5 }, { t: 2, e: 'despawn', i: 5 }], 5), page.upSince([], 5),
    page.upSince([{ t: 1, e: 'spawn', i: 5 }, { t: 2, e: 'ph', i: 5, roll: 'up' }], 5)],
  region: [page.nmRegion(100, 'West Ronfaure'), page.nmRegion(134, 'Dynamis-Beaucedine'), page.nmRegion(33, "Al'Taieu"), page.nmRegion(220, 'Ship bound for Selbina')],
  areaOrder: (() => {
    const zs = { 147: { name: 'Beadeaux' }, 148: { name: 'Qulun Dome', after: 147 }, 109: { name: 'Pashhow Marshlands' },
      103: { name: 'Abyssea' }, 9: { name: 'Zed Inner', after: 148 }, 5: { name: 'Away', after: 77 } };
    return page.areaOrder([109, 148, 9, 147, 103, 5], (z) => zs[z], (z) => zs[z].name, (z) => (z === 5 ? 'Elsewhere' : 'Derfland'));
  })(),
  sources: page.sourcesLines([{ k: 'drop', mob: 'Behemoth', area: "Behemoth's Dominion", rate: 10 }, { k: 'battle', name: 'Horns of War', area: 'Horlais Peak' },
    { k: 'zeni', price: [2000, 5000], seals: ['Maroon Seal'] }, { k: 'craft', craft: 'Cooking', lvl: 41, with: ['Salt', 'Meat'] },
    { k: 'shop', name: 'Bajahb', area: 'Whitegate', price: 1200 }, { k: 'fish', area: 'Lake A' }, { k: 'fish', area: 'Lake B' },
    { k: 'box', item: 'Behemoth Suit +1' }, { k: 'more', n: 3 }]),
  pop: page.popHtml([{ npc: '???', items: [{ slug: 'savory_shank', name: 'Savory Shank', link: 'https://www.bg-wiki.com/x?search=Savory+Shank', sources: [] }],
    kis: [{ name: 'Some Key', link: 'https://www.bg-wiki.com/k' }] }]),
  popTip: page.itemTipHtml({ slug: 'savory_shank', name: 'Savory Shank', kind: 'item', link: 'l', sources: [] }),
  popHow: [page.spawnHow({ kind: 'forcepop', yours: 'trade Glowstone to its ???' }), page.spawnHow({ kind: 'forcepop', yours: 'trade A, B to Rabbit Footprint (key item: Moon Ore)' }),
    page.spawnHow({ kind: 'forcepop', yours: 'examine its ??? with the key item Moon Ore' }),
    page.spawnHow({ kind: 'forcepop', yours: 'Examine the ??? on the quest A Boy\'s Dream. Nothing to trade.' })],
};
console.log(JSON.stringify(out));
"""
    js = os.path.join(tmp, "check_nms.mjs")
    with open(js, "w") as f:
        f.write(script)
    urls = ["file:///" + os.path.join(ROOT, "world_monitor", name).replace(os.sep, "/").lstrip("/")
            for name in ("nms.js", "nms-own.js", "nm-state.js", "nm-text.js")]
    res = subprocess.run([node, js] + urls, capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "nms.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        # (2026-12-08) pop items: where to get them, the card's line and its hover box
        check(len(o["sources"]) == 8 and "Behemoth (Behemoth&#39;s Dominion), 10%" in o["sources"][0].replace("'", "&#39;")
              and "Horns of War (Horlais Peak)" in o["sources"][1] and "2,000-5,000 zeni; needs Maroon Seal" in o["sources"][2]
              and "Cooking 41: Salt, Meat" in o["sources"][3] and "1,200 gil" in o["sources"][4]
              and 'title="Lake A, Lake B">in 2 areas' in o["sources"][5] and "using Behemoth Suit +1" in o["sources"][6]
              and "and 3 more monsters" in o["sources"][7], "sourcesLines: one line a source, fishing spots on one: %s" % o["sources"])
        check('data-item="savory_shank" href="https://www.bg-wiki.com/x?search=Savory+Shank" target="_blank"' in o["pop"]
              and "Some Key</a> <span class=\"muted\">(key item)</span>" in o["pop"] and " at ???" not in o["pop"],
              "popHtml: the item a hover target and a BG-Wiki link, the key item a link: %s" % o["pop"])
        check("Where to get it" in o["popTip"] and "Not in the server" in o["popTip"] and "BG-Wiki page" in o["popTip"],
              "the pop item's hover box says where to get it (or that the server's data has nothing)")
        check(o["popHow"] == ["called at its ??? with Glowstone", "called at Rabbit Footprint with A, B",
                      "called at its ??? with the key item Moon Ore", "Examine the ??? on the quest A Boy's Dream."],
              "spawn history: how a force pop came up, from the new words: %s" % o["popHow"])
        check(o["clock"] == ["42 s", "10 min", "1 h 5 min", "2 d"], "clock: %s" % o["clock"])
        check(o["lvl"] == ["9-10", "75", ""], "level text")
        check(o["upNow"] == [["Bo", "Bastok", "Z2", False], ["Al", "Ronfaure", "Z1", False], ["Cy", "Ronfaure", "Z1", True]],
              "upNow: every up NM by region, area and name, the filters' hidden ones marked (2.19.0): %s" % o["upNow"])
        check(o["upSince"] == [3, None, None, 1],
              "upSince: the last spawn with no kill or despawn after it (2.19.0): %s" % o["upSince"])
        check(o["up"] == {"text": "Up, 64% HP (2)", "cls": "s-up"}, "state: up with HP and how many")
        check(o["soon"]["cls"] == "s-soon" and o["soon"]["text"] == "In 2 min", "state: respawn within an hour")
        check(o["paused"]["text"] == "Cooldown 2 h (paused)", "state: a paused saved cooldown")
        check(o["none"]["text"] == "no data", "state: nothing known of a timed kind")
        check(o["hours"] == {"text": "Out of its hours: from 18:00 Vana'diel, in 26 min", "cls": "s-wait"},
              "state: out of its game hours (2.67.0): %s" % o["hours"])
        check(o["readyUntil"]["text"] == "Can pop now, until 06:00 (24 min)", "state: can pop until its hours end: %s" % o["readyUntil"])
        check(o["vclock"] == ["07:58", "23:00"], "the Vana'diel clock: %s" % o["vclock"])
        check(o["keep"] == [True, False, False], "filters: search, expansion, kind")
        check(o["rates"] == ["24%", "1.5%", "0.1%", "0.25%"], "drop rates: %s" % o["rates"])
        check(o["rolls"][0].endswith('&times;2</span>') and o["rolls"][1] == "" and o["rolls"][2] == 19 and abs(o["rolls"][3] - 26.875) < 1e-9,
              "drops rolled twice: the x2 tag and the chance of at least one: %s" % o["rolls"][:4])
        check('>100% + 10%</td>' in o["rolls"][4] and '>100% + 20%</td>' in o["rolls"][4] and 'TH1 100% + 12%' in o["rolls"][4]
              and '>4.5%</td>' in o["rolls"][5], "a set rolled at two rates: both chances, retail, yours and with TH: %s" % o["rolls"][4:])
        check(o["drop"][0]["label"] == "Drop" and o["drop"][0]["text"] == "Empress Hairpin to Naruto"
              and o["drop"][1]["text"] == "Insect Wing to Botty (a bot)", "the log's drop line: %s" % o["drop"])
        check("Naruto" in o["hist"] and "Botty" not in o["hist"] and "and 11 more" in o["hist"] and "yours 11" in o["hist"]
              and "Empress Hairpin" in o["hist"] and 'class="mine"' in o["hist"], "history on the card: newest, the count, yours marked")
        check(o["histNone"].count("None seen yet") == 3, "history on the card with nothing yet (kills, drops, your deaths)")
        check(o["jobs"][0].endswith('>WAR75/NIN37</span>') and 'class="nm-jobs"' in o["jobs"][0]
              and o["jobs"][1].endswith('>WAR75</span>') and 'no support job' in o["jobs"][1]
              and 'nm-jobs guess' in o["jobs"][2] and 'travel history' in o["jobs"][2] and o["jobs"][3:] == ["", ""],
              "your jobs at a kill or death: main/support with levels, travel history dimmer, none without: %s" % o["jobs"])
        check('>Naruto WAR75/NIN37</span>' in o["histJobs"] and '>BLM30</span>' in o["histJobs"] and 'Naruto BLM30' not in o["histJobs"],
              "history: your jobs on your kill (your name beside a party bot's kill) and death: %s" % o["histJobs"])
        check("Your deaths" in o["histDied"] and "Naruto" in o["histDied"] and "and 2 more" in o["histDied"] and 'class="died"' in o["histDied"],
              "history on the card: your deaths, newest, with the count")
        dt = o["deaths"]
        check(dt[0] == "" and "none yet" in dt[1] and "3 times" in dt[2] and "(last " in dt[2] and "1 time<" in dt[3] and "(last" not in dt[3],
              "the card's Your deaths line: not read yet, none, a count with the last time: %s" % dt)
        ta = o["tally"]
        check("&#10003;2<" in ta[0] and "&#10007;1<" in ta[0] and ta[0].index("10003") < ta[0].index("10007")
              and "beat it 2 times" in ta[0] and "killed you once" in ta[0]
              and "&#10003;1<" in ta[1] and "10007" not in ta[1] and "beat it once" in ta[1]
              and "10003" not in ta[2] and "&#10007;3<" in ta[2] and ta[3] == "" and ta[4] == "",
              "NM column: kills and deaths after the name, each only when not 0: %s" % ta)
        check(o["lost"] == [True, False, False, False], "red cross: killed you and never beaten; not once beaten, not without a death: %s" % o["lost"])
        check(o["slain"]["label"] == "You died" and o["slain"]["text"] == "Naruto was defeated by it" and o["slain"]["cls"] == "ev-slain",
              "eventView: your death to an NM: %s" % o["slain"])
        check(o["ph"] == ["Damselfly (Lv 21-22), Bogy", "Damselfly", ""], "placeholder text: %s" % o["ph"])
        c = o["chance"]
        check(">15%<" in c[0] and "changed" in c[0] and ">30%<" in c[0] and "TH1 60%, TH2 80%, TH3 85%, TH4 90%" in c[0],
              "drop cells: retail, yours marked changed, TH in the title: %s" % c[0])
        check("changed" not in c[1] and "title" not in c[1] and c[2].count("<td") == 2, "drop cells: same / no chance: %s" % c[1:])
        lb = o["labels"]
        check(lb[0]["line"] is None and lb[0]["anchor"] == "start" and lb[0]["tx"] == 210, "a free name sits right of its dot")
        check(lb[1]["line"] is not None, "a name that would cover another moves and points to its dot")
        x1, y1, x2, y2 = lb[1]["line"]
        check(abs(((x1 - 202) ** 2 + (y1 - 201) ** 2) ** 0.5 - 6) < 0.2, "the pointer starts at the dot's edge")
        check(lb[2]["line"] is None, "a lone mark keeps its place")
        check(lb[3]["line"] is not None and lb[3]["anchor"] != "start", "a name that would run off the map moves inwards")
        check(o["avoid"][0]["line"] is not None, "a name keeps clear of the boxes it is told to avoid (region names)")
        check(o["spots"] == [[1, [99, 98], True], [2, [20, 20], False], [3, [40, 40], False]],
              "area map: an up NM with a live place has one dot there, the rest stay on their spawn dots: %s" % o["spots"])
        check(o["phLabel"] == ["Tremor Ram > Rampaging Ram", "Tremor Ram > Rampaging Ram", "Placeholder > Leaping Lizzy"],
              "placeholder label: its name > the NM (the NM's only placeholder name when the add-on sends none): %s" % o["phLabel"])
        check(o["pixel"] == [30, 0], "map pixel of a game position: %s" % o["pixel"])
        bt = o["bubble"]
        check([b["text"] for b in bt] == ["4/45", "45", "1/61"], "world map bubble: up / all, or all when none is up: %s" % bt)
        check(bt[0]["font"] == 9.5 and bt[2]["font"] < 9.5, "world map bubble: the text shrinks only to fit a small bubble: %s" % bt)
        check(o["region"] == ["Ronfaure", "Dynamis", "Tu'Lia", "Sea routes"], "regions, with the extra bubbles")
        check(o["areaOrder"] == [103, 5, 147, 148, 9, 109],
              "(2.63.0) a region's areas by name, an inner area right after the dungeon it is entered from (Qulun Dome after "
              "Beadeaux, and one inside it after that), not when that dungeon is in another region: %s" % o["areaOrder"])
        check(o["you"] == [1, "You: La Theine Plateau G-8", "Kenny: Ghelsba", "Last seen: La Theine Plateau G-8, 2 h ago"], "where you are: the players on a map with a spot, the You button: %s" % o["you"])
        ev = o["evView"]
        check([v["label"] for v in ev] == ["Spawned", "Killed", "Killed", "Killed", "Despawned", "Despawned", "Placeholder", "Placeholder", "Placeholder", "Placeholder"]
              and ev[0]["text"] == "level 51" and ev[1]["text"] == "by Kenny" and ev[2]["text"] == "by Botty (a bot)"
              and ev[3]["text"] == "killer unknown", "eventView: spawn, killed by you / a bot / nobody known: %s" % ev[:4])
        check(ev[4]["text"] == "gone without a kill" and ev[5]["text"] == "left at dawn (night-only NM)",
              "eventView: a despawn, and a night-only NM gone at dawn: %s" % ev[4:6])
        sp = [v["text"] for v in o["evSpawn"]]
        check(sp == ["level 51: its respawn timer ran out", "level 30: Rock Lizard was killed and rolled it",
                     "level 28: Appears at 03:00 and 15:00.", "called at the ???: a pot of honey", "level 9",
                     "level 80: Once 1 min has passed, it comes out in sand storms."],
              "eventView: how a spawn came about (timer, placeholder roll, its How words, ???, not known; How words before the timer): %s" % sp)
        now = o["now"]
        check(now[0] == [["up", 1], ["soon", 1], ["ready", 1], ["cool", 1]] and "2 more are outside your filters" in now[1]
              and now[2] is False and now[3] == [0, 2, 2, 1, 2] and now[4] == 1,
              "(2.124.0) the number buttons: up, back within an hour, can pop, cooling; the area's table has what is up first: %s" % now)
        check(now[5] == [0, 0, 0, 0], "no live state: every number is 0: %s" % now[5:])
        check(o["pops"] == [True, False, False, False],
              "popsBySpawn: a placeholder pop goes with the NM's next spawn only, within 20 minutes: %s" % o["pops"])
        why = [v["text"] for v in o["evWhy"]]
        check(why == ["left after 3 min with nobody fighting it", "left when its weather ended", "gone without a kill after 10 min up"],
              "eventView: why a despawn left (idle, weather) or how long it was up: %s" % why)
        check(ev[6] == {"cls": "ev-pop", "label": "Placeholder", "text": "Orc Grunt killed: Orctrap will spawn"}
              and ev[7]["text"] == "Orc Grunt killed: no luck this time" and "cooling down" in ev[8]["text"] and "up already" in ev[9]["text"],
              "eventView: a placeholder's roll in words: %s" % ev[6:])
        check(o["merge"] == {"added": 2, "ts": [5, 9]}, "mergeEvents: kept ones skipped, oldest first, at most max: %s" % o["merge"])
        check(o["deltas"] == [{}, {"R": 1, "S": -2}], "worldDeltas: regions whose NMs came up or went down: %s" % o["deltas"])
        check(o["nextIn"] == [6, 0, None, None, None], "nextUpdateIn: seconds left, 0 when due, none when old or missing: %s" % o["nextIn"])
        nx = o["next"]
        check(nx[0] == {"kills": 1, "drops": []} and nx[1] == {"kills": 0, "drops": []}, "checklist: tick beaten, untick clears kills and drops")
        check(nx[2]["kills"] == 3 and nx[3]["kills"] == 1, "checklist: one kill more, never under 1 while beaten")
        check(nx[4] == {"kills": 1, "drops": ["a"]} and nx[5] == {"kills": 3, "drops": ["b"]}, "checklist: a drop ticked marks it beaten, untick removes it")
        check(o["doneText"] == ["Not beaten yet", "Beaten once, on 2026-12-01", "Beaten 4 times, first 2026-12-01, last 2026-12-03"], "checklist words: %s" % o["doneText"])
        check(o["doneKeep"] == ["ab", "b", "a"], "checklist filter: all, to do, beaten: %s" % o["doneKeep"])
        check(o["beaten"] == 1, "checklist: beaten count")
        aw = o["addedWhen"]
        check(aw[0] == {"date": "7 Oct 2004", "update": "the three wyrms", "source": "s"}
              and aw[1] == {"date": "16 May 2002", "update": None, "source": None} and aw[2] is None,
              "addedWhen: the NM's own update over its expansion's date: %s" % aw)

print("== NMs the map server never makes (2.67.1)")
# (user 2026-12-14: Lanky Lenglen said Timed and "placed by a script" at once) a spawn with no at, region or route
# only keeps its id free, so the server never makes it: never Timed, never a timed condition
nowhere = nms.describe({"kind": "unused", "name": "Lanky Lenglen", "ids": [17207709], "time": {"nowhere": True}}, st)
check(nowhere["retail"] == nowhere["yours"] == "never spawns: the zone data gives it no spot and no script spawns it",
      "no spot in the zone data: never spawns, and says why: %s" % nowhere["yours"])
check(nms.describe({"kind": "unused", "name": "x", "ids": [1], "time": {}}, st)["yours"] == "never spawns",
      "other never-spawning NMs keep their words")
all_nms = nms.load_data()["nms"]
lanky = [n for n in all_nms if n["name"] == "Lanky Lenglen"]
check(len(lanky) == 1 and lanky[0]["kind"] == "unused" and lanky[0]["time"].get("nowhere"),
      "Lanky Lenglen (no spot in Batallia Downs' zone data) never spawns: %s" % [(n["kind"], n.get("time")) for n in lanky])
spotless = [(n["zone"], n["name"]) for n in all_nms if n["kind"] in ("timed", "condition") and not n.get("spawn")]
check(not spotless, "every Timed NM has a spawn spot: %s" % spotless)
# (2.72.1) Weeping Willow calls Lumber Jack with SpawnMob(mob:getID() + 6): traced as linked, with its own words
lj = [n for n in all_nms if n["zone"] == 105 and n["name"] == "Lumber Jack"]
check(lj and lj[0]["kind"] == "linked" and lj[0]["time"].get("by") == ["Weeping Willow"]
      and "after you kill Weeping Willow" in lj[0].get("how", ""),
      "Lumber Jack: linked, spawned by Weeping Willow: %s" % [(n["kind"], n.get("time")) for n in lj])
ww = [n for n in all_nms if n["zone"] == 105 and n["name"] == "Weeping Willow"]
check(ww and "Lumber Jack" in ww[0].get("note", ""), "Weeping Willow's note names Lumber Jack")
# (2.74.0) NMs another monster spawns by number (pets as ID.mob.KEY + N, runs of ids, mob:getID() through a local)
# are Linked to it, with words; nm_how.json's "by" sets the ones the tracing gets wrong or can't follow
spawned_by = {(178, "Olla Media"): ["Olla Pequena"], (178, "Olla Grande"): ["Olla Media"],
              (178, "Slave Globe"): ["Mother Globe"], (205, "Bomb Prince"): ["Bomb Queen"],
              (190, "Cemetery Cherry"): ["Cherry Sapling"], (190, "Pey"): ["Vrtra"],
              (212, "Macroplasm"): ["Gigaplasm"], (212, "Microplasm"): ["Macroplasm"],
              (24, "Defoliate Leshy"): ["Colorful Leshy"], (141, "Chariotbuster Byakzak"): ["Orcish Panzer"],
              (33, "Qnhpemde"): ["Jailer of Love"], (4, "Shens Filtrate"): ["Shen"]}
for (zone, name), by in spawned_by.items():
    got = [n for n in all_nms if n["zone"] == zone and n["name"] == name]
    check(got and got[0]["kind"] == "linked" and got[0]["time"].get("by") == by and got[0].get("how"),
          "%s: linked, spawned by %s, with words: %s" % (name, by, [(n["kind"], n.get("time")) for n in got]))

print("== NM dates checked one by one")
real = {nms.nm_key(n) for n in all_nms}
missing = [k for k in nms.NM_ADDED if k != "2:Orctrap" and k not in real]
check(not missing, "every NM_ADDED key is an NM in world_monitor/nm_data.json: %s" % missing)
zones = nms.load_data()["zones"]
check(all(str(z) in zones for z in nms.AREA_ADDED if z != 100), "every AREA_ADDED zone is an area in nm_data.json")
check(all(u in nms.UPDATES for u in list(nms.NM_ADDED.values()) + list(nms.AREA_ADDED.values())),
      "every NM_ADDED / AREA_ADDED entry names an update in UPDATES")
check(nms.UPDATES[nms.NM_ADDED["190:Vrtra"]][0] == "7 Oct 2004", "Vrtra came in the 7 Oct 2004 version update")
check(nms.UPDATES[nms.AREA_ADDED[77]][0] == "8 Mar 2007", "Nyzul Isle's NMs date from 8 Mar 2007, not ToAU's release")
eras = [nms.era_of("7 Oct 2004", "orig"), nms.era_of("12 Sep 2002", "orig"), nms.era_of("16 Dec 2003", "orig"),
        nms.era_of("21 Jul 2009", "wotg"), nms.era_of("8 Mar 2007", "toau"), nms.era_of("1 Jan 2003", "rotz")]
check(eras == ["cop", "orig", "rotz", "wotg", "toau", "rotz"],
      "era_of: the newest full expansion out by the date (add-on scenarios left out), never older than needed: %s" % eras)
check(nms.day_of("16 May 2002") == (2002, 5, 16) and nms.day_of("Sep 2004") == (2004, 9, 1) and nms.day_of("2010") == (2010, 1, 1),
      "day_of: full dates, month and year, year only")

# ----------------------------------------------------------------- the area map's zoom (Node)
print("== map-zoom.js (2.16.0)")
if not node:
    print("(Node is not installed: map-zoom.js not checked)")
else:
    js = os.path.join(tmp, "check_zoom.mjs")
    with open(js, "w") as f:
        f.write("""const z = await import(process.argv[2]);
const home = z.homeView();
const in2 = z.zoomAt(home, 2, 256, 256);
const corner = z.zoomAt(home, 2, 0, 0);
const far = z.zoomAt(home, 100, 100, 100);
const out = z.zoomAt(in2, 0.1, 10, 10);
const pan = z.panBy(in2, 1000, -50);
// (2.17.4) a drag in ten steps with stand-ins for the page: the map ends where the mouse went, not further
const on = {};
const box = { getBoundingClientRect: () => ({ left: 0, top: 0, width: 512, height: 512 }), setPointerCapture() {},
  classList: { add() {}, remove() {} } };
const target = { closest: (sel) => (sel === '.nm-mapbox' ? box : null) };
const live = { ...in2 };
const sets = [];
z.attachZoom({ addEventListener: (type, fn) => { on[type] = fn; } }, () => live, (v, moving) => { Object.assign(live, v); sets.push(!!moving); });
const ev = (x, buttons) => ({ target, pointerId: 1, button: 0, buttons, clientX: x, clientY: 100, preventDefault() {} });
on.pointerdown(ev(200, 1));
for (let k = 1; k <= 10; k += 1) on.pointermove(ev(200 + k * 10, 1));
const dragged = live.x - in2.x;
on.pointerup(ev(300, 0));
const ended = sets.length;
on.pointermove(ev(400, 0));
console.log(JSON.stringify({ in2, corner, far: far.z, out, pan, proj: z.project(in2, [256, 256]), proj2: z.project(in2, [100, 50]),
  keep: z.project(z.zoomAt(in2, 1.7, 100, 300), [(100 - in2.x) / in2.z, (300 - in2.y) / in2.z]),
  text: [z.zoomText(home), z.zoomText(z.zoomAt(home, 2.345, 0, 0))], css: z.pictureTransform(in2),
  wheel: [z.wheelFactor(-100), z.wheelFactor(100), z.wheelFactor(-480), z.wheelFactor(-4, 1), z.wheelFactor(0)].map((f) => Math.round(f * 1000) / 1000), drag: z.DRAG_SPEED,
  dragged, moving: sets.slice(0, 10).every(Boolean) && sets[10] === false, after: sets.length - ended }));
""")
    url = "file:///" + os.path.join(ROOT, "world_monitor", "map-zoom.js").replace(os.sep, "/").lstrip("/")
    res = subprocess.run([node, js, url], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        check(False, "map-zoom.js loads in Node: %s" % res.stderr.strip()[-300:])
    else:
        o = json.loads(res.stdout)
        check(o["in2"] == {"z": 2, "x": -256, "y": -256} and o["corner"] == {"z": 2, "x": 0, "y": 0},
              "zoomAt: the point under the pointer stays where it is: %s" % o["in2"])
        check(o["far"] == 8 and o["out"] == {"z": 1, "x": 0, "y": 0}, "zoom stays within 1x and 8x, and 1x is the whole map")
        check(o["pan"] == {"z": 2, "x": 0, "y": -306}, "panBy: the picture always covers the box: %s" % o["pan"])
        check(o["proj"] == [256, 256] and o["proj2"] == [-56, -156], "project: map pixels to box units in the view")
        check(o["keep"] == [100, 300], "zooming again keeps the map point under the pointer: %s" % o["keep"])
        check(o["wheel"] == [1.231, 0.812, 1.231, 1.231, 1.0],
              "wheelFactor: about 23%% a mouse notch, no more for a big or fast spin, lines counted as pixels (2.17.6): %s" % o["wheel"])
        check(o["drag"] == 1, "a drag keeps the map under the pointer (2.17.4)")
        check(o["dragged"] == 100, "a 100 px drag in ten steps moves the map 100 px, not more each step (2.17.4): %s" % o["dragged"])
        check(o["moving"] and o["after"] == 0,
              "while dragging the marks only slide, the end draws them again, a move after it moves nothing: %s" % o)
        check(o["text"] == ["1.0x", "2.3x"] and o["css"] == "translate(-50%, -50%) scale(2)", "zoom text and the picture's CSS: %s" % o)

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
