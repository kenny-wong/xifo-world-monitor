"""(2.98.0) What the World map's "Suggest route" may use for one of your characters: the home points, survival
guides, outposts and Runic Portals it has unlocked, crag teleports, Warp to its home point, the airship and boat
passes and a mount. Only the game's own ways, never an add-on's or a server command. Places come from the server's own
scripts, what the character has from the database. It only reads.

For each character (times and ways are the page's job, atlas/public/js/travel.js):
  points  [{zone, kind, name, x, z}]   kind home | guide | crag (where a crag teleport lands) | waypoint (with
                                      wp city | field | jeuno: where it may take you) | rune (a warp rune's town)
  links   [{way, name, from, to}]      one way only: outpost, outpost_home, runic
  warp    {name, by, to} | None        to = the home point set in the game
  crags   {zone: {name, by}}
  keys    {airship, kazham, boarding, adoulin, delkfutt, brands, pioneer}
  mount, off, seen
"""
import os
import re
import struct
import time

import world_monitor_nms as nms_info

TTL_S = 10
BOT_ID_BASE = 16000000

# data/enums/key_item.yaml
PASSES = {"airship": 8, "kazham": 9, "boarding": 781, "adoulin": 2156}
# what the teleporters and doors on the way ask for (atlas/public/game/rides.json "need"): all of these
DOOR_KEYS = {"delkfutt": (1111,), "brands": (710, 711), "pioneer": (2157,)}
CHOCOBO_LICENSE = 138
MOUNT_KEYS = range(3072, 3123)
RUNIC_ACCESS = (782, 909)   # the Runic Portal use permit, the captain's badge
ADOULIN_CITY = (1, 2)       # waypoint.lua's groups of Western and Eastern Adoulin; 3 to 9 are the field areas

WHM, BLM = 3, 4
WARP_SPELL, WARP_SPELL_LEVEL = 261, 17
# what you carry to use (inventory), what you can wear (inventory and the wardrobes)
CARRIED = (0,)
WORN = (0, 8, 10, 11, 12, 13, 14, 15, 16)
# Warp by something carried, the quickest first after the spell: (item, name, by, where it may be)
WARP_ITEMS = ((28540, "Warp Ring", "ring", WORN), (17040, "Warp Cudgel", "ring", WORN),
              (4181, "Instant Warp", "scroll", CARRIED))

# teleport: (the area it lands in, ring item, WHM level, spell id, gate crystal key item, name)
CRAGS = (
    ("HOLLA", 14661, 36, 122, 352, "Holla"),
    ("DEM", 14662, 36, 123, 353, "Dem"),
    ("MEA", 14663, 36, 124, 354, "Mea"),
    ("VAHZL", 14664, 42, 139, 355, "Vahzl"),
    ("YHOAT", 14665, 38, 120, 356, "Yhoat"),
    ("ALTEP", 14666, 38, 121, 357, "Altep"),
)
# Runic Portal: (the assault area in teleports.lua, its bit in char_unlocks.runic_portal, name)
RUNIC = (("AZOUPH_SP", 1, "Azouph Isle"), ("DVUCCA_SP", 2, "Dvucca Isle"), ("MAMOOL_SP", 3, "Mamool Ja"),
         ("HALVUNG_SP", 4, "Halvung"), ("ILRUSI_SP", 5, "Ilrusi Atoll"), ("NYZUL_SP", 6, "Nyzul Isle"))
# the outpost teleporters of the three nations (Conrad, Jeanvirgaud, Rottata: data/zones/*/npcs.yaml) and where the
# return from an outpost lands (xi.teleport.toHomeNation): nation -> (zone, x, z)
TELEPORTERS = {0: (231, 110, -5), 1: (234, 94, -66), 2: (240, 193, 216)}
HOME_NATION = {0: (231, 49, 29), 1: (234, 89, -66), 2: (240, 193, 220)}
CAMPAIGN_OFF = ("rotz", "cop", "toau", "wotg", "abyssea", "soa", "rov", "acp", "amk", "asa", "tvr")


def _read(server, *parts):
    try:
        with open(os.path.join(server, *parts), "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def enum_ids(text):
    """{NAME: number} of a `NAME = 12,` Lua enum."""
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)\s*,", text, re.M)}


def _num(text):
    return round(float(text), 1)


def parse_homepoints(text, zones):
    """scripts/globals/homepoint.lua -> {index: {zone, name, x, z}}."""
    out = {}
    for m in re.finditer(r"^\s*\[\s*(\d+)\]\s*=\s*\{[^\n]*?dest\s*=\s*\{\s*(-?[\d.]+)\s*,\s*-?[\d.]+\s*,\s*(-?[\d.]+)\s*,"
                         r"\s*\d+\s*,\s*xi\.zone\.(\w+)\s*\}[^\n]*?(?:--\s*(.*))?$", text, re.M):
        zone = zones.get(m.group(4))
        if zone is not None:
            number = re.search(r"#\s*\d+", m.group(5) or "")
            out[int(m.group(1))] = {"zone": zone, "x": _num(m.group(2)), "z": _num(m.group(3)),
                                    "name": "Home Point " + number.group(0).replace(" ", "") if number else "Home Point"}
    return out


def parse_guides(text, zones):
    """scripts/globals/teleports/survival_guide_map.lua -> [{zone, x, z, group, index}]."""
    out = []
    for block in re.findall(r"\[\d+\]\s*=\s*\{(.*?)\}", text, re.S):
        fields = {k: v for k, v in re.findall(r"(\w+)\s*=\s*([\w.+-]+)", block)}
        zone = zones.get(fields.get("zoneId", "").replace("xi.zone.", ""))
        try:
            if zone is not None:
                out.append({"zone": zone, "x": _num(fields["posX"]), "z": _num(fields["posZ"]),
                            "group": int(fields["group"]), "index": int(fields["groupIndex"])})
        except (KeyError, ValueError):
            pass
    return out


def parse_destinations(text):
    """scripts/globals/teleports.lua -> {NAME: (zone, x, z)} of xi.teleport.destination."""
    return {m.group(1): (int(m.group(4)), _num(m.group(2)), _num(m.group(3))) for m in re.finditer(
        r"\[ids\.(\w+)\]\s*=\s*\{\s*(-?[\d.]+)\s*,\s*-?[\d.]+\s*,\s*(-?[\d.]+)\s*,\s*-?\d+\s*,\s*(\d+)", text)}


def parse_outposts(conquest, teleports, regions):
    """The outposts: {region id: {zone, x, z, level, vendor}} (vendor: it has the NPC that sends you home)."""
    lands = {m.group(1): (int(m.group(4)), _num(m.group(2)), _num(m.group(3))) for m in re.finditer(
        r"\[xi\.region\.(\w+)\]\s*=\s*\{\s*(-?[\d.]+)\s*,\s*-?[\d.]+\s*,\s*(-?[\d.]+)\s*,\s*-?\d+\s*,\s*(\d+)\s*\}",
        teleports)}
    out = {}
    for m in re.finditer(r"\[xi\.region\.(\w+)\]\s*=\s*\{\s*zone\s*=[^\n]*?lvl\s*=\s*(\d+)[^\n]*", conquest):
        name = m.group(1)
        if name in regions and name in lands:
            zone, x, z = lands[name]
            out[regions[name]] = {"zone": zone, "x": x, "z": z, "level": int(m.group(2)), "vendor": "ki" in m.group(0)}
    return out


def parse_waypoints(text, zones):
    """scripts/globals/waypoint.lua -> [{zone, group, bit, name, x, z}]: Adoulin's own waypoints."""
    out = []
    for group, x, z, zone, bit, name in re.findall(
            r"\{\s*\d+,\s*(\d+),\s*\d+,\s*\{\s*(-?[\d.]+),\s*-?[\d.]+,\s*(-?[\d.]+),\s*\d+,\s*"
            r"xi\.zone\.(\w+)\s*\},\s*(\d+)\s*\},\s*--\s*(.+)", text):
        if zone in zones:
            out.append({"zone": zones[zone], "group": int(group), "bit": int(bit), "name": name.strip(),
                        "x": float(x), "z": float(z)})
    return out


def parse_jeuno_waypoint(text, zones):
    """(zone, x, z) of the Lower Jeuno waypoint ([100] in waypoint.lua), or None."""
    m = re.search(r"\[100\]\s*=\s*\{[^{\n]*\{\s*(-?[\d.]+),\s*-?[\d.]+,\s*(-?[\d.]+),\s*\d+,\s*xi\.zone\.(\w+)", text)
    return (zones[m.group(3)], _num(m.group(1)), _num(m.group(2))) if m and m.group(3) in zones else None


def parse_runes(text, zones, key_items):
    """The warp runes of waypoint.lua: [{zone, x, z, ki}], towns an Adoulin waypoint sends you to while you hold the
    rune. [200] + n goes with the n-th of runeKeyItems."""
    held = re.search(r"runeKeyItems\s*=\s*\{(.*?)\}", text, re.S)
    names = re.findall(r"xi\.keyItem\.(\w+)", held.group(1)) if held else []
    out = []
    for index, x, z, zone in re.findall(
            r"\[(2\d\d)\]\s*=\s*\{[^{\n]*\{\s*(-?[\d.]+),\s*-?[\d.]+,\s*(-?[\d.]+),\s*\d+,\s*xi\.zone\.(\w+)", text):
        n = int(index) - 200
        if n < len(names) and names[n] in key_items and zone in zones:
            out.append({"zone": zones[zone], "x": _num(x), "z": _num(z), "ki": key_items[names[n]]})
    return out


def parse_hardcore(text):
    """hardcore_profiles.lua -> {row: {"HOMEPOINT_TELEPORT": n, "ENABLE_SURVIVAL_GUIDE": n}}."""
    out = {}
    for row, body in re.findall(r"^\s*\[(\d+)\]\s*=\s*\{(.*)\}\s*,?\s*$", text, re.M):
        out[int(row)] = {k: int(v) for k, v in re.findall(
            r"\['main\.(HOMEPOINT_TELEPORT|ENABLE_SURVIVAL_GUIDE)'\]\s*=\s*(\d+)", body)}
    return out


# the modes without Home Point and Survival Guide teleports when the launcher wrote no profiles
NO_TELEPORT_MODES = (2, 3, 6)
ERA, ERA_PLUS_ROW = 6, 7


def teleports_allowed(mode, perma, plus, profiles, world):
    """(home points, survival guides) may be used: the world's switches, or the character's hardcore profile."""
    row = 5 if mode == 4 and perma else (ERA_PLUS_ROW if mode == ERA and plus and ERA_PLUS_ROW in profiles else mode)
    out = []
    for key in ("HOMEPOINT_TELEPORT", "ENABLE_SURVIVAL_GUIDE"):
        value = world.get(key, 1)
        if mode > 0:
            own = profiles.get(row, {}).get(key)
            if own is None and not profiles:
                own = 0 if mode in NO_TELEPORT_MODES else 1
            if own is not None:
                value = own
        out.append(value != 0)
    return tuple(out)


def _words(blob, count=4):
    """A character's unlock bytes as 32-bit words (short or missing ones are empty)."""
    raw = bytes(blob or b"")[:count * 4]
    return struct.unpack("<%dI" % count, raw + b"\0" * (count * 4 - len(raw)))


def has_key(blob, ki):
    """chars.keyitems: 512 key items a table, 64 bytes of "have" bits then 64 of "seen" bits."""
    table, rest = divmod(ki, 512)
    at = table * 128 + rest // 8
    return at < len(blob) and bool(blob[at] >> (rest % 8) & 1)


def has_bit(blob, bit):
    """A bit of an unlock list kept as bytes (short ones are empty)."""
    return bit // 8 < len(blob) and bool(blob[bit // 8] >> (bit % 8) & 1)


class Travel:
    def __init__(self, server, query, clock=time.time):
        """query(sql, params) -> rows (world_monitor.Database.query)."""
        self.server, self.query, self.clock = server, query, clock
        self._static = None
        self._cache = {}

    def static(self):
        """What the server's scripts say, read once."""
        if self._static is None:
            s = self.server
            zones = enum_ids(_read(s, "scripts", "enum", "zone.codegen.lua"))
            teleports = _read(s, "scripts", "globals", "teleports.lua")
            settings = {}
            for key in ("HOMEPOINT_TELEPORT", "ENABLE_SURVIVAL_GUIDE", "UNLOCK_OUTPOST_WARPS", "RESTRICT_CONTENT"):
                for name in (("settings", "main.lua"), ("settings", "default", "main.lua")):
                    m = re.search(r"^\s*%s\s*=\s*(\d+)" % key, _read(s, *name), re.M)
                    if m:
                        settings[key] = int(m.group(1))
                        break
            nm = nms_info.read_settings(s)
            waypoints = _read(s, "scripts", "globals", "waypoint.lua")
            self._static = {
                "home": parse_homepoints(_read(s, "scripts", "globals", "homepoint.lua"), zones),
                "guide": parse_guides(_read(s, "scripts", "globals", "teleports", "survival_guide_map.lua"), zones),
                "dest": parse_destinations(teleports),
                "outposts": parse_outposts(_read(s, "scripts", "globals", "conquest.lua"), teleports,
                                           enum_ids(_read(s, "scripts", "enum", "region.codegen.lua"))),
                "waypoints": parse_waypoints(waypoints, zones),
                "jeuno": parse_jeuno_waypoint(waypoints, zones),
                "runes": parse_runes(waypoints, zones,
                                     enum_ids(_read(s, "scripts", "enum", "key_item.codegen.lua"))),
                "profiles": parse_hardcore(_read(s, "modules", "custom", "lua", "hardcore_profiles.lua")),
                "settings": settings,
                "off": [key for key, _, _, setting, _ in nms_info.EXPANSIONS if setting and nm.get(setting, 1) == 0],
            }
        return self._static

    def of(self, name):
        """One character's ways by its name, or None (not found, or the database is away). Kept for TTL_S."""
        now = self.clock()
        hit = self._cache.get(name)
        if hit and now - hit[0] < TTL_S:
            return hit[1]
        value = self._read_character(name)
        self._cache[name] = (now, value)
        return value

    def _hardcore(self, cid):
        return {str(k): int(v) for k, v in self.query(
            "SELECT varname, value FROM char_vars WHERE charid = ? AND varname IN ('[HC]Mode', '[HC]Perma', '[HC]Plus')",
            (cid,))}

    def allowed(self, cid, hardcore=None):
        """(home points, survival guides) this character may teleport with (teleports_allowed)."""
        hardcore = self._hardcore(cid) if hardcore is None else hardcore
        st = self.static()
        return teleports_allowed(hardcore.get("[HC]Mode", 0), hardcore.get("[HC]Perma") == 1,
                                 hardcore.get("[HC]Plus") == 1, st["profiles"], st["settings"])

    def _read_character(self, name):
        rows = self.query(
            "SELECT c.charid, c.nation, c.home_zone, c.home_x, c.home_z, c.keyitems, s.mjob, s.mlvl, s.sjob, s.slvl "
            "FROM chars c LEFT JOIN char_stats s ON s.charid = c.charid WHERE c.charname = ? AND c.charid < ?",
            (name, BOT_ID_BASE))
        if not rows:
            return None
        cid, nation, home_zone, home_x, home_z, keys, mjob, mlvl, sjob, slvl = rows[0]
        keys = bytes(keys or b"")
        nation, mlvl = int(nation or 0), int(mlvl or 0)
        unlocks = self.query("SELECT homepoints, survivals, runic_portal, waypoints, outpost_sandy, outpost_bastok, outpost_windy "
                             "FROM char_unlocks WHERE charid = ?", (cid,))
        hp, guides, runic, ways, *outposts = unlocks[0] if unlocks else (b"", b"", 0, b"", 0, 0, 0)
        spells = {int(r[0]) for r in self.query(
            "SELECT spellid FROM char_spells WHERE charid = ? AND spellid IN (%s)"
            % ", ".join(str(i) for i in [WARP_SPELL] + [c[3] for c in CRAGS]), (cid,))}
        wanted = [i for i, *_ in WARP_ITEMS] + [c[1] for c in CRAGS]
        items = {}
        for item, bag in self.query("SELECT itemId, location FROM char_inventory WHERE charid = ? AND itemId IN (%s)"
                                    % ", ".join(str(i) for i in wanted), (cid,)):
            items.setdefault(int(item), set()).add(int(bag))
        hardcore = self._hardcore(cid)
        mode = hardcore.get("[HC]Mode", 0)

        def carried(item, bags):
            return bool(items.get(item, set()) & set(bags))

        def can_cast(spell, job, level):
            return spell in spells and any(int(j or 0) == job and int(lv or 0) >= level
                                           for j, lv in ((mjob, mlvl), (sjob, slvl)))

        st = self.static()
        home_on, guide_on = self.allowed(cid, hardcore)
        points, links, crags = [], [], {}
        if home_on:
            words = _words(hp)
            points += [dict(p, kind="home") for i, p in sorted(st["home"].items())
                       if i < 128 and words[i // 32] >> (i % 32) & 1]
        if guide_on:
            words = _words(guides)
            points += [{"zone": g["zone"], "kind": "guide", "name": "Survival Guide", "x": g["x"], "z": g["z"]}
                       for g in st["guide"] if 1 <= g["group"] <= 4 and words[g["group"] - 1] >> (g["index"] - 1) & 1]

        for where, ring, level, spell, crystal, label in CRAGS:
            if where not in st["dest"] or not has_key(keys, crystal):
                continue
            zone, x, z = st["dest"][where]
            if carried(ring, WORN):
                way = {"name": "%s Ring" % label, "by": "ring"}
            elif can_cast(spell, WHM, level):
                way = {"name": "Teleport-%s" % label, "by": "spell"}
            else:
                continue
            crags[zone] = way
            points.append({"zone": zone, "kind": "crag", "name": way["name"], "x": x, "z": z})

        # Adoulin's waypoints you have attuned, Lower Jeuno's with the charter permit, and the towns of your warp runes
        ways = bytes(ways or b"")
        points += [{"zone": w["zone"], "kind": "waypoint", "name": "%s waypoint" % w["name"], "x": w["x"], "z": w["z"],
                    "wp": "city" if w["group"] in ADOULIN_CITY else "field"}
                   for w in st["waypoints"] if has_bit(ways, w["bit"])]
        if st["jeuno"] and has_key(keys, PASSES["adoulin"]):
            zone, x, z = st["jeuno"]
            points.append({"zone": zone, "kind": "waypoint", "name": "Waypoint", "x": x, "z": z, "wp": "jeuno"})
        points += [{"zone": r["zone"], "kind": "rune", "name": "Warp rune", "x": r["x"], "z": r["z"]}
                   for r in st["runes"] if has_key(keys, r["ki"])]

        place = lambda zone, x, z: {"zone": zone, "x": x, "z": z}
        warp = None
        if can_cast(WARP_SPELL, BLM, WARP_SPELL_LEVEL):
            warp = {"name": "Warp", "by": "spell"}
        else:
            for item, label, by, bags in WARP_ITEMS:
                if carried(item, bags):
                    warp = {"name": label, "by": by}
                    break
        if warp:
            warp["to"] = place(int(home_zone), _num(home_x or 0), _num(home_z or 0)) if home_zone else None
            if not warp["to"]:
                warp = None

        # outposts: to one you did the supply quest for, from your nation's teleporter; home again from any outpost
        # in a region your nation holds
        owners = {int(r): int(n) for r, n in self.query("SELECT region_id, region_control FROM conquest_system")}
        mine = int(outposts[nation] or 0) if 0 <= nation <= 2 else 0
        unlock_all = st["settings"].get("UNLOCK_OUTPOST_WARPS", 0)
        for region, op in sorted(st["outposts"].items()):
            if owners.get(region) != nation or nation not in TELEPORTERS:
                continue
            there = place(op["zone"], op["x"], op["z"])
            unlocked = mine >> (region + 5) & 1 or unlock_all == 2 or (unlock_all == 1 and region <= 15)
            if unlocked and mlvl >= op["level"]:
                links.append({"way": "outpost", "name": "Outpost warp", "from": place(*TELEPORTERS[nation]), "to": there})
            if op["vendor"]:
                links.append({"way": "outpost_home", "name": "Outpost return", "from": there,
                              "to": place(*HOME_NATION[nation])})

        gate = st["dest"].get("WHITEGATE")
        if gate and any(has_key(keys, k) for k in RUNIC_ACCESS):
            for where, bit, label in RUNIC:
                if where in st["dest"] and int(runic or 0) >> bit & 1:
                    there = place(*st["dest"][where])
                    links.append({"way": "runic", "name": label, "from": place(*gate), "to": there})
                    links.append({"way": "runic", "name": "Whitegate", "from": there, "to": place(*gate)})

        return {
            "seen": True,
            "points": points,
            "links": links,
            "crags": crags,
            "warp": warp,
            "keys": {**{key: has_key(keys, ki) for key, ki in PASSES.items()},
                     **{key: all(has_key(keys, ki) for ki in kis) for key, kis in DOOR_KEYS.items()}},
            "mount": mlvl >= 20 and has_key(keys, CHOCOBO_LICENSE) and any(has_key(keys, ki) for ki in MOUNT_KEYS),
            "off": st["off"],
        }
