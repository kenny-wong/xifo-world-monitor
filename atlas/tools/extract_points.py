"""Put the notorious monsters and the quest / mission NPCs of every area on its in-game maps.

Reads the World monitor's NM list (../world_monitor/nm_data.json) and tools/quest-npcs.json
(node tools/build-quest-npcs.js), and places each spawn and NPC on the right floor of the area's map with the
World monitor's client reader (the floor from the area's collision mesh, as its NMs tab does; where the mesh has none, from
the picture, put right by the heights).

Writes into public/game/ (git-ignored, like the maps it goes with):
    points.json             {zone: [NMs, quest NPCs, mission NPCs]}   (counts, for the world map)
    points/<zone>.json      {"nm": [...], "npc": [...], "items": {key: [en, ja, details]}, "quests": {...}, "missions": {...}}
                            (details: tools/item_details.py, for the drops' hover box; every drop of an NM is kept)
    items/<id>.png          the item icons of every drop and pop item (32 x 32, from the client)
    exits.json              {zone: [[to, map, px, py, grid, kind], ...]}   (zone lines and ship doors, tools/links.json)
Each place is [map, px, py, grid] on the 512 x 512 picture (maps.json says how big the saved picture is).

    python tools/extract_points.py [--kit <kit folder>]
"""
import argparse
import functools
import json
import os
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONITOR = ROOT.parent  # the World monitor (this atlas lives in its atlas/ folder)
OUT = ROOT / "public" / "game"
CACHE = ROOT / ".cache" / "maps"
sys.path.insert(0, str(MONITOR))
import world_monitor_paths as wmp  # noqa: E402  (kit folder: --kit, XIFO_KIT or found; server: XIFO_SERVER or the kit's config)
KIT_DEFAULT = wmp.kit_dir()
SERVER_DEFAULT = wmp.server_dir() or ""
import world_monitor_maps as wm  # noqa: E402
sys.path.insert(1, str(MONITOR / "tools"))
import make_nm_floors as floors_tool  # noqa: E402  (the collision meshes: which floor the ground is on)

SKIP_KINDS = {"unused"}
SKIP_IDS = {"NONE", "UNKNOWN"}


def pretty(key):
    small = {"of", "the", "a", "an", "and", "in", "on", "to", "for", "at", "by", "from", "with"}
    words = key.split("_")
    return " ".join(w if (w in small and i) else w[:1].upper() + w[1:] for i, w in enumerate(words) if w)


def item_row(key, details):
    """[English name, Japanese name, details] of an item: the client's names when it has the item."""
    en, ja = details.names(key)
    return [en or pretty(key), ja, details.row(key)]


def load_nms(server=None):
    """The World monitor's NM list (the whole nm_data.json document) with the atlas's own corrections applied
    (tools/nm-fixes.json: an NM the monitor mislabels, found by zone and name), and the Voidwalker NMs' tiers and
    spots from the server's scripts (tools/voidwalker.py)."""
    doc = json.loads((MONITOR / "world_monitor" / "nm_data.json").read_text(encoding="utf-8"))
    fixes_file = ROOT / "tools" / "nm-fixes.json"
    fixes = json.loads(fixes_file.read_text(encoding="utf-8")).get("fixes", []) if fixes_file.exists() else []
    for fix in fixes:
        hit = [n for n in doc.get("nms") or [] if n.get("zone") == fix["zone"] and n.get("name") == fix["name"]]
        if not hit:
            print(f"nm-fixes.json: no NM {fix['name']!r} in zone {fix['zone']} (the monitor's list changed?)")
        for n in hit:
            n.update(fix["set"])
    import voidwalker  # noqa: E402  (tools/, beside this file)
    voidwalker.add_to(doc.get("nms") or [], server or SERVER_DEFAULT)
    return doc


# The monitor's expansion ids -> the atlas's chips. The 2009 add-on scenarios (only their years are known) go with
# Wings of the Goddess, the last full expansion before them, as the atlas has no chips of their own.
ATLAS_EXP = {"orig": "original", "rotz": "zilart", "acp": "wotg", "amk": "wotg", "asa": "wotg"}


def nm_era(nm, zones, area_exp=None):
    """The expansion an NM counts under, worked out as the World monitor's NM list does (world_monitor_nms
    catalogue()): the content its monster is tagged with, else its area's expansion; an NM that a version update added
    later (Vrtra and the wyrms in 2004, the kings, Dynamis, ZNMs...) counts under the newest full expansion out on that
    date. zones is nm_data.json's "zones". area_exp is the atlas's own expansion for the NM's area (tools/areas.json,
    from BG Wiki): it is used over the monitor's, which dates whole groups of areas Original (Yuhtunga Jungle,
    Yhoator Jungle and Sea Serpent Grotto, the Elshimo islands of Zilart; Korroloka Tunnel...). Returns the atlas's
    key."""
    import world_monitor_nms as wmn  # noqa: E402  (the monitor's folder is on sys.path)
    area = ({v: k for k, v in ATLAS_EXP.items() if k in ("orig", "rotz")}.get(area_exp, area_exp) if area_exp
            else wmn.EXPANSION_ID.get((zones.get(str(nm["zone"])) or {}).get("exp"), "orig"))
    own = nm.get("content") in wmn.CONTENT_TAGS
    era = nm["content"] if own else area
    added = wmn.added_by_update(nm, wmn.nm_key(nm), own)
    if added:
        era = wmn.era_of(added["date"], era)
    return ATLAS_EXP.get(era, era)


def timing(nm):
    """The parts of an NM's timing the page words itself (in English or Japanese)."""
    t = nm.get("time") or {}
    out = {}
    if t.get("timer"):
        out["timer"] = t["timer"]
    if t.get("window"):
        out["window"] = t["window"]
    slots = [{"chance": s.get("chance"), "cooldown": s.get("cooldown"), "ph": s.get("ph") or []}
             for s in t.get("slots") or [] if s.get("chance") is not None]
    if slots:
        out["lottery"] = slots
    pops = [{"npc": p.get("npc"), "items": p.get("items") or [], "kis": p.get("kis") or []} for p in t.get("pops") or []]
    if pops:
        out["pops"] = pops
    return out


def how_text(nm):
    import re
    how = nm.get("how")
    if not how:
        return None
    return re.sub(r"\{wait:(\d+(?:-\d+)?)\}", r"\1 s", how)


@functools.lru_cache(maxsize=1)
def mesh_files(server):
    return floors_tool.mesh_files(server)


@functools.lru_cache(maxsize=4)
def mesh_of(server, zone):
    """The collision mesh of an area (make_nm_floors.Mesh), None when the server has none."""
    path = mesh_files(server).get(zone)
    return floors_tool.Mesh(zlib.decompress(Path(path).read_bytes())) if path else None


def known_floor(maps, zone, spot):
    """The map of the ground a spot stands on, from the area's collision mesh, or None when it cannot say."""
    mesh = mesh_of(SERVER_DEFAULT, zone) if spot.get("y") is not None else None
    if mesh is None:
        return None
    return maps.said_floor(zone, floors_tool.spawn_floor(mesh, {"area": spot["pts"], "y": spot["y"]}))


def place(maps, zone, spots):
    """[map, px, py, grid] for each spot {"pts": [(x, z)], "y"}, or None when it is on no map of the area."""
    if not maps.maps_of(zone):
        return [None] * len(spots)
    several = len(maps.maps_of(zone)) > 1
    ranked = []
    for s in spots:
        floor = known_floor(maps, zone, s) if several else None
        ranked.append({"y": s.get("y"), "scores": [(floor, 0.0)] if floor is not None else maps.scores(zone, s["pts"])})
    floors = wm.by_height(ranked)
    out = []
    for s, idx in zip(spots, floors):
        m = next((mm for mm in maps.maps_of(zone) if mm["map"] == idx), None)
        if m is None:
            out.append(None)
            continue
        px = [wm.to_pixel(m, x, z) for x, z in s["pts"]]
        cx, cy = sum(p[0] for p in px) / len(px), sum(p[1] for p in px) / len(px)
        if not (0 <= cx < 512 and 0 <= cy < 512):
            out.append(None)
            continue
        out.append([idx, round(cx, 1), round(cy, 1), wm.grid(cx, cy)])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default=KIT_DEFAULT)
    args = ap.parse_args()
    cfg = json.loads((Path(args.kit) / "config.json").read_text(encoding="utf-8"))
    maps = wm.Maps(cfg.get("ffxi_client_dir") or "", cache_dir=str(CACHE), overlays=wm.pivot_overlays(cfg.get("ashita_dir") or ""))
    if not maps.available():
        sys.exit("no FFXI client (set ffxi_client_dir in the kit's config.json)")
    nmdata = load_nms()
    qn = json.loads((ROOT / "tools" / "quest-npcs.json").read_text(encoding="utf-8"))
    areas = json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))
    wanted = {a["id"] for a in areas if not a.get("skip")}
    items = nmdata.get("items") or {}
    import item_details  # noqa: E402  (tools/, beside this file)
    details = item_details.ItemDetails(cfg.get("ffxi_client_dir") or "", SERVER_DEFAULT,
                                       items, nmdata.get("uses"), OUT / "items", ROOT / ".cache" / "items")

    by_zone = {}
    for nm in nmdata.get("nms") or []:
        if nm.get("kind") in SKIP_KINDS or nm["zone"] not in wanted:
            continue
        by_zone.setdefault(nm["zone"], {"nm": [], "npc": []})["nm"].append(nm)
    for zs, npcs in (qn.get("zones") or {}).items():
        z = int(zs)
        if z not in wanted:
            continue
        for n in npcs:
            q = [i for i in n["q"] if i.split(".")[1] not in SKIP_IDS]
            m = [i for i in n["m"] if i.split(".")[1] not in SKIP_IDS]
            if q or m:
                by_zone.setdefault(z, {"nm": [], "npc": []})["npc"].append({**n, "q": q, "m": m})

    (OUT / "points").mkdir(parents=True, exist_ok=True)
    index = {}
    for z in sorted(by_zone):
        group = by_zone[z]
        # every spot of the area together, so the heights can put the floors right
        spots, owners = [], []
        for i, nm in enumerate(group["nm"]):
            for sp in nm.get("spawn") or []:
                pts = [tuple(p) for p in (sp.get("area") or [sp["at"]])]
                spots.append({"pts": pts, "y": sp.get("y")})
                owners.append(("nm", i))
        for i, n in enumerate(group["npc"]):
            spots.append({"pts": [(n["at"][0], n["at"][2])], "y": n["at"][1]})
            owners.append(("npc", i))
        placed = place(maps, z, spots)
        where = {"nm": {}, "npc": {}}
        for (kind, i), p in zip(owners, placed):
            if p:
                where[kind].setdefault(i, []).append(p)

        used_items = set()
        nms = []
        for i, nm in enumerate(group["nm"]):
            drops = sorted(nm.get("drops") or [], key=lambda d: -(d[1] or 0))
            t = timing(nm)
            for d in drops:
                # [item, rate] or a group [None, rate, [[item, share %], ...]]: one of the group drops
                if d[0] is None:
                    used_items.update(g[0] for g in d[2] if isinstance(g[0], str))
                elif isinstance(d[0], str):
                    used_items.add(d[0])
            for p in t.get("pops") or []:
                used_items.update(p["items"])
            nms.append({k: v for k, v in {
                "n": nm["name"], "k": nm.get("kind"), "lv": nm.get("lvl"), "sp": nm.get("species"),
                "j": nm.get("jobs"), "hp": nm.get("hp"), "cond": nm.get("cond") or None, "how": how_text(nm),
                "t": t or None, "d": drops or None, "at": where["nm"].get(i),
                "vw": nm.get("vw"),   # a Voidwalker NM: [tier, abyssite colour, spots]; "at" = every spot
            }.items() if v})
        npcs = []
        qs, ms = {}, {}
        for i, n in enumerate(group["npc"]):
            npcs.append({k: v for k, v in {"n": n["n"], "q": n["q"] or None, "m": n["m"] or None,
                                           "at": (where["npc"].get(i) or [None])[0]}.items() if v})
            for q in n["q"]:
                qs[q] = qn["quests"].get(q)
            for m in n["m"]:
                ms[m] = qn["missions"].get(m)
        out = {
            "nm": sorted(nms, key=lambda r: r["n"]),
            "npc": sorted(npcs, key=lambda r: r["n"]),
            "items": {k: item_row(k, details) for k in sorted(used_items)},
            "quests": qs,
            "missions": ms,
        }
        (OUT / "points" / f"{z}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        index[z] = [len(nms), sum(1 for n in npcs if n.get("q")), sum(1 for n in npcs if n.get("m"))]
    (OUT / "points.json").write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")

    # exits: where each zone line (or ship's boarding door) of an area is on its map (tools/links.json)
    raw = json.loads((ROOT / "tools" / "links.json").read_text(encoding="utf-8")).get("exits") or {}
    exits = {}
    for zs, rows in raw.items():
        z = int(zs)
        if z not in wanted:
            continue
        spots = [{"pts": [(r[1], r[3])], "y": r[2]} for r in rows]
        for r, p in zip(rows, place(maps, z, spots)):
            if p:
                exits.setdefault(z, []).append([r[0], *p, r[4]])
    (OUT / "exits.json").write_text(json.dumps(exits, separators=(",", ":")), encoding="utf-8")
    print(f"exits on the maps of {len(exits)} areas ({sum(len(v) for v in exits.values())} exits)")
    print(f"item icons: {details.icons} new in {OUT / 'items'}")
    total = [sum(v[i] for v in index.values()) for i in range(3)]
    print(f"{len(index)} areas: {total[0]} NMs, {total[1]} quest NPCs, {total[2]} mission NPCs")


if __name__ == "__main__":
    main()
