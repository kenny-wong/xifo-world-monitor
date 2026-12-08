"""Fit each area drawn on the base map to the game's coordinates, so a spot in the game (an HNM's spawn point, a home
point) can be put exactly where it is on the world map.

The base map's areas are the in-game maps traced north up, most at 0.2915 world pixels per game unit (a few dungeons
and Ghelsba Outpost at other scales). The search below can lock onto a wrong scale near 0.25 (Valkurm, Ronfaure, La
Theine... were wrong that way until 1.9.1), so check the review pictures: put the exits on (links.json) and see that they
end on the drawn roads; correct fits go in "manual". So the scale is taken from a
short list and refined a little, and the offset is searched. For each area this lays the outline of the
in-game map (its dark ink near the edge of the walkable ground, the ground read from the server's navmesh) over the
world map's ink, and keeps the offset where the lines meet best (a chamfer match, a full search then a small refine).

Writes tools/map-fits.json {"scale", "fits": {zone: [ax, bx, az, bz, err]}, "reject": [...], "manual": {...}}:
world x = ax * game x + bx, world y = az * game z + bz; err is the mean distance in world pixels from the in-game
outline to the nearest ink (under ~2.5 is a sure fit). "reject" (by hand, after looking at the overlays) and "manual"
(hand-made fits) are kept when the tool runs again. npm run build:catalog puts the fits into zones.json (zone.fit).

Review pictures (the in-game map laid over the world map, its outline in red) go to .cache/fits/<zone>.jpg.

Needs the FFXI client (the in-game maps, through the World monitor's reader), the server's navmeshes/ and a venv with
numpy, opencv-python-headless, scipy and pillow.

    python tools/fit_maps.py [--zones 100,104] [--server <server folder>] [--kit <kit folder>]
"""
import argparse
import io
import json
import re
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent.parent
MONITOR = ROOT.parent  # the World monitor (this atlas lives in its atlas/ folder)
OUT = ROOT / "tools" / "map-fits.json"
REVIEW = ROOT / ".cache" / "fits"
sys.path.insert(0, str(MONITOR))
import world_monitor_paths as wmp  # noqa: E402  (kit folder: --kit, XIFO_KIT or found; server: XIFO_SERVER or the kit's config)
KIT_DEFAULT = wmp.kit_dir()
SERVER_DEFAULT = wmp.server_dir() or ""
import world_monitor_maps as wm  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SCALES = (0.25, 0.26, 0.27, 0.28, 0.2915, 0.30)  # world pixels per game unit tried (most areas: 0.2915)
TRUNC = 10          # chamfer distances are cut at this many world pixels
REACH = 260         # how far (world pixels) from the area's centre the offset is searched
INK_WORLD = 80      # darker than this (0-255) is ink on the world map
INK_GAME = 125      # darker than this (L of Lab) is ink on an in-game map


def read_nav(path):
    """[[(x, z), ...]] in game coordinates: every walkable polygon of a Detour navmesh set (the server's format:
    'MSET' header, 32-bit tile refs; Detour is right-handed, so game z = -detour z)."""
    data = Path(path).read_bytes()
    magic, _version, ntiles = struct.unpack_from("<iii", data, 0)
    if magic != 0x4D534554:
        raise ValueError(f"{path}: not a navmesh set")
    at = 12 + 28
    polys = []
    for _ in range(ntiles):
        ref, size = struct.unpack_from("<Ii", data, at)
        at += 8
        if not ref or not size:
            break
        head = struct.unpack_from("<15i", data, at)
        poly_count, vert_count = head[6], head[7]
        verts = np.frombuffer(data, "<f4", vert_count * 3, at + 100).reshape(-1, 3)
        p0 = at + 100 + vert_count * 12
        for i in range(poly_count):
            o = p0 + i * 32
            idx = struct.unpack_from("<6H", data, o + 4)
            n = data[o + 30]
            if data[o + 31] >> 6 != 0 or n < 3:   # off-mesh links and degenerate polys
                continue
            polys.append([(float(verts[j, 0]), -float(verts[j, 2])) for j in idx[:n]])
        at += size
    return polys


def norm(s):
    return re.sub(r"[^a-z0-9\[\]]", "", s.lower())


def look(img, pts):
    xi = np.clip(pts[:, 0].astype(int), 0, img.shape[1] - 1)
    yi = np.clip(pts[:, 1].astype(int), 0, img.shape[0] - 1)
    return img[yi, xi]


def fit_one(zid, area, polys, maps, world_rgb, world_l, rings, anchor):
    """(fit dict, review picture) for one area, or (None, reason)."""
    ms = maps.maps_of(zid)
    if not ms:
        return None, "no in-game map"
    # the map most of the walkable ground falls on (an area's maps: 0 outdoors, others for caves and floors)
    def on(m):
        return sum(30 <= wm.to_pixel(m, *p[0])[0] < 482 and 40 <= wm.to_pixel(m, *p[0])[1] < 480 for p in polys[::7])
    m = max(ms, key=on)
    pic = np.array(Image.open(io.BytesIO(maps.png(m["file"]))).convert("RGB").resize((512, 512)))
    walk = np.zeros((512, 512), np.uint8)
    for p in polys:
        q = np.array([wm.to_pixel(m, x, z) for x, z in p])
        cv2.fillPoly(walk, [np.round(q).astype(np.int32)], 1)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(walk)
    walk = np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 0.01 * walk.sum()]).astype(np.uint8)
    if walk.sum() < 200:
        return None, "navmesh not on the map"
    solid = binary_fill_holes(cv2.morphologyEx(walk, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))))
    solid = solid.astype(np.uint8)
    edge = solid - cv2.erode(solid, np.ones((3, 3), np.uint8))
    band = cv2.dilate(edge, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    frame = np.zeros((512, 512), np.uint8)
    frame[36:484, 26:486] = 1
    ink = (cv2.cvtColor(pic, cv2.COLOR_RGB2LAB)[:, :, 0] < INK_GAME).astype(np.uint8) & band & frame
    ys, xs = np.nonzero(ink)
    if len(xs) < 50:
        ys, xs = np.nonzero(edge)
    outline = np.c_[xs, ys].astype(np.float64)[:: max(1, len(xs) // 3000)]
    iy, ix = np.nonzero(solid)
    pick = np.random.default_rng(1).choice(len(ix), min(1500, len(ix)), replace=False)
    inside = np.c_[ix[pick], iy[pick]].astype(np.float64)

    # the world map around the area: its drawn outline when it has one, else around its marker
    if rings:
        allw = np.vstack([np.array(r) for r in rings])
        centre = allw.mean(0)
        x0, y0 = np.maximum(0, allw.min(0) - 300).astype(int)
        x1, y1 = (allw.max(0) + 300).astype(int)
    else:
        centre = np.array(anchor, float)
        x0, y0 = np.maximum(0, centre - 500).astype(int)
        x1, y1 = (centre + 500).astype(int)
    crop = world_l[y0:y1, x0:x1]
    dist = np.minimum(cv2.distanceTransform(1 - (crop < INK_WORLD).astype(np.uint8), cv2.DIST_L2, 3), TRUNC)
    near = np.ones(crop.shape, np.uint8)
    if rings:
        shape = np.zeros(crop.shape, np.uint8)
        cv2.fillPoly(shape, [np.round(np.array(r) - [x0, y0]).astype(np.int32) for r in rings], 1)
        near = cv2.dilate(shape, np.ones((61, 61), np.uint8))
    def cost(t):
        tx, ty, s = t
        c = look(dist, np.c_[tx + s * outline[:, 0], ty + s * outline[:, 1]]).mean() / TRUNC
        return c + 0.5 * (1 - look(near, np.c_[tx + s * inside[:, 0], ty + s * inside[:, 1]]).mean())

    best = (9, None)
    for k0 in SCALES:
        s0 = k0 * 5 / m["scale"]   # world pixels per in-game picture pixel
        cx, cy = centre - [x0, y0] - s0 * inside.mean(0)
        for dx in range(-REACH, REACH + 1, 5):
            for dy in range(-REACH, REACH + 1, 5):
                c = cost((cx + dx, cy + dy, s0))
                if c < best[0]:
                    best = (c, (cx + dx, cy + dy, s0))
    s0 = best[1][2]
    bounded = lambda t: cost(t) if abs(t[2] / s0 - 1) <= 0.04 else 9
    r = minimize(bounded, best[1], method="Nelder-Mead", options={"xatol": 0.02, "fatol": 1e-6, "maxiter": 800,
                 "initial_simplex": [best[1], np.add(best[1], (4, 0, 0)), np.add(best[1], (0, 4, 0)), np.add(best[1], (0, 0, s0 * 0.01))]})
    tx, ty, s = (float(v) for v in r.x)
    err = float(look(dist, np.c_[tx + s * outline[:, 0], ty + s * outline[:, 1]]).mean())
    # game (x, z) -> picture (x * sc / 5 - offX, -z * sc / 5 - offY) -> world (tx + s * px + x0, ty + s * py + y0)
    k = s * m["scale"] / 5
    fit = [round(k, 6), round(tx + x0 - s * m["offX"], 2), round(-k, 6), round(ty + y0 - s * m["offY"], 2), round(err, 2)]

    warp = np.float32([[s, 0, tx], [0, s, ty]])
    size = (crop.shape[1], crop.shape[0])
    over = cv2.warpAffine(pic, warp, size, flags=cv2.INTER_LINEAR)
    shown = cv2.warpAffine(frame * 255, warp, size) > 0
    vis = world_rgb[y0:y1, x0:x1].copy()
    vis[shown] = (vis[shown] * 0.45 + over[shown] * 0.55).astype(np.uint8)
    for x, y in np.c_[tx + s * outline[:, 0], ty + s * outline[:, 1]].astype(int)[::3]:
        cv2.circle(vis, (int(x), int(y)), 1, (220, 0, 0), -1)
    cv2.putText(vis, f"{zid} {area} err {err:.2f}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 0, 0), 2)
    return {"fit": fit, "map": m["map"]}, vis


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zones", help="comma-separated zone ids (default: every area drawn on the map, plus 'marker')")
    ap.add_argument("--server", default=SERVER_DEFAULT)
    ap.add_argument("--kit", default=KIT_DEFAULT)
    args = ap.parse_args()
    cfg = json.loads((Path(args.kit) / "config.json").read_text(encoding="utf-8"))
    maps = wm.Maps(cfg.get("ffxi_client_dir") or "", cache_dir=str(ROOT / ".cache" / "maps"))
    if not maps.available():
        sys.exit("no FFXI client (set ffxi_client_dir in the kit's config.json)")
    shapes = json.loads((ROOT / "public" / "data" / "zone-shapes.json").read_text(encoding="utf-8"))["shapes"]
    places = json.loads((ROOT / "tools" / "places.json").read_text(encoding="utf-8")).get("points", {})
    areas = {a["id"]: a for a in json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))}
    navs = {norm(p.stem): p for p in (Path(args.server) / "navmeshes").glob("*.nav")}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    keep = {k: old.get(k, d) for k, d in (("reject", []), ("manual", {}), ("manual_note", ""), ("marker", []))}
    fits = dict(old.get("fits", {}))
    zids = [int(z) for z in args.zones.split(",")] if args.zones else \
        sorted({int(z) for z in shapes} | set(keep["marker"]))
    rgb = np.array(Image.open(ROOT / "source" / "world-map.jpg").convert("RGB"))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    REVIEW.mkdir(parents=True, exist_ok=True)
    for zid in zids:
        a = areas.get(zid)
        nav = a and navs.get(norm(a["name"]))
        if not nav:
            print(f"{zid}: no navmesh")
            continue
        rings = shapes.get(str(zid))
        anchor = places.get(str(zid))
        if not rings and not anchor:
            print(f"{zid}: not on the map")
            continue
        got, vis = fit_one(zid, a["name"], read_nav(nav), maps, rgb, gray, rings, anchor)
        if not got:
            print(f"{zid} {a['name']}: {vis}")
            continue
        fits[str(zid)] = got["fit"]
        k = 900 / max(vis.shape[:2])
        Image.fromarray(cv2.resize(vis, (int(vis.shape[1] * k), int(vis.shape[0] * k)))).save(REVIEW / f"{zid}.jpg", quality=85)
        print(f"{zid} {a['name']}: err {got['fit'][4]:.2f} (map {got['map']})", flush=True)
    out = {"note": "Base-map areas fitted to game coordinates by tools/fit_maps.py: world = (ax * x + bx, az * z + bz); "
                   "err = mean outline distance in world px. 'reject' and 'manual' are by hand.",
           "fits": dict(sorted(fits.items(), key=lambda kv: int(kv[0]))), **keep}
    # one area a line
    text = json.dumps(out, indent=1)
    text = re.sub(r"\[\n\s+([-\d.,\s]+?)\n\s+\]", lambda mm: "[" + re.sub(r",\s+", ", ", mm.group(1)) + "]", text)
    OUT.write_text(text + "\n", encoding="utf-8")
    print(f"{len(fits)} fits in {OUT.relative_to(ROOT)}; review pictures in {REVIEW.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
