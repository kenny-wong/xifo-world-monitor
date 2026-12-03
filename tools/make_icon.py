"""Makes world_monitor/icon.ico: the World monitor's icon (the desktop shortcut, tools/make_desktop_shortcut.py).

    python tools/make_icon.py

A gold globe (the page's accent, #d9b45a) with its lines of latitude and longitude on the page's dark panel colour,
and a green dot: the world, live. Drawn in plain Python (no Pillow): each pixel is sampled 4 x 4 times for smooth
edges, written as PNG images (zlib) inside one .ico file at 16, 24, 32, 48, 64 and 256 pixels.
"""
import math
import os
import struct
import zlib

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
OUT = os.path.join(ROOT_DIR, "world_monitor", "icon.ico")
SIZES = (16, 24, 32, 48, 64, 256)
SAMPLES = 4

PANEL = (23, 27, 36)          # --panel
EDGE = (45, 52, 68)
GOLD = (217, 180, 90)         # --accent
DEEP = (40, 46, 62)           # the globe's face
GREEN = (63, 185, 120)


def colour_at(x, y):
    """The colour (r, g, b, a) at a point of the unit square (0..1, y down)."""
    # the tile: a rounded square
    r = 0.19
    dx, dy = max(abs(x - 0.5) - (0.5 - r), 0), max(abs(y - 0.5) - (0.5 - r), 0)
    corner = math.hypot(dx, dy)
    if corner > r:
        return (0, 0, 0, 0)
    colour = EDGE if corner > r - 0.025 else PANEL
    # the globe
    cx, cy, R = 0.47, 0.5, 0.33
    d = math.hypot(x - cx, y - cy)
    line = 0.028
    if d <= R + line / 2:
        if d >= R - line / 2:
            return GOLD + (255,)
        colour = DEEP
        u, v = (x - cx) / R, (y - cy) / R
        # lines of latitude: the equator and two more
        for lat in (-0.5, 0.0, 0.5):
            if abs(v - lat) < line / R / 2 * 0.9:
                return GOLD + (255,)
        # lines of longitude: the middle one and two ellipses
        for k in (0.0, 0.55):
            half = math.sqrt(max(1 - v * v, 0))
            if k == 0.0:
                if abs(u) < line / R / 2 * 0.9:
                    return GOLD + (255,)
            elif abs(abs(u) - k * half) < line / R / 2 * 0.9:
                return GOLD + (255,)
    # the live dot, bottom right, with a dark ring so it stands off the globe
    gx, gy, gr = 0.76, 0.76, 0.11
    g = math.hypot(x - gx, y - gy)
    if g <= gr:
        return GREEN + (255,)
    if g <= gr + 0.035:
        return PANEL + (255,)
    return colour + (255,)


def render(size):
    """size x size RGBA rows (bytes per row, each led by PNG's filter byte 0)."""
    rows = []
    step = 1.0 / (size * SAMPLES)
    for py in range(size):
        row = bytearray([0])
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    c = colour_at((px * SAMPLES + sx + 0.5) * step, (py * SAMPLES + sy + 0.5) * step)
                    a = c[3]
                    acc[0] += c[0] * a
                    acc[1] += c[1] * a
                    acc[2] += c[2] * a
                    acc[3] += a
            n = SAMPLES * SAMPLES
            alpha = acc[3] / n
            if acc[3]:
                row += bytes((round(acc[0] / acc[3]), round(acc[1] / acc[3]), round(acc[2] / acc[3]), round(alpha)))
            else:
                row += b"\0\0\0\0"
        rows.append(bytes(row))
    return rows


def png(size):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)       # 8-bit RGBA
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(render(size)), 9))
            + chunk(b"IEND", b""))


def ico(sizes=SIZES):
    images = [png(s) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in zip(sizes, images):
        dim = 0 if size >= 256 else size
        out += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return out + b"".join(images)


def main():
    data = ico()
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes, %s px)" % (OUT, len(data), ", ".join(map(str, SIZES))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
