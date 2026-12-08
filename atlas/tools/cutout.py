"""Cut a monster out of an in-game screenshot, for tools/fetch_pics.py: a background-removal model (rembg) when it is
installed, else OpenCV GrabCut.

A screenshot has the monster near the middle on busy ground, its name in white or yellow letters above it and often a
copyright line along the bottom. The cut starts from a rectangle a little inside the frame, sets the lines of text
as backdrop, keeps the large pieces and feathers the edge. GrabCut separates by colour: a dark monster on dark ground
(Dark Ixion at night) or a busy scene goes wrong, so a picture can carry hints in tools/pic-cuts.json:

    {"<NM name>": {"rect": [x0, y0, x1, y1],              part of the frame the monster is in (fractions 0-1)
                   "fg": [[cx, cy, rx, ry], ...],          ellipses that are surely the monster (fractions)
                   "bg": [[cx, cy, rx, ry], ...],          ellipses that are surely backdrop (another player...)
                   "box": true,                            keep the screenshot framed (no cut looks right)
                   "family": true,                         use the family picture instead of this one
                   "file": "File:Other.jpg",               a picture of the wiki's to use instead
                   "wiki": "bg",                           ... from BG Wiki (else FFXIclopedia)
                   "whose": "family" | "model",            ... which is its family's, or a render of its model
                   "crop": [x0, y0, x1, y1],               cut only this part (fractions), enlarged for the model
                   "fill": true,                           fill the holes the model leaves in the monster
                   "white": 160,                           a render on white: soft cut, shut-in pale gaps too
                                                           (white_cut; brightness floor of the backdrop)
                   "note": "why"}}
"""
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

import cv2


def text_mask(rgb):
    """The pixels of the lines of text in a screenshot (names above monsters, the copyright line): bright, thin
    strokes grouped into a wide, low box."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    v, s = hsv[..., 2].astype(int), hsv[..., 1].astype(int)
    bright = ((v > 190) & (s < 110)).astype(np.uint8)
    thin = cv2.morphologyEx(bright, cv2.MORPH_TOPHAT, np.ones((5, 5), np.uint8)) > 0
    lbl, _ = ndimage.label(cv2.dilate(thin.astype(np.uint8), np.ones((3, 9), np.uint8)))
    h, w = bright.shape
    out = np.zeros((h, w), bool)
    for i, sl in enumerate(ndimage.find_objects(lbl), 1):
        if sl is None:
            continue
        hh, ww = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if ww > 2.5 * hh and hh < h * 0.08 and ww > w * 0.06:
            out[sl] |= lbl[sl] == i
    return cv2.dilate(out.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0


def _ellipses(shape, rows):
    h, w = shape
    yy, xx = np.mgrid[:h, :w]
    m = np.zeros((h, w), bool)
    for cx, cy, rx, ry in rows or []:
        m |= ((xx - cx * w) / max(1, rx * w)) ** 2 + ((yy - cy * h) / max(1, ry * h)) ** 2 <= 1
    return m


def grab_cut(im, hint=None):
    """(RGBA picture trimmed to the monster, share of the frame kept) or (None, share) when the cut looks wrong
    (almost nothing or almost everything kept)."""
    hint = hint or {}
    rgb = np.asarray(im.convert("RGB"))
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = hint.get("rect") or (0.04, 0.06, 0.96, 0.94)
    rect = (round(w * x0), round(h * y0), max(2, round(w * (x1 - x0))), max(2, round(h * (y1 - y0))))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    m = np.zeros((h, w), np.uint8)
    bgm, fgm = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(bgr, m, rect, bgm, fgm, 3, cv2.GC_INIT_WITH_RECT)
    m[text_mask(rgb)] = cv2.GC_BGD
    m[_ellipses((h, w), hint.get("bg"))] = cv2.GC_BGD
    m[_ellipses((h, w), hint.get("fg"))] = cv2.GC_FGD
    cv2.grabCut(bgr, m, None, bgm, fgm, 6, cv2.GC_INIT_WITH_MASK)
    keep = (m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)
    keep = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    lbl, n = ndimage.label(keep)
    if n:
        sizes = ndimage.sum(keep, lbl, range(1, n + 1))
        keep = np.isin(lbl, [i + 1 for i, s in enumerate(sizes) if s >= 0.12 * sizes.max()])
    share = float(keep.mean())
    if share < 0.02 or share > 0.75:
        return None, share
    alpha = Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert("RGB")
    out.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 40 else 0).getbbox()
    if box:
        bx0, by0, bx1, by1 = box
        out = out.crop((max(0, bx0 - 2), max(0, by0 - 2), min(w, bx1 + 2), min(h, by1 + 2)))
    return out, share


# ---- a background-removal model (rembg, BiRefNet): much better than GrabCut on busy or dark screenshots ----
# Dev only: `pip install rembg[cpu]` in the dev venv; the model (~220 MB) is downloaded on first use into ~/.rembg.
def white_cut(im, floor=160):
    """RGBA picture trimmed to the monster: a render on a white backdrop (JPEG-noisy) cut with soft edges. Backdrop =
    bright, nearly grey pixels (brightest-channel minimum above floor, spread under 32) that touch the edge or are
    shut in by the monster (the gaps between Woodland Sage's trunks, the specks between its leaves); the pixels beside
    it get an alpha from how far they are from white, with the white taken back out of their colour."""
    rgb = np.asarray(im.convert("RGB")).astype(np.float32)
    lo, hi = rgb.min(2), rgb.max(2)
    pale = (lo > floor) & ((hi - lo) < 32)
    lbl, n = ndimage.label(pale)
    sizes = ndimage.sum(pale, lbl, range(1, n + 1))
    back = np.isin(lbl, [i + 1 for i, s in enumerate(sizes) if s >= 2])
    band = cv2.dilate(back.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    a = np.ones(lo.shape, np.float32)
    soft = np.clip(((255 - lo) - 30) / 110.0, 0, 1)
    a[band] = soft[band]
    a[back] = 0
    k = np.maximum(a, 0.02)[..., None]
    col = np.clip((rgb - (1 - a[..., None]) * 255) / k, 0, 255)
    out = Image.fromarray(np.dstack([col, a * 255]).astype(np.uint8), "RGBA")
    box = out.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    if box:
        x0, y0, x1, y1 = box
        out = out.crop((max(0, x0 - 2), max(0, y0 - 2), min(out.width, x1 + 2), min(out.height, y1 + 2)))
    return out


MODEL = "birefnet-general-lite"
_session = None


def have_model():
    try:
        import rembg  # noqa: F401
        return True
    except ImportError:
        return False


def lift_dark(im):
    """A monster from a night or cave screenshot brightened so it reads on the map: when the opaque part is dark, its
    levels are stretched so its brightest 2% reach a light grey (colours kept, the alpha untouched)."""
    a = np.asarray(im.getchannel("A")) > 128
    rgb = np.asarray(im.convert("RGB")).astype(np.float32)
    if not a.any():
        return im
    lum = rgb.mean(2)[a]
    if lum.mean() >= 55:
        return im
    top = max(float(np.percentile(lum, 98)), 1.0)
    gain = min(4.5, 215.0 / top)
    out = Image.fromarray(np.clip(rgb * gain, 0, 255).astype(np.uint8))
    out.putalpha(im.getchannel("A"))
    return out


def model_cut(im, hint=None, cache=None):
    """(RGBA picture trimmed to the monster, share of the frame kept) or (None, share), like grab_cut: the model's
    mask, without the lines of text (names over monsters, the copyright line), the hint's backdrop ellipses and
    whatever lies outside its rect, keeping the large pieces (or with "keep": "centre" only the one nearest the
    middle)."""
    global _session
    from rembg import new_session, remove
    hint = hint or {}
    if hint.get("crop"):
        # a small monster in a big scene: the part it stands in, enlarged for the model (and a mask of its own)
        x0, y0, x1, y1 = hint["crop"]
        im = im.crop((round(im.width * x0), round(im.height * y0), round(im.width * x1), round(im.height * y1)))
        if min(im.size) < 512:
            k = 512 / min(im.size)
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        if cache:
            cache = cache.with_name(cache.name.replace(".mask.png", "") + "-crop-" + "-".join(f"{v:g}" for v in hint["crop"]) + ".mask.png")
    rgb = np.asarray(im.convert("RGB"))
    h, w = rgb.shape[:2]
    # (the model's mask is kept beside the raw picture: a change to the rules below needs no model run)
    if cache and cache.exists() and Image.open(cache).size == (w, h):
        a = np.asarray(Image.open(cache).convert("L")).astype(np.float32)
    else:
        if _session is None:
            _session = new_session(MODEL)
        m = remove(Image.fromarray(rgb), session=_session, only_mask=True).convert("L")
        if cache:
            m.save(cache)
        a = np.asarray(m).astype(np.float32)
    a[text_mask(rgb)] = 0
    a[_ellipses((h, w), hint.get("bg"))] = 0
    if hint.get("rect"):
        x0, y0, x1, y1 = hint["rect"]
        out_of = np.ones((h, w), bool)
        out_of[round(h * y0):round(h * y1), round(w * x0):round(w * x1)] = False
        a[out_of] = 0
    solid = a > 128
    solid = cv2.morphologyEx(solid.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    if hint.get("fill"):
        # a monster the model leaves full of holes (Ophanim's eyes): the holes filled
        holes = ndimage.binary_fill_holes(solid) & ~solid
        a[holes] = 255
        solid |= holes
    lbl, n = ndimage.label(solid)
    if not n:
        return None, 0.0
    sizes = ndimage.sum(solid, lbl, range(1, n + 1))
    if hint.get("keep") == "centre":
        cy, cx = h * 0.55, w / 2
        centres = ndimage.center_of_mass(solid, lbl, range(1, n + 1))
        big = [i for i in range(n) if sizes[i] >= 0.05 * sizes.max()]
        keep_ids = [min(big, key=lambda i: (centres[i][0] - cy) ** 2 + (centres[i][1] - cx) ** 2) + 1]
    else:
        keep_ids = [i + 1 for i, s in enumerate(sizes) if s >= 0.12 * sizes.max()]
    near = cv2.dilate(np.isin(lbl, keep_ids).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    a[~near] = 0
    # a faint haze round the monster (smoke, glow, motion blur) goes; the soft edge stays
    a = np.clip((a - 40) * (255 / 175), 0, 255)
    share = float((a > 128).mean())
    if share < 0.01 or share > 0.8:
        return None, share
    alpha = Image.fromarray(a.astype(np.uint8))
    out = im.convert("RGB")
    out.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 40 else 0).getbbox()
    if box:
        bx0, by0, bx1, by1 = box
        out = out.crop((max(0, bx0 - 2), max(0, by0 - 2), min(w, bx1 + 2), min(h, by1 + 2)))
    return out, share
