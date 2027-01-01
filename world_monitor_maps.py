"""World monitor: the game's own area maps, read from the player's FFXI client folder, for the NMs tab.

The pictures are never copied into this program: each one is read from the client's DAT files the first time the page asks
for it, turned into a PNG and kept on disk (paths.store) and in memory.

What is shipped is world_monitor/map_table.json, made by tools/make_map_table.py from the client's own map
table (FFXiMain.dll): for each area its maps (floors), each with its picture, scale and offset. A game position (x, z,
the horizontal coordinates the server uses) lands on the 512 x 512 picture at
    px = x * scale / 5 - offX,   py = -z * scale / 5 - offY

DAT files: VTABLE.DAT[file id] = the ROM number, FTABLE.DAT holds a uint16 at file id * 2: ROM/<v >> 7>/<v & 0x7F>.DAT
(ROM2 and later have their own ROMn/VTABLEn.DAT and FTABLEn.DAT). A map DAT has a flag byte at 0x30, a 40-byte
BITMAPINFOHEADER at 0x41 and then a 4-byte kind: either (0xB1) the number 10, a 256-colour BGRA palette and 8-bit
pixels stored bottom-up, or (0xA1) "3TXD", 8 bytes and DXT3 blocks stored top-down. (2.67.2: before, the palette was
read from the kind on, so every colour came from the entry before its own and the pixels started 4 bytes early. The
game's own palettes run smoothly from entry to entry, so their maps only moved 4 px; Remapster's do not, and its maps
came out grainy with their walls in the parchment's colour; user, 2026-12-14: "why the big map is so clear but mini
map is so blur".)

(2.16.0) HD map packs: XIPivot (Ashita's config/pivot/pivot.ini) hands the game a pack's file in place of its own,
so with the Remapster maps the game shows 2048 x 2048 pictures drawn over the same 512 x 512 map pixels. The page
shows what the game shows: the picture comes from the first pack that has the file. Which floor a spawn area is on
is still worked out from the game's own pictures (their parchment colours are what by_height expects).
"""
import collections
import hashlib
import itertools
import json
import math
import operator
import os
import re
import struct
import threading
import time
import zlib

import world_monitor_paths as paths

HERE = paths.HERE
TABLE_FILE = os.path.join(HERE, "world_monitor", "map_table.json")
PICTURE_BASE = {0: 0x14C0, 1: 0xD02F, 2: 0xD417}    # by category; any other category: 0x1592
WORLD_FILE = 0x14C0      # "menumap conquest": the map of Vana'diel the Region Info menu shows (no names on it)
# (2.25.0) the game's continent maps, found by scanning the DATs for "menumap" pictures that are not an area's
# (2026-12-05): m_ex3_rg the Near East (Aradjiah: Aht Urhgan, east of Mindartia), m_ex4_rg the Middle Lands of the
# past (Wings of the Goddess), m_ex5_rg Ulbuka (Adoulin). The page shows the Near East one as Aht Urhgan's map.
EAST_FILE = 0xD0A8

# The expansions' Japanese logos in the client: ROM/0/2.DAT holds textures "menu    xilogo" (the FINAL FANTASY XI
# logo at the bottom), "ex1jp" (240 x 48 strips: Zilart, Promathia, Aht Urhgan, Altana, Stone), "ex2jp" (the
# add-ons, Abyssea third) and "ex5jp" (Adoulin). (texture, x, y, w, h) by expansion id.
LOGO_FILE = os.path.join("ROM", "0", "2.DAT")
LOGOS = {"orig": ("xilogo", 0, 168, 256, 88), "rotz": ("ex1jp", 0, 0, 240, 48), "cop": ("ex1jp", 0, 48, 240, 48),
         "toau": ("ex1jp", 0, 96, 240, 48), "wotg": ("ex1jp", 0, 144, 240, 48), "abyssea": ("ex2jp", 0, 96, 240, 48),
         "soa": ("ex5jp", 0, 0, 240, 48), "acp": ("ex1jp", 0, 192, 240, 48), "amk": ("ex2jp", 0, 0, 240, 48),
         "asa": ("ex2jp", 0, 48, 240, 48)}
# (2.10.0) the English logos: file id 79 holds "ex1us", "ex2us" and "ex5us" with the same strips as the Japanese
# ones; the original game's logo is the same texture as above, cut above its katakana line
LOGO_FILE_EN = 79
LOGO_EN = {"ex1jp": "ex1us", "ex2jp": "ex2us", "ex5jp": "ex5us"}
ORIG_EN_CROP = (0, 168, 256, 66)
# (2.10.0) the area names in both languages: d_msg string tables, one entry per zone id (300), the text stored
# inverted (xor 0xFF): file 55465 English, 55535 Japanese
AREA_NAME_FILES = {"en": (55465, "cp1252"), "ja": (55535, "shift_jis")}
# (2.10.1) the conquest region names in both languages, same order (55 entries), and the names the server uses for some
REGION_NAME_FILES = {"en": (55654, "cp1252"), "ja": (55534, "shift_jis")}
REGION_ALIASES = {"Qufim Island": "Qufim", "Tavnazia": "Tavnazian Marquisate", "Halvung": "Halvung Territory",
                  "Arrapago": "Arrapago Islands", "Alzadaal": "Ruins of Alzadaal"}
OTHER_BASE = 0x1592
HEADER_AT = 0x41
PALETTE_FLAGS = (0xB1, 0x91)    # palette pictures: maps (0xB1) and item icons (0x91, world_monitor_items)
KIND_BIT = 0x20     # (2.67.2) set in 0xB1 and 0xA1: a 4-byte kind follows the header (10, or "3TXD"); not in 0x91


def palette_at(flag):
    """(2.67.2) Where a palette picture's colours start, after its BITMAPINFOHEADER: past the 4-byte kind when its
    flag has one (maps), right away when not (item icons, 2105 bytes: header, palette, 32 x 32 pixels)."""
    return 4 if flag & KIND_BIT else 0

DECODE_MARK = "k4"   # (2.67.2) in cached PNG names and Maps.version(): pictures made by the old reading are not used


# ---------------------------------------------------------------- the table (tested)
# (2.60.2) Unfinished maps the client ships as placeholders: a rough shape with "Dummy Map" written across it
# (Beadeaux map 16 "m_147_16", area 171 map 0 "m_171_00"). The game never shows them; they were all one dark patch,
# so Maps.scores put every spawn and player of the area on them. Found by matching the watermark's pixels against
# all 829 pictures of the client: only these two have it, the next best match is far off.
DUMMY_FILES = frozenset({5353, 5408})

# (2.65.0) Pieces of a floor (user, 2026-12-13: "Crawlers' Nest has no map 4"). In seven areas the client's map 14 is a
# small piece of another floor: a dead end or side room drawn alone on its own picture, with that floor's scale and
# offset. The HD map pack draws the whole floor for it, pixel for pixel the same picture as the floor's, labelled with
# the floor's number (Crawlers' Nest 14 and 17 are both "Map #3"). The piece is left out and its floor stands for it.
# {piece's file: floor's file}. Found by comparing the HD pack's pictures of maps that share a scale and offset; King
# Ranperre's Tomb (190) has no HD picture but the same kind of piece with only one floor at its offset. Ordelle's Caves,
# Outer Horutoto and Fei'Yin also have a map 14 piece, but two floors share its offset and nothing says which one it
# belongs to, so they stay as they are.
# Carpenters' Landing's map 0 is its map 1 once more, without the names of the landings: same drawing, scale and offset.
SAME_FLOOR = {5425: 5429,     # King Ranperre's Tomb 14 -> 2
              5427: 5431,     # Dangruf Wadi 14 -> 1
              5533: 5442,     # The Eldieme Necropolis 14 -> 16 ("Map #2")
              5534: 5444,     # Gusgen Mines 14 -> 15 ("Map #2")
              5535: 5528,     # Crawlers' Nest 14 -> 17 ("Map #3")
              5536: 5450,     # Maze of Shakhrami 14 -> 16 ("Map #2")
              5537: 5461,     # Garlaige Citadel 14 -> 3 ("Map #3")
              5689: 5742}     # Carpenters' Landing 0 -> 1

# (2.65.0) The number each map is shown with: the "Map #N" the HD pack writes on it (user, 2026-12-13: "match the map 1 to
# map 3 to actual map label on the map"). It is the map's place in the area's list (pieces left out) except in these
# areas, read off the pictures. Several Pso'Xja maps are all "Map #16" (its tower entrances, at different offsets) and
# Delkfutt's Tower's two stairs both "Map #5": the page tells them apart with a letter (16a, 16b, ...).
MAP_LABELS = {
    # Pso'Xja (9)
    5694: 1, 5695: 3, 5696: 5, 5697: 6, 5698: 8, 5699: 9, 5700: 10, 5701: 16, 5702: 16, 5703: 16, 5704: 16,
    5705: 12, 5706: 13, 5707: 14, 5708: 15, 5709: 16,
    # Arrapago Reef (54)
    53303: 1, 53304: 4, 53305: 5, 53398: 6, 53399: 7, 53400: 8, 53401: 9, 53402: 10, 53403: 11, 53404: 2, 53405: 3,
    # Upper Delkfutt's Tower (158)
    5519: 5, 5520: 5,
    # These have no number on their pictures, so the one players use: BG Wiki's Map 1, 2, 3..., its pictures compared with
    # the client's (by shape, then by eye; 2027-01-01). The other areas whose wiki pictures were found agree, but for
    # Mamook, Pso'Xja and Upper Delkfutt's Tower: there the number written on the HD pack's picture counts, not the wiki's
    # Ordelle's Caves (193): the exit at K-3, the one at H-2, the one at G-10, the small piece
    5437: 1, 5438: 2, 5439: 3, 5531: 4,
    # Grand Palace of Hu'Xzoi (34): the ground level, the basement, the way in from Al'Taieu
    5733: 1, 5734: 2, 5741: 3,
    # Halvung (62): 3 is the passage from Mount Zhayolm to Bhaflau Thickets, 4 the rooms behind the Decorative Bronze Gate
    53329: 1, 53330: 2, 53415: 3, 53407: 4,
    # Fei'Yin (204): 3 is the small piece
    5454: 1, 5455: 2, 5538: 3,
    # Quicksand Caves (208)
    5671: 1, 5672: 2, 5673: 3, 5687: 4, 5674: 5, 5686: 6, 5675: 7, 5676: 8,
}


def label_maps(maps):
    """(2.65.0) Gives an area's maps (in map order) each its "label", the number the page shows ("3", or "16a" when
    several maps share a number), and returns them sorted by it."""
    nums = [MAP_LABELS.get(m["file"], k + 1) for k, m in enumerate(maps)]
    seen = collections.Counter(nums)
    used = collections.Counter()
    for m, n in zip(maps, nums):
        if seen[n] > 1:
            m["label"] = "%d%s" % (n, "abcdefghijklmnopqrstuvwxyz"[used[n]])
            used[n] += 1
        else:
            m["label"] = str(n)
    order = {id(m): (n, k) for k, (m, n) in enumerate(zip(maps, nums))}
    return sorted(maps, key=lambda m: order[id(m)])


def load_table(path=TABLE_FILE):
    """{zone id: [map, ...]} with each map {"map", "order", "scale", "file", "offX", "offY", "label"}, sorted by label
    (the game's order but for a few areas, MAP_LABELS). The placeholder maps (DUMMY_FILES) and the pieces of a floor
    (SAME_FLOOR) are left out."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for row in raw.get("maps") or []:
        zone, idx, order, cat, scale, pic, off_x, off_y = row
        base = PICTURE_BASE.get(cat, OTHER_BASE)
        if base + pic in DUMMY_FILES or base + pic in SAME_FLOOR:
            continue
        out.setdefault(int(zone), []).append({"map": idx, "order": order, "scale": scale, "file": base + pic,
                                              "offX": off_x, "offY": off_y})
    for zone, maps in out.items():
        maps.sort(key=lambda m: m["map"])
        out[zone] = label_maps(maps)
    return out


def load_pieces(path=TABLE_FILE):
    """{(zone id, map): the floor's map} of the pieces load_table leaves out (SAME_FLOOR): the game can name one."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            rows = json.load(f).get("maps") or []
    except (OSError, ValueError):
        return {}
    at = {(int(r[0]), PICTURE_BASE.get(r[3], OTHER_BASE) + r[5]): r[1] for r in rows}
    return {(zone, idx): at[(zone, SAME_FLOOR[file])] for (zone, file), idx in at.items()
            if file in SAME_FLOOR and (zone, SAME_FLOOR[file]) in at}


def to_pixel(m, x, z):
    """Where game position (x, z) lands on map m's 512 x 512 picture."""
    return x * m["scale"] / 5.0 - m["offX"], -z * m["scale"] / 5.0 - m["offY"]


# ---------------------------------------------------------------- DAT files
def dat_path(game, file_id):
    """The DAT file of a file id in the client folder, or None."""
    for rom in range(1, 10):
        if rom == 1:
            vt, ft, folder = "VTABLE.DAT", "FTABLE.DAT", "ROM"
        else:
            vt = os.path.join("ROM%d" % rom, "VTABLE%d.DAT" % rom)
            ft = os.path.join("ROM%d" % rom, "FTABLE%d.DAT" % rom)
            folder = "ROM%d" % rom
        try:
            with open(os.path.join(game, vt), "rb") as f:
                f.seek(file_id)
                b = f.read(1)
            if not b or b[0] != rom:
                continue
            with open(os.path.join(game, ft), "rb") as f:
                f.seek(file_id * 2)
                v = struct.unpack("<H", f.read(2))[0]
        except (OSError, struct.error):
            continue
        return os.path.join(game, folder, str(v >> 7), "%d.DAT" % (v & 0x7F))
    return None


def _rgb565(c):
    return ((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31


# (2.18.1) for a block's average colour: each byte of a DXT3 block's index word holds 4 pixels' shades (0 = colour 0,
# 1 = colour 1, 2 = 2/3 colour 0 + 1/3 colour 1, 3 = 1/3 colour 0 + 2/3 colour 1). _W0[byte] is colour 0's weight
# in thirds over those 4 pixels (colour 1's is 12 - that). _A[byte] adds the two 4-bit alphas of one alpha byte.
_W0 = [sum((3, 0, 2, 1)[(b >> (2 * i)) & 3] for i in range(4)) for b in range(256)]
_A = [(b & 15) + (b >> 4) for b in range(256)]


def decode_dxt3_small(data, at, width, height, step):
    """(2.16.0) DXT3 blocks -> RGBA bytes of a picture step times smaller (step a multiple of 4), without decoding
    each pixel. (2.18.1) Each output pixel is the average of its step x step square, worked out from the blocks' two
    colours and how many pixels use each shade: picking one pixel per block turned the HD maps' fine parchment grain
    into dark specks. Returns (w, h, rgba)."""
    bw, bh = max(1, width // 4), max(1, height // 4)
    skip = step // 4
    out = bytearray()
    for by in range(0, bh - skip + 1, skip):
        for bx in range(0, bw - skip + 1, skip):
            r = g = b = a = 0
            for yy in range(by, by + skip):
                row = at + yy * bw * 16
                for xx in range(bx, bx + skip):
                    o = row + xx * 16
                    c0, c1 = struct.unpack_from("<HH", data, o + 8)
                    w0 = _W0[data[o + 12]] + _W0[data[o + 13]] + _W0[data[o + 14]] + _W0[data[o + 15]]
                    w1 = 48 - w0
                    (r0, g0, b0), (r1, g1, b1) = _rgb565(c0), _rgb565(c1)
                    r += r0 * w0 + r1 * w1
                    g += g0 * w0 + g1 * w1
                    b += b0 * w0 + b1 * w1
                    a += sum(_A[v] for v in data[o:o + 8])
            n = skip * skip
            out += bytes((r // (48 * n), g // (48 * n), b // (48 * n), min(255, a * 34 // (16 * n))))
    return len(range(0, bw - skip + 1, skip)), len(range(0, bh - skip + 1, skip)), bytes(out)


def decode_dxt3(data, at, width, height):
    """DXT3 blocks -> RGBA bytes (rows top-down)."""
    out = bytearray(width * height * 4)
    bw, bh = max(1, width // 4), max(1, height // 4)
    for by in range(bh):
        for bx in range(bw):
            alpha = int.from_bytes(data[at:at + 8], "little")
            c0, c1, bits = struct.unpack_from("<HHI", data, at + 8)
            at += 16
            r0, g0, b0 = _rgb565(c0)
            r1, g1, b1 = _rgb565(c1)
            pal = ((r0, g0, b0), (r1, g1, b1),
                   ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3),
                   ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3))
            for i in range(16):
                px, py = bx * 4 + (i & 3), by * 4 + (i >> 2)
                if px >= width or py >= height:
                    continue
                r, g, b = pal[(bits >> (2 * i)) & 3]
                a = min(255, ((alpha >> (4 * i)) & 15) * 34)   # (8 = solid, as the palette maps' 128)
                o = (py * width + px) * 4
                out[o:o + 4] = bytes((r, g, b, a))
    return bytes(out)


def decode_map(data, step=1):
    """A map DAT -> (width, height, RGBA bytes). Raises ValueError for anything else. (2.16.0) step: only every
    step-th pixel of every step-th row (a power of 2), for a small copy of a big picture."""
    if len(data) < HEADER_AT + 40:
        raise ValueError("too short for a map")
    flag = data[0x30]
    _, width, height, _, bpp = struct.unpack_from("<IiiHH", data, HEADER_AT)
    width, height = abs(width), abs(height)
    if not (16 <= width <= 4096 and 16 <= height <= 4096):
        raise ValueError("odd picture size %dx%d" % (width, height))
    at = HEADER_AT + 40
    if flag in PALETTE_FLAGS:
        at += palette_at(flag)
    if flag in PALETTE_FLAGS and step > 1:
        # (2.18.1) the whole picture, then averaged down (shrink), so no grain turns into specks
        palette = data[at:at + 1024]
        at += 1024
        colour = [bytes((palette[p * 4 + 2], palette[p * 4 + 1], palette[p * 4], min(255, palette[p * 4 + 3] * 2)))
                  for p in range(256)]
        rows = [b"".join(colour[p] for p in data[at + (height - 1 - y) * width: at + (height - y) * width])
                for y in range(height)]
        return shrink(width, height, b"".join(rows), step)
    if flag in PALETTE_FLAGS:
        palette = data[at:at + 1024]
        at += 1024
        out = bytearray(width * height * 4)
        for y in range(height):
            row = data[at + (height - 1 - y) * width: at + (height - y) * width]
            o = y * width * 4
            for x, p in enumerate(row):
                b, g, r, a = palette[p * 4:p * 4 + 4]
                out[o:o + 4] = bytes((r, g, b, min(255, a * 2)))
                o += 4
        return width, height, bytes(out)
    if flag == 0xA1:
        if data[at:at + 4] != b"3TXD":
            raise ValueError("no 3TXD mark")
        if step >= 4:
            return decode_dxt3_small(data, at + 12, width, height, step)
        out = decode_dxt3(data, at + 12, width, height)
        if step > 1:
            return shrink(width, height, out, step)
        return width, height, out
    raise ValueError("unknown map format 0x%02X" % flag)


def shrink(width, height, rgba, step):
    """An RGBA picture step times smaller -> (w, h, rgba). (2.18.1) Each pixel is the average of its step x step
    square (it was every step-th pixel, which left a fine grain as specks). Rows summed with map() at C speed."""
    w, h = width // step, height // step
    stride, used, n = width * 4, w * step * 4, step * step
    rows = []
    for oy in range(h):
        acc = rgba[oy * step * stride:oy * step * stride + used]
        for dy in range(1, step):
            o = (oy * step + dy) * stride
            acc = list(map(operator.add, acc, rgba[o:o + used]))
        lanes = []
        for c in range(4):
            col = acc[c::step * 4]
            for dx in range(1, step):
                col = map(operator.add, col, acc[dx * 4 + c::step * 4])
            lanes.append([v // n for v in col])
        rows.append(bytes(itertools.chain.from_iterable(zip(*lanes))))
    return w, h, b"".join(rows)


def png(width, height, rgba):
    """RGBA bytes -> a PNG file's bytes (no library needed)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def find_texture(data, name):
    """(w, h, rgba) of the texture called "menu    <name>" in a DAT, or None."""
    key = ("menu    %s" % name).ljust(16).encode("ascii")
    at = data.find(bytes([0xA1]) + key + bytes([0x28, 0, 0, 0]))
    if at < 0:
        return None
    try:
        return decode_map(bytes(0x30) + data[at:])
    except (ValueError, struct.error):
        return None


def dmsg_first_strings(data, encoding):
    """The first string of each entry of a d_msg file (FFXI's string tables: a 0x40-byte header with the header size
    at 0x18, the table size at 0x1C and the entry count at 0x28; a table of (offset, length) per entry and the
    entries, all inverted; an entry is a count, (offset, flags) pairs and texts 28 bytes after their offset)."""
    if not data.startswith(b"d_msg"):
        return []
    hsize, tsize = struct.unpack_from("<I", data, 0x18)[0], struct.unpack_from("<I", data, 0x1C)[0]
    count = struct.unpack_from("<I", data, 0x28)[0]
    table = bytes(b ^ 0xFF for b in data[hsize:hsize + tsize])
    at = hsize + tsize
    out = []
    for i in range(min(count, tsize // 8)):
        off, length = struct.unpack_from("<II", table, i * 8)
        block = bytes(b ^ 0xFF for b in data[at + off:at + off + length])
        text = ""
        if len(block) >= 8:
            start = struct.unpack_from("<I", block, 4)[0] + 28
            end = block.find(b"\x00", start)
            if 0 <= start < len(block):
                text = block[start:end if end >= 0 else len(block)].decode(encoding, errors="replace")
        out.append(text)
    return out


def crop(width, rgba, x, y, w, h):
    return b"".join(rgba[((y + row) * width + x) * 4:((y + row) * width + x + w) * 4] for row in range(h))


def _rgba_reader(width, rgba):
    """rgb(x, y) of decoded RGBA bytes."""
    def rgb(x, y):
        o = (y * width + x) * 4
        return rgba[o], rgba[o + 1], rgba[o + 2]
    return rgb


def background(width, height, rgba):
    """The picture's most common colour (the parchment), from a coarse sample."""
    return background_of(width, height, _rgba_reader(width, rgba))


def background_of(width, height, rgb):
    """background() from a pixel reader rgb(x, y) -> (r, g, b) (decoded bytes, or MapPixels)."""
    counts = {}
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            r, g, b = rgb(x, y)
            key = (r >> 4, g >> 4, b >> 4)
            counts[key] = counts.get(key, 0) + 1
    r, g, b = max(counts, key=counts.get)
    return r * 16 + 8, g * 16 + 8, b * 16 + 8


GRID_STEP = 32      # px of the 512 map between two grid lines
GRID_SAMPLES = 24   # pixels read along each line for grid_lines
# (2.60.3) Maps._patch_owner: floors differ at a pixel when their colours spread this much (bare parchment of two
# floors: about 8, up to 24; a room drawn on one: 70 and more); rays per spot, how far they go (px of the 512 map),
# how many pixels in a row make the patch's edge, and how sharp the owner's change there must be
PATCH_DIFFER = 36
PATCH_RAYS = 16
PATCH_REACH = 160
PATCH_EDGE = 3
PATCH_JUMP = 30
PATCH_CLOSE = 0.5   # the patch's floor goes first only when its own score is at least this share of the best one's


def grid_lines(width, height, rgb, bg):
    """(2.60.3) Where a map's grid lines are: (columns, rows), each a set of offsets within one grid step, in the
    picture's own pixels (x % step in columns is on a vertical line); empty for a picture without a grid. The lines
    are 1 px wide every 32 px of the 512 map, but they start at 16 or 20 px depending on the picture, so they are
    found in the picture: the offsets whose pixels are clearly further from the parchment than the rest. DOM-free."""
    step = max(1, int(round(GRID_STEP * width / 512.0)))

    def lines(axis):
        size = width if axis == 0 else height
        other = height if axis == 0 else width
        across = [int(other * (i + 0.5) / GRID_SAMPLES) for i in range(GRID_SAMPLES)]
        means = []
        for off in range(step):
            tot = n = 0
            for start in range(step, size - step, step):
                for o in across:
                    x, y = (start + off, o) if axis == 0 else (o, start + off)
                    r, g, b = rgb(x, y)
                    tot += abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2])
                    n += 1
            means.append(tot / n if n else 0)
        low = sorted(means)[len(means) // 2]
        top = max(means)
        if top < low * 1.5 + 8:
            return set()
        return {off for off, v in enumerate(means) if v > low + (top - low) / 2}

    return lines(0), lines(1)


def ink_at(width, height, rgba, bg, px, py, size=512):
    """How much is drawn at and right around (px, py) on a picture scaled to size x size: the mean distance from the
    parchment colour bg (0 = plain parchment). A spawn area on another floor lands on plain parchment."""
    return ink_of(width, height, _rgba_reader(width, rgba), bg, px, py, size)


def ink_of(width, height, rgb, bg, px, py, size=512):
    """ink_at() from a pixel reader rgb(x, y) -> (r, g, b) (decoded bytes, or MapPixels)."""
    sx, sy = width / float(size), height / float(size)
    total = n = 0
    for dx, dy in ((0, 0), (-3, 0), (3, 0), (0, -3), (0, 3)):
        x, y = int((px + dx) * sx), int((py + dy) * sy)
        if 0 <= x < width and 0 <= y < height:
            r, g, b = rgb(x, y)
            total += abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2])
            n += 1
    return total / n if n else 0


class MapPixels:
    """(2.40.1) Single pixels of a map DAT, each decoded only when asked for. Finding an area's floor (Maps.scores)
    looks at 5 pixels per point and the parchment colour at every 8th pixel, but decoded whole pictures in plain
    Python, 0.3 s each: the NMs tab's start-up work decoded 341 of them (about 100 s) and the World map's live layer
    155 at its first answer (about 45 s), and while they ran the program answered nothing else, so the page waited
    (user, 2026-12-08: "why it suddenly happens"). A DXT3 picture is 4 x 4 blocks of 16 bytes each, so one pixel needs
    one block; a palette picture is one byte per pixel. Gives exactly the colours decode_map() gives (tested).
    Raises ValueError for anything decode_map() refuses, or a picture shorter than its size says."""

    def __init__(self, data):
        if len(data) < HEADER_AT + 40:
            raise ValueError("too short for a map")
        flag = data[0x30]
        _, width, height, _, _ = struct.unpack_from("<IiiHH", data, HEADER_AT)
        width, height = abs(width), abs(height)
        if not (16 <= width <= 4096 and 16 <= height <= 4096):
            raise ValueError("odd picture size %dx%d" % (width, height))
        at = HEADER_AT + 40
        self.data, self.width, self.height = data, width, height
        if flag in PALETTE_FLAGS:
            at += palette_at(flag)
            self.palette, self.at, self.dxt = data[at:at + 1024], at + 1024, False
            if len(data) < self.at + width * height:
                raise ValueError("picture cut short")
        elif flag == 0xA1:
            if data[at:at + 4] != b"3TXD":
                raise ValueError("no 3TXD mark")
            self.at, self.dxt = at + 12, True
            self.bw, self.bh = max(1, width // 4), max(1, height // 4)
            if len(data) < self.at + self.bw * self.bh * 16:
                raise ValueError("picture cut short")
        else:
            raise ValueError("unknown map format 0x%02X" % flag)

    def rgb(self, x, y):
        """(r, g, b) of pixel (x, y), rows top-down as decode_map() gives them."""
        if not self.dxt:
            p = self.data[self.at + (self.height - 1 - y) * self.width + x] * 4
            return self.palette[p + 2], self.palette[p + 1], self.palette[p]
        bx, by = x >> 2, y >> 2
        if bx >= self.bw or by >= self.bh:      # (decode_dxt3 leaves a ragged edge black)
            return 0, 0, 0
        c0, c1, bits = struct.unpack_from("<HHI", self.data, self.at + (by * self.bw + bx) * 16 + 8)
        shade = (bits >> (2 * ((y & 3) * 4 + (x & 3)))) & 3
        if shade == 0:
            return _rgb565(c0)
        if shade == 1:
            return _rgb565(c1)
        (r0, g0, b0), (r1, g1, b1) = _rgb565(c0), _rgb565(c1)
        if shade == 2:
            return (2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3
        return (r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3


FRAME = 16          # the picture's frame with its grid letters, in pixels of the 512 map (grid() starts inside it)


INK_SPOT = ((0, 0), (-3, 0), (3, 0), (0, -3), (0, 3))     # the pixels ink_at looks at round a point
# (2.50.4) and two rings round it, 8 and 16 px of the 512 map, where a room's walls are for a spawn inside it
OWN_RING = tuple((round(r * dx), round(r * dy)) for r in (8, 16)
                 for dx, dy in ((1, 0), (0.7, 0.7), (0, 1), (-0.7, 0.7), (-1, 0), (-0.7, -0.7), (0, -1), (0.7, -0.7)))
SHARED_SLACK = 2    # px of the 512 map: ink of another floor this near counts as drawn on both (the same decoration)
SHARED_WINDOW = tuple((dx, dy) for dy in (-SHARED_SLACK, 0, SHARED_SLACK) for dx in (-SHARED_SLACK, 0, SHARED_SLACK))


HEIGHT_GAP = 20     # yalms: a spawn this far above or below its floor's usual height is on another floor


def by_height(spawns, gap=HEIGHT_GAP):
    """The floor of each spawn area of one area, from the pictures and then the heights (2026-12-03). spawns:
    [{"y": height or None, "scores": [(map, score)] best first (Maps.scores)}]. Returns the maps, in order (None
    for a spawn area on no map). The pictures alone are fooled where a floor's picture has decoration (Gusgen
    Mines' title ribbon) or a spawn is inside a wide room (only outlines are ink); the floors of an area lie at
    different heights, so each floor's height is the median of the spawns the pictures put on it, and a spawn more
    than gap from its floor's height (known from three spawns or more) goes on the best floor it fits whose height is within gap, or that has no
    spawns yet. DOM-free (tested)."""
    picks = [s["scores"][0][0] if s["scores"] else None for s in spawns]
    heights = {}
    for s, mp in zip(spawns, picks):
        if mp is not None and s.get("y") is not None:
            heights.setdefault(mp, []).append(s["y"])
    return [pick_floor(s["scores"], s.get("y"), heights, gap) for s in spawns]


def pick_floor(scores, y, heights, gap=HEIGHT_GAP):
    """The floor of one spot from the pictures' scores (best first, [(map, score)]) and its height y. heights: the
    heights of the area's spawns by the floor the pictures put them on, {map: [y, ...]}. A floor's height is their
    median; one known from three spawns or more can say the spot is out of place (more than gap above or below), and
    then the spot goes on the best floor it fits whose height is within gap, or that has no spawns yet. (2.17.0)
    Shared by the NM spawns (by_height) and the players (place_players). DOM-free (tested)."""
    mp = scores[0][0] if scores else None
    known = {m for m, ys in heights.items() if len(ys) >= 3}  # (fewer cannot say which one is out of place)
    middle = {m: sorted(ys)[len(ys) // 2] for m, ys in heights.items() if ys}
    if mp in known and y is not None and abs(y - middle[mp]) > gap:
        fits = [m for m, score in scores if score >= 0 and (m not in middle or abs(middle[m] - y) <= gap)]
        mp = fits[0] if fits else mp
    return mp


FLOOR_DRAWN = 5         # a floor's score (Maps.scores) from which something is drawn at a spot
FLOOR_SWITCH = 3        # how many more bare spots a walk puts up with on its floor before it moves to another
FLOOR_SAID = 1000        # what a floor costs that is not the one the game said
LEVEL_STEP = 8          # yalms up or down: a new level, where another floor costs nothing
WALK_GAP_S = 90         # a longer gap (the add-on writes at least every minute) starts a new walk
WALK_JUMP = 100         # yalms between two points: a warp, a new walk
WALK_MOST = 240         # points of a walk whose floor can still be put right


class Walks:
    """The floor of each point of a walk in an area with several maps, decided from the whole walk. One spot alone is
    often ambiguous (the floors share their parchment and overlap), so asking the pictures point by point made a walk
    on one floor jump between floors and broke its travel line. A walk stays on its floor until the pictures or the
    heights give real evidence for another. DOM-free (tested)."""

    def __init__(self):
        self.walks = {}             # player -> its walk
        self.lock = threading.Lock()

    def add(self, name, t, zone, pos, maps, ranked, heights, said=None):
        """Takes a player's next point and gives the walk's points with their floors, oldest first:
        [(t, x, z, map)]; the last one is this point, and earlier ones may have changed floor. pos: (x, y, z);
        maps: the area's map ids; ranked: Maps.scores() of this point; heights: {map: [y, ...]} (pick_floor).
        said: the floor the game itself gave for this point; nothing guessed outweighs it."""
        x, y, z = pos
        score, rank = dict(ranked), {m: i for i, (m, _) in enumerate(ranked)}
        middle = {m: sorted(ys)[len(ys) // 2] for m, ys in heights.items() if ys}
        known = {m for m, ys in heights.items() if len(ys) >= 3}

        def cost_of(m):
            if said is not None:
                return 0 if m == said else FLOOR_SAID
            # (only a height known from three spawns or more: one spawn put on the wrong floor could rule out a floor)
            if y is not None and m in known and abs(y - middle[m]) > HEIGHT_GAP:
                return 2
            return 0 if score.get(m, -1) >= FLOOR_DRAWN else 1

        with self.lock:
            walk = self.walks.get(name)
            if (walk is None or walk["zone"] != zone or not 0 <= t - walk["t"] <= WALK_GAP_S
                    or math.hypot(x - walk["x"], z - walk["z"]) > WALK_JUMP):
                walk = self.walks[name] = {"zone": zone, "points": [], "cost": None, "best": None, "level": y}
            walk.update(t=t, x=x, z=z)
            new_level = y is not None and walk["level"] is not None and abs(y - walk["level"]) > LEVEL_STEP
            if new_level or walk["level"] is None:
                walk["level"] = y
            before, back, cost = walk["cost"], {}, {}
            low = None if before is None else min(maps, key=lambda m: (before[m], m != walk["best"]))
            for m in maps:
                if before is None:
                    cost[m] = cost_of(m)
                    continue
                move = before[low] + (0 if new_level else FLOOR_SWITCH)
                # (a new level comes from the floor the walk was on, so what was walked before stays there)
                stay = not new_level and before[m] <= move
                back[m] = m if stay else low
                cost[m] = (before[m] if stay else move) + cost_of(m)
            walk["cost"] = cost
            walk["best"] = min(maps, key=lambda m: (cost[m], m != walk["best"], rank.get(m, len(maps))))
            walk["points"] = walk["points"][-(WALK_MOST - 1):] + [(t, x, z, back)]
            out, m = [], walk["best"]
            for pt, px, pz, came in reversed(walk["points"]):
                out.append((pt, px, pz, m))
                m = came.get(m, m)
        return out[::-1]


def place_players(players, maps, floors=None, walks=None):
    """(2.15.0) The real players logged in, each with where it stands on its area's maps, for the NMs tab's "you" mark:
    a copy of each player with "map" (the floor, by Maps.scores), "c" ([px, py] on that 512 x 512 picture) and "grid"
    ("G-8") when the area has a map the position falls on. players: the live file's [{"zone", "x", "y", "z", ...}];
    maps: a Maps (or None without the client). (2.17.0) floors(zone): the heights of the area's NM spawns by floor,
    {map: [y, ...]} (Nms.floor_heights), so a player's height puts right a floor the picture got wrong, as for the
    spawns (pick_floor). A player it cannot place is kept as it was. walks (Walks): the floor comes from the walk
    so far, not from this spot alone, and the row has "walk": its points with their floors. A player's "m" is the floor
    the game itself gave (0 or absent: it could not say): then nothing is guessed."""
    out = []
    for p in players or []:
        row = dict(p)
        out.append(row)
        if maps is None or p.get("zone") is None or p.get("x") is None or p.get("z") is None:
            continue
        zone = int(p["zone"])
        said = maps.said_floor(zone, p["m"]) if p.get("m") else None
        try:
            ranked = [(said, 0.0)] if said is not None else maps.scores(zone, [(p["x"], p["z"])])
        except Exception:
            continue
        idx = ranked[0][0] if ranked else None
        heights = {}
        if idx is not None and floors is not None and len(ranked) > 1:
            try:
                heights = floors(zone) or {}
            except Exception:
                pass
        if idx is not None:
            ids = [mm["map"] for mm in maps.maps_of(zone)]
            name = p.get("name") or p.get("n")
            if walks is not None and name and len(ids) > 1:
                row["walk"] = walks.add(name, p.get("t") or time.time(), zone, (p["x"], p.get("y"), p["z"]),
                                        ids, ranked, heights, said)
                idx = row["walk"][-1][3]
            elif p.get("y") is not None and heights:
                idx = pick_floor(ranked, p["y"], heights)
        m = next((mm for mm in maps.maps_of(zone) if mm["map"] == idx), None)
        if m is None:
            continue
        px, py = to_pixel(m, p["x"], p["z"])
        row.update({"map": m["map"], "c": [round(px, 1), round(py, 1)], "grid": grid(px, py)})
    return out


def grid(px, py):
    """The map's grid square of a pixel, as the game names it ("G-8")."""
    col = int((px - 16) // 32)
    row = int((py - 16) // 32) + 1
    if not (0 <= col < 15 and 1 <= row <= 15):
        return ""
    return "%s-%d" % ("ABCDEFGHIJKLMNO"[col], row)


# ---------------------------------------------------------------- the pictures, cached
# ---------------------------------------------------------------- HD map packs (XIPivot)
_OVERLAYS = re.compile(r"(?ms)^\[overlays\][^\n]*\n(.*?)(?=^\[|\Z)")
_OVERLAY = re.compile(r"^[ \t]*(\d+)[ \t]*=[ \t]*(.*?)[ \t]*$")
_ROOT_PATH = re.compile(r"(?mi)^[ \t]*root_path[ \t]*=[ \t]*(.*?)[ \t]*$")


def pivot_overlays(ashita):
    """(2.16.0) The pack folders XIPivot hands the game files from, the one that wins first: the [overlays] of
    <ashita>/config/pivot/pivot.ini, numbered from 0 (XIPivot stops at the first missing number), found under its
    root_path (by default <ashita>/polplugins/DATs). [] without Ashita, XIPivot or packs."""
    if not ashita or not os.path.isfile(os.path.join(ashita, "polplugins", "pivot.dll")):
        return []
    try:
        with open(os.path.join(ashita, "config", "pivot", "pivot.ini"), encoding="utf-8-sig", errors="replace") as f:
            text = f.read().replace("\r\n", "\n")
    except OSError:
        return []
    m = _ROOT_PATH.search(text)
    root = m.group(1).strip().strip('"') if m and m.group(1).strip() else ""
    if not root:      # (a root_path that is gone: XIPivot loads nothing from it, and nor do we)
        root = os.path.join(ashita, "polplugins", "DATs")
    section = _OVERLAYS.search(text)
    names = {}
    for line in (section.group(1).split("\n") if section else []):
        e = _OVERLAY.match(line)
        if e and e.group(2):
            names.setdefault(int(e.group(1)), e.group(2))
    out, n = [], 0
    while n in names:
        folder = os.path.join(root, names[n])
        if os.path.isdir(folder):
            out.append(folder)
        n += 1
    return out


class Maps:
    WORLD = WORLD_FILE
    EAST = EAST_FILE
    SMALL = 512         # the size the page's small maps ask for

    def __init__(self, game_dir, cache_dir=None, table=None, overlays=None):
        self.game = game_dir or ""
        self.overlays = list(overlays or [])   # (2.16.0) HD pack folders, first wins (pivot_overlays)
        self.making = {}     # PNG cache name -> lock, so two requests for one picture decode it once
        self.cache_dir = cache_dir or paths.store("maps")
        self.table = load_table() if table is None else table
        self.pieces = load_pieces() if table is None else {}
        self.lock = threading.Lock()
        self.decoded = {}    # file id -> (w, h, rgba) or None
        self.backgrounds = {}  # file id -> parchment colour
        self.grids = {}      # (2.60.3) file id -> its grid lines (grid_lines), which Maps.scores does not count as ink
        self.pngs = {}       # file id -> PNG bytes
        self.textures = {}   # (path, texture name) -> texture, while logos are made (several share one texture)
        self.pixel_lock = threading.Lock()
        self.pixel_files = collections.OrderedDict()  # (2.40.1) file id -> MapPixels or None, the newest PIXEL_FILES

    def available(self):
        return bool(self.table) and os.path.isfile(os.path.join(self.game, "VTABLE.DAT"))

    def maps_of(self, zone):
        return self.table.get(int(zone)) or []

    def said_floor(self, zone, idx):
        """The map of an area for the floor number the game gives (a piece of a floor: that floor), None when the area
        has no such map."""
        zone, idx = int(zone), int(idx)
        idx = self.pieces.get((zone, idx), idx)
        return idx if any(m["map"] == idx for m in self.maps_of(zone)) else None

    def picture(self, file_id):
        """(w, h, rgba) of a map picture, or None when the client does not have it."""
        with self.lock:
            if file_id in self.decoded:
                return self.decoded[file_id]
            pic = None
            path = dat_path(self.game, file_id)
            if path:
                try:
                    with open(path, "rb") as f:
                        pic = decode_map(f.read())
                except (OSError, ValueError, struct.error):
                    pic = None
            self.decoded[file_id] = pic
            return pic

    PIXEL_FILES = 64     # map files kept for scores() (about 260 KB each)

    def pixels(self, file_id):
        """(2.40.1) A map picture's pixels read one at a time (MapPixels), or None when the client does not have it.
        For finding floors: no whole picture is decoded."""
        with self.pixel_lock:
            if file_id in self.pixel_files:
                self.pixel_files.move_to_end(file_id)
                return self.pixel_files[file_id]
        pix = None
        path = dat_path(self.game, file_id)
        if path:
            try:
                with open(path, "rb") as f:
                    pix = MapPixels(f.read())
            except (OSError, ValueError, struct.error):
                pix = None
        with self.pixel_lock:
            self.pixel_files[file_id] = pix
            while len(self.pixel_files) > self.PIXEL_FILES:
                self.pixel_files.popitem(last=False)
        return pix

    def png(self, file_id):
        """PNG bytes of a map picture (from the disk cache when it was made before), or None."""
        if file_id in self.pngs:
            return self.pngs[file_id]
        cached = os.path.join(self.cache_dir, "%d-%s.png" % (file_id, DECODE_MARK))
        try:
            with open(cached, "rb") as f:
                data = f.read()
        except OSError:
            pic = self.picture(file_id)
            if pic is None:
                return None
            data = png(*pic)
            try:
                os.makedirs(self.cache_dir, exist_ok=True)
                with open(cached + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(cached + ".tmp", cached)
            except OSError:
                pass
        self.pngs[file_id] = data
        return data

    def version(self):
        """(2.16.0) A short mark of the packs in use: the page puts it in its picture addresses, so a picture the
        browser kept from before a pack was added or taken off is not shown. (2.67.2) DECODE_MARK is in it too, so a
        pack's pictures made by the old reading go; without packs it stays "game" (the game's own maps only moved)."""
        if not self.overlays:
            return "game"
        return hashlib.sha1("|".join(self.overlays + [DECODE_MARK]).encode("utf-8")).hexdigest()[:8]

    def source(self, file_id):
        """(2.16.0) (path, pack folder or None): the file the game shows for a file id, from the first pack that has
        it, else the client's own. (None, None) when the client does not have the file."""
        path = dat_path(self.game, file_id)
        if not path:
            return None, None
        rel = os.path.relpath(path, self.game)
        for pack in self.overlays:
            p = os.path.join(pack, rel)
            if os.path.isfile(p):
                return p, pack
        return path, None

    def shown_png(self, file_id, size=None):
        """(2.16.0) PNG bytes of a map picture as the game shows it (from an HD pack when one has it, else the
        client's own), or None. size: shrink a bigger picture to about this many pixels across (the small maps).
        Kept on disk under a name made from the file, its size and time, so a changed pack makes a new one."""
        path, pack = self.source(file_id)
        if path is None:
            return None
        if pack is None:
            pic = self.picture(file_id) if size else None
            if not size or pic is None or pic[0] <= size:
                return self.png(file_id)
        try:
            st = os.stat(path)
        except OSError:
            return self.png(file_id)
        tag = hashlib.sha1(("%s|%d|%d" % (path, st.st_size, int(st.st_mtime))).encode("utf-8")).hexdigest()[:10]
        # (2.18.1 "a": the small copies are averaged now; the old point-sampled ones in the cache are not used)
        name = "%d-%s%s-%s.png" % (file_id, tag, "-%da" % size if size else "", DECODE_MARK)
        if name in self.pngs:
            return self.pngs[name]
        with self.lock:
            lock = self.making.setdefault(name, threading.Lock())
        with lock:
            if name in self.pngs:
                return self.pngs[name]
            cached = os.path.join(self.cache_dir, name)
            try:
                with open(cached, "rb") as f:
                    data = f.read()
            except OSError:
                data = None
            if data is None:
                try:
                    with open(path, "rb") as f:
                        raw = f.read()
                    width = abs(struct.unpack_from("<i", raw, HEADER_AT + 4)[0])
                    step = 1
                    while size and width // (step * 2) >= size:
                        step *= 2
                    data = png(*decode_map(raw, step))
                except (OSError, ValueError, struct.error):
                    return self.png(file_id) if pack else None   # (a pack file that is not a map: the game's own)
                try:
                    os.makedirs(self.cache_dir, exist_ok=True)
                    with open(cached + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(cached + ".tmp", cached)
                except OSError:
                    pass
            if size:                # (small ones stay in memory; a 2048 one is 4 MB and is read from disk)
                self.pngs[name] = data
            return data

    def logo(self, key, lang="ja"):
        """PNG bytes of an expansion's logo from the client, Japanese or (lang "en") English, or None."""
        if key not in LOGOS:
            return None
        lang = "en" if lang == "en" else "ja"
        cache_key = "logo-%s-%s" % (key, lang)
        if cache_key in self.pngs:
            return self.pngs[cache_key]
        # (2.10.8) kept on disk beside the map pictures, like them: finding a logo in the client's texture file takes
        # about 0.05 s, so the ten of a language made the NMs tab's first open half a second slower
        cached = os.path.join(self.cache_dir, "%s.png" % cache_key)
        try:
            with open(cached, "rb") as f:
                self.pngs[cache_key] = f.read()
            return self.pngs[cache_key]
        except OSError:
            pass
        name, x, y, w, h = LOGOS[key]
        path = os.path.join(self.game, LOGO_FILE)
        if lang == "en" and name in LOGO_EN:
            name, path = LOGO_EN[name], dat_path(self.game, LOGO_FILE_EN) or ""
        elif lang == "en" and name == "xilogo":
            x, y, w, h = ORIG_EN_CROP
        data = None
        try:
            if (path, name) not in self.textures:
                with open(path, "rb") as f:
                    self.textures[(path, name)] = find_texture(f.read(), name)
            tex = self.textures[(path, name)]
            if tex is not None and x + w <= tex[0] and y + h <= tex[1]:
                data = png(w, h, crop(tex[0], tex[2], x, y, w, h))
        except OSError:
            pass
        if data is not None:
            try:
                os.makedirs(self.cache_dir, exist_ok=True)
                with open(cached + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(cached + ".tmp", cached)
            except OSError:
                pass
        self.pngs[cache_key] = data
        return data

    def area_names(self):
        """(2.10.0) {zone id: {"en", "ja"}} from the client's area-name files; {} without a client."""
        if getattr(self, "_area_names", None) is not None:
            return self._area_names
        names = {}
        for lang, (fid, enc) in AREA_NAME_FILES.items():
            path = dat_path(self.game, fid) if self.game else None
            if not path:
                continue
            try:
                with open(path, "rb") as f:
                    texts = dmsg_first_strings(f.read(), enc)
            except OSError:
                continue
            for zone, text in enumerate(texts):
                if text and text not in ("none", "unknown"):
                    names.setdefault(zone, {})[lang] = text
        self._area_names = names
        return names

    def region_names(self):
        """(2.10.1) {English region name: Japanese} from the client's region-name files, with the server's own names
        for the regions it calls otherwise (REGION_ALIASES); {} without a client."""
        if getattr(self, "_region_names", None) is not None:
            return self._region_names
        lists = {}
        for lang, (fid, enc) in REGION_NAME_FILES.items():
            path = dat_path(self.game, fid) if self.game else None
            try:
                with open(path, "rb") as f:
                    lists[lang] = dmsg_first_strings(f.read(), enc)
            except (OSError, TypeError):
                lists[lang] = []
        names = {en: ja for en, ja in zip(lists.get("en", []), lists.get("ja", [])) if en and ja}
        for ours, theirs in REGION_ALIASES.items():
            if theirs in names:
                names[ours] = names[theirs]
        self._region_names = names
        return names

    def place(self, zone, points):
        """Which map (floor) of an area a spawn area is on: the first of scores(), or None when it fits on no map."""
        ranked = self.scores(zone, points)
        return ranked[0][0] if ranked else None

    def scores(self, zone, points):
        """The maps (floors) of an area a spawn area fits on, best first: [(map, score)]. points: [(x, z)]. With one
        map, that map. With several, by how much is drawn under the points (see ink_at), counting only the part
        inside the picture's frame: (2026-12-03) the frame and its grid letters (the outer 16 px, see grid()) are ink
        on every floor and had put spawn areas of other floors on Map 1's top edge (Gusgen Mines). A map the spawn
        area fits only on the frame of comes last, with score -0.5. The heights then correct it (by_height).
        (2.50.4) Ink found at the same spot of the picture on every floor of the area does not count: the floors share
        one parchment, so its burnt edges (wider than the frame on HD maps), title ribbon, grid and compass are on all
        of them, and had put the spawns of Bhaflau Remnants' floor 4 on floor 3's ribbon and top edge (all its NMs
        stand at one height, so by_height could not put them right). Only what a floor draws itself counts, at the
        point (as ink_at) and on two rings round it (OWN_RING): a spawn inside a room has only parchment under it, and
        the room's walls round it then say which floor it is on."""
        maps = self.maps_of(zone)
        readers, seen = {}, {}

        def reader(m):
            if m["file"] not in readers:
                pix = self.pixels(m["file"])     # (2.40.1) only the pixels looked at, not the whole picture
                if pix is not None and m["file"] not in self.backgrounds:
                    self.backgrounds[m["file"]] = background_of(pix.width, pix.height, pix.rgb)
                if pix is not None and m["file"] not in self.grids:
                    self.grids[m["file"]] = grid_lines(pix.width, pix.height, pix.rgb, self.backgrounds[m["file"]])
                readers[m["file"]] = pix and (pix, self.backgrounds[m["file"]], self.grids[m["file"]])
            return readers[m["file"]]

        def on_grid(pix, cols, rows, x, y):
            step = max(1, int(round(GRID_STEP * pix.width / 512.0)))
            return x % step in cols or y % step in rows

        def ink(m, px, py):
            """How far one pixel at (px, py) of the 512 picture is from the parchment, or None off the picture or on
            one of its grid lines (2.60.3): a floor draws its rooms over the grid, so where another floor has rooms
            this one showed bare grid lines, and those counted as drawn."""
            pix, bg, (cols, rows) = reader(m)
            x, y = int(px * pix.width / 512.0), int(py * pix.height / 512.0)
            key = (m["file"], x, y)
            if key not in seen:
                if on_grid(pix, cols, rows, x, y):
                    seen[key] = None
                elif 0 <= x < pix.width and 0 <= y < pix.height:
                    r, g, b = pix.rgb(x, y)
                    seen[key] = abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2])
                else:
                    seen[key] = None
            return seen[key]

        def near(o, px, py):
            """The most ink of floor o within SHARED_SLACK px of (px, py): the floors' copies of the ribbon or the
            frame can sit a pixel or two apart."""
            got = [v for v in (ink(o, px + dx, py + dy) for dx, dy in SHARED_WINDOW) if v is not None]
            return max(got) if got else None

        def own(m, px, py):
            """The ink of this floor at (px, py) less what every other floor of the area draws there too."""
            mine = ink(m, px, py)
            if mine is None:
                return None
            others = [v for v in (near(o, px, py) for o in maps if o is not m and reader(o)) if v is not None]
            return max(0, mine - min(others)) if others else mine

        def drawn(m, px, py, ring):
            got = [v for v in (own(m, px + dx, py + dy) for dx, dy in ring) if v is not None]
            return sum(got) / len(got) if got else 0.0

        ranked = []
        for m in maps:
            onto = [to_pixel(m, x, z) for x, z in points]
            onto = [(px, py) for px, py in onto if 0 <= px < 512 and 0 <= py < 512]
            if not onto:
                continue
            if len(maps) == 1:
                return [(m["map"], 0.0)]
            inside = [(px, py) for px, py in onto if FRAME <= px < 512 - FRAME and FRAME <= py < 512 - FRAME]
            if not inside:
                ranked.append((m["map"], -0.5))
                continue
            if not reader(m):
                score = 0.0
            else:
                score = sum(drawn(m, px, py, INK_SPOT) + drawn(m, px, py, OWN_RING) for px, py in inside) / len(points)
            ranked.append((m["map"], score))
        ranked.sort(key=lambda r: -r[1])
        if len(ranked) > 1:
            owner = self._patch_owner(maps, reader, on_grid, points)
            # (only a close call: where the floors do not share one parchment, or by the picture's burnt edge, the
            # patches can mislead, and a floor the ink clearly prefers stays first)
            if owner is not None and owner != ranked[0][0] and dict(ranked)[owner] >= PATCH_CLOSE * ranked[0][1]:
                ranked.sort(key=lambda r: r[0] != owner)
        return ranked

    def _patch_owner(self, maps, reader, on_grid, points):
        """(2.60.3) The floor that drew the patch a spot lies in, when the pictures say so clearly, else None. Ink
        alone cannot tell: a room's fill can be near the parchment's usual colour while a bare floor's parchment is
        stained darker there (Beadeaux: the spawns in floor 1's rooms went to the tunnels floor). But the floors share
        one parchment, nearly pixel for pixel where they are bare, so where they differ one of them drew, and at the
        patch's edge that floor's picture changes sharply (its outline, or its fill giving way to parchment) while a
        bare floor's parchment just goes on. From the spot's place on each floor, rays go out to where the floors agree
        again and compare each floor's change there; a floor whose patch it is in at most rays wins."""
        pics = [(m, reader(m)) for m in maps]
        pics = [(m, got) for m, got in pics if got]
        if len(pics) < 2:
            return None

        def colours(qx, qy):
            out = []
            for m, (pix, _, (cols, rows)) in pics:
                x, y = int(qx * pix.width / 512.0), int(qy * pix.height / 512.0)
                if not (0 <= x < pix.width and 0 <= y < pix.height) or on_grid(pix, cols, rows, x, y):
                    return None
                out.append(pix.rgb(x, y))
            return out

        def spread(cs):
            return sum(max(c[i] for c in cs) - min(c[i] for c in cs) for i in range(3))

        def mean(rows, k):
            got = [r[k] for r in rows]
            return [sum(c[i] for c in got) / len(got) for i in range(3)]

        best = {}
        for m, _ in pics:
            onto = [to_pixel(m, x, z) for x, z in points]
            onto = [(px, py) for px, py in onto if FRAME <= px < 512 - FRAME and FRAME <= py < 512 - FRAME]
            if not onto:
                continue
            sx, sy = sum(p[0] for p in onto) / len(onto), sum(p[1] for p in onto) / len(onto)
            here = colours(sx, sy)
            if here is None or spread(here) < PATCH_DIFFER:
                continue
            wins = rays = 0
            for a in range(PATCH_RAYS):
                dx, dy = math.cos(2 * math.pi * a / PATCH_RAYS), math.sin(2 * math.pi * a / PATCH_RAYS)
                trail, agree = [], 0
                for t in range(1, PATCH_REACH):
                    cs = colours(sx + dx * t, sy + dy * t)
                    if cs is None:
                        continue
                    trail.append((spread(cs) < PATCH_DIFFER, cs))
                    agree = agree + 1 if trail[-1][0] else 0
                    if agree == PATCH_EDGE:
                        break
                if agree < PATCH_EDGE or len(trail) < 2 * PATCH_EDGE:
                    continue
                inside = [cs for same, cs in trail[-2 * PATCH_EDGE:-PATCH_EDGE]]
                outside = [cs for same, cs in trail[-PATCH_EDGE:]]
                jumps = []
                for k in range(len(pics)):
                    # (the strongest pixel against the parchment outside: a dark outline and a light fill averaged
                    # would come out near the parchment's colour)
                    o_c = mean(outside, k)
                    jumps.append(max(sum(abs(cs[k][c] - o_c[c]) for c in range(3)) for cs in inside))
                order = sorted(range(len(jumps)), key=lambda k: -jumps[k])
                rays += 1
                if pics[order[0]][0] is m and jumps[order[0]] >= PATCH_JUMP and jumps[order[0]] >= 2 * jumps[order[1]]:
                    wins += 1
            if rays >= PATCH_RAYS // 4:
                best[m["map"]] = wins / float(rays)
        if not best:
            return None
        top = max(best, key=best.get)
        others = [v for k, v in best.items() if k != top]
        if best[top] >= 0.5 and all(v < 0.25 for v in others):
            return top
        return None
