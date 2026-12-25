"""The family pictures an NM's card shows when FFXIclopedia has no photo of the NM (monitor 2.113.0).

The library's family icons (game/fam/, tools/fetch_family_pics.py) are 72 px squares: too small for a card. This cuts
the same downloaded pictures again (.cache/pics-raw/, nothing is asked of the wikis), trimmed and up to SIZE px, and
writes, for the families of the NMs in nm_data.json:

    <out>/famcard/<file>.webp
    <out>/famcard.json   {"species": {species: family},
                          "fam": {family: [file, wiki file(, "ffx")]},     the family's picture
                          "mob": {name: [file, wiki file(, "ffx")]}}       a monster's own (mixed families)

    .cache/venv/Scripts/python.exe tools/make_fam_cards.py [--server <folder>] [--nm <nm_data.json>] [--out <game folder>]

--server: where data/ecosystems.yaml says each species' family. For the retail monitor give a plain LandSandBoat folder
and its nm_data.json and atlas/public/game.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

ATLAS = Path(__file__).resolve().parent.parent
MONITOR = ATLAS.parent
sys.path.insert(0, str(MONITOR))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_monitor_paths as paths  # noqa: E402

if paths.KIT:
    sys.path.insert(1, paths.KIT)
import build_mobdb_data as mobdb  # noqa: E402  (data/ecosystems.yaml with the modules' patches)
from cutout import have_model, lift_dark, model_cut  # noqa: E402
from fetch_pics import GAME, RAW, cut_out  # noqa: E402

SIZE = 240          # px, the longer side: the card draws 180 px wide
# families with no picture of their own that look like one that has
AS = {"wyvern_pet": "wyvern", "wynav": "wyvern"}
# the library's "hume" icon is a Tarutaru (Cherukiki): too wrong to show large on an NM's card
NO_CARD = {"hume"}


def families_of(server):
    """{species: family}"""
    eco = mobdb.load_merged(server, ["ecosystems.yaml"]).get("ecosystems", {})
    return {s: fam for e in eco.values() for fam, f in ((e or {}).get("families") or {}).items()
            for s in ((f or {}).get("species") or {})}


def card(raw, out):
    """the monster cut out of its downloaded picture (as fetch_family_pics.py does), trimmed, SIZE px at most"""
    im = Image.open(raw).convert("RGBA")
    pic, cut = cut_out(im)
    if not cut and have_model():
        m, _ = model_cut(im, None, raw.with_suffix(".mask.png"))
        if m is not None:
            pic, cut = lift_dark(m), True
    if cut:
        box = pic.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        pic = pic.crop(box) if box else pic
    else:
        pic = im.convert("RGB")
    pic.thumbnail((SIZE, SIZE), Image.LANCZOS)
    pic.save(out, "WEBP", quality=82, method=6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=paths.server_dir())
    ap.add_argument("--nm", type=Path, default=MONITOR / "world_monitor" / "nm_data.json")
    ap.add_argument("--out", type=Path, default=GAME)
    args = ap.parse_args()
    nms = json.loads(args.nm.read_text(encoding="utf-8"))["nms"]
    family = families_of(args.server)
    icons = json.loads((GAME / "fam.json").read_text(encoding="utf-8"))
    species = {n["species"]: family[n["species"]] for n in nms if n.get("species") in family}
    names = {n["name"] for n in nms}

    folder = args.out / "famcard"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    missing = set()

    def make(row, raw):
        if not raw.exists():
            missing.add(raw.name)
            return None
        if not (folder / row[0]).exists():
            card(raw, folder / row[0])
        return [row[0], row[1]] + row[3:]

    fams, mobs = {}, {}
    for fam in sorted(set(species.values())):
        like = AS.get(fam, fam)
        row = None if like in NO_CARD else icons["fam"].get(like)
        got = row and make(row, RAW / f"fam-{like}.png")
        if got:
            fams[fam] = got
    for name, row in sorted(icons.get("mob", {}).items()):
        if name not in names:
            continue
        wiki = "ffx" if "ffx" in row[3:] else "bg"
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        raw = RAW / f"mob-{wiki}-{slug}.png"
        # (one that borrows another's picture has that one's raw file, or its family's)
        if not raw.exists():
            raw = RAW / (row[0].replace("mob-", f"mob-{wiki}-", 1) if row[0].startswith("mob-") else "fam-" + row[0])
            raw = raw.with_suffix(".png")
        got = make(row, raw)
        if got:
            mobs[name] = got
    (args.out / "famcard.json").write_text(json.dumps({"species": species, "fam": fams, "mob": mobs}, sort_keys=True,
                                                      separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    files = list(folder.glob("*.webp"))
    print(f"{len(files)} pictures, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB; {len(fams)} families, "
          f"{len(mobs)} monsters of their own; no picture for: {', '.join(sorted(set(species.values()) - set(fams)))}")
    if missing:
        print("not downloaded (run tools/fetch_family_pics.py):", ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
