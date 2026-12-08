"""Fetch a picture of every big NM on the world map (HNMs and big pop NMs) from BG Wiki, for its icon and tooltip.

Reads the names from public/game/mobs.json (python tools/extract_mobs.py). For each NM it asks BG Wiki's MediaWiki API
for the NM's page (following redirects, else a search hit with the same name), takes the picture named after the NM on
that page, else BG Wiki's picture of the NM's family ("Category-<family>") or of the model it uses ("Wyrm 4"),
and saves a 200 px wide WebP.

The pictures are screenshots of Final Fantasy XI (c) Square Enix uploaded to BG Wiki, so like the client's maps they
go into the git-ignored public/game/ folder and never into git:
    public/game/pics/<file>.webp
    public/game/pics.json     {"src": "BG Wiki", "url": "https://www.bg-wiki.com/ffxi/",
                               "nm": {name: [file, page title, "own" | "family", "cut" | "box"]}}
The monster is cut out of a plain white or black backdrop (transparent, trimmed: "cut"); a screenshot is kept as it
is ("box"). The fetched pictures are kept in .cache/pics-raw/, so changing the cut needs no new requests.

Polite: titles are asked 50 at a time and pictures are fetched one at a time with a pause. Pictures already saved are
kept (delete public/game/pics/ to fetch them all again).

    python tools/fetch_pics.py [--wait 0.6]
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

from cutout import grab_cut, have_model, lift_dark, model_cut, white_cut

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "public" / "game"
RAW = ROOT / ".cache" / "pics-raw"   # the pictures as fetched, so they can be cut again without asking twice
OWN = ROOT / "source" / "nm-pics"     # pictures given by hand (<NM name>.png): used before the wiki's
API = "https://www.bg-wiki.com/api.php"
FFX_API = "https://ffxiclopedia.fandom.com/api.php"
FFX_WIKI = "https://ffxiclopedia.fandom.com/wiki/"
FFW_API = "https://finalfantasy.fandom.com/api.php"     # the Final Fantasy Wiki: model pictures picked by hand
# wiki -> (API, file name prefix, pics.json source key: none for BG Wiki, credited as "src")
WIKIS = {"bg": (API, "", None), "ffx": (FFX_API, "ffx-", "ffx"), "ffw": (FFW_API, "ffw-", "ffw")}
SOURCES = {"ffx": ["FFXIclopedia", FFX_WIKI], "ffw": ["Final Fantasy Wiki", "https://finalfantasy.fandom.com/wiki/"]}
CUTS = Path(__file__).resolve().parent / "pic-cuts.json"   # hints for cutting screenshots (tools/cutout.py)
WIKI = "https://www.bg-wiki.com/ffxi/"
AGENT = "VanadielAtlas/1.8 (unofficial fan map; one-off picture fetch)"
WIDTH = 200
# item pictures, icons and badges on an NM's page, never the NM
SKIP = re.compile(r"(icon|description|qmark|aggro|ffxidb|atma|check|damage|blunt|h2h|slashing|piercing|ranged|"
                  r"copy image|passive|markers|^file:blue\.|(^|[\s_:])map([\s_.]|$)|\.gif$|\.svg$|logo|banner|button|arrow)", re.I)

MODEL = re.compile(r"^[A-Za-z' -]+ \d+$")  # a model picture: "Wyrm 4", "Dragon 2"


def cut_out(im):
    """(picture, cut): the monster cut out of a plain white or black backdrop (the backdrop made transparent and the
    picture trimmed to the monster), or the picture as it is when its edge is not a plain backdrop (a screenshot)."""
    if im.mode == "RGBA":
        # already cut out on the wiki: keep its own transparency (the colours under it are rubbish), and trim
        a = np.asarray(im)[:, :, 3]
        if (a < 16).mean() > 0.08:
            box = im.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
            if box:
                x0, y0, x1, y1 = box
                im = im.crop((max(0, x0 - 2), max(0, y0 - 2), min(im.width, x1 + 2), min(im.height, y1 + 2)))
            return im, True
    rgb = np.asarray(im.convert("RGB")).astype(np.int16)
    lo, hi = rgb.min(2), rgb.max(2)
    white = lo > 228
    for plain in (white, hi < 24):             # white, then black backdrop
        ring = np.r_[plain[0], plain[-1], plain[:, 0], plain[:, -1]]
        if ring.mean() < 0.85:
            continue
        lbl, _ = ndimage.label(plain)
        outside = set(np.unique(np.r_[lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]]).tolist()) - {0}
        back = np.isin(lbl, list(outside))
        if back.mean() > 0.97 or back.mean() < 0.1:
            continue
        if plain is white:
            # backdrop shut in by the monster (between a wing and the neck): sizeable patches of pure white
            pure = lo > 240
            sizes = ndimage.sum(np.ones_like(lbl), lbl, index=np.arange(1, lbl.max() + 1))
            for i, n in enumerate(sizes, start=1):
                if i in outside or n < 0.0012 * lbl.size:
                    continue
                patch = lbl == i
                if pure[patch].mean() > 0.85:
                    back |= patch
        alpha = Image.fromarray(np.where(back, 0, 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))
        alpha = alpha.filter(ImageFilter.GaussianBlur(0.7))
        out = im.convert("RGB")
        out.putalpha(alpha)
        box = alpha.point(lambda v: 255 if v > 40 else 0).getbbox()
        if box:
            x0, y0, x1, y1 = box
            out = out.crop((max(0, x0 - 2), max(0, y0 - 2), min(im.width, x1 + 2), min(im.height, y1 + 2)))
        return out, True
    return im.convert("RGB"), False


def trim_frame(im):
    """A picture without the dark or grey strips some screenshots carry along an edge (so a white backdrop is seen
    as one)."""
    a = np.asarray(im.convert("RGB")).astype(np.int16).mean(2)
    x0, y0, x1, y1 = 0, 0, im.width, im.height
    body = float(np.median(a))
    if body < 200:          # not a light backdrop: leave it
        return im
    while x1 - x0 > 50 and a[y0:y1, x0].mean() < 245:
        x0 += 1
    while x1 - x0 > 50 and a[y0:y1, x1 - 1].mean() < 245:
        x1 -= 1
    while y1 - y0 > 50 and a[y0, x0:x1].mean() < 245:
        y0 += 1
    while y1 - y0 > 50 and a[y1 - 1, x0:x1].mean() < 245:
        y1 -= 1
    # only thin strips are a frame; a picture that fills its edges keeps them
    if max(x0, im.width - x1) > im.width * 0.06 or max(y0, im.height - y1) > im.height * 0.06:
        return im
    return im.crop((x0, y0, x1, y1))


def own_pictures():
    """{normalised NM name: file} for the pictures given by hand in source/nm-pics/ (<NM name>.png / .jpg / .webp;
    git-ignored like the rest of the game's art). They are used before the wiki's."""
    out = {}
    if OWN.exists():
        for f in sorted(OWN.iterdir()):
            if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                out[norm(f.stem)] = f
    return out


CURL = next((str(c) for c in (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/mingw64/bin/curl.exe",)
             if c.exists()), shutil.which("curl") or "curl")


def get(url, tries=3):
    # (Fandom's picture server turns Python's own HTTPS client and Windows' curl away with a 403 but serves the curl
    # that comes with Git, same user agent)
    if "wikia.nocookie.net" in url:
        # (it turns a request away now and then: wait and ask again)
        for i in range(tries):
            try:
                return subprocess.run([CURL, "-sfL", "-A", AGENT, url], capture_output=True, check=True,
                                      timeout=60).stdout
            except subprocess.CalledProcessError:
                if i == tries - 1:
                    raise
                time.sleep(3 + 4 * i)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def api(base=API, **params):
    params = {**params, "format": "json", "formatversion": "2"}
    return json.loads(get(base + "?" + urllib.parse.urlencode(params)))


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def pick(name, images):
    """(file, "own" | "family"): the page's picture named after the NM, else its family's; None without either."""
    titles = [i["title"] for i in images or []]
    want = norm(name)
    for f in titles:
        stem = f.split(":", 1)[1].rsplit(".", 1)[0]
        if not SKIP.search(f) and not stem.lower().startswith("category-") and want in norm(stem):
            return f, "own"
    for f in titles:
        if f.split(":", 1)[1].lower().startswith("category-") and not SKIP.search(f):
            return f, "family"
    # newer pages show the model the NM uses ("Wyrm 4.png")
    rest = [f for f in titles if not SKIP.search(f) and MODEL.match(f.split(":", 1)[1].rsplit(".", 1)[0])]
    return (rest[0], "family") if rest else None


def pages_of(names):
    """{name: (page title, (file, whose) or None)} for the names that have a BG Wiki page."""
    out = {}
    names = list(names)
    for i in range(0, len(names), 50):
        part = names[i:i + 50]
        r = api(action="query", titles="|".join(part), prop="images", imlimit="max", redirects="1")
        q = r.get("query", {})
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        redir = {n["to"]: back.get(n["from"], n["from"]) for n in q.get("redirects", [])}
        for p in q.get("pages", []):
            if p.get("missing"):
                continue
            t = p["title"]
            asked = redir.get(t, back.get(t, t))
            out[asked] = (t, pick(asked, p.get("images")))
    return out


def search(name):
    """(page title, (file, whose) or None) for a page whose title is the name written another way ("Lamie No.9")."""
    # the whole name, then its longest word: the search does not find "NoMho Crimsonarmor" for "No'Mho Crimsonarmor"
    for words in dict.fromkeys((name, max(re.findall(r"[A-Za-z]+", name), key=len, default=name))):
        r = api(action="query", list="search", srsearch=words, srnamespace="0", srlimit="10")
        for hit in r.get("query", {}).get("search", []):
            t = hit["title"]
            if norm(t) == norm(name):
                p = api(action="query", titles=t, prop="images", imlimit="max")["query"]["pages"][0]
                return t, pick(name, p.get("images"))
    return None


# ---- FFXIclopedia: the NM's own screenshot when BG Wiki has none ----
# (pictures of a whole area's NMs, maps and the like are never the NM)
FFX_SKIP = re.compile(r"(nms?\b|-nm|_nm|map|weakness|keyitem|\.gif$|\.svg$|logo|icon|banner|spoiler)", re.I)


def ffx_pick(name, page, info):
    """The FFXIclopedia page's picture of the NM: one named after it, else the page's main picture; None."""
    titles = [i["title"] for i in info.get("images") or []]
    wants = {norm(name), norm(page)}
    is_pic = lambda f: re.search(r"\.(jpe?g|png|webp)$", f, re.I)   # (a page may hold videos: "File:FFXI NM Saga 069")
    for f in titles:
        stem = f.split(":", 1)[1].rsplit(".", 1)[0]
        if is_pic(f) and not FFX_SKIP.search(stem) and not SKIP.search(f) and any(w and w in norm(stem) for w in wants):
            return f
    main = info.get("pageimage")
    if main and is_pic(main) and not FFX_SKIP.search(main) and not SKIP.search("File:" + main):
        return "File:" + main.replace("_", " ")
    return None


def ffx_pages(names, titles):
    """{name: (page title, file or None)} for the names with an FFXIclopedia page. titles: {name: the title to ask
    for} (BG Wiki's page title when it is the name written another way)."""
    out = {}
    names = list(names)
    for i in range(0, len(names), 50):
        part = names[i:i + 50]
        asks = {titles.get(n, n): n for n in part}
        r = api(FFX_API, action="query", titles="|".join(asks), prop="pageimages|images", piprop="name",
                imlimit="max", redirects="1")
        q = r.get("query", {})
        back = {x["to"]: x["from"] for x in q.get("normalized", [])}
        redir = {x["to"]: back.get(x["from"], x["from"]) for x in q.get("redirects", [])}
        for p in q.get("pages", []):
            if p.get("missing"):
                continue
            t = p["title"]
            n = asks.get(redir.get(t, back.get(t, t)))
            if n:
                out[n] = (t, ffx_pick(n, t, p))
    return out


def ffx_search(name, wait):
    """(page title, file or None) for an FFXIclopedia page whose title is the name written another way."""
    for words in dict.fromkeys((name, max(re.findall(r"[A-Za-z]+", name), key=len, default=name))):
        r = api(FFX_API, action="query", list="search", srsearch=words, srnamespace="0", srlimit="10")
        time.sleep(wait)
        for hit in r.get("query", {}).get("search", []):
            t = hit["title"]
            if norm(t) == norm(name):
                p = api(FFX_API, action="query", titles=t, prop="pageimages|images", piprop="name",
                        imlimit="max")["query"]["pages"][0]
                return t, ffx_pick(name, t, p)
    return None


def file_search(base, name, wait):
    """A picture on a wiki named after the NM though its page doesn't show it ("Lumber Jack - Batallia Downs.jpg"):
    the first file whose name starts with the NM's; None."""
    r = api(base, action="query", list="search", srsearch=name, srnamespace="6", srlimit="10")
    time.sleep(wait)
    for hit in r.get("query", {}).get("search", []):
        f = hit["title"]
        stem = f.split(":", 1)[1].rsplit(".", 1)[0]
        if norm(stem).startswith(norm(name)) and not SKIP.search(f) and not FFX_SKIP.search(stem) and \
                re.search(r"\.(jpe?g|png|webp)$", f, re.I):
            return f
    return None


def thumbs(files, base=API, width=WIDTH):
    """{file: url of a WIDTH px wide copy}"""
    out = {}
    files = list(files)
    for i in range(0, len(files), 50):
        r = api(base, action="query", titles="|".join(files[i:i + 50]), prop="imageinfo", iiprop="url",
                iiurlwidth=str(width))
        for p in r.get("query", {}).get("pages", []):
            info = (p.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if url:
                out[p["title"]] = url
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=float, default=0.6, help="seconds between picture downloads")
    ap.add_argument("--out", type=Path, default=GAME, help="folder for pics/ and pics.json (default public/game; "
                    "another one to look the pictures over before they go on the site)")
    args = ap.parse_args()
    mobs = json.loads((GAME / "mobs.json").read_text(encoding="utf-8"))
    out_dir = args.out
    names = sorted({k[3] for k in mobs.get("keys", []) if k[0] in ("hnm", "pop", "void")})
    print(f"{len(names)} big NMs")

    found = pages_of(names)
    for n in names:
        if n not in found or not found[n][1]:
            hit = search(n)
            # the page is kept even without a picture: its title gives the card's wiki link ("No'Mho Crimsonarmor"
            # for the server's "NoMho Crimsonarmor")
            if hit and (hit[1] or n not in found):
                found[n] = hit
            time.sleep(args.wait)
    urls = thumbs({got[0] for _, got in found.values() if got})
    hints = json.loads(CUTS.read_text(encoding="utf-8")) if CUTS.exists() else {}
    hints = {k: v for k, v in hints.items() if not k.startswith("_")}
    given = own_pictures()

    # FFXIclopedia, for the NMs without a picture of their own on BG Wiki (or given by hand)
    has_own = lambda n: norm(n) in given or (found.get(n) and found[n][1] and found[n][1][1] == "own")
    want = [n for n in names if not has_own(n) and not hints.get(n, {}).get("family")]
    titles = {n: found[n][0] for n in want if n in found and norm(found[n][0]) == norm(n)}
    ffx = ffx_pages(want, titles)
    for n in want:
        if n not in ffx or not ffx[n][1]:
            hit = ffx_search(n, args.wait)
            if hit and (hit[1] or n not in ffx):
                ffx[n] = hit
    # a picture chosen by hand (pic-cuts.json "file", from BG Wiki with "wiki": "bg") wins over all of the above
    for n, h in hints.items():
        if h.get("file") and n in names:
            page = (ffx.get(n) or found.get(n) or (n,))[0]
            ffx[n] = (page, h["file"], h.get("wiki", "ffx"))
    # last, a file on either wiki named after the NM that its page doesn't show
    for n in want:
        if not (ffx.get(n) or (None, None))[1]:
            for base in (API, FFX_API):
                f = file_search(base, n, args.wait)
                if f:
                    ffx[n] = ((ffx.get(n) or (n, None))[0], f, "bg" if base == API else "ffx")
                    break
    # (wiki, file) -> url: the same file name can be on two wikis ("Earth Elemental.jpg")
    by_wiki = {}
    for v in ffx.values():
        if v[1]:
            by_wiki.setdefault(v[2] if len(v) > 2 else "ffx", set()).add(v[1])
    ffx_urls = {(w, f): u for w, fs in by_wiki.items() for f, u in thumbs(fs, WIKIS[w][0], 640).items()}

    (out_dir / "pics").mkdir(parents=True, exist_ok=True)
    newest_rule = max((Path(__file__).parent / "cutout.py").stat().st_mtime,
                      CUTS.stat().st_mtime if CUTS.exists() else 0)

    def fetch_raw(url, raw):
        if not raw.exists() or Image.open(raw).mode != "RGBA":
            RAW.mkdir(parents=True, exist_ok=True)
            Image.open(io.BytesIO(get(url))).convert("RGBA").save(raw)
            time.sleep(args.wait)

    def make(n, src, out, quality=82, frame=False):
        mask = src.with_suffix(".mask.png") if src.parent == RAW else None
        """Cut the picture at src into out (200 px wide WebP): its own transparency or a plain backdrop, else a
        GrabCut of the screenshot; "cut", "grab" or "box"."""
        if out.exists() and out.stat().st_mtime >= max(src.stat().st_mtime, newest_rule):
            return "cut" if Image.open(out).mode == "RGBA" else "box"
        im = Image.open(src).convert("RGBA")
        if frame:
            im = trim_frame(im)
        hint = hints.get(n, {})
        how = "box"
        if hint.get("white"):
            im, how = white_cut(im, hint["white"]), "cut"
        elif not hint.get("box"):
            pic, cut = cut_out(im)
            if cut:
                im, how = pic, "cut"
            else:
                pic, _ = model_cut(im, hint, mask) if use_model else grab_cut(im, hint)
                if pic is not None:
                    im, how = pic, "model" if use_model else "grab"
        if how == "box":
            im = im.convert("RGB")
        elif how in ("model", "grab"):
            im = lift_dark(im)
        if im.width > WIDTH:
            im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
        im.save(out, "WEBP", quality=quality, method=6)
        return how

    use_model = have_model()
    print("cutting screenshots with", "the rembg model" if use_model else "GrabCut (pip install rembg[cpu] for better)")
    slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    index, missing, cuts = {}, [], {}
    for n in names:
        page, got = found.get(n, (None, None))
        mine = given.get(norm(n))
        if mine:
            # a picture given by hand: cut out like the wiki's, marked "given" (no wiki credit)
            name = f"own-{slug(n)}.webp"
            cuts[n] = make(n, mine, out_dir / "pics" / name, 86, frame=True)
            index[n] = [name, page or n, "own", "box" if cuts[n] == "box" else "cut", "given"]
            continue
        if got and got[1] == "own" and got[0] in urls and not hints.get(n, {}).get("file"):
            f = got[0]
            name = slug(f.split(":", 1)[1].rsplit(".", 1)[0]) + ".webp"
            raw = RAW / name.replace(".webp", ".png")
            fetch_raw(urls[f], raw)
            cuts[n] = make(n, raw, out_dir / "pics" / name)
            index[n] = [name, page, "own", "box" if cuts[n] == "box" else "cut"]
            continue
        fp, ff, *wiki = ffx.get(n, (None, None))
        wiki = wiki[0] if wiki else "ffx"
        if ff and (wiki, ff) in ffx_urls:
            name = WIKIS[wiki][1] + slug(ff.split(":", 1)[1].rsplit(".", 1)[0]) + ".webp"
            raw = RAW / name.replace(".webp", ".png")
            fetch_raw(ffx_urls[(wiki, ff)], raw)
            how = make(n, raw, out_dir / "pics" / name)
            # a screenshot no cut suits: the family's clean picture rather than a framed scene, when there is one
            if how != "box" or not got:
                cuts[n] = how
                whose = hints.get(n, {}).get("whose", "own")
                src = WIKIS[wiki][2]
                index[n] = [name, page or fp, whose, "box" if how == "box" else "cut"] + ([src] if src else [])
                continue
        if not got or got[0] not in urls:
            missing.append(n)
            continue
        f, whose = got
        name = slug(f.split(":", 1)[1].rsplit(".", 1)[0]) + ".webp"
        raw = RAW / name.replace(".webp", ".png")
        # (raw pictures saved before 1.12.1 lost their transparency: those are fetched again)
        fetch_raw(urls[f], raw)
        cuts[n] = make(n, raw, out_dir / "pics" / name)
        index[n] = [name, page, whose, "box" if cuts[n] == "box" else "cut"]
    # {name: BG Wiki page} where the page is not called what the server calls the NM, picture or not
    pages = {n: found[n][0] for n in names if n in found and found[n][0] != n}
    (out_dir / "pics.json").write_text(json.dumps({"src": "BG Wiki", "url": WIKI, "nm": index, "pages": pages,
                                                "srcs": SOURCES}, ensure_ascii=False,
                                               separators=(",", ":")), encoding="utf-8")
    used = {v[0] for v in index.values()}
    for old in (out_dir / "pics").glob("*.webp"):
        if old.name not in used:
            old.unlink()
    # for the review: which NMs have no picture of their own, and how each was cut
    (ROOT / ".cache" / "pics-report.json").write_text(json.dumps({
        "family": sorted(n for n, v in index.items() if v[2] != "own"), "none": missing,
        "cuts": cuts, "ffx": {n: list(v) for n, v in ffx.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    own = sum(1 for v in index.values() if v[2] == "own")
    models = sum(1 for v in index.values() if v[2] == "model")
    size = sum(p.stat().st_size for p in (out_dir / "pics").glob("*.webp"))
    print(f"{len(index)} with a picture ({own} their own, {models} a render of their model, {len(index) - own - models} their family's; "
          f"{len({v[0] for v in index.values()})} files, {size / 1e3:.0f} KB); none for {len(missing)}: {', '.join(missing)}")


if __name__ == "__main__":
    main()
