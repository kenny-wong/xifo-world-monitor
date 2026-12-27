"""Makes spell_book.json.gz: every spell, Phantom Roll and automaton part, and where each comes from, for the Magic page
of My stats (world_monitor_spells.py).

    python tools/make_spell_book.py <server folder> [out file]

It reads a game server's checkout (data/*.yaml with the module patches, scripts, sql) and this program's own World map
data (atlas/public/game: the shops of people/<zone>.json, the monster drops of drops.json and the monsters of
mobs.json), so the map and this page never disagree. Run it again after those are made again. Needs PyYAML.

  {"spells": {id: {"n": name, "g": category, "jobs": {job: level}, "x": expansion, "w": [way, ...]}},
   "rolls": {ability id: {"n", "lv", "x", "item", "w"}},
   "puppet": {item id: {"n", "slot": 1 head | 2 frame | 3 attachment, "w"}}}

A way:
  ["shop", zone, NPC, gil, expansion, condition]     ["drop", zone, monster, percent]
  ["quest" | "mission", name, expansion]             ["battle", name, zone]
  ["npc", zone, NPC]                                 ["craft", craft, level]
  ["chest", zone]                                    ["trade", list name]
  ["blue", zone, monster, lowest, highest, notorious 0 | 1]
  ["reservoir", zone]                                ["cipher", item id]
"""
import gzip
import json
import os
import re
import sys

import yaml

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project

YAML = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
CRAFTS = ["Woodworking", "Smithing", "Goldsmithing", "Clothcraft", "Leathercraft", "Bonecraft", "Alchemy", "Cooking"]
NATIONS = ("San d'Oria", "Bastok", "Windurst")
REGIONS = ("Ronfaure", "Zulkheim", "Norvallen", "Gustaberg", "Derfland", "Sarutabaruta", "Kolshushu", "Aragoneu",
           "Fauregandi", "Valdeaunia", "Qufim", "Li'Telor", "Kuzotz", "Vollbow", "Elshimo Lowlands", "Elshimo Uplands",
           "Tu'Lia", "Movalpolos", "Tavnazian Archipelago")
# shops that sell only under a condition of their own
SHOP_NOTES = {"curio": "Curio vendor", "troupe": "travelling troupe, in the first nation's town", "outpost": "outpost shop"}
SKIP_TYPES = {"unused", "battlefield", "event", "called"}
F_NM = 4                        # mobs.json: a notorious monster
MOST = {"shop": 6, "drop": 8, "blue": 10, "quest": 4, "mission": 3, "battle": 6, "npc": 4, "chest": 6, "craft": 2}

# the quest / mission folders of the scripts, and the expansion each needs
FOLDER_TAGS = {"ahtUrhgan": "toau", "toau": "toau", "crystalWar": "wotg", "wotg": "wotg", "abyssea": "abyssea",
               "adoulin": "soa", "soa": "soa", "rotz": "rotz", "cop": "cop", "acp": "acp", "amk": "amk", "asa": "asa",
               "rov": "rov", "tvr": "tvr"}
# scripts/globals files that hand out items, and what the page calls each
TRADES = {"conquest": "conquest point guards", "besieged": "Imperial Standing traders", "campaign": "Allied Notes traders",
          "sparkshop": "the Sparks of Eminence exchange", "roe_records": "a Records of Eminence reward",
          "unity": "Unity accolades", "assault/data": "Assault appraisals", "appraisal": "appraised items",
          "artisan": "Artisan Moogles", "abyssea": "Abyssea cruor traders", "abyssea/sturdypyxis/item": "Abyssea Sturdy Pyxis chests"}
# a script line that hands an item out (and not one that only looks for it)
GIVES = re.compile(r"giveItem|addItem|addTreasure|\bitemId\s*=|\bitem\s*=|reward|^\s*\{\s*(?:\d+\s*,\s*)?xi\.item\."
                   r"|\[\s*xi\.item\.\w+\s*\]\s*=")
ASKS = re.compile(r"tradeHas|hasItem|getItemCount|confirmTrade|delItem|findItem")
# a line of a shopkeeper's stock: the World map's shop lists tell those, after the server's modules have changed them
STOCK = re.compile(r"^\s*\{\s*xi\.item\.[A-Z0-9_]+\s*,\s*\d+")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def load_json(*parts):
    text = read(os.path.join(*parts))
    return json.loads(text) if text else {}


def rows(server, table):
    """The value rows of a table's INSERT lines, strings unquoted."""
    head = re.compile(r"^INSERT INTO `%s` VALUES \((.*?)\);" % table, re.M)
    value = re.compile(r"'((?:[^'\\]|\\.|'')*)'|([^,]+)")
    for m in head.finditer(read(os.path.join(server, "sql", table + ".sql"))):
        yield [a if a or not b else b.strip() for a, b in value.findall(m.group(1))]


def data_roots(server):
    """The data folders of the loaded modules (modules/init.txt), in order; a server's own additions are left out."""
    out = []
    for line in read(os.path.join(server, "modules", "init.txt")).splitlines():
        line = line.strip().rstrip("/")
        if not line or line.startswith("#") or line.split("/")[0] == "custom":
            continue
        root = os.path.join(server, "modules", *line.split("/"))
        if "data" in line.split("/") and os.path.isdir(root):
            out.append(root)
    return out


def merge(target, patch):
    """A module's patch over the server's data (RFC 7396: null takes a key away)."""
    if not isinstance(patch, dict):
        return patch
    out = dict(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge(out.get(key), value)
    return out


class Server:
    def __init__(self, path):
        self.path = path
        self.roots = data_roots(path)

    def data(self, *rel):
        text = read(os.path.join(self.path, "data", *rel))
        doc = (yaml.load(text, Loader=YAML) if text else None) or {}
        for root in self.roots:
            patch = read(os.path.join(root, *rel))
            if patch:
                doc = merge(doc, yaml.load(patch, Loader=YAML) or {})
        return doc

    def zone_ids(self):
        """{area name with only letters and digits, in capitals: zone id}."""
        return {plain(r[3]): int(r[0]) for r in rows(self.path, "zone_settings")}


def plain(name):
    return re.sub(r"[^A-Za-z0-9]", "", str(name)).upper()


def title(name):
    """A script file's name as words: "BLU_LB_The_Beast_Within" -> "The Beast Within"."""
    name = re.sub(r"^(?:[A-Z]{2,4}\d{0,2}(?:_\d+)?_)(?=[A-Z])", "", name)
    return name.replace("_", " ").strip()


def items(server, parts=()):
    """({item key: id}, {id: key}, {cipher id: spell id}, {part id: [item id]}) of item_basic.sql. A cipher and an
    automaton part's item keep what they teach in their sub id."""
    by_key, names, ciphers, part_items = {}, {}, {}, {}
    for r in rows(server, "item_basic"):
        iid, sub, key = int(r[0]), int(r[1]), r[2]
        by_key.setdefault(key, iid)
        names[iid] = key
        if key.startswith("cipher_") and sub & 0x0FFF:
            ciphers[iid] = sub & 0x0FFF
        if sub in parts and iid not in parts:
            part_items.setdefault(sub, []).append(iid)
    return by_key, names, ciphers, part_items


def enum_items(server):
    """{xi.item name: id} of scripts/enum/item.lua."""
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"^\s*([A-Z0-9_]+)\s*=\s*(\d+)\s*,", read(os.path.join(server, "scripts", "enum", "item.lua")), re.M)}


def teachers(server, by_key, spell_ids, roll_ids):
    """What an item teaches when used: ({spell id: [item id]}, {ability id: [item id]})."""
    spells, rolls = {}, {}
    folder = os.path.join(server, "scripts", "items")
    for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        iid = by_key.get(file[:-4])
        if not file.endswith(".lua") or iid is None:
            continue
        text = read(os.path.join(folder, file))
        for name in set(re.findall(r"addSpell\(xi\.magic\.spell\.([A-Z0-9_]+)", text)):
            if name in spell_ids:
                spells.setdefault(spell_ids[name], []).append(iid)
        for name in set(re.findall(r"addLearnedAbility\(xi\.jobAbility\.([A-Z0-9_]+)", text)):
            if name in roll_ids:
                rolls.setdefault(roll_ids[name], []).append(iid)
    return spells, rolls


def shop_ways(root, listed=None):
    """{item id: [way]} from the World map's townspeople (atlas/public/game/people/<zone>.json). listed: a set that
    gets (zone, name) of every shopkeeper the map knows the stock of."""
    out = {}
    folder = os.path.join(root, "atlas", "public", "game", "people")
    for file in sorted(os.listdir(folder), key=lambda f: int(f[:-5]) if f[:-5].isdigit() else 0) if os.path.isdir(folder) else ():
        if not file[:-5].isdigit():
            continue
        zone = int(file[:-5])
        for p in load_json(folder, file).get("p") or []:
            if listed is not None and p.get("s"):
                listed.add((zone, p.get("n")))
            for row in p.get("s") or []:
                notes = [SHOP_NOTES.get(p.get("r"), "")]
                if p.get("g"):
                    notes.append("while %s holds %s" % (NATIONS[p["g"][1]], REGIONS[p["g"][0]]))
                rank = row[2] if len(row) > 2 else 0
                if rank:
                    notes.append("nation in 1st place" if rank == 1 else "nation in 1st or 2nd place" if rank == 2 else
                                 "not always")
                out.setdefault(row[0], []).append(["shop", zone, p.get("n") or "Conquest guards", row[1] or 0, p.get("x") or "",
                                                   ", ".join(n for n in notes if n)])
    return out


def module_shops(server, zone_ids, item_enum, wanted_items, listed):
    """{item id: [way]} of the shops that only the server's modules give a townsperson (the World map lists those it
    finds a shop on already)."""
    out = {}
    modules = os.path.join(server, "modules")
    for line in read(os.path.join(modules, "init.txt")).splitlines():
        line = line.strip()
        if line.startswith(("#", "custom")) or "/lua" not in line:     # (the server's own era rules)
            continue
        path = os.path.join(modules, line)
        files = [os.path.join(d, f) for d, _, names in os.walk(path) for f in names] if os.path.isdir(path) else [path]
        for file in sorted(f for f in files if f.endswith(".lua")):
            text = read(file)
            for m in re.finditer(r"addOverride(?:ByEra)?\('xi\.zones\.(\w+)\.npcs\.([^.']+)\.onTrigger'", text):
                end = text.find("addOverride", m.end())
                block = text[m.end():end if end > 0 else len(text)]
                zone, npc = zone_ids.get(plain(m.group(1))), m.group(2).replace("_", " ")
                if zone is None or (zone, npc) in listed or "xi.shop." not in block:
                    continue
                for item, price in re.findall(r"^\s*\{\s*xi\.item\.([A-Z0-9_]+)\s*,\s*(\d+)", block, re.M):
                    iid = item_enum.get(item)
                    way = ["shop", zone, npc, int(price), "", ""]
                    if iid in wanted_items and way not in out.setdefault(iid, []):
                        out[iid].append(way)
    return out


def drop_ways(root):
    """{item id: [way]} from the World map's drop list, the best chances first."""
    atlas = load_json(root, "atlas", "public", "game", "drops.json")
    out = {}
    for slug, found in (atlas.get("drops") or {}).items():
        meta = (atlas.get("items") or {}).get(slug) or []
        item = (meta[2] or {}).get("id") if len(meta) > 2 else None
        if item:
            out[item] = [["drop", zone, name, round(rate / 10.0, 1)]
                         for zone, name, rate in sorted(found, key=lambda r: (-(r[2] or 0), r[0], r[1]))]
    return out


def craft_ways(server):
    out = {}
    text = read(os.path.join(server, "sql", "synth_recipes.sql"))
    if not text:
        return out
    columns = re.findall(r"^\s*`(\w+)`", text.split("CREATE TABLE `synth_recipes`", 1)[1].split("PRIMARY KEY", 1)[0], re.M)
    at = {c: i for i, c in enumerate(columns)}
    skills = ("Wood", "Smith", "Gold", "Cloth", "Leather", "Bone", "Alchemy", "Cook")
    for r in rows(server, "synth_recipes"):
        if int(r[at["Desynth"]]):
            continue
        levels = [int(r[at[c]]) for c in skills]
        main = max(range(len(levels)), key=lambda i: levels[i])
        way = ["craft", CRAFTS[main], levels[main]]
        for item in {int(r[at["Result"]]), int(r[at["ResultHQ1"]])}:
            if way not in out.setdefault(item, []):
                out[item].append(way)
    return out


def script_ways(server, zone_ids, item_enum, wanted_items, spell_ids, listed=frozenset()):
    """What the scripts hand out: ({item id: [way]}, {spell id: [way]}, {automaton part id: [way]})."""
    by_item, by_spell, by_part = {}, {}, {}

    def add(table, key, way):
        if way not in table.setdefault(key, []):
            table[key].append(way)

    top = os.path.join(server, "scripts")
    for area in ("quests", "missions", "battlefields", "zones", "globals"):
        for folder, _, files in sorted(os.walk(os.path.join(top, area))):
            for file in sorted(files):
                if not file.endswith(".lua"):
                    continue
                text = read(os.path.join(folder, file))
                if "addSpell(" not in text and "xi.item." not in text:       # (a part given outright names its item)
                    continue
                rel = os.path.relpath(os.path.join(folder, file), os.path.join(top, area)).replace("\\", "/")[:-4]
                parts, name = rel.split("/"), file[:-4]
                way = None
                if area in ("quests", "missions"):
                    way = [area[:-1], title(name), FOLDER_TAGS.get(parts[0], "")]
                elif area == "battlefields" and plain(parts[0]) in zone_ids:
                    way = ["battle", title(name).capitalize(), zone_ids[plain(parts[0])]]
                elif area == "zones" and plain(parts[0]) in zone_ids and len(parts) > 2 and parts[1] == "npcs":
                    npc = name.replace("_", " ")
                    way = ["chest", zone_ids[plain(parts[0])]] if npc.startswith("Treasure ") else \
                          ["npc", zone_ids[plain(parts[0])], "a ???" if npc.startswith("qm") else npc]
                    if npc == "Treasure Coffer Tenshodo":        # opened with a key of the add-on stories
                        way.append("acp")
                elif area == "globals" and rel in TRADES:
                    way = ["trade", TRADES[rel]]
                if way is None:
                    continue
                for spell in set(re.findall(r"addSpell\(\s*xi\.magic\.spell\.([A-Z0-9_]+)", text)):
                    if spell in spell_ids:
                        add(by_spell, spell_ids[spell], way)
                for part in set(re.findall(r"unlockAttachment\(\s*xi\.item\.([A-Z0-9_]+)", text)):
                    if part in item_enum:
                        add(by_part, item_enum[part], way)
                for line in text.splitlines():
                    if "xi.item." not in line or ASKS.search(line) or not GIVES.search(line) or line.lstrip().startswith("--"):
                        continue
                    if way[0] == "npc" and (way[1], way[2]) in listed and STOCK.search(line):
                        continue
                    for item in re.findall(r"xi\.item\.([A-Z0-9_]+)", line):
                        if item_enum.get(item) in wanted_items:
                            add(by_item, item_enum[item], way)
    return by_item, by_spell, by_part


def chest_ways(server, zone_ids, item_enum, wanted_items):
    """{item id: [["chest", zone]]} from scripts/globals/treasure.lua's areas."""
    out, zone = {}, None
    for line in read(os.path.join(server, "scripts", "globals", "treasure.lua")).splitlines():
        head = re.search(r"\[\s*xi\.zone\.([A-Z0-9_]+)\s*\]", line)
        if head:
            zone = zone_ids.get(plain(head.group(1)))
        for item in re.findall(r"xi\.item\.([A-Z0-9_]+)", line.split("--")[0]):
            iid = item_enum.get(item)
            if zone is not None and iid in wanted_items and ["chest", zone] not in out.get(iid, []):
                out.setdefault(iid, []).append(["chest", zone])
    return out


def reservoir_ways(server, zone_ids, spell_ids):
    out = {}
    folder = os.path.join(server, "scripts", "zones")
    for zone in sorted(os.listdir(folder)):
        for name in re.findall(r"onTrigger\(player, npc, xi\.magic\.spell\.(GEO_[A-Z0-9_]+)\)",
                               read(os.path.join(folder, zone, "npcs", "Geomantic_Reservoir.lua"))):
            if name in spell_ids and plain(zone) in zone_ids:
                out.setdefault(spell_ids[name], []).append(["reservoir", zone_ids[plain(zone)]])
    return out


def blue_ways(srv, root, wanted):
    """{spell id: [["blue", zone, monster, lowest, highest, notorious]]}: the monsters that use the move a blue spell is
    learnt from, the lowest first. wanted: the blue spell ids."""
    moves = {}
    for r in rows(srv.path, "blue_spell_list"):
        if int(r[0]) in wanted:
            moves.setdefault(int(r[0]), set()).add(int(r[1]))
    skill_of = {key: s.get("id") for key, s in (srv.data("mob_skills.yaml").get("mob_skills") or {}).items()
                if isinstance(s, dict)}
    lists = {name: {skill_of.get(k) for k in (l or {}).get("skills") or []}
             for name, l in (srv.data("mob_skill_lists.yaml").get("mob_skill_lists") or {}).items()}
    for name in list(lists):        # a monster also has the moves of its other forms: a uragnite's in its shell
        base = re.sub(r"_(shell|curl|roll|sleep|stand|flying|hidden)$", "", name)
        if base != name and base in lists:
            lists[base] = lists[base] | lists[name]
    library = load_json(root, "atlas", "public", "game", "mobs.json").get("zones") or {}
    zones_dir = os.path.join(srv.path, "data", "zones")
    zone_ids = srv.zone_ids()
    uses = {}                                                    # zone -> {species: set of move ids}
    for folder in sorted(os.listdir(zones_dir)):
        zone = zone_ids.get(plain(folder))
        if zone is None or str(zone) not in library:
            continue
        doc = srv.data("zones", folder, "mobs.yaml")
        templates = doc.get("templates") or {}
        for spawn in (doc.get("spawns") or {}).values():
            tpl = templates.get((spawn or {}).get("template"))
            if not isinstance(tpl, dict) or set(tpl.get("type") or []) & SKIP_TYPES:
                continue
            found = lists.get(spawn.get("skill_list") or tpl.get("skill_list"))
            if found:
                uses.setdefault(zone, {}).setdefault(tpl.get("species") or "unclassified", set()).update(found)
    out = {}
    for spell, ids in moves.items():
        spots = {}
        for zone, species in uses.items():
            for m in library[str(zone)].get("m") or []:
                if species.get(m[3], set()) & ids and m[2] and m[2] < 100:
                    old = spots.get((zone, m[0]))
                    spots[(zone, m[0])] = ["blue", zone, m[0], min(m[1], old[3] if old else m[1]),
                                           max(m[2], old[4] if old else m[2]), 1 if m[4] & F_NM else 0]
        out[spell] = sorted(spots.values(), key=lambda w: (w[5], w[3], w[4], w[1], w[2]))
    return out


def category(spell):
    group, family = spell.get("group"), spell.get("family")
    if group == "summoning":
        return "spirit" if family == "spirit" else "avatar"
    return {"white": "white", "black": "black", "song": "song", "ninjutsu": "ninja", "blue": "blue",
            "geomancy": "geo", "trust": "trust"}.get(group, "black")


def capped(ways):
    """At most MOST of each kind, one of each; a map shop of the same NPC is not told twice."""
    out, count, sellers = [], {}, {(w[1], plain(w[2])) for w in ways if w[0] == "shop"}
    for way in ways:
        if way[0] == "npc" and (way[1], plain(way[2])) in sellers:
            continue
        if way in out or count.get(way[0], 0) >= MOST.get(way[0], 4):
            continue
        count[way[0]] = count.get(way[0], 0) + 1
        out.append(way)
    return out


def make(server, root=ROOT_DIR):
    srv = Server(server)
    spells = srv.data("spells.yaml").get("spells") or {}
    spell_ids = {name.upper().replace("-", "_"): s["id"] for name, s in spells.items() if s.get("id")}
    abilities = (srv.data("abilities.yaml").get("abilities") or {}).get("cor") or {}
    rolls = {name: a for name, a in abilities.items() if name.endswith("_roll") and "learned" in (a.get("add_type") or [])}
    roll_ids = {name.upper(): a["id"] for name, a in rolls.items()}
    parts = {int(r[0]): (r[1], int(r[2])) for r in rows(server, "item_puppet")}
    by_key, item_names, ciphers, part_items = items(server, parts)
    spell_items, roll_items = teachers(server, by_key, spell_ids, roll_ids)
    for iid, spell in ciphers.items():
        spell_items.setdefault(spell, []).append(iid)
    wanted = {i for found in [*spell_items.values(), *roll_items.values(), *part_items.values()] for i in found} | set(parts)
    zone_ids, item_enum = srv.zone_ids(), enum_items(server)
    listed = set()
    shops, drops, crafts = shop_ways(root, listed), drop_ways(root), craft_ways(server)
    handed, spells_handed, parts_handed = script_ways(server, zone_ids, item_enum, wanted, spell_ids, listed)
    chests = chest_ways(server, zone_ids, item_enum, wanted)
    for iid, found in module_shops(server, zone_ids, item_enum, wanted, listed).items():
        shops.setdefault(iid, []).extend(found)
    reservoirs = reservoir_ways(server, zone_ids, spell_ids)
    blue = blue_ways(srv, root, {s["id"] for s in spells.values() if s.get("group") == "blue"})

    def item_ways(iid):
        out = shops.get(iid, []) + handed.get(iid, []) + chests.get(iid, []) + drops.get(iid, []) + crafts.get(iid, [])
        if iid in ciphers:
            return [["cipher", iid]] + out
        return out

    out = {"spells": {}, "rolls": {}, "puppet": {}}
    for name, s in spells.items():
        sid = s.get("id")
        jobs = {j.upper(): lv for j, lv in (s.get("jobs") or {}).items()}
        ways = blue.get(sid, []) + reservoirs.get(sid, []) + spells_handed.get(sid, [])
        taught = sorted(spell_items.get(sid, []), key=lambda i: (item_names.get(i, "").endswith("_ex"), i))
        for iid in sorted(taught):
            ways += item_ways(iid)
        out["spells"][str(sid)] = {"n": name, "g": category(s), "jobs": jobs, "x": s.get("content") or "", "w": capped(ways),
                                   "i": taught[0] if taught else 0}       # the item whose icon the page shows
    for name, a in rolls.items():
        dice = sorted(roll_items.get(a["id"], []))
        ways = [w for iid in dice for w in item_ways(iid)]
        out["rolls"][str(a["id"])] = {"n": name, "lv": a.get("level") or 0, "x": a.get("content") or "",
                                      "item": dice[0] if dice else 0, "w": capped(ways)}
    for iid, (name, slot) in sorted(parts.items()):
        ways = list(parts_handed.get(iid, []))
        for item in [iid, *part_items.get(iid, [])]:
            ways += item_ways(item)
        out["puppet"][str(iid)] = {"n": name, "slot": slot, "w": capped(ways)}
    return out


def default_out(root=ROOT_DIR):
    """Beside item_book.json.gz, wherever this program keeps it."""
    for folder in ("data", "world_monitor"):
        if os.path.isfile(os.path.join(root, folder, "item_book.json.gz")):
            return os.path.join(root, folder, "spell_book.json.gz")
    return os.path.join(root, "world_monitor", "spell_book.json.gz")


def write(book, path):
    text = json.dumps(book, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    with open(path, "wb") as f:
        f.write(gzip.compress(text, mtime=0))       # (the same input makes the same bytes)


def main(argv):
    if not argv or not os.path.isfile(os.path.join(argv[0], "modules", "init.txt")):
        sys.exit(__doc__)
    book = make(os.path.abspath(argv[0]))
    out = argv[1] if len(argv) > 1 else default_out()
    write(book, out)
    for key, found in book.items():
        print("%s: %d, %d with a way to get them" % (key, len(found), sum(1 for e in found.values() if e["w"])))
    print("%s: %d KB" % (os.path.basename(out), os.path.getsize(out) // 1024))


if __name__ == "__main__":
    main(sys.argv[1:])
