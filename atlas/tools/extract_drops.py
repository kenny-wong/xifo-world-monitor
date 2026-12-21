"""Every monster drop for the Items page -> public/game/drops.json.

    python tools/extract_drops.py [--server <server folder>] [--kit <kit folder>]   (~1 min; PyYAML, the FFXI client)

The same monsters, with the same names, as the monster library (extract_mobs.py: the client's name of each spawn, the
same template types and scripted spawns left out), so a drop row's (area, monster) is a library entry
(tests/drops.test.js checks it against mobs.json). Run it after extract_mobs.py.

Output: {"v": 1, "items": {key: [en, ja, details]}, "drops": {key: [[zone, monster, rate], ...]}}
  - rate: the zone data's chance in 1/1000 (always 1000 ... ultra rare 1); an item of a "one of" group gets the
    group's rate times its share. The best rate when a monster lists the item more than once.
  - details: as items.js reads them (item_details.py's fields: id, c, t, w, f, st, g, lv, j, s, de, dj, u, ic).
    Names and descriptions from the client; the Japanese name from the client's Japanese files, else item_basic.sql.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_mobs as xm  # noqa: E402  (the library's spawn rules and readers)
import item_details as idt  # noqa: E402

OUT = ROOT / "public" / "game" / "drops.json"
RATES = {"always": 1000, "very_common": 240, "common": 150, "uncommon": 100, "rare": 50,
         "very_rare": 10, "super_rare": 5, "ultra_rare": 1}
Q = r"'((?:[^'\\]|\\.)*)'"


def item_keys(server):
    """item_basic.sql -> {key: (id, Japanese name)}."""
    text = (Path(server) / "sql" / "item_basic.sql").read_text(encoding="utf-8", errors="replace")
    rx = re.compile(rf"^INSERT INTO `item_basic` VALUES \((\d+),\d+,{Q},{Q},{Q},", re.M)
    return {m.group(2): (int(m.group(1)), m.group(4)) for m in rx.finditer(text)}


def equipment(server):
    """item_equipment.sql -> {id: (level, job bits, slot bits)}."""
    text = (Path(server) / "sql" / "item_equipment.sql").read_text(encoding="utf-8", errors="replace")
    rx = re.compile(rf"^INSERT INTO `item_equipment` VALUES \((\d+),{Q},(\d+),\d+,(\d+),\d+,\d+,\d+,(\d+),", re.M)
    return {int(m.group(1)): (int(m.group(3)), int(m.group(4)), int(m.group(5))) for m in rx.finditer(text)}


def drop_parts(entry):
    """One loot entry -> [(item key, rate in 1/1000)]."""
    ch = entry.get("chance", 0)
    rate = RATES.get(ch, ch if isinstance(ch, (int, float)) else 0)
    if "item" in entry:
        return [(entry["item"], rate)]
    group = entry.get("one_of") or []
    if isinstance(group, dict):
        total = sum(float(w) for w in group.values()) or 1
        return [(k, rate * float(w) / total) for k, w in group.items()]
    keys = [k for k in group if isinstance(k, str)]
    return [(k, rate / len(keys)) for k in keys]


def has_ja(text):
    return any(ord(c) > 0x3000 for c in text or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=xm.SERVER_DEFAULT)
    ap.add_argument("--kit", default=xm.KIT_DEFAULT)
    args = ap.parse_args()
    server = args.server
    sys.path.insert(1, args.kit)
    import build_mobdb_data as mobdb  # noqa: E402  (the kit's monster reader)
    xm.mobdb = mobdb
    cfg = json.loads((Path(args.kit) / "config.json").read_text(encoding="utf-8"))
    client = cfg.get("ffxi_client_dir") or ""
    if not idt.available(client):
        sys.exit("no FFXI client (set ffxi_client_dir in the kit's config.json)")

    areas = json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))
    wanted = {a["id"] for a in areas if not a.get("skip")}
    folders = xm.zone_folders(server)
    species = xm.species_info(mobdb.load_merged(server, ["ecosystems.yaml"]))

    drops = {}  # key -> {(zone, name): rate}
    for zid in sorted(wanted):
        folder = folders.get(zid)
        if not folder:
            continue
        doc = mobdb.load_merged(server, ["zones", folder, "mobs.yaml"]) or {}
        regions = (mobdb.load_merged(server, ["zones", folder, "regions.yaml"]) or {}).get("regions") or {}
        templates = doc.get("templates") or {}
        names = mobdb.entity_names(client, zid)
        # the spawns extract_mobs.py keeps, in the same order of checks
        for sid, s in (doc.get("spawns") or {}).items():
            if not isinstance(s, dict):
                continue
            tpl = templates.get(s.get("template"))
            if not isinstance(tpl, dict) or set(tpl.get("type") or []) & xm.SKIP_TYPES:
                continue
            if tpl.get("allegiance") == "player":
                continue
            if not xm.level_of(s) or not xm.spot_of(s, regions):
                continue
            sp = tpl.get("species") or "unclassified"
            base = species.get(sp, ("unclassified", "unclassified", {}))[2]
            attrs = mobdb.merge_attrs(mobdb.merge_attrs(base, tpl.get("attributes")), s.get("attributes"))
            if "scripted" in set((attrs.get("spawn") or {}).get("type") or []) and "notorious" not in (tpl.get("type") or []):
                continue
            name = (names.get(int(sid) & 0xFFF) or tpl.get("display_name") or xm.pretty(s.get("script") or s.get("template"))).strip()
            if not name:
                continue
            for entry in ((tpl.get("loot") or {}).get("drops") or []):
                for key, rate in drop_parts(entry):
                    d = drops.setdefault(key, {})
                    rate = round(rate, 2)
                    if rate > d.get((zid, name), -1):
                        d[(zid, name)] = rate

    keys = item_keys(server)
    basic = idt.read_item_basic(server)
    skills = idt.read_weapon_skills(server)
    equip = equipment(server)
    uses = xm.xp.load_nms(server).get("uses") or {}
    cache = ROOT / ".cache" / "items"
    en = idt.wi.Items(client, cache_dir=str(cache / "en"))
    ja = idt.JaItems(client, cache_dir=str(cache / "ja"))

    items, out = {}, {}
    for key in sorted(drops):
        if key not in keys:
            continue
        iid, sql_ja = keys[key]
        typ, stack, flags, ah, sell = basic.get(iid, (0, 1, 0, 0, 0))
        e = en.text(iid) or {}
        j = ja.text(iid) or {}
        lv, jobs, slot = equip.get(iid, (0, 0, 0))
        det = {"id": iid, "c": ah if 0 < ah < 99 else None, "t": typ, "w": skills.get(iid), "f": flags,
               "st": stack if stack > 1 else None, "g": sell if sell and not flags & idt.FLAGS["FLAG_NOSALE"] else None,
               "lv": lv or None, "j": jobs or None, "s": slot or None, "de": (e.get("desc") or "").strip() or None,
               "dj": j.get("desc") if has_ja(j.get("desc")) else None, "u": uses.get(key) or None,
               "ic": 1 if e else None}
        ja_name = j.get("name") if has_ja(j.get("name")) else (sql_ja if has_ja(sql_ja) else None)
        items[key] = [e.get("name") or key.replace("_", " "), ja_name, {k: v for k, v in det.items() if v}]
        out[key] = sorted(([z, n, r] for (z, n), r in drops[key].items()), key=lambda x: (-x[2], x[0], x[1]))
    text = json.dumps({"v": 1, "items": items, "drops": out}, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(text, encoding="utf-8")
    print(f"{len(items)} items, {sum(len(v) for v in out.values())} drop rows, "
          f"{len({(z, n) for v in out.values() for z, n, _ in v})} monsters -> {OUT} ({len(text.encode()) // 1024} KB)")


if __name__ == "__main__":
    main()
