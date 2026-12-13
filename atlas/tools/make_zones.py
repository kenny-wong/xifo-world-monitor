"""Cut the zone maps drawn on source/world-map.jpg into one shape per zone.

1. Find the drawn zone maps: inland pixels that carry many fine lines or a fill
   colour unlike the plain parchment, smoothed into solid areas.
2. Split them between zones with the seed points in tools/places.json
   (a watershed that grows every seed through the drawn areas).
3. Trace each zone's area into polygons in source-image pixels.

Writes public/data/zone-shapes.json; tools/shape-fixes.json (outlines drawn by hand) replaces the trace for its areas. Needs numpy, opencv-python-headless,
pillow, scipy and scikit-image (dev only; the site itself has no dependencies):

    python tools/make_zones.py [--preview out.jpg]
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage.segmentation import watershed

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "world-map.jpg"
PLACES = ROOT / "tools" / "places.json"
OUT = ROOT / "public" / "data" / "zone-shapes.json"
FIXES = ROOT / "tools" / "shape-fixes.json"  # outlines drawn by hand, used in place of the trace
F = 3  # work at a third of the size
COMPACT = 0.006  # 0 follows colour edges only; higher gives rounder zones
LAND = np.array([242, 218, 162])


def disc(n):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))


def drawn_areas(im):
    w, h = im.size
    full = np.asarray(im)
    a = np.asarray(im.resize((w // F, h // F), Image.BOX)).astype(np.int16)
    dl = np.abs(a - LAND).sum(2)
    sat = a.max(2) - a.min(2)
    val = a.max(2)
    # sea: large grey unsaturated areas (with their depth lines)
    sea0 = ((sat < 22) & (val >= 120) & (val <= 215)).astype(np.uint8)
    n0, l0, st0, _ = cv2.connectedComponentsWithStats(sea0, 4)
    sea = np.isin(l0, [i for i in range(1, n0) if st0[i, cv2.CC_STAT_AREA] > 5000])
    # land: what is left, minus sea labels (pieces with almost no parchment)
    n1, l1, st1, _ = cv2.connectedComponentsWithStats((~sea).astype(np.uint8), 4)
    landpix = np.bincount(l1.ravel(), weights=(dl < 70).ravel(), minlength=n1)
    frac = landpix / np.maximum(st1[:, cv2.CC_STAT_AREA], 1)
    good = [i for i in range(1, n1) if frac[i] > 0.15 and st1[i, cv2.CC_STAT_AREA] > 30]
    cont = np.isin(l1, good).astype(np.uint8)
    interior = cv2.erode(cont, disc(15))  # keep away from the coastline
    # drawn maps: dense fine lines, or a fill unlike plain parchment
    edges = cv2.Canny(cv2.cvtColor(full, cv2.COLOR_RGB2GRAY), 40, 110)
    ep = cv2.resize((edges > 0).astype(np.float32), (w // F, h // F), interpolation=cv2.INTER_AREA)
    score = cv2.blur(ep, (21, 21)) + 0.6 * cv2.blur((dl > 50).astype(np.float32), (9, 9))
    art = ((score > 0.10) & (interior > 0)).astype(np.uint8)
    art = cv2.morphologyEx(art, cv2.MORPH_CLOSE, disc(11))
    holes = ndi.binary_fill_holes(art) & (art == 0)
    nh, lh, sth, _ = cv2.connectedComponentsWithStats(holes.astype(np.uint8), 4)
    small = np.isin(lh, [i for i in range(1, nh) if sth[i, cv2.CC_STAT_AREA] < 3000])
    art = (art | small).astype(np.uint8)  # fill small gaps, keep wide plain land
    art = cv2.morphologyEx(art, cv2.MORPH_OPEN, disc(15))
    return a.astype(np.uint8), art, cont


def split(a, art, cont, places):
    seeds = places["seeds"]
    radius = places.get("radius", {})
    ids = sorted(seeds, key=int)
    mask = art.copy()
    for zid in ids:
        r = max(int(radius.get(zid, 45)) // F, 4)
        for x, y in seeds[zid]:
            cv2.circle(mask, (x // F, y // F), r, 1, -1)
    mask &= cont
    seedmap = np.zeros(mask.shape, np.int32)
    for i, zid in enumerate(ids):
        for x, y in seeds[zid]:
            cv2.circle(seedmap, (x // F, y // F), 4, i + 2, -1)
    # keep only drawn areas that hold a seed (drops stray labels and art)
    n, comp = cv2.connectedComponents(mask, connectivity=8)
    seeded = np.unique(comp[(seedmap > 0) & (mask > 0)])
    mask = np.isin(comp, seeded[seeded > 0])
    # grow the seeds through the drawn areas; borders settle on colour changes
    # between neighbouring zone maps, with a pull towards compact shapes
    smooth = cv2.GaussianBlur(cv2.cvtColor(a, cv2.COLOR_RGB2LAB).astype(np.float32), (0, 0), 4)
    grad = sum(np.hypot(cv2.Sobel(smooth[..., c], cv2.CV_32F, 1, 0), cv2.Sobel(smooth[..., c], cv2.CV_32F, 0, 1))
               for c in range(3))
    grad = grad / max(float(np.percentile(grad[mask], 99)), 1e-6)
    markers = watershed(grad, seedmap, mask=mask, compactness=COMPACT).astype(np.int32)
    return ids, markers


def trace(ids, markers):
    shapes = {}
    for i, zid in enumerate(ids):
        m = (markers == i + 2).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, disc(3))
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        rings = []
        for c in sorted(cnts, key=cv2.contourArea, reverse=True):
            if cv2.contourArea(c) < 150 and rings:
                continue
            c = cv2.approxPolyDP(c, 1.2, True)
            if len(c) >= 3:
                rings.append([[int(p[0][0] * F + F // 2), int(p[0][1] * F + F // 2)] for p in c])
        if rings:
            shapes[zid] = rings
        else:
            print("no shape for zone", zid, file=sys.stderr)
    return shapes


def preview(a, ids, markers, path):
    rng = np.random.default_rng(7)
    col = np.zeros((len(ids) + 2, 3), np.uint8)
    col[2:] = rng.integers(40, 255, (len(ids), 3))
    lab = np.clip(markers, 0, None)
    vis = (a * 0.55).astype(np.uint8)
    m = lab >= 2
    vis[m] = (a[m] * 0.35 + col[lab[m]] * 0.65).astype(np.uint8)
    vis[markers == -1] = (255, 0, 0)
    Image.fromarray(vis).save(path, quality=85)


def main():
    places = json.loads(PLACES.read_text(encoding="utf-8"))
    im = Image.open(SRC).convert("RGB")
    a, art, cont = drawn_areas(im)
    ids, markers = split(a, art, cont, places)
    shapes = trace(ids, markers)
    if FIXES.exists():
        shapes.update(json.loads(FIXES.read_text(encoding="utf-8")).get("shapes") or {})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"width": im.size[0], "height": im.size[1], "shapes": shapes},
                              separators=(",", ":")), encoding="utf-8")
    print(f"{len(shapes)} zone shapes -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")
    if "--preview" in sys.argv:
        preview(a, ids, markers, sys.argv[sys.argv.index("--preview") + 1])


if __name__ == "__main__":
    main()
