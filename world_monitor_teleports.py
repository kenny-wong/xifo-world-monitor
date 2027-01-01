"""(2.100.0) The Teleports page of My stats: every teleport point of this server by region, and which ones one of your
characters has unlocked. DOM-free; tested by tests/test_world_monitor_character.py. It only reads.

The points come from the server's scripts (world_monitor_travel.Travel.static, plus maws.lua and waypoint.lua), what a
character has from the database: char_unlocks (home points, survival guides, outposts, Runic Portals, Cavernous Maws,
waypoints) and, for the crags, the gate crystals among its key items. Points in areas of expansions that are off are
left out unless you have them. The same points name their marks on the World map (marks()).
"""
import json
import os
import re
import time

import world_monitor_paths as paths
from world_monitor_guide import KEY_ITEM_BITS, KEY_TABLE_BYTES
import world_monitor_travel as travel_info

TTL_S = 10
KINDS = ("home", "guide", "outpost", "crag", "runic", "maw", "waypoint")
MARK_NEAR = 20 ** 2         # a point's mark on the World map stands within this many yalms (squared)
parse_waypoints, has_bit = travel_info.parse_waypoints, travel_info.has_bit
ATLAS = os.path.join(paths.HERE, "atlas", "public")

# The regions in the order the page lists them, under the lands they belong to (names as the World map's)
LANDS = (
    ("San d'Oria", ("San d'Oria", "Ronfaure", "Zulkheim", "Norvallen")),
    ("Bastok", ("Bastok", "Gustaberg", "Movalpolos", "Kuzotz", "Vollbow")),
    ("Windurst", ("Windurst", "Sarutabaruta", "Kolshushu", "Aragoneu", "Li'Telor", "Elshimo Lowlands",
                  "Elshimo Uplands")),
    ("Jeuno", ("Jeuno", "Derfland", "Qufim", "Fauregandi", "Valdeaunia", "Tu'Lia")),
    ("Tavnazia and beyond", ("Tavnazian Archipelago", "Lumoria")),
    ("Aht Urhgan", ("West Aht Urhgan", "Mamool Ja Savagelands", "Halvung Territory", "Arrapago Islands",
                     "Ruins of Alzadaal")),
    ("The past", ("The Ronfaure Front", "The Norvallen Front", "The Gustaberg Front", "The Derfland Front",
                  "The Sarutabaruta Front", "The Aragoneu Front", "The Fauregandi Front", "The Valdeaunia Front")),
    ("Adoulin", ("The Adoulin Islands", "East Ulbuka Territory")),
)
# where the World map's name for a region is not the client's, which has the Japanese one
CLIENT_NAMES = {"Qufim": "Qufim Island", "Halvung Territory": "Halvung", "Arrapago Islands": "Arrapago"}

# crag -> its gate crystal (data/enums/key_item.yaml) and the name of its teleport
CRYSTALS = dict([(where, (crystal, "Teleport-%s" % label)) for where, _, _, _, crystal, label in travel_info.CRAGS],
                JUGNER=(963, "Recall-Jugner"), PASHH=(964, "Recall-Pashh"), MERIPH=(965, "Recall-Meriph"))
NATIONS = {0: "San d'Oria", 1: "Bastok", 2: "Windurst", 3: "the beastmen"}


def parse_maws(text, zones):
    """scripts/globals/maws.lua -> [{zone, bit, to: (zone, x, z)}]: the maws between today and the past."""
    out = []
    for m in re.finditer(r"\[xi\.zone\.(\w+)\]\s*=\s*\{\s*bit\s*=\s*(\d+)[^\n]*?dest\s*=\s*\{\s*(-?[\d.]+)\s*,\s*-?[\d.]+"
                         r"\s*,\s*(-?[\d.]+)\s*,\s*-?\d+\s*,\s*(\d+)", text):
        if m.group(1) in zones:
            out.append({"zone": zones[m.group(1)], "bit": int(m.group(2)),
                        "to": (int(m.group(5)), float(m.group(3)), float(m.group(4)))})
    return out


def _json(*parts):
    try:
        with open(os.path.join(ATLAS, *parts), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def build_points(static, maws, waypoints, keys):
    """Every point: {"kind", "zone", "name", "bit" (or "ki"), "marks": [(zone, nth)], "region" and "level" (outposts), "past" (a
    maw's other end), "at": (x, z) where it puts you}.
    static: Travel.static(); keys: the World map's marks (mobs.json "keys")."""
    placed = {}                                             # (kind, zone) -> [(name, x, z)] in the map's order
    for k in keys:
        if k[0] == "tp":
            placed.setdefault((k[2], k[1]), []).append((k[3], k[4], k[5]))

    def mark(kind, zone, x, z, name=None):
        there = placed.get((kind, zone)) or []
        same = [i for i, m in enumerate(there) if name and m[0] == name]
        if len(same) == 1:
            return [(zone, same[0])]
        near = sorted(((mx - x) ** 2 + (mz - z) ** 2, i) for i, (_, mx, mz) in enumerate(there))
        return [(zone, near[0][1])] if near and near[0][0] <= MARK_NEAR else []

    points = []

    def add(kind, zone, name, marks, **how):
        points.append(dict(how, kind=kind, zone=zone, name=name, marks=marks))

    for bit, p in sorted(static["home"].items()):
        add("home", p["zone"], p["name"], mark("home", p["zone"], p["x"], p["z"], p["name"]), bit=bit,
            at=(p["x"], p["z"]))
    for g in static["guide"]:
        add("guide", g["zone"], "Survival Guide", mark("guide", g["zone"], g["x"], g["z"], "Survival Guide"),
            bit=(g["group"] - 1) * 32 + g["index"] - 1, at=(g["x"], g["z"]))
    for region, op in sorted(static["outposts"].items()):
        add("outpost", op["zone"], "Outpost", [], bit=region + 5, region=region, level=op["level"],
            at=(op["x"], op["z"]))
    for where, (crystal, name) in CRYSTALS.items():
        if where in static["dest"]:
            zone, x, z = static["dest"][where]
            add("crag", zone, name, mark("crag", zone, x, z, name), ki=crystal, at=(x, z))
    for where, bit, label in travel_info.RUNIC:
        if where in static["dest"]:
            zone, x, z = static["dest"][where]
            add("runic", zone, label, [], bit=bit, at=(x, z))
    # a maw has two ends and one bit: listed once, at its end in the present (the first the server names), marked at both
    ends = {}
    for m in maws:
        ends.setdefault(m["bit"], []).append(m)
    for bit, pair in sorted(ends.items()):
        marks = [spot for m in pair for spot in mark("maw", *m["to"])]
        add("maw", pair[0]["zone"], "Cavernous Maw", marks, bit=bit, past=pair[0]["to"][0])
    for w in waypoints:
        add("waypoint", w["zone"], w["name"], mark("waypoint", w["zone"], w["x"], w["z"]), bit=w["bit"], at=(w["x"], w["z"]))
    return points


def in_world(point, zone_ok):
    """Whether the point is part of this server: its area is, and for a maw the past it leads to."""
    return zone_ok(point["zone"]) and ("past" not in point or zone_ok(point["past"]))


class Teleports:
    def __init__(self, travel, query, clock=time.time):
        """travel: world_monitor_travel.Travel; query(sql, params) -> rows (world_monitor.Database.query)."""
        self.travel, self.query, self.clock = travel, query, clock
        self._points = None
        self._zones = None
        self._marks = {}
        self._spots = {}

    def points(self):
        """Every point of the server, read once."""
        if self._points is None:
            s = self.travel.server
            zones = travel_info.enum_ids(travel_info._read(s, "scripts", "enum", "zone.codegen.lua"))
            self._points = build_points(
                self.travel.static(), parse_maws(travel_info._read(s, "scripts", "globals", "maws.lua"), zones),
                parse_waypoints(travel_info._read(s, "scripts", "globals", "waypoint.lua"), zones),
                _json("game", "mobs.json").get("keys") or [])
        return self._points

    def zones(self):
        """{area id: (region, expansion)} as the World map has them."""
        if self._zones is None:
            self._zones = {z["id"]: (z.get("region") or "", z.get("exp") or "")
                           for z in _json("data", "zones.json").get("zones") or []}
        return self._zones

    def expansions(self):
        """{area id: its expansion's switch in the server's settings, ENABLE_<...>}"""
        return {zone: {"zilart": "rotz"}.get(exp, exp) for zone, (_, exp) in self.zones().items()}

    def states(self, char_id):
        """[(point, have, note)] of a character: have is True or False; note says why one you have is of no use now."""
        rows = self.query("SELECT nation, keyitems FROM chars WHERE charid = ?", (char_id,))
        if not rows:
            return []
        nation, keys = int(rows[0][0] or 0), bytes(rows[0][1] or b"")
        rows = self.query("SELECT homepoints, survivals, waypoints, runic_portal, maw, outpost_sandy, outpost_bastok, "
                          "outpost_windy FROM char_unlocks WHERE charid = ?", (char_id,))
        homes, guides, ways, runic, maw, *outposts = rows[0] if rows else (b"", b"", b"", 0, 0, 0, 0, 0)
        # (the unlock bits are the first 16 bytes; a home point or guide list also keeps its menu's favourites)
        lists = {"home": bytes(homes or b"")[:16], "guide": bytes(guides or b"")[:16], "waypoint": bytes(ways or b"")}
        masks = {"runic": int(runic or 0), "maw": int(maw or 0),
                 "outpost": int(outposts[nation] or 0) if 0 <= nation <= 2 else 0}
        owners = {int(r): int(n) for r, n in self.query("SELECT region_id, region_control FROM conquest_system")}
        given = self.travel.static()["settings"].get("UNLOCK_OUTPOST_WARPS", 0)
        home_on, guide_on = self.travel.allowed(char_id)
        shut = {"home": not home_on, "guide": not guide_on}
        out = []
        for p in self.points():
            kind, note = p["kind"], ""
            if kind == "crag":
                have = travel_info.has_key(keys, p["ki"])
            elif kind in lists:
                have = has_bit(lists[kind], p["bit"])
            else:
                have = bool(masks[kind] >> p["bit"] & 1)
            if kind == "outpost":
                have = have or given == 2 or (given == 1 and p["region"] <= 15)
                owner = owners.get(p["region"])
                if owner is not None and owner != nation:
                    note = "closed while the region is held by %s" % NATIONS.get(owner, "nobody")
            elif shut.get(kind):
                note = "this character's rules do not let it teleport here"
            out.append((p, have, note))
        return out

    def spot(self, p, place=None, on_floor=None):
        """Where a point is on its area's map: [map, x, y (on the 512 picture), grid], or None where no map has it. Its
        mark on the World map; a point without one (an outpost) stands where it puts you. place(zone, (x, height,
        north)) -> {"map", "c", "grid"}; on_floor(zone, map, x, north) -> (x, y) on that map's picture."""
        key = (p["kind"], p["zone"], p["name"])
        if key not in self._spots:
            spot = next((s for s in (self._mark_spot(p["kind"], *m) for m in p["marks"] if m[0] == p["zone"]) if s), None)
            if spot is None and p["kind"] == "runic" and on_floor:
                spot = self._portal_spot(p["zone"], *p["at"], on_floor)
            if spot is None and place and p.get("at"):
                on = place(p["zone"], (p["at"][0], None, p["at"][1]))
                spot = [on["map"], *on["c"], on["grid"]] if "map" in on else None
            if spot is None:
                return None
            self._spots[key] = spot
        return self._spots[key]

    @staticmethod
    def _mark_spot(kind, zone, nth):
        """The area map's mark that is the nth of its kind (both maps list them in the same order)."""
        marks = [t for t in _json("game", "mobs", "%d.json" % zone).get("tp") or [] if t[0] == kind]
        return marks[nth][2:6] if nth < len(marks) and marks[nth][2] is not None else None

    @staticmethod
    def _portal_spot(zone, x, z, on_floor):
        """The area map's Runic Portal nearest to where it puts you. (By the pictures alone the two of Caedarva Mire
        came out on each other's map.)"""
        found = []
        for npc in _json("game", "points", "%d.json" % zone).get("npc") or []:
            if npc.get("n") == "Runic Portal" and npc.get("at"):
                px, py = on_floor(zone, npc["at"][0], x, z)
                if px is not None:
                    found.append(((npc["at"][1] - px) ** 2 + (npc["at"][2] - py) ** 2, npc["at"]))
        return min(found)[1] if found else None

    def of(self, char_id, zone_ok=lambda zone: True, area_names=None, region_ja=None, place=None, on_floor=None):
        """What the page draws: {"lands": [{"name", "regions": [{"name", "ja", "areas": [{"zone", "area", "points":
        [{"kind", "name", "have", "note"?, "level"?, "spot"?}]}]}]}]}. zone_ok(zone): the area is part of this server;
        place, on_floor: for spot()."""
        area_names, region_ja = area_names or {}, region_ja or {}
        areas = {}                                          # region -> area -> points
        for p, have, note in self.states(char_id):
            if not have and not in_world(p, zone_ok):
                continue
            row = {"kind": p["kind"], "name": p["name"], "have": have}
            if note:
                row["note"] = note
            if p.get("level"):
                row["level"] = p["level"]
            spot = self.spot(p, place, on_floor)
            if spot:
                row["spot"] = spot
            areas.setdefault(self.zones().get(p["zone"], ("",))[0] or "Elsewhere", {}).setdefault(p["zone"], []).append(row)
        listed = {r for _, regions in LANDS for r in regions}
        name_of = lambda zone: area_names.get(zone) or "Area %d" % zone
        out = []
        for land, regions in LANDS + (("Elsewhere", tuple(sorted(set(areas) - listed))),):
            found = [{"name": region, "ja": region_ja.get(region) or region_ja.get(CLIENT_NAMES.get(region), ""),
                      "areas": [{"zone": zone, "area": name_of(zone),
                                 "points": sorted(points, key=lambda r: (KINDS.index(r["kind"]), r["name"]))}
                                for zone, points in sorted(areas[region].items(), key=lambda a: name_of(a[0]))]}
                     for region in regions if region in areas]
            if found:
                out.append({"name": land, "regions": found})
        return {"lands": out}

    def marks(self, name, zone_open=lambda: lambda zone: True):
        """{"<area>:<kind>:<which of the area's marks of that kind>": 1 or 0} for the World map, by a character's name;
        kept for TTL_S. Marks of areas that are not part of this server (zone_open()(area) false) are left out: they
        keep their plain look."""
        now = self.clock()
        hit = self._marks.get(name)
        if hit and now - hit[0] < TTL_S:
            return hit[1]
        rows = self.query("SELECT charid FROM chars WHERE charname = ? AND charid < ?", (name, travel_info.BOT_ID_BASE))
        out, zone_ok = {}, zone_open()
        for p, have, _ in self.states(int(rows[0][0])) if rows else []:
            if have or in_world(p, zone_ok):
                for zone, nth in p["marks"]:
                    out["%d:%s:%d" % (zone, p["kind"], nth)] = int(have)
        self._marks[name] = (now, out)
        return out


def key_items_held(blob):
    """(2.100.0) Every key item id of chars.keyitems that is held."""
    data = bytes(blob or b"")
    return [table * KEY_ITEM_BITS + i * 8 + bit for table in range((len(data) + KEY_TABLE_BYTES - 1) // KEY_TABLE_BYTES)
            for i, byte in enumerate(data[table * KEY_TABLE_BYTES:table * KEY_TABLE_BYTES + KEY_ITEM_BITS // 8])
            for bit in range(8) if byte >> bit & 1]
