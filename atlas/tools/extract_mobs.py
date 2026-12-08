"""The monster library: every monster of every area, where it spawns, and the key places for the world map.

Reads the server's zone data (data/zones/<zone>/mobs.yaml, regions.yaml and npcs.yaml, with the patches of the modules
modules/init.txt loads, as the server merges them), data/ecosystems.yaml (species > family > ecosystem and what they
detect by), the era experience table (modules/custom/lua/era_exp.lua, else scripts/data/experience_table.lua), the
World monitor's NM list for the big NMs, and the names the game client gives each monster. Places every spawn on the
right floor of the area's in-game map with the World monitor's client reader, as tools/extract_points.py does.

Writes into public/game/ (git-ignored, deployed with the maps):
    mobs.json           the library and the key places (see build_index)
    mobs/<zone>.json    where each monster of the area is on its maps, and its teleports

    python tools/extract_mobs.py [--server <server folder>] [--kit <kit folder>]

Needs PyYAML and the FFXI client (the kit's config.json ffxi_client_dir). Run it again whenever the zone data changes.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2]))  # the World monitor
import world_monitor_paths as wmp  # noqa: E402  (kit folder: --kit, XIFO_KIT or found; server: XIFO_SERVER or the kit's config)
KIT_DEFAULT = wmp.kit_dir()
SERVER_DEFAULT = wmp.server_dir() or ""
import extract_points as xp  # noqa: E402  (place(), and the World monitor's map reader as xp.wm)

wm = xp.wm
OUT = ROOT / "public" / "game"

# template types that are not out in the world: fished up, called by another, battlefields and events
SKIP_TYPES = {"unused", "battlefield", "event", "fished", "called"}
# what a monster notices you by (flags, in this order of bits after aggressive / links / notorious)
F_AGGRO, F_LINK, F_NM = 1, 2, 4
DETECT_BITS = {"sight": 8, "hearing": 16, "magic": 32, "lowhp": 64, "scent": 128, "truesight": 256, "ability": 512}
F_NIGHT, F_WEATHER = 1024, 2048
# NM kinds out in the world (World monitor's nm_data.json), for the big NMs on the world map
OPEN_NM_KINDS = {"king", "timed", "condition", "lottery", "forcepop", "linked"}
# the crags the Teleport spells take you to: where each spell lands (scripts/globals/teleports.lua)
CRAGS = {"HOLLA": "Teleport-Holla", "DEM": "Teleport-Dem", "MEA": "Teleport-Mea", "ALTEP": "Teleport-Altep",
         "YHOAT": "Teleport-Yhoat", "VAHZL": "Teleport-Vahzl"}


POP_HP = 18000   # a popped NM this strong is "big" (the four gods of the sky run from 19,000 to 25,000)


def is_big_nm(nm):
    """A notorious monster worth a mark on the world map: a Land King, one of the server's "legendary" species (the
    gods of Ru'Aun Gardens, Kirin, Simurgh...), 25,000 HP or more (18,000 when it is popped with items), a window of
    18 hours or more with 10,000 HP, or a window of two days or more. Only those out in the world."""
    if ((nm.get("lvl") or [0, 0])[-1] or 0) > 99:
        return False
    if nm.get("kind") == "other":
        # spawned by a script the monitor can't put a timer on (Dark Ixion roaming the past, Lumber Jack after
        # Weeping Willow, Cemetery Cherry after its saplings): the strong ones count
        return (nm.get("hp") or 0) >= 25000
    if nm.get("kind") not in OPEN_NM_KINDS:
        return False
    if nm.get("kind") == "king":
        return True
    species = nm.get("species")
    if any(str(sp).startswith("legendary") for sp in (species if isinstance(species, list) else [species])):
        return True
    t = nm.get("time") or {}
    w = t.get("timer") or t.get("window")
    lo = (w[0] if isinstance(w, list) else w) or 0
    hp = nm.get("hp") or 0
    if nm.get("kind") == "forcepop" and hp >= POP_HP:
        return True
    return hp >= 25000 or (lo >= 64800 and hp >= 10000) or lo >= 172800


def is_long_window_nm(nm):
    """A lesser mark on the world map: an NM out in the world that comes back only every 18 hours or more (the
    21-24 hour NMs: Diamond Quadav, Old Two-Wings, Skewer Sam...), whatever its HP."""
    if nm.get("kind") not in OPEN_NM_KINDS or ((nm.get("lvl") or [0, 0])[-1] or 0) > 99:
        return False
    t = nm.get("time") or {}
    w = t.get("timer") or t.get("window")
    lo = (w[0] if isinstance(w, list) else w) or 0
    return lo >= 64800


def key_spawn(nm):
    """The spawn a key place stands at: its first, or for a Voidwalker NM (one of many spots) the spot nearest the
    middle of them all, so its mark sits in the part of the area it roams."""
    spawns = nm.get("spawn") or []
    if not nm.get("vw") or len(spawns) < 2:
        return spawns[:1]
    mx = sum(s["at"][0] for s in spawns) / len(spawns)
    mz = sum(s["at"][1] for s in spawns) / len(spawns)
    return [min(spawns, key=lambda s: (s["at"][0] - mx) ** 2 + (s["at"][1] - mz) ** 2)]


def pop_chain(nms, wanted):
    """Which NM's drops pop which: {"zone:name": [needs, gives]}, needs = [[item, NM that drops it, its zone]] for
    the items this NM is popped with, gives = [[item, NM it pops, its zone]] for this NM's drops. Only NMs out in the
    world; an item dropped by more than four NMs is too common to be a chain."""
    out_in_world = [n for n in nms if n.get("kind") in OPEN_NM_KINDS and n["zone"] in wanted]
    dropped = {}
    for n in out_in_world:
        for d in n.get("drops") or []:
            for item in ([d[0]] if d[0] else [g[0] for g in (d[2] if len(d) > 2 else [])]):
                dropped.setdefault(str(item).lower(), set()).add((n["name"], n["zone"]))
    out = {}
    for n in out_in_world:
        me = (n["name"], n["zone"])
        for pop in (n.get("time") or {}).get("pops") or []:
            for item in pop.get("items") or []:
                key = str(item).lower()
                sources = sorted(dropped.get(key, ()))
                if len(sources) > 4:
                    continue
                for src in sources:
                    if src == me:
                        continue
                    need = out.setdefault(f"{me[1]}:{me[0]}", [[], []])[0]
                    give = out.setdefault(f"{src[1]}:{src[0]}", [[], []])[1]
                    if [key, src[0], src[1]] not in need:
                        need.append([key, src[0], src[1]])
                    if [key, me[0], me[1]] not in give:
                        give.append([key, me[0], me[1]])
    return out


def teleport_kind(folder, npc):
    """The kind of a teleport NPC ("home", "guide", "crag", "maw", "waypoint"), or None."""
    name = str(npc.get("display_name") or "")
    script = str(npc.get("script") or "")
    if name.startswith("Home Point"):
        return "home"
    if name == "Survival Guide" or script == "Survival_Guide":
        return "guide"
    if script == "Cavernous_Maw":
        return "maw"
    if script in ("Waypoint", "Proto-Waypoint") or name in ("Waypoint", "Proto-Waypoint"):
        return "waypoint"
    return None


def crags(server):
    """{zone id: [(name, [x, y, z])]}: where the Teleport spells land, the crags' teleport points."""
    src = (Path(server) / "scripts" / "globals" / "teleports.lua").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"\[ids\.(\w+)\]\s*=\s*\{([^}]*)\}", src):
        if m.group(1) not in CRAGS:
            continue
        v = [float(x) for x in m.group(2).split(",") if x.strip()]
        out.setdefault(int(v[4]), []).append((CRAGS[m.group(1)], v[:3]))
    return out


def zone_folders(server):
    """{zone id: data folder name} from scripts/enum/zone.codegen.lua (the folder is the key in lower case)."""
    src = (Path(server) / "scripts" / "enum" / "zone.codegen.lua").read_text(encoding="utf-8")
    return {int(m.group(2)): m.group(1).lower() for m in re.finditer(r"^\s*([A-Z0-9_]+)\s*=\s*(\d+),", src, re.M)}


def species_info(eco_doc):
    """{species: (family, ecosystem, attributes)}: attributes merged ecosystem > family > species."""
    out = {}
    for eco, e in (eco_doc.get("ecosystems") or {}).items():
        e = e or {}
        for fam, f in (e.get("families") or {}).items():
            f = f or {}
            for sp, s in (f.get("species") or {}).items():
                s = s or {}
                attrs = xp_merge(xp_merge(e.get("attributes"), f.get("attributes")), s.get("attributes"))
                out[sp] = (fam, eco, attrs)
    return out


def xp_merge(a, b):
    return mobdb.merge_attrs(a, b)


def exp_table(server):
    """The base experience by level difference: {"min": lowest difference, "rows": [[20 brackets], ...]} from the era
    module (the classic table XIFO plays with), else the retail one."""
    for rel, pat in (("modules/custom/lua/era_exp.lua", r"local ERA_BASE\s*=\s*\{(.*?)\n\}"),
                     ("scripts/data/experience_table.lua", r"baseTable\s*=\s*\{(.*?)\n\}")):
        p = Path(server) / rel
        if not p.exists():
            continue
        m = re.search(pat, p.read_text(encoding="utf-8"), re.S)
        if not m:
            continue
        rows = {int(r.group(1)): [int(v) for v in r.group(2).split(",") if v.strip()]
                for r in re.finditer(r"\[\s*(-?\d+)\]\s*=\s*\{([^}]*)\}", m.group(1))}
        if rows:
            lo, hi = min(rows), max(rows)
            return {"min": lo, "rows": [rows.get(d, [0] * 20) for d in range(lo, hi + 1)], "src": rel}
    return None


def level_of(s):
    lv = s.get("level")
    if isinstance(lv, list) and lv:
        return int(lv[0]), int(lv[-1])
    if isinstance(lv, int) and lv:
        return lv, lv
    return None


def spot_of(s, regions):
    """(key, [(x, z)], y) for a placed spawn: a fixed spot, or the corners of its spawn area. None when a script places
    it ((1, 1, 1) and no area)."""
    at = s.get("at")
    if isinstance(at, list) and len(at) >= 3:
        if abs(at[0]) < 2 and abs(at[2]) < 2:
            return None
        return (None, [(at[0], at[2])], at[1])
    names = s.get("region") or []
    names = names if isinstance(names, list) else [names]
    poly = []
    for n in names:
        poly += [p for p in (regions.get(n) or {}).get("poly") or [] if isinstance(p, list) and len(p) >= 3]
    if not poly:
        return None
    pts = xp_hull([(round(p[0]), round(p[2])) for p in poly])
    return ("+".join(names), [tuple(p) for p in pts], sum(p[1] for p in poly) / len(poly))


def xp_hull(points):
    """Convex hull of [(x, z)] (monotone chain), at most 16 corners."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    out = lower[:-1] + upper[:-1]
    if len(out) > 16:
        step = len(out) / 16.0
        out = [out[int(i * step)] for i in range(16)]
    return out


def flags_of(tpl, attrs, spawn_types):
    beh = attrs.get("behaviors") or {}
    f = 0
    if beh.get("aggressive"):
        f |= F_AGGRO
    if beh.get("links"):
        f |= F_LINK
    if "notorious" in (tpl.get("type") or []):
        f |= F_NM
    det = attrs.get("detects") or []
    for d in (det if isinstance(det, list) else [det]):
        f |= DETECT_BITS.get(d, 0)
    if beh.get("true_detection"):
        f |= DETECT_BITS["truesight"]
    if spawn_types & {"at_night", "at_evening"}:
        f |= F_NIGHT
    if spawn_types & {"weather", "fog"}:
        f |= F_WEATHER
    return f


def percentile(vals, q):
    vals = sorted(vals)
    if not vals:
        return 0
    k = min(len(vals) - 1, max(0, int(round(q * (len(vals) - 1)))))
    return vals[k]


def pretty(key):
    return re.sub(r"_+", " ", str(key)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=SERVER_DEFAULT)
    ap.add_argument("--kit", default=KIT_DEFAULT)
    args = ap.parse_args()
    server = args.server
    sys.path.insert(1, args.kit)
    global mobdb
    import build_mobdb_data as mobdb  # noqa: E402  (load_merged, merge_attrs, entity_names: the kit's monster reader)

    cfg = json.loads((Path(args.kit) / "config.json").read_text(encoding="utf-8"))
    client = cfg.get("ffxi_client_dir") or ""
    maps = wm.Maps(client, cache_dir=str(xp.CACHE), overlays=wm.pivot_overlays(cfg.get("ashita_dir") or ""))
    if not maps.available():
        sys.exit("no FFXI client (set ffxi_client_dir in the kit's config.json)")

    areas = json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))
    wanted = {a["id"] for a in areas if not a.get("skip")}
    area_kind = {a["id"]: a.get("kind") for a in areas}
    area_exp = {a["id"]: a.get("expansion") for a in areas if not a.get("skip")}
    folders = zone_folders(server)
    crag_at = crags(server)
    species = species_info(mobdb.load_merged(server, ["ecosystems.yaml"]))
    nmdata = xp.load_nms(server)   # the World monitor's NM list, with tools/nm-fixes.json and the Voidwalker tiers
    nm_zones = nmdata.get("zones") or {}
    big = {}
    for nm in nmdata.get("nms") or []:
        if nm["zone"] not in wanted:
            continue
        if is_big_nm(nm):
            big.setdefault(nm["zone"], []).append(nm)
        elif is_long_window_nm(nm):
            big.setdefault(nm["zone"], []).append({**nm, "lesser": True})
        elif nm.get("kind") == "voidwalker" and nm.get("vw"):
            big.setdefault(nm["zone"], []).append(nm)

    (OUT / "mobs").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "mobs").glob("*.json"):
        old.unlink()
    zones_out, keys_out, used_species = {}, [], set()
    totals = {"groups": 0, "spawns": 0, "tp": 0, "hnm": 0}
    for zid in sorted(wanted):
        folder = folders.get(zid)
        if not folder:
            continue
        doc = mobdb.load_merged(server, ["zones", folder, "mobs.yaml"]) or {}
        regions = (mobdb.load_merged(server, ["zones", folder, "regions.yaml"]) or {}).get("regions") or {}
        npcs = (mobdb.load_merged(server, ["zones", folder, "npcs.yaml"]) or {}).get("npcs") or {}
        templates = doc.get("templates") or {}
        names = mobdb.entity_names(client, zid)

        groups, order = {}, []  # (name, species, lo, hi, flags) -> {"respawn", "spots": {spotkey: [pts, y, n]}}
        for sid, s in (doc.get("spawns") or {}).items():
            if not isinstance(s, dict):
                continue
            tpl = templates.get(s.get("template"))
            if not isinstance(tpl, dict) or set(tpl.get("type") or []) & SKIP_TYPES:
                continue
            if tpl.get("allegiance") == "player":
                continue
            lv = level_of(s)
            spot = spot_of(s, regions)
            if not lv or not spot:
                continue
            sp = tpl.get("species") or "unclassified"
            fam, eco, base = species.get(sp, ("unclassified", "unclassified", {}))
            attrs = mobdb.merge_attrs(mobdb.merge_attrs(base, tpl.get("attributes")), s.get("attributes"))
            sa = attrs.get("spawn") or {}
            stypes = set(sa.get("type") or [])
            if "scripted" in stypes and not ("notorious" in (tpl.get("type") or [])):
                continue  # brought out by a script (a quest, a pop), not roaming
            name = (names.get(int(sid) & 0xFFF) or tpl.get("display_name") or pretty(s.get("script") or s.get("template"))).strip()
            if not name:
                continue
            key = (name, sp, lv[0], lv[1], flags_of(tpl, attrs, stypes))
            g = groups.get(key)
            if g is None:
                g = groups[key] = {"respawn": int(sa.get("respawn") or 0), "spots": {}, "n": 0}
                order.append(key)
            g["n"] += 1
            sk = spot[0] or f"@{round(spot[1][0][0])},{round(spot[1][0][1])}"
            if sk in g["spots"]:
                g["spots"][sk][2] += 1
            else:
                g["spots"][sk] = [spot[1], spot[2], 1, spot[0] is not None]
            used_species.add(sp)

        tps = []
        for nid, n in npcs.items():
            if not isinstance(n, dict):
                continue
            kind = teleport_kind(folder, n)
            at = n.get("at")
            if kind and isinstance(at, list) and len(at) >= 3:
                tps.append((kind, str(n.get("display_name") or pretty(n.get("script"))), at))
        tps += [("crag", name, at) for name, at in crag_at.get(zid, [])]
        hnms = big.get(zid) or []
        if not order and not tps and not hnms:
            continue

        # every spot of the area together, so the heights can put the floors right (as extract_points does)
        spots, owners = [], []
        for gi, key in enumerate(order):
            for sk, (pts, y, cnt, is_area) in groups[key]["spots"].items():
                spots.append({"pts": pts, "y": y})
                owners.append(("m", gi, sk))
        for ti, (kind, name, at) in enumerate(tps):
            spots.append({"pts": [(at[0], at[2])], "y": at[1]})
            owners.append(("tp", ti, None))
        for hi_, nm in enumerate(hnms):
            for sp_ in key_spawn(nm):
                pts = [tuple(p) for p in (sp_.get("area") or [sp_["at"]])]
                spots.append({"pts": pts, "y": sp_.get("y")})
                owners.append(("hnm", hi_, None))
        placed = xp.place(maps, zid, spots)
        mapdef = {m["map"]: m for m in maps.maps_of(zid)}

        rows, zfile_m = [], []
        for gi, key in enumerate(order):
            name, sp, lo, hi, fl = key
            g = groups[key]
            rows.append([name, lo, hi, sp, fl, g["n"], g["respawn"]])
            zfile_m.append({"p": [], "a": []})
        zfile_tp, tp_at = [], {}
        hnm_at = {}
        for (kind, i, sk), spot, p in zip(owners, spots, placed):
            if kind == "m":
                pts, y, cnt, is_area = groups[order[i]]["spots"][sk]
                if not p:
                    continue
                zfile_m[i]["p"].append([p[0], p[1], p[2], cnt, p[3]])
                if is_area and len(pts) >= 3 and p[0] in mapdef:
                    m = mapdef[p[0]]
                    ring = [v for x, z in pts for v in (round(c, 1) for c in wm.to_pixel(m, x, z))]
                    zfile_m[i]["a"].append([p[0], ring])
            elif kind == "tp":
                tp_at[i] = p
            else:
                hnm_at[i] = p
        for ti, (kind, name, at) in enumerate(tps):
            p = tp_at.get(ti)
            zfile_tp.append([kind, name] + (list(p) if p else [None, None, None, ""]))
            keys_out.append(["tp", zid, kind, name, round(at[0]), round(at[2]), (p[3] if p else "")])
        for hi_, nm in enumerate(hnms):
            sp0 = (key_spawn(nm) or [None])[0]
            if sp0:
                pts = sp0.get("area") or [sp0["at"]]
                cx, cz = sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)
            else:
                cx = cz = None
            p = hnm_at.get(hi_)
            t = nm.get("time") or {}
            sp = nm.get("species") or ""
            used_species.add(sp)
            # called at a ??? / NPC, or in an instanced area (Abyssea): a pop NM, not one that roams on a timer
            kind = "pop" if nm.get("kind") == "forcepop" or area_kind.get(zid) in ("instance", "battlefield") else "hnm"
            if nm.get("vw"):
                kind = "void"   # a Voidwalker NM: called with an abyssite, at one of the area's spots
            # then 1 = a lesser mark (a long window, not a big NM), the Voidwalker [tier, abyssite colour, spots] (or 0),
            # and the expansion the NM counts under (the World monitor's rule: Vrtra is Promathia, not Original)
            keys_out.append([kind, zid, sp, nm["name"], None if cx is None else round(cx), None if cz is None else round(cz),
                             (p[3] if p else ""), nm.get("lvl"), nm.get("hp"), t.get("timer") or t.get("window"),
                             1 if nm.get("lesser") else 0, nm.get("vw") or 0, xp.nm_era(nm, nm_zones, area_exp.get(zid))])

        # the area's extent in game units (from where its monsters and NPCs stand), to place key places inside its
        # outline on the world map
        xs, zs = [], []
        for key in order:
            for pts, y, cnt, is_area in groups[key]["spots"].values():
                xs += [q[0] for q in pts]
                zs += [q[1] for q in pts]
        for n in npcs.values():
            at = n.get("at") if isinstance(n, dict) else None
            if isinstance(at, list) and len(at) >= 3 and not (abs(at[0]) < 2 and abs(at[2]) < 2):
                xs.append(at[0])
                zs.append(at[2])
        ext = [round(percentile(xs, 0.02)), round(percentile(zs, 0.02)), round(percentile(xs, 0.98)), round(percentile(zs, 0.98))] if xs else None
        zones_out[str(zid)] = {k: v for k, v in {"ext": ext, "m": rows}.items() if v}
        (OUT / "mobs" / f"{zid}.json").write_text(json.dumps({"m": zfile_m, "tp": zfile_tp}, separators=(",", ":")), encoding="utf-8")
        totals["groups"] += len(rows)
        totals["spawns"] += sum(r[5] for r in rows)
        totals["tp"] += len(tps)
        totals["hnm"] += len(hnms)

    fams = {sp: list(species[sp][:2]) for sp in sorted(used_species) if sp in species}
    index = {"v": 1, "sp": fams, "exp": exp_table(server), "zones": zones_out, "keys": keys_out,
             "chain": pop_chain(nmdata.get("nms") or [], wanted)}
    (OUT / "mobs.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size = (OUT / "mobs.json").stat().st_size
    print(f"{len(zones_out)} areas: {totals['groups']} monster groups, {totals['spawns']} spawns, "
          f"{totals['hnm']} big NMs, {totals['tp']} teleports; mobs.json {size // 1024} KB")


if __name__ == "__main__":
    main()
