"""Makes world_monitor/nm_data.json: every notorious monster of the server with how it spawns, its level, family, jobs,
mob ids and where it spawns, for the World monitor's NMs tab. Needs PyYAML (pip install pyyaml), dev only:

    python tools/make_nm_data.py <server folder>

Read from the server's zone data (data/zones/*/mobs.yaml for the NMs, their spawns, levels and spawn slots,
regions.yaml for the spawn areas) and scripts (each NM's script for its timer, placeholders' xi.mob.phOnDespawn calls
for script lotteries, ??? NPCs for force pops, quests (with the NPCs of quest and mission files that call an NM:
nm_quest_pops.py), battlefields, Garrison, Besieged). Kinds:
    king (Land Kings), voidwalker (sensed with an Abyssite and /heal), lottery (a placeholder rolls it), timed (its own respawn timer), condition (a timer plus time of
    day, weather or moon), forcepop (called at a ??? or NPC), linked (another monster or the area's script spawns it),
    system (Garrison, Besieged, Mimics), battlefield, instance, quest, other (scripted, not traced), unused.
Times are written as the zone data and scripts give them (retail). world_monitor_nms.py applies the player's RULES
(NM_TIMED_RESPAWN, NM_LOTTERY_CHANCE, NM_LOTTERY_COOLDOWN, LAND_KINGS_TIMED) when the page shows them.
Run again whenever the server's zone data changes. tests/test_world_monitor_nm_ids.py fails while the mob ids here
differ from the server's (an upstream merge renumbered six Adoulin areas' monsters in December 2026).
"""
import glob
import json
import math
import os
import re
import struct
import sys

import yaml

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
sys.path.insert(0, ROOT_DIR)
import world_monitor_paths as paths  # noqa: E402  (the kit's config.json server_dir)
# (2026-12-03) build_mobdb_data.py stayed in the kit when the monitor moved out: found through the kit folder
if paths.KIT:
    sys.path.insert(1, paths.KIT)
import build_mobdb_data as mobdb  # noqa: E402  (species attributes with the modules' patches)
import nm_item_uses as uses_mod  # noqa: E402  (2026-12-07: what a drop is used for)
import nm_item_sources as sources_mod  # noqa: E402  (2026-12-08: where to get a pop item)
import nm_quest_pops as quest_pops_mod  # noqa: E402  (2.80.1: the NMs a quest's NPC calls)
ROOT = sys.argv[1] if len(sys.argv) > 1 else (paths.server_dir() or ".")
OUT = os.path.join(ROOT_DIR, "world_monitor", "nm_data.json")
# (2026-12-03) how each script-spawned NM comes out, written by hand from its scripts: copied into the records
HOW = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "nm_how.json"),
                                       encoding="utf-8")).items() if not k.startswith("_")}
P = lambda *a: os.path.join(ROOT, *a)
ERA_TIMERS = "era/lua/globals/old_nm_respawn_timers.lua"


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""

def looseTargets(src, own_ids, key_first):
    """(2.74.0) the mob ids a monster's script names by number: mob:getID() +/- N (also through a local set to
    mob:getID(), or to mob:getID() + N), ID.mob.KEY +/- N, and every id of a run 'for i = A, B do' between two of
    those. own_ids: the ids that run this script; key_first: IDs.lua key -> its first mob id."""
    found = set()
    base_vars = {"mob:getID()": 0}
    for var, sign, n in re.findall(r"local\s+(\w+)\s*=\s*mob:getID\(\)(?:\s*([+-])\s*(\d+))?", src):
        base_vars[var] = int(sign + n) if n else 0
    own = "|".join(re.escape(v) for v in base_vars)
    ref = r"(?:(%s)|ID\.mob\.(\w+))(?:\s*([+-])\s*(\d+))?" % own

    def ids_of(m):
        off = int(m.group(3) + m.group(4)) if m.group(4) else 0
        if m.group(1):
            if m.group(1) == "mob:getID()" and not m.group(4):
                return []
            return [mid + base_vars[m.group(1)] + off for mid in own_ids]
        first = key_first.get(m.group(2))
        return [first + off] if first is not None else []
    for m in re.finditer(ref, src):
        found.update(ids_of(m))
    for a, b in re.findall(r"for\s+\w+\s*=\s*([^,\n]+?)\s*,\s*([^,\n]+?)\s+do\b", src):
        ma, mb = re.fullmatch(ref, a), re.fullmatch(ref, b)
        lo, hi = (ids_of(ma) if ma else []), (ids_of(mb) if mb else [])
        if len(lo) == len(hi) == 1 and 0 < hi[0] - lo[0] <= 40:
            found.update(range(lo[0], hi[0] + 1))
    return found



def era_timers():
    """(2026-12-05) the era module's NM timers from before the November 2013 update (Roc 21 to 24 h, Rampaging Ram's
    one-hour lottery cooldown...), when modules/init.txt loads it: {(zone folder, mob file) in lower case: {"pre":
    expansion tag, "timer": [lo, hi]} or {"pre", "cooldown": seconds}}. The module only runs while that expansion is
    restricted (xi.pre); the page checks the settings."""
    loaded = False
    for line in read(P("modules", "init.txt")).splitlines():
        line = line.split("#")[0].strip().replace("\\", "/").strip("/").lower()
        if line and (ERA_TIMERS + "/").startswith(line + "/"):
            loaded = True
    src = read(P("modules", *ERA_TIMERS.split("/")))
    gate = re.search(r"Module:new\([^,]+,\s*xi\.pre\(xi\.expansion\.(\w+)\)\)", src)
    if not loaded or not gate:
        return {}
    pre, out = gate.group(1).lower(), {}
    for m in re.finditer(r"\{\s*'([\w-]+)',\s*'(\w+)',\s*(\d+),\s*(\d+)\s*\}", src):
        out[(m.group(1).lower(), m.group(2).lower())] = {"pre": pre, "timer": [int(m.group(3)), int(m.group(4))]}
    for m in re.finditer(r"\{\s*'([\w-]+)',\s*'(\w+)',\s*(\d+)\s*\}", src):
        out[(m.group(1).lower(), m.group(2).lower())] = {"pre": pre, "cooldown": int(m.group(3))}
    return out


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------- interval evaluation of respawn expressions ----------
class I:
    def __init__(self, lo, hi=None):
        self.lo, self.hi = lo, lo if hi is None else hi

    def _o(self, o):
        return o if isinstance(o, I) else I(o)

    def __add__(self, o): o = self._o(o); return I(self.lo + o.lo, self.hi + o.hi)
    __radd__ = __add__

    def __sub__(self, o): o = self._o(o); return I(self.lo - o.hi, self.hi - o.lo)
    def __rsub__(self, o): return self._o(o) - self

    def __mul__(self, o):
        o = self._o(o); v = [self.lo * o.lo, self.lo * o.hi, self.hi * o.lo, self.hi * o.hi]
        return I(min(v), max(v))
    __rmul__ = __mul__

    def __truediv__(self, o): o = self._o(o); return I(self.lo / o.hi, self.hi / o.lo)


def R(a, b=None):
    a, b = (a if isinstance(a, I) else I(a)), (b if b is None or isinstance(b, I) else I(b))
    return I(a.lo, b.hi) if b is not None else I(1, a.hi)


def ev(expr, consts=None):
    e = expr.strip()
    e = re.sub(r"\bmath\.random(Int)?\s*\(", "R(", e)
    e = re.sub(r"\butils\.random\s*\(", "R(", e)
    for k, v in (consts or {}).items():
        e = re.sub(r"\b%s\b" % re.escape(k), str(v), e)
    if not re.fullmatch(r"[0-9R(),.+\-*/ \t]+", e):
        return None
    try:
        v = eval(e, {"R": R, "__builtins__": {}})
    except Exception:
        return None
    v = v if isinstance(v, I) else I(v)
    return [int(v.lo), int(v.hi)]


def fn_body(src, name):
    m = re.search(r"entity\.%s\s*=\s*function[^\n]*\n(.*?)\nend\b" % name, src, re.S)
    return m.group(1) if m else ""


def call_args(text, start):
    """Splits the arguments of the call whose '(' is at text[start]."""
    depth, cur, out, i = 0, "", [], start
    while i < len(text):
        c = text[i]
        if c in "({[":
            depth += 1
            if depth > 1:
                cur += c
        elif c in ")}]":
            depth -= 1
            if depth == 0:
                out.append(cur.strip())
                return out
            cur += c
        elif c == "," and depth == 1:
            out.append(cur.strip()); cur = ""
        else:
            cur += c
        i += 1
    return out


# the script folder names drop apostrophes ("RuLude", "Ranperres"): put them back for the page
POSSESSIVE = {"Balgas": "Balga's", "Behemoths": "Behemoth's", "Carpenters": "Carpenters'", "Crawlers": "Crawlers'",
              "Dragons": "Dragon's", "Ghoyus": "Ghoyu's", "Ifrits": "Ifrit's", "Ranperres": "Ranperre's",
              "Delkfutts": "Delkfutt's", "Ordelles": "Ordelle's", "Sealions": "Sealion's"}


def area_name(script):
    words = re.sub(r"([a-z])([A-Z])", r"\1'\2", script.replace("_", " ")).split(" ")
    return " ".join(POSSESSIVE.get(w, w) for w in words)


# ---------- an NM's base stats, as the map server works them out (src/map/utils/mobutils.cpp CalculateMobStats) ----------
# [stat] = family rank part + main job grade part + sub job grade part (the sub job part halved, or by the rank's own
# formula below level 50 in Original / Zilart areas: CheckSubJobZone). Ranks a..g = 1..7; jobs default to WAR / WAR.
# The settings' NM_STAT_MULTIPLIER is applied by world_monitor_nms.py. Equipment-like mods are not counted.
RANK = {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 6, "g": 7, "none": 0}
STATS = ["str", "dex", "vit", "agi", "int", "mnd", "chr"]


def f32(x):
    """The C++ code works in float: round to it after each step, so floor() lands where the server's does."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def base_to_rank(rank, lvl):
    """GetBaseToRank: (base, per 100 levels) by rank, integer maths."""
    table = {1: (5, 50), 2: (4, 45), 3: (4, 40), 4: (3, 35), 5: (3, 30), 6: (2, 25), 7: (2, 20)}
    if rank not in table:
        return 0
    base, per = table[rank]
    return base + ((lvl - 1) * per) // 100


# GetSubJobStats: by rank, the divisor's (start, slope, offset) in four level bands (<= 30, <= 40, <= 45 or 46, more)
# and the floor of the first band. Copied from mobutils.cpp; G's last band divides by 2.
SUB_BANDS = {
    1: (46, 2.0, [(4.0, 0.225, 30), (3.25, 0.073, 30), (2.55, 0.001, 41), (2.7, 0.001, 45)]),
    2: (45, 2.0, [(3.1, 0.075, 32), (3.1, 0.075, 32), (2.5, 0.025, 40), (2.35, 0.04, 44)]),
    3: (45, 2.0, [(4.5, 0.15, 26), (3.28, 0.001, 30), (2.6, 0.025, 40), (2.1, 0.2, 49)]),
    4: (45, 1.0, [(5.0, 0.05, 21), (3.2, 0.001, 29), (3.5, 0.08, 32), (3.25, 0.045, 32)]),
    5: (45, 1.0, [(3.8, 0.1, 32), (3.8, 0.15, 32), (2.7, 0.075, 40), (2.7, 0.05, 45)]),
    6: (46, 1.0, [(4.0, 0.15, 35), (4.0, 0.15, 30), (3.0, 0.1125, 40), (3.0, 0.07, 40)]),
    7: (46, 1.0, [(4.0, 0.15, 35), (4.0, 0.2, 31), (2.5, 0.09, 40), None]),
}


def sub_job_stat(rank, level, stat):
    if rank not in SUB_BANDS:
        return int(f32(stat / 2.0))
    third_end, low_floor, bands = SUB_BANDS[rank]
    band = 0 if level <= 30 else 1 if level <= 40 else 2 if level <= third_end else 3
    if bands[band] is None:
        return int(math.floor(stat / 2))
    start, slope, offset = bands[band]
    value = math.floor(f32(stat / f32(f32(start) - f32(f32(slope) * (level - offset)))))
    if band == 0:
        value = max(value, low_floor)
    return int(value)


def mob_stats(ranks, grades, mjob, sjob, lvl, sub_zone):
    """[STR, DEX, VIT, AGI, INT, MND, CHR] at a level (the sub job level is the main job's)."""
    out = []
    for k, stat in enumerate(STATS):
        family = base_to_rank(ranks[k], lvl)
        main = base_to_rank(grades.get(mjob, {}).get(stat, 0), lvl)
        sub_rank = grades.get(sjob, {}).get(stat, 0)
        sub = base_to_rank(sub_rank, lvl)
        sub = sub_job_stat(sub_rank, lvl, sub) if sub_zone and lvl < 50 else sub // 2
        out.append(family + main + sub)
    return out


def level_range(entries):
    lo = hi = None
    for _, s in entries:
        lv = s.get("level")
        if isinstance(lv, list) and lv:
            lo = lv[0] if lo is None else min(lo, lv[0])
            hi = lv[-1] if hi is None else max(hi, lv[-1])
        elif isinstance(lv, int):
            lo = lv if lo is None else min(lo, lv)
            hi = lv if hi is None else max(hi, lv)
    return [lo, hi] if lo is not None else None


def hull(points):
    """Convex hull of [(x, z)] (monotone chain), as integers, at most 12 corners."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return [list(p) for p in pts]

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
    if len(out) > 12:
        step = len(out) / 12.0
        out = [out[int(i * step)] for i in range(12)]
    return [list(p) for p in out]


def spawn_place(sid, s, regions):
    """{"id", "at": [x, z]} for a fixed spot, or {"id", "area": [[x, z], ...]} for a spawn area. None when unplaced."""
    at = s.get("at")
    if isinstance(at, list) and len(at) >= 3:
        if abs(at[0]) < 2 and abs(at[2]) < 2:
            return None  # (1, 1, 1): placed by a script
        return {"id": sid, "at": [round(at[0]), round(at[2])], "y": round(at[1])}
    names = s.get("region") or []
    poly = []
    for name in (names if isinstance(names, list) else [names]):
        poly += (regions.get(name) or {}).get("poly") or []
    pts = [(round(p[0]), round(p[2])) for p in poly if isinstance(p, list) and len(p) >= 3]
    if not pts:
        return None
    ys = [p[1] for p in poly if isinstance(p, list) and len(p) >= 3]
    return {"id": sid, "area": hull(pts), "y": round(sum(ys) / len(ys))}


def local_consts(src):
    return {m.group(1): m.group(2) for m in re.finditer(r"local\s+(\w+)\s*=\s*([0-9][0-9 *+]*)\s*(?:--|\n)", src)}


# ---------- zones ----------
enum = yaml.safe_load(read(P("data", "enums", "zone.yaml")))["values"]
scriptName, enabled = {}, set()
for m in re.finditer(r"VALUES \((\d+),'([^']*)',(\d+),'([^']+)'\)", read(P("sql", "zone_settings.sql"))):
    zid = int(m.group(1)); scriptName[zid] = m.group(4)
    if m.group(2) and int(m.group(3)) != 0:
        enabled.add(zid)


def expansion(zid, name):
    n = name.lower()
    if n.startswith("abyssea"):
        return "Abyssea"
    if zid >= 256:
        return "Seekers of Adoulin+"
    if n.endswith("_s") or 80 <= zid <= 99 or "[s]" in n:
        return "Wings of the Goddess"
    if 46 <= zid <= 79:
        return "Treasures of Aht Urhgan"
    if 1 <= zid <= 44 and zid != 15:
        return "Chains of Promathia"
    if zid in ZILART:
        return "Rise of the Zilart"
    return "Original"


# Areas Rise of the Zilart added (the server data has no expansion tag per area): Kuzotz and Vollbow (Altepa, Rabao,
# Cape Teriggan, Valley of Sorrows, Quicksand Caves, Kuftal and Gustav Tunnels), Li'Telor and Tu'Lia (Zi'Tah,
# Ro'Maeve, Hall of the Gods, Ru'Aun Gardens and the Zilart palaces), Norg, the Temple of Uggalepih, Den of Rancor,
# Ifrit's Cauldron, the Boyahda Tree, Dragon's Aery, the avatar cloisters, the Labyrinth of Onzozo and the mission arenas.
ZILART = {113, 114, 121, 122, 125, 128, 130, 153, 154, 159, 160, 163, 168, 174, 177, 178, 179, 180, 181, 201, 202,
          203, 205, 207, 208, 209, 211, 212, 213, 247, 251, 252}



KINGS = {"Fafnir", "Nidhogg", "Adamantoise", "Aspidochelone", "Behemoth", "King_Behemoth"}

quest_text = ""
for f in glob.glob(P("scripts", "quests", "**", "*.lua"), recursive=True) + glob.glob(P("scripts", "missions", "**", "*.lua"), recursive=True):
    quest_text += read(f) + "\n"
bf_text = {}
for f in glob.glob(P("scripts", "battlefields", "**", "*.lua"), recursive=True):
    z = os.path.basename(os.path.dirname(f))
    bf_text[z] = bf_text.get(z, "") + read(f) + "\n"

# (2.80.1) the NMs the NPCs of quest and mission scripts call, by area (xi.zone.ALTAR_ROOM -> altar_room)
QUEST_CALLS = {}
for c in quest_pops_mod.scan(ROOT, read):
    QUEST_CALLS.setdefault(c["zone"].lower(), []).append(c)

garrisonBoss = {}
for m in re.finditer(r"\[xi\.zone\.(\w+)\]\s*=\s*\{[^}]*?mobBoss\s*=\s*'([^']+)'", read(P("scripts", "globals", "garrison_data.lua")), re.S):
    garrisonBoss[m.group(1).lower()] = m.group(2)

nms, kinds_seen = [], {}
used_items = set()
popNpcs = {}  # (2026-12-07) (zone script folder, npc file) -> [(NM name, zone id)] it can call, for the drops' uses
# drop rates in tenths of a percent (data/enums/drop_rate.yaml: always 1000, very_common 240, ... ultra_rare 1)
DROP_RATE = {k: int(v) for k, v in re.findall(r"^\s+(\w+):\s+(\d+)", read(P("data", "enums", "drop_rate.yaml")), re.M)}
# for the stats: species attributes (with the modules' patches, as build_mobdb_data.py reads them), job grades and the
# areas CheckSubJobZone lists (read from mobutils.cpp itself)
SPECIES = mobdb.species_table(ROOT)
GRADES = {job: {s: RANK.get(str(g).lower(), 0) for s, g in (row or {}).items()}
          for job, row in ((yaml.safe_load(read(P("data", "grades.yaml"))) or {}).get("grades", {}).get("jobs") or {}).items()}
_mobutils = read(P("src", "map", "utils", "mobutils.cpp"))
_subzones = _mobutils[_mobutils.find("auto CheckSubJobZone("):]
SUB_JOB_ZONES = {z.lower() for z in re.findall(r"ZoneId::(\w+)", _subzones[:_subzones.find("\n}\n")]) if z != "Unknown"}
ERA = era_timers()
ITEM_ENUM = uses_mod.enum_ids(read(P("scripts", "enum", "item.lua")))
# (2.65.0) every item id, for plain item numbers in a ???'s trade check (not all have an xi.item name)
ITEM_IDS = {int(i) for i in re.findall(r"VALUES \((\d+),", read(P("sql", "item_basic.sql")))}
mobDrops = {}  # (2026-12-08) item slug -> [(monster, zone id, rate)] of every placed monster, for the pop items
zones = {}
for folder, zid in enum.items():
    yf = P("data", "zones", folder, "mobs.yaml")
    if not os.path.exists(yf):
        continue
    # (2026-12-05) with the patches of the modules modules/init.txt loads (RFC 7396, as the server merges them): a
    # module can change a slot's chance or cooldown, a respawn or the drops (Valkurm Emperor's one-hour cooldown)
    d = mobdb.load_merged(ROOT, ["zones", folder, "mobs.yaml"]) or {}
    templates = d.get("templates") or {}
    spawns = d.get("spawns") or {}
    slots = d.get("slots") or []
    zscript = scriptName.get(zid) or folder
    zones[zid] = {"name": area_name(zscript), "exp": expansion(zid, folder), "open": zid in enabled}
    zdir = P("scripts", "zones", zscript)
    ztype = (yaml.safe_load(read(P("data", "zones", folder, "zone.yaml"))) or {}).get("type") or []
    ids = read(os.path.join(zdir, "IDs.lua"))
    regions = mobdb.load_merged(ROOT, ["zones", folder, "regions.yaml"]).get("regions") or {}
    keyName = {m.group(1): m.group(2) for m in re.finditer(r"(\w+)\s*=\s*Get(?:FirstID|TableOfIDs)\(\s*'([^']+)'", ids)}

    spawnOf = {}  # template -> [spawn entries]
    for sid, s in spawns.items():
        if isinstance(s, dict) and s.get("template"):
            spawnOf.setdefault(s["template"], []).append((int(sid), s))
    templateOfId = {sid: s.get("template") for sid, s in spawns.items() if isinstance(s, dict)}

    def made(s):
        """(2.67.1) whether the map server makes this spawn: it needs a spot (at), an area (region) or a route (path,
        circuit). One with none only keeps its id free for scripts (zoneutils InsertMobs skips it), so it never exists.
        Not in an instanced area: an instance takes its monsters from the database (instance_loader.cpp), not this file."""
        return "instanced" in ztype or any(s.get(k) is not None for k in ("at", "region", "path", "circuit"))

    def respawn_of(mid):
        """A spawn's respawn wait in seconds: its own spawn attributes, else its template's (None when neither sets it)."""
        s = spawns.get(mid) or spawns.get(str(mid)) or {}
        own = ((s.get("attributes") or {}).get("spawn") or {}).get("respawn")
        if own is not None:
            return own
        tm = templates.get(s.get("template")) or {}
        return ((tm.get("attributes") or {}).get("spawn") or {}).get("respawn")

    def spawn_attr(tm, entries):
        a = ((tm.get("attributes") or {}).get("spawn") or {})
        types, respawn, window = set(a.get("type") or []), a.get("respawn"), a.get("window")
        for _, s in entries:
            sa = ((s.get("attributes") or {}).get("spawn") or {})
            types |= set(sa.get("type") or [])
            respawn = sa.get("respawn", respawn)
            window = sa.get("window", window)
        return sorted(types) or ["normal"], respawn, window

    def hours_of(types, window):
        """(2.67.0) the game hours it may be out, [start, end) as the map server's spawn handler reads them: its own
        window, else at_night 20-4, at_evening 18-6; None when any hour will do"""
        if window:
            return [int(window.get("start", 0)), int(window.get("end", 0))]
        if "at_night" in types:
            return [20, 4]
        if "at_evening" in types:
            return [18, 6]
        return None

    def hours_of_id(mid):
        """(2.67.0) one spawn's hours (a placeholder's): its own spawn attributes over its template's"""
        s = spawns.get(mid) or spawns.get(str(mid)) or {}
        tm = templates.get(s.get("template")) or {}
        types, _, window = spawn_attr(tm, [(mid, s)])
        return hours_of(types, window)

    # placeholder (phOnDespawn) calls and other references in this zone
    phCalls, popRefs, mobSpawnRefs, looseSpawnRefs = {}, {}, {}, {}
    # (2026-12-06) the mob ids of each NM's placeholders, for their live positions on the NMs tab's maps: the slot
    # mates of a slot lottery, every spawn that runs the placeholder script of a script lottery
    phIds = {}
    idsOfScript = {}
    for sid, s in spawns.items():
        if isinstance(s, dict) and (s.get("script") or s.get("template")):
            idsOfScript.setdefault(s.get("script") or s.get("template"), []).append(int(sid))
    scriptOfId = {mid: script for script, mids in idsOfScript.items() for mid in mids}
    keyFirst = {k: min(idsOfScript[v]) for k, v in keyName.items() if idsOfScript.get(v)}
    for f in glob.glob(os.path.join(zdir, "mobs", "*.lua")):
        src = read(f); caller = os.path.basename(f)[:-4]
        consts = local_consts(src)
        for m in re.finditer(r"xi\.mob\.phOnDespawn\s*\(", src):
            a = call_args(src, m.end() - 1)
            if len(a) < 4:
                continue
            target = re.findall(r"ID\.mob\.(\w+)", a[1])
            chance, cooldown = ev(a[2], consts), ev(a[3], consts)
            params = a[4] if len(a) > 4 else ""
            for key in target:
                nm = keyName.get(key)
                if nm:
                    phIds.setdefault(nm, set()).update(idsOfScript.get(caller, []))
                    phCalls.setdefault(nm, []).append({"ph": caller, "chance": chance, "cooldown": cooldown,
                                                       "night": "nightOnly" in params, "day": "dayOnly" in params,
                                                       "immediate": "immediate" in params})
        for m in re.finditer(r"SpawnMob\s*\(\s*ID\.mob\.(\w+)", src):
            nm = keyName.get(m.group(1))
            if nm and nm != caller:
                mobSpawnRefs.setdefault(nm, set()).add(caller)
        # (2.72.1, 2.74.0) a monster that spawns other mobs by number rather than by name: the mob a few ids from its
        # own (Weeping Willow: local lumberJackID = mob:getID() + 6 ... SpawnMob(lumberJackID); Gigaplasm: local
        # mobId = mob:getID() ... SpawnMob(mobId + 1)), or its pets as ID.mob.KEY + N (Bomb Queen, Mother Globe,
        # Vrtra), or a run of them (for i = ID.mob.JAILER_OF_LOVE + 1, ID.mob.JAILER_OF_LOVE + 27 do). Counted
        # only in a script that spawns something, and used only for an NM nothing else explains (looseSpawnRefs)
        if re.search(r"SpawnMob\s*\(|callPets\s*\(|spawnPet\s*\(", src):
            for mid in looseTargets(src, idsOfScript.get(caller, []), keyFirst):
                nm = scriptOfId.get(mid)
                if nm and nm != caller:
                    looseSpawnRefs.setdefault(nm, set()).add(caller)
    for f in glob.glob(os.path.join(zdir, "npcs", "*.lua")):
        src = read(f); npc = os.path.basename(f)[:-4]
        # (2.65.0) and the Abyssea ??? (xi.abyssea.qmOnTrade / qmOnTrigger), which call their NM themselves
        if not re.search(r"popFromQM|SpawnMob|abyssea\.qmOn(?:Trade|Trigger)", src):
            continue
        # (2026-12-07) the items its onTrade takes (not the ones it only names, like a reward); (2.65.0) with plain
        # item numbers in a trade check (npcUtil.tradeHas(trade, { 1186, { 1187, 3 } })), kept as numbers
        bodies = "\n".join(uses_mod.trade_bodies(src))
        items = sorted(set(re.findall(r"xi\.item\.(\w+)", bodies)))
        items += sorted({int(n) for args in uses_mod.TRADE_CALL.findall(bodies) for n in uses_mod.NUMBER.findall(args)
                         if int(n) in ITEM_IDS})
        # (2.65.0) the key items it needs: the server writes xi.keyItem.NAME (never xi.ki.NAME, which this looked for
        # before), checked with hasKeyItem (not one it must not have, nor one it gives) or listed to an Abyssea ???
        kis = re.findall(r"(?<!not )(?<![\w.:])\w+:hasKeyItem\(\s*xi\.keyItem\.(\w+)", src)
        for args in re.findall(r"abyssea\.qmOnTrigger\s*\(([^)]*)\)", src):
            kis += re.findall(r"xi\.keyItem\.(\w+)", args)
        kis = sorted(set(kis))
        # (2026-12-08) a ??? that calls one of two NMs by the item traded (Behemoth / King Behemoth): each NM gets
        # only the item checked right before its popFromQM
        paired = {}
        for pm in re.finditer(r"xi\.item\.(\w+)\s*\)\s*and\s*npcUtil\.popFromQM\s*\([^)]*?ID\.mob\.(\w+)", bodies):
            paired.setdefault(pm.group(2), []).append(pm.group(1))
        # (2.67.1) in a fixed order: a set's order changes between runs, and with it a pop item's list of NMs
        for key in sorted(set(re.findall(r"ID\.mob\.(\w+)", src))):
            nm = keyName.get(key)
            if nm:
                own = sorted(set(paired[key])) if key in paired else items
                popRefs.setdefault(nm, []).append({"npc": npc, "items": own[:4], "kis": kis[:3]})
                # (2026-12-08) with the items that call this NM there, so a drop's use names only its own NM
                popNpcs.setdefault((zscript, npc), []).append((nm.replace("_", " "), zid, frozenset(
                    ITEM_ENUM[i] for i in paired[key] if i in ITEM_ENUM) if key in paired else None))
    # (2.80.1) the NMs a quest's NPC calls here: where and with what, and the quests (A Moral Manifest's Stone Lid
    # calls the Altar Room's seven Yagudo NMs since the quest moved into its own file)
    questPops, questsOf = {}, {}
    for c in QUEST_CALLS.get(folder.lower(), []):
        if c["off"]:
            first = keyFirst.get(c["key"])
            nm = (templateOfId.get(first + c["off"]) or templateOfId.get(str(first + c["off"]))) if first else None
        else:
            nm = keyName.get(c["key"])
        if not nm:
            continue
        pop = {"npc": c["npc"], "items": c["items"][:4], "kis": c["kis"][:3]}
        if pop not in questPops.setdefault(nm, []):
            questPops[nm].append(pop)
        if c["quest"] not in questsOf.setdefault(nm, []):
            questsOf[nm].append(c["quest"])
    refsBy = {}  # NM name -> set of 'npcs' / 'mobs' / 'zone'
    nameKeys = {}
    for k, v in keyName.items():
        nameKeys.setdefault(v, set()).add(k)
    for f in glob.glob(os.path.join(zdir, "**", "*.lua"), recursive=True):
        if os.path.basename(f) == "IDs.lua":
            continue
        src = read(f)
        rel = os.path.relpath(f, zdir).replace(os.sep, "/")
        where = "npcs" if rel.startswith("npcs/") else "mobs" if rel.startswith("mobs/") else "zone"
        for key in set(re.findall(r"ID\.mob\.(\w+)", src)):
            nm = keyName.get(key)
            if nm and not (where == "mobs" and rel == "mobs/%s.lua" % nm):
                refsBy.setdefault(nm, set()).add(where)
    zone_src = read(os.path.join(zdir, "Zone.lua"))
    zone_refs = {keyName.get(k) for k in re.findall(r"ID\.mob\.(\w+)", zone_src)}
    # (2026-12-03) which of the area script's functions name each NM (onGameHour, onZoneWeatherChange...)
    zone_fns = {}
    for fm in re.finditer(r"zoneObject\.(\w+)\s*=\s*function(.*?)\nend\b", zone_src, re.S):
        for k in set(re.findall(r"ID\.mob\.(\w+)", fm.group(2))):
            if keyName.get(k):
                zone_fns.setdefault(keyName[k], []).append(fm.group(1))

    # slot lotteries
    slotInfo = {}
    phLevels = {}   # NM template -> placeholder template -> [[lo, hi], ...] of its slot mates
    for sl in slots:
        members = (sl or {}).get("members") or {}
        for mid, md in members.items():
            md = md or {}
            if md.get("chance"):
                t = templateOfId.get(mid) or templateOfId.get(str(mid))
                phs, waits = [], []
                for oid in members:
                    if oid != mid:
                        pt = templateOfId.get(oid) or templateOfId.get(str(oid))
                        if pt and pt != templateOfId.get(mid):
                            phs.append(pt)
                            if t:
                                phIds.setdefault(t, set()).add(int(oid))
                            # (2026-12-05) the slot mate's own level, for the NM card's Placeholder line
                            lv = level_range([(oid, spawns.get(oid) or spawns.get(str(oid)) or {})])
                            if lv:
                                phLevels.setdefault(t, {}).setdefault(pt, []).append(lv)
                            if respawn_of(oid):
                                waits.append(respawn_of(oid))
                if t:
                    # (2026-12-05) "wait": how long after a placeholder's kill the slot comes back and rolls (the
                    # placeholder's own respawn); "respawn": the same after the NM's own kill
                    info = {"chance": md.get("chance"), "cooldown": md.get("cooldown") or 0, "ph": phs}
                    if waits:
                        info["wait"] = [min(waits), max(waits)]
                    if respawn_of(mid):
                        info["respawn"] = respawn_of(mid)
                    slotInfo.setdefault(t, []).append(info)

    garrisonIds = set()
    boss = garrisonBoss.get(folder)
    if boss:
        for sid, _ in spawnOf.get(boss, []):
            garrisonIds |= set(range(sid - 8, sid + 1))

    for name, tm in templates.items():
        if not isinstance(tm, dict):
            continue
        # (2.67.1, user 2026-12-14: Lanky Lenglen said Timed and "placed by a script" at once) only the spawns the
        # server makes; a template whose every spawn has no spot never exists and is listed as never spawning
        entries = [e for e in spawnOf.get(name, []) if made(e[1])]
        nowhere = not entries and bool(spawnOf.get(name))
        if nowhere:
            entries = spawnOf[name]
        if entries and not nowhere:
            for dr in (tm.get("loot") or {}).get("drops") or []:
                dr = dr or {}
                rate = DROP_RATE.get(dr.get("chance"), dr.get("chance") if isinstance(dr.get("chance"), (int, float)) else 0)
                group = dr.get("one_of") if isinstance(dr.get("one_of"), dict) else {dr.get("item"): 1}
                total = sum(w for w in group.values() if isinstance(w, (int, float))) or 1
                for slug, w in group.items():
                    if slug and isinstance(w, (int, float)):
                        mobDrops.setdefault(slug, []).append((name, zid, round(rate * w / total, 1)))
        types, respawn, window = spawn_attr(tm, entries)
        notorious = "notorious" in (tm.get("type") or [])
        src = read(os.path.join(zdir, "mobs", name + ".lua"))
        # (2026-12-13) or the script its spawns name: ZaDha_Adamantking_QD runs mobs/ZaDha_Adamantking.lua, and without
        # it the NM was "unused" and hidden. Only a script no other monster of the area is named after (Vee Ladu the
        # Titterer 2 is four copies of Vee Ladu, listed already), and one that sets when it comes back (a [POP] server
        # variable or a respawn time when it leaves): other copies run by a script (Pandemonium Warden 2-7, an avatar's
        # pet, the Gargoyle 5158 set) stay as they were, out of the open-world lists
        for script in sorted({e.get("script") for _, e in entries if isinstance(e, dict) and e.get("script")} - {name}):
            other = read(os.path.join(zdir, "mobs", script + ".lua")) if script not in templates else ""
            if not src and re.search(r"'\[POP\]|setRespawnTime", fn_body(other, "onMobDespawn")):
                src = other
        init, desp = fn_body(src, "onMobInitialize"), fn_body(src, "onMobDespawn")
        consts = local_consts(src)
        timer = None
        # (2026-12-03) any receiver, as Odqan's twins (odqan2:setRespawnTime(respawnTime)), and a local set in the same
        # function (local respawnTime = math.randomInt(7200, 18000))
        # Another receiver counts only with a real range: a placeholder given back its own timer
        # (ph:setRespawnTime(GetMobRespawnTime(...)), as Noble Mold) is not the NM's timer.
        for m in re.finditer(r"\b(\w+):setRespawnTime\s*\(", desp):
            arg = call_args(desp, m.end() - 1)[0]
            lm = re.search(r"local\s+%s\s*=\s*([^\n]+)" % re.escape(arg), desp) if re.fullmatch(r"\w+", arg) else None
            if lm:
                arg = re.sub(r"\s*--.*$", "", lm.group(1))
            value = ev(arg, consts)
            if m.group(1) == "mob" or value:
                timer = value or "script"
                break
        first = None
        m = re.search(r"\bmob:setRespawnTime\s*\(", init)
        if m:
            first = ev(call_args(init, m.end() - 1)[0], consts) or "script"
        popVar = None
        m = re.search(r"SetServerVariable\(\s*'\[POP\][^']*'\s*,\s*GetSystemTime\(\)\s*\+\s*([^)]+)\)", desp)
        if m:
            popVar = ev(m.group(1), consts)
        # (2.65.1, user 2026-12-13: "Puroboros in Crawlers' Nest is not a NM") only monsters the zone data marks
        # notorious. A plain monster with a long respawn (Puroboros, Anemone, Foul Meat, Goblin Gruel, the Ghelsba Orcs)
        # is no longer listed.
        if not notorious:
            continue
        if not entries:
            continue  # a template nothing places

        # (every spawn at [1, 1, 1]: a script places it, as Voidwatch NMs; a respawn in the zone data alone is not a timer)
        unplaced = all(isinstance(e.get("at"), list) and abs(e["at"][0]) < 2 and abs(e["at"][2]) < 2 for _, e in entries)

        cond = []
        if "at_night" in types: cond.append("night only")
        if "at_evening" in types: cond.append("evening only")
        if "weather" in types: cond.append("in its weather")
        if "fog" in types: cond.append("in fog")
        if "moonphase" in types: cond.append("by moon phase")
        if window: cond.append("Vana'diel %02d:00-%02d:00" % (window.get("start", 0), window.get("end", 0)))

        rec = {"zone": zid, "name": name.replace("_", " "), "ids": [sid for sid, _ in entries], "types": types,
               "cond": cond, "species": tm.get("species") or "", "jobs": ((tm.get("attributes") or {}).get("jobs") or [])[:2],
               "lvl": level_range(entries), "spawn": [p for p in (spawn_place(sid, s, regions) for sid, s in entries) if p]}
        # (2.67.0, user 2026-12-13: "add the game clock") the game hours it may come out in, for the page's clock
        hours = hours_of(types, window)
        if hours:
            rec["hours"] = hours
        # (2026-12-03) the details: HP / MP when the zone data sets them, behaviour, drops and steal
        attrs = tm.get("attributes") or {}
        stats = attrs.get("stats") or {}
        for key in ("hp", "mp"):
            if stats.get(key):
                rec[key] = stats[key]
        behave = [k for k in ("aggressive", "links", "true_detection") if (attrs.get("behaviors") or {}).get(k)]
        if behave:
            rec["behave"] = behave
        if attrs.get("detects"):
            rec["detects"] = attrs["detects"]
        loot = tm.get("loot") or {}
        drops = []
        for dr in loot.get("drops") or []:
            dr = dr or {}
            chance = dr.get("chance")
            rate = DROP_RATE.get(chance, chance if isinstance(chance, (int, float)) else 0)
            if dr.get("item"):
                drops.append([dr["item"], rate])
                used_items.add(dr["item"])
            elif isinstance(dr.get("one_of"), dict):
                drops.append([None, rate, [[k, w] for k, w in dr["one_of"].items()]])
                used_items.update(dr["one_of"])
        if drops:
            rec["drops"] = drops
        if loot.get("steal"):
            rec["steal"] = loot["steal"] if isinstance(loot["steal"], list) else [loot["steal"]]
            used_items.update(rec["steal"])
        # (2026-12-03) jobs and base stats: the species' attributes (ecosystem > family > species) under the template's
        merged = mobdb.merge_attrs((SPECIES.get(tm.get("species")) or (None, {}))[1], attrs)
        jobs = [str(j).lower() for j in (merged.get("jobs") or [])][:2]
        rec["jobs"] = (jobs + ["war", "war"])[:2] if jobs else ["war", "war"]
        rec["job_default"] = not jobs
        letters = merged.get("stats") or {}
        ranks = [RANK.get(str(letters.get(s, "c")).lower(), 3) for s in STATS]
        if rec["lvl"]:
            sub_zone = folder.replace("_", "").lower() in SUB_JOB_ZONES
            rec["stat"] = {"lo": mob_stats(ranks, GRADES, rec["jobs"][0], rec["jobs"][1], rec["lvl"][0], sub_zone),
                           "hi": mob_stats(ranks, GRADES, rec["jobs"][0], rec["jobs"][1], rec["lvl"][1], sub_zone),
                           "ranks": "".join("?abcdefg"[r] for r in ranks)}
        if tm.get("content") and tm.get("content") != "none":
            rec["content"] = tm["content"]  # the content it came with (rotz, wotg, abyssea, rov...), over its area's
        if nowhere:
            kind = "unused"
            rec["time"] = {"nowhere": True}
        elif name in KINGS and folder in ("dragons_aery", "valley_of_sorrows", "behemoths_dominion"):
            kind = "king"
            # (2026-12-08) and the ??? and item that call it when Land Kings on a timer is off
            rec["time"] = {"window": [75600, 86400], "pops": popRefs.get(name, [])}
        elif "xi.voidwalker." in src:
            # (2026-12-03) Voidwalker NMs: sensed with an Abyssite (Assai Nybaem, Ru'Lude Gardens) and /heal, placed
            # by voidwalker.lua (their spawns are at [1, 1, 1]); main.ENABLE_VOIDWALKER switches it
            kind = "voidwalker"
            rec["time"] = {}
        elif "dynamis" in ztype or "instanced" in ztype or re.search(r"dynamis|limbus|temenos|apollyon|nyzul|salvage|einherjar|hazhalm|walk_of_echoes|remnants", folder):
            kind = "instance"
            rec["time"] = {}
        elif name in slotInfo or name in phCalls or "phList" in src or "lottery" in types:
            kind = "lottery"
            rec["time"] = {"slots": slotInfo.get(name, []), "calls": phCalls.get(name, [])}
            # (2026-12-05) each placeholder's level: a slot mate's own, a script placeholder's from all its spawns
            phLv = {p: [min(r[0] for r in rs), max(r[1] for r in rs)] for p, rs in phLevels.get(name, {}).items()}
            for c in rec["time"]["calls"]:
                lv = level_range(spawnOf.get(c["ph"], []))
                if lv and c["ph"] not in phLv:
                    phLv[c["ph"]] = lv
            if phLv:
                rec["ph_lvl"] = phLv
            if phIds.get(name):
                rec["ph_ids"] = sorted(phIds[name] - set(int(i) for i in rec["ids"]))
                # (2.67.0) the hours its placeholders may be out in, when every one of them has some: a placeholder
                # sent away at the end of its hours is not killed, so it opens no roll (Black Triple Stars' Midnight
                # Wings leave at 04:00, two game hours before the NM's own 06:00)
                phHours = [hours_of_id(mid) for mid in rec["ph_ids"]]
                if phHours and all(phHours):
                    rec["ph_hours"] = sorted({tuple(h) for h in phHours})
        elif popVar is not None:
            kind = "timed"
            rec["time"] = {"timer": popVar, "data": None, "first": None, "serverVar": True}
        elif timer is not None or (respawn and "normal" in types and not set(types) & {"scripted", "windowed"} and not unplaced) or (
                "scripted" in types and first is not None):
            kind = "timed" if not cond else "condition"
            rec["time"] = {"timer": timer, "data": respawn, "first": first}
        elif cond and not set(types) & {"scripted"} and not unplaced:
            kind = "condition"
            rec["time"] = {"data": respawn}
        elif name in popRefs:
            kind = "forcepop"
            rec["time"] = {"pops": popRefs[name], "popVar": popVar}
        elif zscript in bf_text:
            kind = "battlefield"
            rec["time"] = {}
        elif any(sid in garrisonIds for sid, _ in entries) or ("scripted" in types and re.search(
                r"^(Theoyagudo|Demisahagin|Halforc|Hobgoblin|Metaquadav|Gigas|Contantican|Antican|Orcish|Yagudo|Goblin|Quadav|Sahagin|Tonberry|Demon|Mamool_Ja|Troll|Lamia|Kindred)_"
                r"(Warrior|Monk|White_Mage|Black_Mage|Red_Mage|Thief|Paladin|Dark_Knight|Beastmaster|Bard|Ranger|Samurai|Ninja|Dragoon|Summoner)$", name)):
            kind = "system"
            rec["time"] = {"system": "Conquest Garrison wave"}
        elif name == "Mimic" or name.startswith("Mimic_"):
            kind = "system"
            rec["time"] = {"system": "Treasure chest or coffer Mimic"}
        elif "Besieged" in name or (folder == "al_zahbi" and "scripted" in types):
            kind = "system"
            rec["time"] = {"system": "Besieged"}
        elif "npcs" in refsBy.get(name, ()):
            kind = "forcepop"
            rec["time"] = {"pops": [], "popVar": popVar, "loose": True}
        elif name in mobSpawnRefs or name in zone_refs or refsBy.get(name):
            kind = "linked"
            rec["time"] = {"by": sorted(x.replace("_", " ") for x in mobSpawnRefs.get(name, []))[:4], "zoneScript": name in zone_refs}
            if zone_fns.get(name):
                rec["time"]["zoneFns"] = zone_fns[name]
        elif name in questPops or re.search(r"\b%s\b" % re.escape(name), quest_text):
            kind = "quest"
            rec["time"] = {}
            if name in questPops:
                # (2.80.1) the quests that call it, and the NPC and what it needs, as a ???'s pops
                rec["time"] = {"quests": questsOf[name][:3], "pops": questPops[name][:4]}
        elif name in looseSpawnRefs:
            kind = "linked"
            rec["time"] = {"by": sorted(x.replace("_", " ") for x in looseSpawnRefs[name])[:4], "zoneScript": False}
        elif not src and "scripted" in types:
            kind = "unused"
            rec["time"] = {}
        elif "normal" in types and not set(types) & {"scripted", "windowed"} and not unplaced:
            kind = "timed"
            rec["time"] = {"timer": None, "data": respawn, "first": first}
        else:
            kind = "other"
            rec["time"] = {}
        rec["kind"] = kind
        for key, value in HOW.get("%d:%s" % (zid, rec["name"]), {}).items():
            if key in ("how", "note"):
                rec[key] = value
            # (2.74.0) who spawns it, read by hand when the script finds it by a sum the tracing can't follow
            # (Macroplasm: SpawnMob(mobId + offset + 1)) or names one that only checks on it (Leshy, Defoliate Leshy)
            if key == "by":
                kind = rec["kind"] = "linked"
                rec["time"] = {"by": value, "zoneScript": False}
        era = ERA.get((zscript.lower(), name.lower()))
        if era:
            rec["era"] = era
        if popVar and kind != "forcepop":
            rec["time"]["popVar"] = popVar
        nms.append(rec)

nms.sort(key=lambda n: (n["zone"], n["name"]))
used = {n["zone"] for n in nms}

# the items NMs drop or have stolen: [id, Japanese name, kind (equip / weapon / item), rare, ex, level, jobs, slot]
# (2026-12-07) item_equipment is matched by item id: its name column is the short name (katayama, dst._codpiece)
equip = {}
for m in re.finditer(r"VALUES \((\d+),'([^']*)',(\d+),(\d+),(\d+),\d+,\d+,\d+,(\d+),", read(P("sql", "item_equipment.sql"))):
    equip[int(m.group(1))] = (int(m.group(3)), int(m.group(5)), int(m.group(6)))
items = {}
ITEM_ROWS = list(re.finditer(r"VALUES \((\d+),\d+,'([^']*)','[^']*','([^']*)',@(\w+),\d+,([^,]*),", read(P("sql", "item_basic.sql"))))
# (2.80.1) a name two rows share (bastore_sardine 4360 and 5792 since December 2026) is the first row's; every id
# keeps its own name
SLUG_IDS = {}
for m in ITEM_ROWS:
    SLUG_IDS.setdefault(m.group(2), int(m.group(1)))
SLUG_OF = {int(m.group(1)): m.group(2) for m in ITEM_ROWS}
# (2026-12-08) the pop items by their item_basic name (the ??? scripts give xi.item names), kept in items as well
pop_slugs = set()
for n in nms:
    for p in (n.get("time") or {}).get("pops") or []:
        p["items"] = [SLUG_OF.get(x if isinstance(x, int) else ITEM_ENUM.get(x)) or str(x).lower() for x in p["items"]]
        pop_slugs.update(p["items"])
used_items |= pop_slugs
def item_row(m):
    """An item_basic row as nm_data.json's items row"""
    flags = m.group(5)
    kind = {"EQUIPMENT_TYPE": "equip", "WEAPON_TYPE": "weapon"}.get(m.group(4), "item")
    lvl, jobs, slot = equip.get(int(m.group(1)), (0, 0, 0))
    return [int(m.group(1)), m.group(3), kind, int("FLAG_RARE" in flags), int("FLAG_EX" in flags), lvl, jobs, slot]


for m in ITEM_ROWS:
    if m.group(2) in used_items and m.group(2) not in items:
        items[m.group(2)] = item_row(m)
# (2026-12-07) what each of those items is used for: the NM it calls at a ???, quests, missions, battlefields, trades
nm_names = {(n["zone"], n["name"]) for n in nms}
pops = {k: [(nm, z, own) for nm, z, own in dict.fromkeys(v) if (z, nm) in nm_names] for k, v in popNpcs.items()}
item_ids = {row[0]: slug for slug, row in items.items()}
all_uses = uses_mod.scan(ROOT, uses_mod.enum_ids(read(P("scripts", "enum", "item.lua"))), area_name,
                         {k: v for k, v in pops.items() if v}, known_ids=set(item_ids), read=read,
                         quests=uses_mod.quest_table(read(P("scripts", "globals", "quests.lua"))))
uses = {item_ids[i]: u for i, u in all_uses.items() if i in item_ids}
# (2.79.0) a trade's summary names its items as [id, slug], as the recipes do (the card's names come from the client)
for rows in uses.values():
    for u in rows:
        if u and isinstance(u[-1], dict):
            for k in ("w", "r"):
                if k in u[-1]:
                    u[-1][k] = [[i, SLUG_OF.get(i, "")] for i in u[-1][k]]
# (2.80.0) and keeps those items too (the card links them, with their gear in the hover box)
ROW_OF = {}
for m in ITEM_ROWS:
    ROW_OF.setdefault(m.group(2), m)
for rows in uses.values():
    for u in rows:
        if u and isinstance(u[-1], dict):
            for _, slug in (u[-1].get("w") or []) + (u[-1].get("r") or []):
                if slug and slug not in items and slug in ROW_OF:
                    items[slug] = item_row(ROW_OF[slug])
# (2026-12-08) where to get each pop item: drops, battlefields, recipes, shops, fishing, item boxes
all_area = {zid: area_name(scriptName.get(zid) or folder) for folder, zid in enum.items()}
by_id = {}
for slug, rows in mobDrops.items():
    if slug in pop_slugs and slug in SLUG_IDS:
        by_id[SLUG_IDS[slug]] = rows
found = sources_mod.scan(ROOT, ITEM_ENUM, area_name, {SLUG_IDS[s] for s in pop_slugs if s in SLUG_IDS}, by_id,
                         all_area, SLUG_IDS)
sources = {}
for iid, rows in found.items():
    out, drops = [], 0
    for r in rows:
        if r[0] == "drop":
            drops += 1
            if drops > sources_mod.MAX_DROPS:
                continue
            r = r + [all_area.get(r[2], "")]
        elif r[0] in ("craft", "desynth"):
            r = r[:3] + [[[i, SLUG_OF.get(i, "")] for i in r[3]]]
        elif r[0] == "box":
            r = ["box", [r[1], SLUG_OF.get(r[1], "")]]
        out.append(r)
    if drops > sources_mod.MAX_DROPS:
        out.append(["more", "drop", drops - sources_mod.MAX_DROPS])
    sources[SLUG_OF[iid]] = out
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write('{"note": "Made by tools/make_nm_data.py from the server zone data and scripts. Do not edit.",\n')
    f.write(' "zones": {\n')
    f.write(",\n".join('  "%d": %s' % (z, json.dumps(zones[z], ensure_ascii=True)) for z in sorted(used)))
    f.write('\n },\n "items": {\n')
    f.write(",\n".join('  "%s": %s' % (k, json.dumps(items[k], ensure_ascii=True)) for k in sorted(items)))
    f.write('\n },\n "uses": {\n')
    f.write(",\n".join('  "%s": %s' % (k, json.dumps(uses[k], ensure_ascii=True)) for k in sorted(uses)))
    f.write('\n },\n "sources": {\n')
    f.write(",\n".join('  "%s": %s' % (k, json.dumps(sources[k], ensure_ascii=True)) for k in sorted(sources)))
    f.write('\n },\n "nms": [\n')
    f.write(",\n".join("  " + json.dumps(n, ensure_ascii=True, separators=(",", ":")) for n in nms))
    f.write("\n]}\n")
from collections import Counter
print("%d NMs in %d areas -> %s (%d KB)" % (len(nms), len(used), OUT, os.path.getsize(OUT) // 1024))
print(Counter(n["kind"] for n in nms))
