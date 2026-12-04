"""World monitor: the game's own area maps, read from the player's FFXI client folder, for the NMs tab.

The pictures are never copied into the kit: each one is read from the client's DAT files the first time the page asks
for it, turned into a PNG and kept in <kit>/logs/world_monitor_maps/ (and in memory).

What is shipped is world_monitor/map_table.json, made by tools/make_map_table.py from the client's own map
table (FFXiMain.dll): for each area its maps (floors), each with its picture, scale and offset. A game position (x, z,
the horizontal coordinates the server uses) lands on the 512 x 512 picture at
    px = x * scale / 5 - offX,   py = -z * scale / 5 - offY

DAT files: VTABLE.DAT[file id] = the ROM number, FTABLE.DAT holds a uint16 at file id * 2: ROM/<v >> 7>/<v & 0x7F>.DAT
(ROM2 and later have their own ROMn/VTABLEn.DAT and FTABLEn.DAT). A map DAT has a flag byte at 0x30, a 40-byte
BITMAPINFOHEADER at 0x41 and then either (0xB1) a 256-colour BGRA palette and 8-bit pixels stored bottom-up, or
(0xA1) "3TXD", 8 bytes and DXT3 blocks stored top-down.
"""
import json
import os
import struct
import threading
import zlib

import world_monitor_paths as paths

HERE = paths.HERE
TABLE_FILE = os.path.join(HERE, "world_monitor", "map_table.json")
PICTURE_BASE = {0: 0x14C0, 1: 0xD02F, 2: 0xD417}    # by category; any other category: 0x1592
WORLD_FILE = 0x14C0      # "menumap conquest": the map of Vana'diel the Region Info menu shows (no names on it)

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


# ---------------------------------------------------------------- the table (tested)
def load_table(path=TABLE_FILE):
    """{zone id: [map, ...]} with each map {"map", "order", "scale", "file", "offX", "offY"}, in the game's order."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for row in raw.get("maps") or []:
        zone, idx, order, cat, scale, pic, off_x, off_y = row
        base = PICTURE_BASE.get(cat, OTHER_BASE)
        out.setdefault(int(zone), []).append({"map": idx, "order": order, "scale": scale, "file": base + pic,
                                              "offX": off_x, "offY": off_y})
    for maps in out.values():
        maps.sort(key=lambda m: m["map"])
    return out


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


def decode_map(data):
    """A map DAT -> (width, height, RGBA bytes). Raises ValueError for anything else."""
    if len(data) < HEADER_AT + 40:
        raise ValueError("too short for a map")
    flag = data[0x30]
    _, width, height, _, bpp = struct.unpack_from("<IiiHH", data, HEADER_AT)
    width, height = abs(width), abs(height)
    if not (16 <= width <= 2048 and 16 <= height <= 2048):
        raise ValueError("odd picture size %dx%d" % (width, height))
    at = HEADER_AT + 40
    if flag == 0xB1:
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
        return width, height, decode_dxt3(data, at + 12, width, height)
    raise ValueError("unknown map format 0x%02X" % flag)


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


def background(width, height, rgba):
    """The picture's most common colour (the parchment), from a coarse sample."""
    counts = {}
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            o = (y * width + x) * 4
            key = (rgba[o] >> 4, rgba[o + 1] >> 4, rgba[o + 2] >> 4)
            counts[key] = counts.get(key, 0) + 1
    r, g, b = max(counts, key=counts.get)
    return r * 16 + 8, g * 16 + 8, b * 16 + 8


def ink_at(width, height, rgba, bg, px, py, size=512):
    """How much is drawn at and right around (px, py) on a picture scaled to size x size: the mean distance from the
    parchment colour bg (0 = plain parchment). A spawn area on another floor lands on plain parchment."""
    sx, sy = width / float(size), height / float(size)
    total = n = 0
    for dx, dy in ((0, 0), (-3, 0), (3, 0), (0, -3), (0, 3)):
        x, y = int((px + dx) * sx), int((py + dy) * sy)
        if 0 <= x < width and 0 <= y < height:
            o = (y * width + x) * 4
            total += abs(rgba[o] - bg[0]) + abs(rgba[o + 1] - bg[1]) + abs(rgba[o + 2] - bg[2])
            n += 1
    return total / n if n else 0


FRAME = 16          # the picture's frame with its grid letters, in pixels of the 512 map (grid() starts inside it)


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
    known = {mp for mp, ys in heights.items() if len(ys) >= 3}  # (fewer cannot say which one is out of place)
    heights = {mp: sorted(ys)[len(ys) // 2] for mp, ys in heights.items()}
    out = []
    for s, mp in zip(spawns, picks):
        y = s.get("y")
        if mp in known and y is not None and abs(y - heights[mp]) > gap:
            fits = [m for m, score in s["scores"] if score >= 0 and (m not in heights or abs(heights[m] - y) <= gap)]
            mp = fits[0] if fits else mp
        out.append(mp)
    return out


def place_players(players, maps):
    """(2.15.0) The real players logged in, each with where it stands on its area's maps, for the NMs tab's "you" mark:
    a copy of each player with "map" (the floor, by Maps.scores), "c" ([px, py] on that 512 x 512 picture) and "grid"
    ("G-8") when the area has a map the position falls on. players: the live file's [{"zone", "x", "z", ...}]; maps: a
    Maps (or None without the client). A player it cannot place is kept as it was."""
    out = []
    for p in players or []:
        row = dict(p)
        out.append(row)
        if maps is None or p.get("zone") is None or p.get("x") is None or p.get("z") is None:
            continue
        try:
            ranked = maps.scores(int(p["zone"]), [(p["x"], p["z"])])
        except Exception:
            continue
        m = next((mm for mm in maps.maps_of(int(p["zone"])) if ranked and mm["map"] == ranked[0][0]), None)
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
class Maps:
    WORLD = WORLD_FILE

    def __init__(self, game_dir, cache_dir=None, table=None):
        self.game = game_dir or ""
        self.cache_dir = cache_dir or paths.kit_file("logs", "world_monitor_maps")
        self.table = load_table() if table is None else table
        self.lock = threading.Lock()
        self.decoded = {}    # file id -> (w, h, rgba) or None
        self.backgrounds = {}  # file id -> parchment colour
        self.pngs = {}       # file id -> PNG bytes
        self.textures = {}   # (path, texture name) -> texture, while logos are made (several share one texture)

    def available(self):
        return bool(self.table) and os.path.isfile(os.path.join(self.game, "VTABLE.DAT"))

    def maps_of(self, zone):
        return self.table.get(int(zone)) or []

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

    def png(self, file_id):
        """PNG bytes of a map picture (from the disk cache when it was made before), or None."""
        if file_id in self.pngs:
            return self.pngs[file_id]
        cached = os.path.join(self.cache_dir, "%d.png" % file_id)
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
        area fits only on the frame of comes last, with score -0.5. The heights then correct it (by_height)."""
        maps = self.maps_of(zone)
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
            pic = self.picture(m["file"])
            if pic is None:
                score = 0.0
            else:
                bg = self.backgrounds.get(m["file"])
                if bg is None:
                    bg = self.backgrounds[m["file"]] = background(*pic)
                score = sum(ink_at(pic[0], pic[1], pic[2], bg, px, py) for px, py in inside) / len(points)
            ranked.append((m["map"], score))
        ranked.sort(key=lambda r: -r[1])
        return ranked
