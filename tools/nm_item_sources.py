"""Where to get an NM's pop item (2026-12-08), read from the server's data by make_nm_data.py: the monsters that drop
it, the battlefields that give it, the recipes that make it, the NPC shops that sell it, the fishing spots where it
bites and the items whose use gives it.

Each source is a list:
    ["drop", monster name, zone id, rate]          a monster drops it (rate in tenths of a percent, as the zone data)
    ["battle", battlefield name, area]             a battlefield's loot holds it
    ["craft", craft, level, [ingredient ids]]      a recipe makes it (craft "Cooking"...; level of the main craft)
    ["desynth", craft, level, [ingredient ids]]    a desynthesis gives it
    ["shop", NPC name, area, price]                an NPC sells it
    ["fish", area]                                 it bites in that area
    ["box", item id]                               using that item can give it
    ["zeni", [min, max], [seal key items]]         Sanraku (Aht Urhgan Whitegate) sells it for Zeni (a ZNM pop)
"""
import glob
import os
import re

from nm_item_uses import header, npc_name

CRAFTS = ("Woodworking", "Smithing", "Goldsmithing", "Clothcraft", "Leathercraft", "Bonecraft", "Alchemy", "Cooking")
KINDS = ("drop", "battle", "zeni", "craft", "desynth", "shop", "fish", "box")
MAX_DROPS = 12      # the monsters kept per item, highest chance first ("+N more" after them)
SHOP_ROW = re.compile(r"\{\s*xi\.item\.(\w+)\s*,\s*(\d+)")
LOOT_ROW = re.compile(r"itemId\s*=\s*xi\.item\.(\w+)")
RECIPE = re.compile(r"^INSERT INTO `synth_recipes` VALUES \(([^;]*)\);", re.M)
FISH_GROUP = re.compile(r"^INSERT INTO `fishing_group` VALUES \((\d+),(\d+),", re.M)
COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]|--[^\n]*", re.S)
FISH_CATCH = re.compile(r"^INSERT INTO `fishing_catch` VALUES \((\d+),\d+,(\d+)\)", re.M)


def add(out, item_id, source):
    rows = out.setdefault(item_id, [])
    if source not in rows:
        rows.append(source)


def recipe_rows(sql):
    """(desynth, craft, level, ingredient ids, result ids) of every recipe in synth_recipes.sql"""
    for m in RECIPE.finditer(sql):
        v = [x.strip() for x in m.group(1).split(",")]
        if len(v) < 25 or not all(x.isdigit() for x in v[:25]):
            continue
        n = [int(x) for x in v[:25]]
        skills = n[3:11]
        main = max(range(8), key=lambda k: skills[k])
        if not skills[main]:
            continue
        yield bool(n[1]), CRAFTS[main], skills[main], [i for i in n[13:21] if i], {i for i in n[21:25] if i}


def scan(root, enum_ids, area_name, wanted, mob_drops, zone_area, slug_ids):
    """{item id: [source, ...]} for the item ids in `wanted`.
    mob_drops: {item slug: [(monster name, zone id, rate)]} from make_nm_data.py's reading of every area's mobs.yaml
    (with the modules' patches); enum_ids: xi.item names -> ids; area_name: a zone script folder -> its name;
    zone_area: zone id -> area name (for fishing); slug_ids: item_basic names -> ids (an item script's own item)."""
    raw = lambda p: open(p, encoding="utf-8", errors="ignore").read()
    read = lambda p: COMMENT.sub("", raw(p)) if p.endswith(".lua") else raw(p)
    S = lambda *a: os.path.join(root, "scripts", *a)
    out = {}
    for iid, rows in mob_drops.items():
        if iid in wanted:
            for name, zid, rate in sorted(rows, key=lambda r: -r[2]):
                add(out, iid, ["drop", name.replace("_", " "), zid, rate])
    for f in sorted(glob.glob(S("battlefields", "*", "*.lua"))):
        src = read(f)
        at = re.search(r"\bloot\s*=", src)
        if not at:
            continue
        head = header(src)
        name = head[0] if head else os.path.basename(f)[:-4].replace("_", " ")
        for n in LOOT_ROW.findall(src[at.start():]):
            if enum_ids.get(n) in wanted:
                add(out, enum_ids[n], ["battle", name, area_name(os.path.basename(os.path.dirname(f)))])
    for desynth, craft, level, ingredients, results in recipe_rows(read(os.path.join(root, "sql", "synth_recipes.sql"))):
        for iid in results & wanted:
            add(out, iid, ["desynth" if desynth else "craft", craft, level, ingredients])
    for f in sorted(glob.glob(S("zones", "*", "npcs", "*.lua"))):
        src = read(f)
        if "xi.shop." not in src:
            continue
        folder = os.path.basename(os.path.dirname(os.path.dirname(f)))
        for n, price in SHOP_ROW.findall(src):
            if enum_ids.get(n) in wanted:
                add(out, enum_ids[n], ["shop", npc_name(os.path.basename(f)[:-4]), area_name(folder), int(price)])
    groups = {}
    for g, fish in FISH_GROUP.findall(read(os.path.join(root, "sql", "fishing_group.sql"))):
        if int(fish) in wanted:
            groups.setdefault(int(g), set()).add(int(fish))
    for zid, g in FISH_CATCH.findall(read(os.path.join(root, "sql", "fishing_catch.sql"))):
        for fish in groups.get(int(g), ()):
            add(out, fish, ["fish", zone_area.get(int(zid), "Zone %s" % zid)])
    znm = read(S("globals", "znm_data.lua"))
    costs = {int(t): [int(lo), int(hi)] for t, lo, hi in re.findall(
        r"\[(\d)\]\s*=\s*\{\s*minPrice\s*=\s*(\d+)\s*,\s*maxPrice\s*=\s*(\d+)", znm)}
    for n, tier, seal in re.findall(r"item\s*=\s*xi\.item\.(\w+)\s*,\s*tier\s*=\s*(\d+)\s*,\s*seal\s*=\s*(0|xi\.keyItem\.\w+|\{[^}]*\})", znm):
        if enum_ids.get(n) in wanted:
            seals = [k.replace("_", " ").lower() for k in re.findall(r"xi\.keyItem\.(\w+)", seal)]
            add(out, enum_ids[n], ["zeni", costs.get(int(tier)), seals])
    for f in sorted(glob.glob(S("items", "*.lua"))):
        src = read(f)
        own = slug_ids.get(os.path.basename(f)[:-4])
        for n in set(LOOT_ROW.findall(src)):
            if enum_ids.get(n) in wanted and own and own != enum_ids[n]:
                add(out, enum_ids[n], ["box", own])
    for rows in out.values():
        rows.sort(key=lambda s: KINDS.index(s[0]))
    return out
