"""Cut source/world-map.jpg into a zoom pyramid of 512 px WebP tiles.

Level N (the largest) is the source size; each level below halves it, down to
one that fits in a single tile. Writes public/tiles/<level>/<col>_<row>.webp and
public/tiles/info.json. Needs pillow (dev only):

    python tools/make_tiles.py
"""
import json
import math
import shutil
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "world-map.jpg"
OUT = ROOT / "public" / "tiles"
TILE = 512
QUALITY = 82


def main():
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    top = math.ceil(math.log2(max(w, h) / TILE))
    if OUT.exists():
        shutil.rmtree(OUT)
    total = 0
    for level in range(top, -1, -1):
        f = 2 ** (top - level)
        lw, lh = math.ceil(w / f), math.ceil(h / f)
        img = im if f == 1 else im.resize((lw, lh), Image.LANCZOS)
        d = OUT / str(level)
        d.mkdir(parents=True)
        for row in range(math.ceil(lh / TILE)):
            for col in range(math.ceil(lw / TILE)):
                box = (col * TILE, row * TILE, min((col + 1) * TILE, lw), min((row + 1) * TILE, lh))
                p = d / f"{col}_{row}.webp"
                img.crop(box).save(p, "WEBP", quality=QUALITY, method=6)
                total += p.stat().st_size
        print(f"level {level}: {lw}x{lh}")
    im.resize((900, round(900 * h / w)), Image.LANCZOS).save(OUT / "overview.webp", "WEBP", quality=80)
    info = {"width": w, "height": h, "tile": TILE, "maxLevel": top, "format": "webp"}
    (OUT / "info.json").write_text(json.dumps(info), encoding="utf-8")
    print(f"total {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
