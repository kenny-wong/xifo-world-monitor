"""One picture per monster family, as a small square icon: the library's rows, the "where it lives" badges on the
world map and the area card's monster list show it in place of the drawn family / ecosystem icon (monitor 2.46.0).

BG Wiki keeps one picture per family, named "Category-<Family>" (the picture at the top of its family page). This
lists them all (one request), matches them to the families in public/game/mobs.json (by name, plus the few BG Wiki
names differently: FAMILY_FILES), cuts the monster out of the picture (its own transparency or a plain backdrop, else
the rembg model, as tools/fetch_pics.py does for the NMs) and saves a SIZE px square WebP with the monster centred:
    public/game/fam/<family>.webp
    public/game/fam.json   {"src": "BG Wiki", "url": ..., "fam": {family: [file, wiki file, "cut" | "box"]}}
A picture no cut suits is kept as a square from its middle ("box"). Families without a BG Wiki picture keep the
drawn icon. The pictures are screenshots of Final Fantasy XI (c) Square Enix uploaded to BG Wiki, like the NM
pictures in public/game/pics/.

Polite: the list and the thumbnail addresses are asked 50 at a time, pictures are fetched one at a time with a pause
and kept in .cache/pics-raw/fam-*.png (with the model's masks), so a change to the cut asks nothing again.

    .cache/venv/Scripts/python.exe tools/fetch_family_pics.py [--wait 0.6]
"""
import argparse
import collections
import io
import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

from cutout import have_model, lift_dark, model_cut
from fetch_pics import API, FFX_API, GAME, RAW, WIKI, api, cut_out, get, thumbs

OUT = GAME / "fam"
SIZE = 72          # px: drawn at 18-36 px, sharp on a 2x screen
# families BG Wiki names otherwise (our family -> its "Category-..." file)
FAMILY_FILES = {
    "bird": "Category-Lesser_Bird.jpg",
    "botuli": "Category-Botulus.jpg",
    "cactaur": "Category-Sabotender.jpg",
    "lizard": "Category-Hill_Lizard.jpg",
}


# (monitor 2.48.1, user: "for some missed real pic icon find it here": FFXIclopedia's Mikilulu page) families BG Wiki
# has no family picture for: the main picture of a monster's FFXIclopedia page (credited "ffx"). "unclassified" is a
# mix of unrelated monsters and keeps the drawn icon.
FFX_FAMILY = {
    "frog": "Mikilulu",
    "shadow": "Dark Stalker",
    "statue": "Goblin Statue",
    "spheroid": "Mother Globe",
    "hume": "Cherukiki",
    "tarutaru": "Uran-Mafran",
    "elvaan": "Alsha",
    "shinryu": "Shinryu",
    "cloud_of_darkness": "Cloud of Darkness",
    "shadow_lord": "Dynamis Lord",
}


def ffx_files(fams):
    """{family: "File:..."}: the main picture of each FFX_FAMILY page, for the families given"""
    want = {f: FFX_FAMILY[f] for f in fams if f in FFX_FAMILY}
    if not want:
        return {}
    r = api(FFX_API, action="query", titles="|".join(want.values()), prop="pageimages", piprop="name", redirects="1")
    by = {p["title"]: p.get("pageimage") for p in r.get("query", {}).get("pages", [])}
    return {f: "File:" + by[t] for f, t in want.items() if by.get(t)}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def families():
    """{family: spawn count} of the families with monsters in mobs.json"""
    mobs = json.loads((GAME / "mobs.json").read_text(encoding="utf-8"))
    out = collections.Counter()
    for z in mobs["zones"].values():
        for m in z.get("m", []):
            f = mobs["sp"].get(m[3])
            if f:
                out[f[0]] += 1
    return out


def wiki_family_files():
    """every "Category-..." picture on BG Wiki"""
    out, cont = [], {}
    while True:
        r = api(action="query", list="allimages", aiprefix="Category-", ailimit="500", **cont)
        out += [i["name"] for i in r["query"]["allimages"]]
        if "continue" not in r:
            return out
        cont = r["continue"]


def match(fams, files):
    """{family: "File:Category-..."}: the same name, or one plural / Latin ending off ("botuli", "lamiae"); a .png
    (often cut out already) before a .jpg of the same name"""
    by = {}
    for f in sorted(files, key=lambda f: f.lower().endswith(".png")):
        by[norm(f.split("-", 1)[1].rsplit(".", 1)[0])] = f
    out = {}
    for fam in fams:
        if fam in FAMILY_FILES:
            out[fam] = "File:" + FAMILY_FILES[fam]
            continue
        k = norm(fam)
        for c in (k, k.rstrip("s"), k + "s", k[:-2] if k.endswith("ae") else ""):
            if c and c in by:
                out[fam] = "File:" + by[c]
                break
    return out


def square(im, cut):
    """the monster centred on a SIZE px square: a cut-out fitted whole on transparency, a screenshot cropped to the
    square of its middle"""
    if cut:
        box = im.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        if box:
            im = im.crop(box)
        side = max(im.size)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        return sq.resize((SIZE, SIZE), Image.LANCZOS)
    side = min(im.size)
    x0, y0 = (im.width - side) // 2, (im.height - side) // 2
    return im.convert("RGB").crop((x0, y0, x0 + side, y0 + side)).resize((SIZE, SIZE), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=float, default=0.6, help="seconds between picture downloads")
    args = ap.parse_args()
    fams = families()
    files = wiki_family_files()
    got = match(fams, files)
    print(f"{len(fams)} families, {len(files)} family pictures on BG Wiki, {len(got)} matched")
    # (the wiki answers "File:Category-Flock Bat.jpg" for "File:Category-Flock_Bat.jpg")
    urls = {k.replace(" ", "_"): v for k, v in thumbs(set(got.values()), API, 400).items()}
    ffx = ffx_files(set(fams) - set(got))
    urls.update({k.replace(" ", "_"): v for k, v in thumbs(set(ffx.values()), FFX_API, 400).items()})
    print(f"{len(ffx)} more from FFXIclopedia")
    got.update(ffx)
    use_model = have_model()
    print("cutting screenshots with", "the rembg model" if use_model else "nothing (pip install rembg[cpu]): kept as squares")
    OUT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    index, kinds = {}, collections.Counter()
    for fam in sorted(got):
        f = got[fam].replace(" ", "_")
        if f not in urls:
            continue
        raw = RAW / f"fam-{fam}.png"
        if not raw.exists():
            Image.open(io.BytesIO(get(urls[f]))).convert("RGBA").save(raw)
            time.sleep(args.wait)
        im = Image.open(raw).convert("RGBA")
        pic, cut = cut_out(im)
        if not cut and use_model:
            m, _ = model_cut(im, None, raw.with_suffix(".mask.png"))
            if m is not None:
                pic, cut = lift_dark(m), True
        how = "cut" if cut else "box"
        name = f"{fam}.webp"
        square(pic if cut else im, cut).save(OUT / name, "WEBP", quality=86, method=6)
        index[fam] = [name, f, how] + (["ffx"] if fam in ffx else [])
        kinds[how] += 1
    for old in OUT.glob("*.webp"):
        if old.name not in {v[0] for v in index.values()}:
            old.unlink()
    (GAME / "fam.json").write_text(json.dumps({"src": "BG Wiki", "url": WIKI, "fam": index}, ensure_ascii=False,
                                              separators=(",", ":")), encoding="utf-8")
    left = sorted(set(fams) - set(index), key=lambda f: -fams[f])
    print(f"{len(index)} icons ({dict(kinds)}); drawn icon kept for {len(left)}: {', '.join(left)}")


if __name__ == "__main__":
    main()
