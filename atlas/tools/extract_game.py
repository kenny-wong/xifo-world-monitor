"""Read what the page shows from the player's own FFXI client: area and region names in English and Japanese, the
expansion logos and every area's in-game map (with the HD map packs the game uses, as the World monitor does).

Writes public/game/ (git-ignored: these are Square Enix's pictures and stay on this PC):
    names.json          {"zones": {id: {"en", "ja"}}, "regions": {en: ja}, "logos": ["<exp>-<lang>", ...]}
    logos/<exp>-<lang>.png
    maps/<zone>-<map>.webp, maps.json  {zone: [{"map", "w", "h", "label"}, ...]} (floors in the monitor's order)

Uses the World monitor's client reader (../world_monitor_maps.py and its map_table.json) and
pillow. The client and Ashita folders come from the kit's config.json:

    python tools/extract_game.py [--kit <kit folder>] [--size 1024] [--jobs 8]
"""
import argparse
import io
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MONITOR = ROOT.parent  # the World monitor (this atlas lives in its atlas/ folder)
OUT = ROOT / "public" / "game"
CACHE = ROOT / ".cache" / "maps"
# the page's expansion keys -> the client's logo keys (world_monitor_maps.LOGOS); RoV and TVR have none
LOGO_KEYS = {"original": "orig", "zilart": "rotz", "cop": "cop", "toau": "toau", "wotg": "wotg",
             "abyssea": "abyssea", "soa": "soa"}

sys.path.insert(0, str(MONITOR))
import world_monitor_paths as wmp  # noqa: E402  (kit folder: --kit, XIFO_KIT or found; server: XIFO_SERVER or the kit's config)
KIT_DEFAULT = wmp.kit_dir()
SERVER_DEFAULT = wmp.server_dir() or ""
import world_monitor_maps as wm  # noqa: E402

_maps = None


def client(kit):
    cfg = json.loads((Path(kit) / "config.json").read_text(encoding="utf-8"))
    return cfg.get("ffxi_client_dir") or "", cfg.get("ashita_dir") or ""


def init_worker(game, ashita):
    global _maps
    _maps = wm.Maps(game, cache_dir=str(CACHE), overlays=wm.pivot_overlays(ashita))


def one_map(job):
    zone, idx, file_id, size = job
    data = _maps.shown_png(file_id, size)
    if data is None:
        return zone, idx, None
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if im.width > size:
        im = im.resize((size, size * im.height // im.width), Image.LANCZOS)
    im.save(OUT / "maps" / f"{zone}-{idx}.webp", "WEBP", quality=80, method=5)
    return zone, idx, (im.width, im.height)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default=KIT_DEFAULT)
    ap.add_argument("--size", type=int, default=1024, help="largest map width in pixels (HD packs are 2048)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args()
    game, ashita = client(args.kit)
    init_worker(game, ashita)
    if not _maps.available():
        sys.exit(f"no FFXI client at {game!r} (set ffxi_client_dir in the kit's config.json)")
    (OUT / "maps").mkdir(parents=True, exist_ok=True)
    (OUT / "logos").mkdir(parents=True, exist_ok=True)

    areas = json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))
    wanted = {a["id"] for a in areas if not a.get("skip")}
    logos = []
    for key, theirs in LOGO_KEYS.items():
        for lang in ("en", "ja"):
            data = _maps.logo(theirs, lang)
            if data:
                (OUT / "logos" / f"{key}-{lang}.png").write_bytes(data)
                logos.append(f"{key}-{lang}")
    print(f"logos: {len(logos)}")
    names = _maps.area_names()
    regions = _maps.region_names()
    (OUT / "names.json").write_text(json.dumps({
        "zones": {str(z): n for z, n in sorted(names.items()) if z in wanted},
        "regions": regions,
        "logos": logos,
    }, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"names: {sum(1 for z in names if z in wanted)} areas, {len(regions)} regions")

    jobs = [(z, m["map"], m["file"], args.size) for z, ms in sorted(_maps.table.items()) if z in wanted for m in ms]
    print(f"maps: {len(jobs)} pictures from {len({j[0] for j in jobs})} areas, {args.jobs} at a time ...")
    index = {}
    labels = {(z, m["map"]): m["label"] for z, ms in _maps.table.items() for m in ms}
    with ProcessPoolExecutor(args.jobs, initializer=init_worker, initargs=(game, ashita)) as pool:
        for n, (zone, idx, wh) in enumerate(pool.map(one_map, jobs, chunksize=4), 1):
            if wh:
                index.setdefault(str(zone), []).append({"map": idx, "w": wh[0], "h": wh[1],
                                                        "label": labels[(zone, idx)]})
            if n % 100 == 0:
                print(f"  {n}/{len(jobs)}")
    # (2.65.0) floors in the World monitor's order: by the number the game's map shows ("label"; the map number but for
    # a few areas, world_monitor_maps.MAP_LABELS)
    order = {(z, m["map"]): k for z, ms in _maps.table.items() for k, m in enumerate(ms)}
    for zone, ms in index.items():
        ms.sort(key=lambda m: order[(int(zone), m["map"])])
    (OUT / "maps.json").write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    size = sum(p.stat().st_size for p in (OUT / "maps").glob("*.webp"))
    print(f"maps: {sum(len(v) for v in index.values())} written, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
