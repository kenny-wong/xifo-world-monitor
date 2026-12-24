"""Makes item_book.json.gz: what every item is used for (nm_item_uses.py, for all items and not only the ones an NM
drops), for the item box of the Character page (world_monitor_item_book.py).

    python tools/make_item_book.py [server folder] [out file]

Run it after nm_data.json was made: the NMs an NPC or ??? calls come from there. "--all" adds what a program with no
game database needs too: every item's type, the recipes and the guild points.
"""
import gzip
import json
import os
import re
import sys

import yaml

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
sys.path.insert(0, ROOT_DIR)
sys.path.insert(1, os.path.join(ROOT_DIR, "tools"))
import nm_item_uses as uses_mod  # noqa: E402

NM_DATA = os.path.join(ROOT_DIR, "world_monitor", "nm_data.json")
# (as in make_nm_data.py: the script folder names drop apostrophes)
POSSESSIVE = {"Balgas": "Balga's", "Behemoths": "Behemoth's", "Carpenters": "Carpenters'", "Crawlers": "Crawlers'",
              "Dragons": "Dragon's", "Ghoyus": "Ghoyu's", "Ifrits": "Ifrit's", "Ranperres": "Ranperre's",
              "Delkfutts": "Delkfutt's", "Ordelles": "Ordelle's", "Sealions": "Sealion's"}
POP_ITEMS = 4       # nm_data.json lists at most this many items of a ???
LEVELS = 8          # the craft levels of a recipe: Wood, Smith, Gold, Cloth, Leather, Bone, Alchemy, Cook


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def item_uses_kept(uses):
    """Without what is no use of an item: the Trader in the GMs' own area takes anything."""
    return [u for u in uses if u[0] != "trade" or u[2] != "GM Home"]


def rows(server, table):
    """The value rows of a table's INSERT lines, strings unquoted."""
    head = re.compile(r"^INSERT INTO `%s` VALUES \((.*?)\);" % table, re.M)
    value = re.compile(r"'((?:[^'\\]|\\.|'')*)'|([^,]+)")
    for m in head.finditer(read(os.path.join(server, "sql", table + ".sql"))):
        yield [a if a or not b else b.strip() for a, b in value.findall(m.group(1))]


def area_name(script):
    words = re.sub(r"([a-z])([A-Z])", r"\1'\2", script.replace("_", " ")).split(" ")
    return " ".join(POSSESSIVE.get(w, w) for w in words)


def item_uses(server, nm_data, item_ids):
    """{item id: [use]} and {area name: zone id}."""
    enum = yaml.safe_load(read(os.path.join(server, "data", "enums", "zone.yaml")))["values"]
    folder = {int(r[0]): r[3] for r in rows(server, "zone_settings")}
    ids = {slug: row[0] for slug, row in nm_data["items"].items()}
    pops = {}
    for nm in nm_data["nms"]:
        for p in (nm.get("time") or {}).get("pops") or []:
            own = frozenset(ids[s] for s in p.get("items") or [] if s in ids)
            pops.setdefault((folder.get(nm["zone"]), p.get("npc")), []).append(
                (nm["name"], nm["zone"], own if 0 < len(own) < POP_ITEMS else None))
    items = uses_mod.enum_ids(read(os.path.join(server, "scripts", "enum", "item.lua")))
    found = uses_mod.scan(server, items, area_name, pops, known_ids=item_ids, read=read,
                          quests=uses_mod.quest_table(read(os.path.join(server, "scripts", "globals", "quests.lua"))))
    slug_of = {int(r[0]): r[2] for r in rows(server, "item_basic")}
    for uses in found.values():
        for u in uses:
            if isinstance(u[-1], dict):
                for k in ("w", "r"):
                    if k in u[-1]:
                        u[-1][k] = [[i, slug_of.get(i, "")] for i in u[-1][k]]
    found = {i: kept for i, kept in ((i, item_uses_kept(uses)) for i, uses in found.items()) if kept}
    return found, {area_name(name): zone for zone, name in folder.items()} | {area_name(k): z for k, z in enum.items()}


def item_kinds(server):
    """{item id: [type, auction house category]} (item_basic.sql writes both as @NAMES set at its top)."""
    var = {k: int(v) for k, v in re.findall(r"^SET @(\w+)\s*=\s*(\d+);", read(os.path.join(server, "sql", "item_basic.sql")), re.M)}
    number = lambda v: var.get(v.strip()[1:], 0) if v.strip().startswith("@") else int(v)
    return {int(r[0]): [number(r[5]), number(r[8])] for r in rows(server, "item_basic")}


def recipes(server):
    """[[desynth, the eight levels, crystal, first ingredient, result, [ingredients]]]"""
    text = read(os.path.join(server, "sql", "synth_recipes.sql"))
    columns = re.findall(r"^\s*`(\w+)`", text.split("CREATE TABLE `synth_recipes`", 1)[1].split("PRIMARY KEY", 1)[0], re.M)
    at = {c: i for i, c in enumerate(columns)}
    wood = at["Wood"]
    out = []
    for r in rows(server, "synth_recipes"):
        parts = [int(r[at["Ingredient%d" % n]]) for n in range(1, 9)]
        out.append([int(r[at["Desynth"]]), *map(int, r[wood:wood + LEVELS]), int(r[at["Crystal"]]), parts[0],
                    int(r[at["Result"]]), sorted({p for p in parts if p})])
    return out


def guild_points(server):
    out = {}
    for guild, item, rank, points, *_ in rows(server, "guild_item_points"):
        out.setdefault(int(item), []).append([int(guild), int(rank), int(points)])
    return out


def make(server, nm_data, everything=False):
    kinds = item_kinds(server)
    uses, areas = item_uses(server, nm_data, set(kinds))
    named = {u[2] for of in uses.values() for u in of if u[0] in ("battle", "trade")}
    book = {"uses": uses, "areas": {k: v for k, v in areas.items() if k in named}}
    if everything:
        book.update(kinds=kinds, recipes=recipes(server), guild=guild_points(server))
    return book


def write(path, book):
    text = json.dumps(book, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    with open(path, "wb") as f:
        f.write(gzip.compress(text, mtime=0))       # (mtime 0: the same input makes the same bytes)
    print("%s: %d items used for something, %d KB" % (path, len(book["uses"]), os.path.getsize(path) // 1024))


if __name__ == "__main__":
    import world_monitor_paths as paths
    args = [a for a in sys.argv[1:] if a != "--all"]
    folder = args[0] if args else (paths.server_dir() or ".")
    target = args[1] if len(args) > 1 else os.path.join(ROOT_DIR, "world_monitor", "item_book.json.gz")
    write(target, make(folder, json.loads(read(NM_DATA)), "--all" in sys.argv))
