"""Trace the connections between areas along the grey lines drawn on the base map.

The base map joins its areas with grey lines (thin solid ones, and thick dotted ones to dungeons): they start and end
where you really leave and enter. For every way between two areas (tools/dump-gates.js -> .cache/gate-pairs.json, the
same pairs the page draws) this looks for the cheapest path from one end to the other that rides such a line, and keeps
it when most of it is on the line and both ends are close to it. Ways without a drawn line keep the page's own curve.

Writes public/data/roads.json {"a-b": [[ax, ay, bx, by, [x, y, x, y, ...]], ...]}: per link (area ids as the page orders
them) the pair's two ends as the page computes them, and the line to draw (its first and last points are where the
exits really are on the base map).

    node tools/dump-gates.js && python tools/make_roads.py [--review]

Needs numpy, opencv-python-headless, scipy, pillow (the dev venv). --review writes pictures to .cache/roads/.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "data" / "roads.json"
PAIRS = ROOT / ".cache" / "gate-pairs.json"
REVIEW = ROOT / ".cache" / "roads"
Image.MAX_IMAGE_PIXELS = None

PARCHMENT = np.array([241.0, 216.0, 162.0])
OFF = 14.0          # cost of a pixel off the line (on it: 1)
OFF_WEAK = 7.0      # ... of a line-coloured pixel right beside ink (a line running along a label)
OFF_DARK = 40.0     # ... of ink (an outline, text)
REACH = 110         # how far (px) an end may be from the line when its area is fitted to the game
REACH_LOOSE = 200   # ... and when it is only placed roughly inside its outline
EXTEND = 90         # a line is followed this far past where the path left it, to its end at the area's outline
MARGIN = 140        # the search looks this far around the two ends
MIN_ON = 0.8        # this much of the line part must be on drawn line (labels lie over some)


def classes(rgb):
    """(line, weak, ink) pictures of a crop of the base map.
    line: a grey connecting line: parchment darkened to about 0.7 (same hue), thin, and not the soft edge of something
    darker (outlines, label pointers, text). weak: the same colour right beside something dark (a line running along
    a label, or just an outline's edge). dark: ink (outlines, text)."""
    r = rgb.astype(np.float32) / PARCHMENT
    rr, rg, rb = r[:, :, 0], r[:, :, 1], r[:, :, 2]
    core = (rg > 0.60) & (rg < 0.86) & (np.abs(rr - rg) < 0.05) & (rb < rg - 0.01) & (rb > rg - 0.16)
    dark = rg < 0.56
    near_dark = cv2.dilate(dark.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    m = (core & ~near_dark).astype(np.uint8)
    # thin only: drop what survives an opening (filled regions of a similar colour)
    thick = cv2.dilate(cv2.morphologyEx(core.astype(np.uint8), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8)), np.ones((9, 9), np.uint8)) > 0
    m[thick] = 0
    # dotted lines: join the dots; then drop specks
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = np.maximum(st[1:, cv2.CC_STAT_WIDTH], st[1:, cv2.CC_STAT_HEIGHT]) >= 14
    line = keep[lbl]
    # the darker dots of some dotted lines (0.5 - 0.6): ink by colour, but a path may step over them cheaply
    mid = dark & (rg > 0.50) & (np.abs(rr - rg) < 0.06) & (rb < rg) & ~thick
    return line, (core & near_dark & ~dark & ~thick & ~line) | mid, dark & ~mid


def road_mask(rgb):
    return classes(rgb)[0]


def cheapest_path(cost, start, end):
    """The cheapest 8-connected path through a cost picture, [(x, y), ...] from start to end (both (x, y))."""
    h, w = cost.shape
    g = grid_graph(cost)
    s, e = start[1] * w + start[0], end[1] * w + end[0]
    _, pred = dijkstra(g, directed=False, indices=s, return_predecessors=True)
    path = [e]
    while path[-1] != s:
        p = pred[path[-1]]
        if p < 0:
            return None
        path.append(p)
    path.reverse()
    return [(i % w, i // w) for i in path]


def grid_graph(cost):
    h, w = cost.shape
    idx = np.arange(h * w).reshape(h, w)
    c = cost.astype(np.float32)
    rows, cols, vals = [], [], []
    for (dy, dx), d in (((0, 1), 1.0), ((1, 0), 1.0), ((1, 1), 1.4142), ((1, -1), 1.4142)):
        ya, yb = (slice(0, h - dy), slice(dy, h))
        if dx >= 0:
            xa, xb = slice(0, w - dx), slice(dx, w)
        else:
            xa, xb = slice(-dx, w), slice(0, w + dx)
        rows.append(idx[ya, xa].ravel())
        cols.append(idx[yb, xb].ravel())
        vals.append(((c[ya, xa] + c[yb, xb]) * 0.5 * d).ravel())
    n = h * w
    return coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()


def extend(wide, start, blocked, limit=EXTEND):
    """Follow the line on from `start` (x, y), away from the `blocked` pixels (the part already traced), to the
    farthest point of the line within `limit`: [(x, y), ...] from start outwards (empty when the line ends there)."""
    h, w = wide.shape
    x0, y0 = max(0, start[0] - limit), max(0, start[1] - limit)
    x1, y1 = min(w, start[0] + limit + 1), min(h, start[1] + limit + 1)
    m = wide[y0:y1, x0:x1] & ~blocked[y0:y1, x0:x1]
    sx, sy = start[0] - x0, start[1] - y0
    m[sy, sx] = True
    g = grid_graph(np.where(m, 1.0, 1e6))
    ww = m.shape[1]
    dist, pred = dijkstra(g, directed=False, indices=sy * ww + sx, return_predecessors=True, limit=limit)
    dist = np.where(np.isfinite(dist) & m.ravel(), dist, -1)
    far = int(dist.argmax())
    if dist[far] < 4:
        return []
    out = [far]
    while pred[out[-1]] >= 0:
        out.append(int(pred[out[-1]]))
    out.reverse()
    return [(i % ww + x0, i // ww + y0) for i in out][1:]


def simplify(pts, eps=1.2):
    """Douglas-Peucker."""
    pts = np.asarray(pts, float)
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        d = pts[b] - pts[a]
        n = np.hypot(*d) or 1.0
        dist = np.abs(d[0] * (pts[a + 1:b, 1] - pts[a, 1]) - d[1] * (pts[a + 1:b, 0] - pts[a, 0])) / n
        i = int(dist.argmax())
        if dist[i] > eps:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return pts[keep]


def trace(world, a, b, sure_a=2, sure_b=2):
    """The drawn line between two ends (world px): ([(x, y), ...] from a's exit to b's, what happened), or (None, why).
    The first and last points are where the two areas are left: the given end when its area's fit is trusted (sure 2;
    labels often hide a line's last stretch), unless the line clearly runs on past it; else the line's own end."""
    reach_a, reach_b = (REACH if sure_a else REACH_LOOSE), (REACH if sure_b else REACH_LOOSE)
    x0 = int(max(0, min(a[0], b[0]) - MARGIN)); y0 = int(max(0, min(a[1], b[1]) - MARGIN))
    x1 = int(min(world.shape[1], max(a[0], b[0]) + MARGIN)); y1 = int(min(world.shape[0], max(a[1], b[1]) + MARGIN))
    crop = world[y0:y1, x0:x1]
    line, weak, dark = classes(crop)
    wide = cv2.dilate(line.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    cost = np.full(crop.shape[:2], OFF, np.float32)
    cost[dark] = OFF_DARK
    cost[weak] = OFF_WEAK
    cost[wide] = 1.0
    s = (int(round(a[0])) - x0, int(round(a[1])) - y0); e = (int(round(b[0])) - x0, int(round(b[1])) - y0)
    if not (0 <= s[0] < crop.shape[1] and 0 <= s[1] < crop.shape[0] and 0 <= e[0] < crop.shape[1] and 0 <= e[1] < crop.shape[0]):
        return None, "off the map"
    path = cheapest_path(cost, s, e)
    if not path:
        return None, "no path"
    on = np.array([wide[y, x] for x, y in path])
    if not on.any():
        return None, "no line"
    P = np.array(path, float)
    seg = np.r_[0, np.hypot(*np.diff(P, axis=0).T)]
    along = np.cumsum(seg)
    first, last = int(np.argmax(on)), int(len(on) - 1 - np.argmax(on[::-1]))
    lead, tail = along[first], along[-1] - along[last]
    # along the line part, a stretch beside ink (the line passing a label or a tree) counts as on it
    part = np.array([wide[y, x] or weak[y, x] for x, y in path[first:last + 1]])
    on_len = float(seg[first + 1:last + 1][part[1:]].sum())
    road_len = float(along[last] - along[first])
    if road_len < 12:
        return None, "line too short"
    if lead > reach_a or tail > reach_b:
        return None, f"ends {lead:.0f}/{tail:.0f} px from the line"
    if on_len / road_len < MIN_ON:
        return None, f"only {on_len / road_len:.0%} on the line"
    if road_len < 0.9 * max(lead, tail):
        return None, "mostly off the line"
    road = [tuple(p) for p in path[first:last + 1]]
    blocked = np.zeros(wide.shape, np.uint8)
    for x, y in road[6:-6] if len(road) > 16 else road[len(road) // 2:len(road) // 2 + 1]:
        blocked[y, x] = 1
    blocked = cv2.dilate(blocked, np.ones((7, 7), np.uint8)) > 0

    def end(given, joint, gap, sure):
        """The points to put before the line at one end (from the area's exit to the line's joint), and how."""
        # an unchecked spot that sits on the line: the line may still run on to its real end
        more = extend(wide, joint, blocked) if gap > 12 or sure < 2 else []
        if gap <= 6 and (sure == 2 or len(more) < 8):
            return [given], "at"
        if len(more) >= 8:
            return more[::-1], "on"          # the line runs on: its end is the exit
        if sure == 2:
            return [given], "kept"           # a trusted spot: straight on from the line to it
        return more[::-1], "cut"             # an unchecked or rough spot: the line's end is the exit

    head, how_a = end(s, road[0], lead, sure_a)
    back, how_b = end(e, road[-1], tail, sure_b)
    full = head + road + back[::-1]
    pts = simplify(np.array(full, float)) + [x0, y0]
    return pts, f"{road_len:.0f} px, ends {lead:.0f} {how_a} / {tail:.0f} {how_b}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", action="store_true", help="write pictures of every traced and refused way to .cache/roads/")
    ap.add_argument("--only", help="comma-separated link keys (a-b) to run")
    ap.add_argument("--mask", nargs=2, metavar=("X0,Y0,X1,Y1", "OUT"), help="just draw what counts as a line in a crop")
    args = ap.parse_args()
    if args.mask:
        x0, y0, x1, y1 = [int(v) for v in args.mask[0].split(",")]
        rgb = np.array(Image.open(ROOT / "source" / "world-map.jpg").convert("RGB").crop((x0, y0, x1, y1)))
        vis = rgb.copy()
        vis[road_mask(rgb)] = (255, 0, 0)
        k = max(1, 1400 // max(vis.shape[:2]))
        Image.fromarray(cv2.resize(vis, (vis.shape[1] * k, vis.shape[0] * k), interpolation=cv2.INTER_NEAREST)).save(args.mask[1])
        return
    pairs = json.loads(PAIRS.read_text(encoding="utf-8"))
    world = np.array(Image.open(ROOT / "source" / "world-map.jpg").convert("RGB"))
    names = {a["id"]: a["name"] for a in json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))}
    out, log, taken = {}, [], {}
    only = set(args.only.split(",")) if args.only else None
    for key, rows in pairs.items():
        if only and key not in only:
            continue
        za, zb = (int(v) for v in key.split("-"))
        for ax, ay, bx, by, anca, ancb, exa, exb in rows:
            d = float(np.hypot(ax - bx, ay - by))
            label = f"{key} {names.get(za)} - {names.get(zb)}"
            if anca or ancb:
                log.append((label, None, "an end is a marker", (ax, ay, bx, by)))
                continue
            if d < 14 or d > 1500:
                log.append((label, None, "touching" if d < 14 else "too far", (ax, ay, bx, by)))
                continue
            pts, why = trace(world, (ax, ay), (bx, by), exa, exb)
            if pts is not None:
                # two ways of one link traced onto the same drawn line: the one whose ends were nearer keeps it
                gap = float(np.hypot(*(pts[0] - (ax, ay))) + np.hypot(*(pts[-1] - (bx, by))))
                mid = pts[len(pts) // 2]
                for other in list(taken.get(key, [])):
                    if min(np.hypot(*(np.asarray(other["pts"]) - mid).T)) < 6:
                        if other["gap"] <= gap:
                            pts, why = None, "the same line as another way"
                        else:
                            taken[key].remove(other)
                            out[key].remove(other["row"])
                        break
            log.append((label, pts, why, (ax, ay, bx, by)))
            if pts is not None:
                row = [ax, ay, bx, by, [round(float(v), 1) for v in pts.ravel()]]
                out.setdefault(key, []).append(row)
                taken.setdefault(key, []).append({"pts": pts, "gap": gap, "row": row})
            print(("ROAD " if pts is not None else "     ") + label, why, flush=True)
    if not only:
        OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    n = sum(len(v) for v in out.values())
    print(f"{n} ways follow a drawn line, {len(log) - n} keep their curve -> {OUT.relative_to(ROOT)}")
    if args.review:
        REVIEW.mkdir(parents=True, exist_ok=True)
        for i, (label, pts, why, (ax, ay, bx, by)) in enumerate(log):
            if why in ("an end is a marker", "touching", "too far"):
                continue
            x0 = int(max(0, min(ax, bx) - 90)); y0 = int(max(0, min(ay, by) - 90))
            x1 = int(max(ax, bx) + 90); y1 = int(max(ay, by) + 90)
            vis = world[y0:y1, x0:x1].copy()
            k = max(1, min(4, 700 // max(vis.shape[:2])))
            vis = cv2.resize(vis, (vis.shape[1] * k, vis.shape[0] * k), interpolation=cv2.INTER_CUBIC)
            if pts is not None:
                cv2.polylines(vis, [np.round((pts - [x0, y0]) * k).astype(np.int32)], False, (255, 140, 0), 2)
            for (x, y), col in (((ax, ay), (0, 200, 255)), ((bx, by), (255, 0, 255))):
                cv2.circle(vis, (int((x - x0) * k), int((y - y0) * k)), 6, (0, 0, 0), 2)
                cv2.circle(vis, (int((x - x0) * k), int((y - y0) * k)), 4, col, -1)
            cv2.putText(vis, f"{label}: {why}"[:90], (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (160, 0, 0), 1)
            Image.fromarray(vis).save(REVIEW / f"{'ok' if pts is not None else 'no'}-{i:03d}-{label.split()[0]}.png")


if __name__ == "__main__":
    main()
