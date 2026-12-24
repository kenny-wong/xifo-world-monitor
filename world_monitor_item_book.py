"""World monitor: what the item box of the Character page shows (point at an item in your bags): the item as the game
shows it, what it is used for and the crafts it goes into.

ItemBook reads item_book.json.gz (tools/make_item_book.py):
  {"uses": {item id: [use, ...]}, "areas": {area name: zone id}, "kinds": {item id: [type, auction house category]},
   "recipes": [[desynth, the eight craft levels, crystal, first ingredient, result, [ingredients]], ...],
   "guild": {item id: [[guild, rank, points], ...]}}
A use is as in nm_data.json (tools/nm_item_uses.py): ["pop", NM, zone, NPC] or ["quest" / "mission" / "battle" / "trade",
name, area, summary]. A part that is not in the file is empty.
"""
import gzip
import json
import struct

import world_monitor_guide as guide

RARE, EX = 0x8000, 0x4000                   # the item flags, the same in the game client and on a server
WEAPON, ARMOUR = 4, 5                       # the client record's kinds of gear
TYPE_ARMOUR, TYPE_WEAPON = 6, 7             # a server's item types (the page names them: atlas/public/js/items.js)
CRAFTS = ["Fishing"] + guide.CRAFTS         # by guild number
RANKS = ("Amateur", "Recruit", "Initiate", "Novice", "Apprentice", "Journeyman", "Craftsman", "Artisan", "Adept",
         "Veteran", "Expert")
EXAMPLES = 3                                # what a craft line names of the things it makes
QUEST_EXPANSION = {"Aht Urhgan": "TOAU", "Crystal War": "WOTG", "Abyssea": "ABYSSEA", "Adoulin": "SOA", "Coalitions": "SOA"}
MISSION_EXPANSION = (("Zilart", "ROTZ"), ("Promathia", "COP"), ("Aht U", "TOAU"), ("Wings of", "WOTG"),
                     ("A Crystalline", "ACP"), ("A Moogle", "AMK"), ("A Shantotto", "ASA"), ("Seekers", "SOA"),
                     ("Rhapsodies", "ROV"), ("The Voracious", "TVR"))


def client_facts(record):
    """What the client's record of an item says: Rare / Ex, how many stack, and for a weapon or armour its level, slots,
    races (bit n = race n), jobs (bit k = job k + 1, as a server keeps them) and weapon skill."""
    flags, = struct.unpack_from("<H", record, 0x04)
    stack, kind = struct.unpack_from("<HH", record, 0x08)
    out = {"rare": bool(flags & RARE), "ex": bool(flags & EX), "stack": max(1, stack)}
    if kind in (WEAPON, ARMOUR):
        level, slots, races = struct.unpack_from("<HHH", record, 0x10)
        jobs, = struct.unpack_from("<I", record, 0x18)
        out.update(t=TYPE_WEAPON if kind == WEAPON else TYPE_ARMOUR, lv=level, s=slots, races=races, j=jobs >> 1)
        if kind == WEAPON:
            out["w"] = record[0x26]
    return out


def craft_uses(item_id, recipes, guilds, name):
    """The crafts an item is for: [{"k": "synth", "name" (craft), "n" (recipes), "lv" [lowest, highest], "eg" [a few of
    what it makes], "more"}, {"k": "desynth", ...}, {"k": "crystal", "n"}, {"k": "guild", "name", "rank", "points"}].
    recipes: rows (desynth, the eight craft levels, crystal, first ingredient, result) that use the item as an ingredient
    or as the crystal; guilds: rows (guild, rank, points); name(item id) -> what an example is shown as."""
    groups, crystal = {"synth": {}, "desynth": {}}, 0
    for row in recipes:
        desynth, levels, crys, first, result = int(row[0]), [int(v or 0) for v in row[1:9]], int(row[9]), int(row[10]), int(row[11])
        if crys == item_id and not desynth:
            crystal += 1
            continue
        if desynth and first != item_id:
            continue
        craft = max(range(len(levels)), key=lambda k: levels[k])
        level = levels[craft]
        g = groups["desynth" if desynth else "synth"].setdefault(craft, {"n": 0, "lv": [level, level], "eg": {}})
        g["n"] += 1
        g["lv"] = [min(g["lv"][0], level), max(g["lv"][1], level)]
        g["eg"][result] = min(level, g["eg"].get(result, level))
    out = []
    for kind, of in groups.items():
        for craft, g in sorted(of.items(), key=lambda kv: (-kv[1]["n"], kv[0])):
            made = sorted(g["eg"], key=lambda i: (g["eg"][i], i))
            out.append({"k": kind, "name": guide.CRAFTS[craft], "n": g["n"], "lv": g["lv"],
                        "eg": [name(i) for i in made[:EXAMPLES]], "more": max(0, len(made) - EXAMPLES)})
    if crystal:
        out.append({"k": "crystal", "n": crystal})
    best = {}
    for guild, rank, points in guilds:              # a guild lists an item once per day pattern: its lowest rank, its best points
        low, most = best.get(int(guild), (99, 0))
        best[int(guild)] = (min(low, int(rank)), max(most, int(points)))
    for guild, (rank, points) in sorted(best.items()):
        if guild < len(CRAFTS):
            out.append({"k": "guild", "name": CRAFTS[guild], "points": points,
                        "rank": RANKS[rank] if rank < len(RANKS) else "rank %d" % rank})
    return out


class ItemBook:
    def __init__(self, path):
        self.path = path
        self.data = None
        self.by_item = None

    def _data(self):
        if self.data is None:
            try:
                with gzip.open(self.path, "rt", encoding="utf-8") as f:
                    self.data = json.load(f)
            except (OSError, ValueError, EOFError):
                self.data = {}
        return self.data

    def kind(self, item_id):
        """(item type, auction house category), 0 when unknown."""
        return tuple((self._data().get("kinds") or {}).get(str(item_id)) or (0, 0))

    def recipes(self, item_id):
        """The recipes that use an item, for craft_uses."""
        if self.by_item is None:
            found = {}
            for row in self._data().get("recipes") or []:
                for i in {row[9], *row[12]}:
                    found.setdefault(i, []).append(row)
            self.by_item = found
        return self.by_item.get(item_id) or []

    def guild(self, item_id):
        return (self._data().get("guild") or {}).get(str(item_id)) or []

    def uses(self, item_id, zone_open=None, expansion_on=None):
        """The uses of an item. zone_open(zone) and expansion_on("TOAU") leave out what a server does not have."""
        areas = self._data().get("areas") or {}

        def there(use):
            if use[0] == "quest":
                needs = QUEST_EXPANSION.get(use[2])
            elif use[0] == "mission":
                needs = next((exp for start, exp in MISSION_EXPANSION if use[2].startswith(start)), None)
            else:
                zone = use[2] if use[0] == "pop" else areas.get(use[2])
                return zone_open is None or zone is None or zone_open(zone)
            return expansion_on is None or needs is None or expansion_on(needs)
        return [u for u in (self._data().get("uses") or {}).get(str(item_id)) or [] if there(u)]


def item_box(item_id, facts, uses, crafts, texts, icon):
    """GET /api/item/box: one item for the box. facts: client_facts' keys, with the server's own values where there are
    any, t / c the item's type and auction house category; texts: ({"name", "desc"} in English, in Japanese), each None
    when that client text is missing."""
    en, ja = (t or {} for t in texts)
    out = {"id": item_id, "en": en.get("name") or ja.get("name") or "Item #%d" % item_id, "ja": ja.get("name") or "",
           "desc": (en.get("desc") or "").strip(), "desc_ja": (ja.get("desc") or "").strip(), "icon": bool(icon), "uses": uses, "crafts": crafts}
    out.update({k: facts[k] for k in ("rare", "ex", "stack", "t", "c", "w", "lv", "s", "races", "j") if facts.get(k)})
    return out
