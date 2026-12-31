"""The NMs tab: every notorious monster, where it spawns, its level and how it spawns, with what was seen of it.

Where the data comes from:
  * world_monitor/nm_data.json: each NM's kind (how it spawns), level, family, jobs, mob ids, spawn areas, times and
    placeholders.
  * <data folder>/log/nm_events.jsonl, written by the add-on: one line per NM that came, was defeated (and who by),
    dropped something or knocked you out. Only its end is read.
  * where the program has a game server to read: its settings, <server>/log/nm_status.json (which NMs are up, asked for
    by writing the time into nm_status.want) and the timers it keeps in its database ("[NMT]<id>" > 0 when it is due,
    -1 waiting its turn, -2 up; "[NML]<id>" and "[NMC]<id>" lottery cooldown ends; "[NMT]beat" last save).

The NM checklist is the player's own: which NMs they have beaten, how many times, and which of each NM's drops they
got. It is kept in nm_checklist.json (paths.store), never replaced by an update, keyed "<zone>:<name>" so it survives a new nm_data.json.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time

import world_monitor_paths as paths
import world_monitor_site as site

HERE = paths.HERE
DATA_FILE = os.path.join(HERE, "world_monitor", "nm_data.json")
FLOORS_FILE = os.path.join(HERE, "world_monitor", "nm_floors.json")
CHECKLIST_NAME = "nm_checklist.json"   # your own marks
# (2026-12-05) every NM kill and drop the NM log has seen, kept for good (the log itself is cut when large):
# beside the checklist
HISTORY_NAME = "nm_history.json"
HISTORY_SHOWN = 200   # the newest kills / drops an NM's card is sent
KILLS_MOST = 99999
LIVE_STALE_S = 30           # the server writes every 10 s while asked

# the kinds, in the order the page lists them, and which are out in the open world
KINDS = ["king", "timed", "condition", "lottery", "forcepop", "linked", "quest", "system", "other", "voidwalker",
         "battlefield", "instance", "unused"]
OPEN_WORLD = {"king", "timed", "condition", "lottery", "forcepop", "linked", "quest", "system", "other"}
# The releases, in order: (id, English name, Japanese name, RULES switch, release in Japan as precise as could be
# checked). An NM came with its area's expansion unless the zone data tags its monster with later content
# ("content: wotg" on a template in an original area, say), which then counts.
EXPANSIONS = [
    ("orig", "Original", "ファイナルファンタジーXI", None, "16 May 2002"),
    ("rotz", "Rise of the Zilart", "ジラートの幻影", "ENABLE_ROTZ", "17 Apr 2003"),
    ("cop", "Chains of Promathia", "プロマシアの呪縛", "ENABLE_COP", "Sep 2004"),
    ("toau", "Treasures of Aht Urhgan", "アトルガンの秘宝", "ENABLE_TOAU", "20 Apr 2006"),
    ("wotg", "Wings of the Goddess", "アルタナの神兵", "ENABLE_WOTG", "22 Nov 2007"),
    ("acp", "A Crystalline Prophecy", "石の見る夢", "ENABLE_ACP", "Apr 2009"),
    ("amk", "A Moogle Kupo d'Etat", "戦慄！モグ祭りの夜", "ENABLE_AMK", "2009"),
    ("asa", "A Shantotto Ascension", "シャントット帝国の陰謀", "ENABLE_ASA", "2009"),
    ("abyssea", "Abyssea", "禁断の地アビセア", "ENABLE_ABYSSEA", "2010"),
    ("soa", "Seekers of Adoulin+", "アドゥリンの魔境", "ENABLE_SOA", "2013"),
    ("rov", "Rhapsodies of Vana'diel", "ヴァナ・ディールの星唄", "ENABLE_ROV", "May 2015"),
    ("tvr", "The Voracious Resurgence", "蝕世のエンブリオ", "ENABLE_TVR", "2020"),
]
# NMs and areas that a version update added after their expansion came out (2026-12-03), each checked in BG-Wiki's
# "The History of Final Fantasy XI" page for that year: (date, what the update added, that page). The Added line shows
# these over the expansion's date: an NM's own entry first, else its area's (not for an NM tagged with later content,
# which keeps that content's date). The NM still counts under its expansion for the filters, because that is what a
# player needs to own. Vrtra, say, is in an Original area, so the area's date said 2002 although the wyrm came in 2004.
# The three kings (Nidhogg, King Behemoth, Aspidochelone) come from the Japanese "FFXI shi" history instead: BG-Wiki
# claims both Jul and Dec 2003, the Japanese page puts them in Dec 2003 with the Abjurations, and all three drop
# Abjurations, which came then. Fafnir and Adamantoise keep Zilart's date: their areas are reached through Zilart
# areas, and the Japanese page has "many HNMs in the new areas" in Zilart's pre-patch (15 Apr 2003).
# Not dated here because nothing clear was found: Taisaijin ("later on in 2005"), Serket in Ghoyu's Reverie.
# A row is (key, date, what it added) and, when it was not checked in BG-Wiki's page for that year, its source.
_HISTORY = "https://www.bg-wiki.com/ffxi/The_History_of_Final_Fantasy_XI/%s"
UPDATES = {row[0]: (row[1], row[2], row[3] if len(row) > 3 else _HISTORY % row[1][-4:]) for row in [
    ("hnm", "12 Sep 2002", "high-level NMs such as Behemoth"),
    ("serket", "19 Dec 2002", "Serket"),
    ("lv75", "16 Dec 2003", "the four gods of the sky and Kirin"),
    ("kings", "16 Dec 2003", "the upper HNMs Nidhogg, King Behemoth and Aspidochelone", "https://wikiwiki.jp/online/Past3"),
    ("dynamis", "26 Feb 2004", "Dynamis in San d'Oria, Bastok, Windurst and Jeuno"),
    ("dynamis2", "22 Apr 2004", "Dynamis - Beaucedine and Dynamis - Xarcabard"),
    ("wyrms", "7 Oct 2004", "the three wyrms Jormungand, Tiamat and Vrtra"),
    ("altaieu", "24 Feb 2005", "Al'Taieu"),
    ("lumoria", "21 Apr 2005", "the Grand Palace of Hu'Xzoi and the Aegis relic quest"),
    ("limbus", "11 Oct 2005", "Limbus: Temenos and Apollyon"),
    ("dreamland", "13 Dec 2005", "Dreamland Dynamis and the battle The Wyrmking Descends"),
    ("tavnazia", "20 Feb 2006", "Dynamis - Tavnazia"),
    ("alzadaal", "25 Jul 2006", "the Ruins of Alzadaal and new Besieged leaders"),
    ("salvage", "19 Dec 2006", "Salvage"),
    ("nyzul", "8 Mar 2007", "Nyzul Isle Investigation"),
    ("einherjar", "6 Jun 2007", "Einherjar"),
    ("znm", "10 Jun 2008", "Zeni NMs and Dark Ixion"),
    ("northlands", "21 Jul 2009", "the amphiptere family"),
]}
AREA_ADDED = {
    185: "dynamis", 186: "dynamis", 187: "dynamis", 188: "dynamis",
    134: "dynamis2", 135: "dynamis2",
    33: "altaieu", 34: "lumoria", 37: "limbus", 38: "limbus",
    39: "dreamland", 40: "dreamland", 41: "dreamland", 42: "tavnazia",
    73: "salvage", 74: "salvage", 75: "salvage", 76: "salvage", 77: "nyzul", 78: "einherjar",
}
NM_ADDED = {key: update for update, keys in [
    ("hnm", ["127:Behemoth"]),
    ("serket", ["200:Serket"]),
    ("kings", ["127:King Behemoth", "128:Aspidochelone", "154:Nidhogg"]),
    ("lv75", ["130:Byakko", "130:Genbu", "130:Seiryu", "130:Suzaku", "178:Kirin"]),
    ("wyrms", ["5:Jormungand", "7:Tiamat", "190:Vrtra", "190:Pey", "190:Iruci", "190:Airi"]),
    ("lumoria", ["24:Amaltheia"]),
    ("dreamland", ["29:Jormungand bv2", "29:Ouryu bv2", "29:Tiamat bv2", "29:Vrtra bv2", "29:Iruci", "29:Airi"]),
    ("alzadaal", ["62:Gurfurlur the Menacing", "54:Medusa"]),
    ("znm", ["51:Vulpangue", "65:Chamrosh", "72:Cheese Hoarder Gigiroon", "51:Iriz Ima", "52:Lividroot Amooshah",
             "65:Iriri Samariri", "72:Armed Gears", "51:Gotoh Zha the Redolent", "52:Dea", "51:Tinnin",
             "61:Brass Borer", "61:Claret", "72:Ob", "61:Anantaboga", "62:Reacton", "62:Dextrose", "68:Nosferatu",
             "61:Khromasoul Bhurborlor", "62:Achamoth", "61:Sarameya", "54:Velionis", "54:Lil Apkallu", "68:Chigre",
             "72:Wulgaru", "54:Zareehkl the Jubilant", "79:Verdelet", "79:Mahjlaef the Paintorn",
             "79:Experimental Lamia", "54:Nuhn", "79:Tyger", "68:Pandemonium Warden",
             "81:Dark Ixion", "82:Dark Ixion", "84:Dark Ixion", "89:Dark Ixion", "91:Dark Ixion", "95:Dark Ixion",
             "96:Dark Ixion"]),
    ("northlands", ["136:Amphiptere"]),
] for key in keys}


def added_by_update(nm, key, own_content):
    """The version update that added an NM after its expansion came out, as {date, update, source}, or None: its own
    entry, else its area's when it has no content tag of its own."""
    update = NM_ADDED.get(key) or (None if own_content else AREA_ADDED.get(nm["zone"]))
    if not update:
        return None
    date, what, source = UPDATES[update]
    return {"date": date, "update": what, "source": source}


# The filters group NMs by when they came out (the user's choice, 2026-12-03): an NM a version update added counts
# under the newest full expansion out by then (Vrtra, 7 Oct 2004: Chains of Promathia). The 2009 add-on scenarios are
# left out, as only their years are known.
ERAS = ["orig", "rotz", "cop", "toau", "wotg", "abyssea", "soa", "rov", "tvr"]
MONTHS = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                           "Dec"])}


def day_of(text):
    """'16 May 2002', 'Sep 2004' or '2010' as (year, month, day), a missing month or day counting as the first."""
    parts = text.split()
    day = int(parts[0]) if len(parts) == 3 else 1
    month = MONTHS[parts[-2]] if len(parts) >= 2 else 1
    return int(parts[-1]), month, day


def era_of(date, need):
    """The expansion an NM added on this date counts under: the newest full expansion out by then, never older than
    the one it needs."""
    released = {key: day_of(when) for key, _, _, _, when in EXPANSIONS}
    era = max((k for k in ERAS if released[k] <= day_of(date)), key=ERAS.index, default="orig")
    order = [key for key, _, _, _, _ in EXPANSIONS]
    return era if order.index(era) >= order.index(need) else need


EXPANSION_ID = {en: key for key, en, _, _, _ in EXPANSIONS}
EXPANSION_SETTING = {en: setting for _, en, _, setting, _ in EXPANSIONS if setting}
CONTENT_TAGS = {key for key, _, _, _, _ in EXPANSIONS}
SETTINGS = {"NM_TIMED_RESPAWN": 1.0, "NM_LOTTERY_CHANCE": 1.0, "NM_LOTTERY_COOLDOWN": 1.0, "LAND_KINGS_TIMED": 0,
            "NM_TIMER_MODE": 1, "ENABLE_ROTZ": 1, "ENABLE_COP": 1, "ENABLE_TOAU": 1, "ENABLE_WOTG": 1, "ENABLE_ABYSSEA": 1, "ENABLE_SOA": 1, "ENABLE_VOIDWALKER": 1, "ENABLE_ACP": 1, "ENABLE_AMK": 1, "ENABLE_ASA": 1,
            "ENABLE_ROV": 1, "ENABLE_TVR": 1, "ENABLE_VOIDWATCH": 1, "ENABLE_FIELD_MANUALS": 1, "ENABLE_GROUNDS_TOMES": 1,
            "RESTRICT_CONTENT": 0}


# ---------------------------------------------------------------- settings and data (tested)
def parse_settings(texts):
    """The NM settings from settings files' text, the first file that sets a value wins (local, then default)."""
    out = dict(SETTINGS)
    for key in SETTINGS:
        for text in texts:
            m = re.search(r"^\s*%s\s*=\s*(-?[0-9.]+)" % key, text, re.M)
            if m:
                out[key] = float(m.group(1))
                break
    return out


def stat_multiplier(server):
    """map.NM_STAT_MULTIPLIER (settings/map.lua, else the default): the map server multiplies an NM's base stats by it,
    kept to 0.1..2 (anything else counts as 1), as mobutils.cpp does."""
    for name in (os.path.join("settings", "map.lua"), os.path.join("settings", "default", "map.lua")):
        try:
            with open(os.path.join(server, name), "r", encoding="utf-8", errors="replace") as f:
                m = re.search(r"^\s*NM_STAT_MULTIPLIER\s*=\s*(-?[0-9.]+)", f.read(), re.M)
        except OSError:
            continue
        if m:
            value = float(m.group(1))
            return value if 0.1 <= value <= 2.0 else 1.0
    return 1.0


def drop_multiplier(server, notorious=False):
    """(multiplier, the RULES setting it comes from): the map server multiplies every drop roll's chance by it
    (mob_entity.cpp DropItems). map.DROP_RATE_MULTIPLIER ("Monster item drops") from settings/map.lua, else the default.
    (2.58.1) A monster marked notorious takes map.NM_DROP_RATE_MULTIPLIER ("Notorious monster drops") on a server that
    has it (its default settings list it), unless it is below 0: the same as other monsters. A hardcore character can
    carry its own rate."""
    texts = []
    for name in (os.path.join("settings", "map.lua"), os.path.join("settings", "default", "map.lua")):
        try:
            with open(os.path.join(server, name), "r", encoding="utf-8", errors="replace") as f:
                texts.append(f.read())
        except OSError:
            texts.append("")

    def value(key):
        found = [re.search(r"^\s*%s\s*=\s*(-?[0-9.]+)" % key, text, re.M) for text in texts]
        return next((float(m.group(1)) for m in found if m), None)

    if notorious and re.search(r"^\s*NM_DROP_RATE_MULTIPLIER\s*=", texts[1], re.M):
        own = value("NM_DROP_RATE_MULTIPLIER")
        if own is not None and own >= 0:
            return own, "Notorious monster drops"
    normal = value("DROP_RATE_MULTIPLIER")
    return (1.0 if normal is None else max(0.0, normal)), "Monster item drops"


# Treasure Hunter: a drop's chance (in 1/10000) is replaced by its bracket's chance at the TH level
# (scripts/combat/basic/treasure_hunter.lua, from https://forum.square-enix.com/ffxi/threads/56550)
TH_TABLE = [
    [2400, 1500, 1000, 500, 100, 50, 10],
    [4800, 3000, 1200, 600, 150, 75, 20],
    [5600, 4000, 1500, 700, 200, 100, 30],
    [6000, 4250, 1650, 750, 225, 120, 35],
    [6400, 4500, 1800, 800, 250, 140, 40],
    [6666, 4750, 1900, 850, 300, 160, 45],
    [6800, 5000, 2000, 900, 350, 180, 50],
    [6900, 5250, 2100, 950, 400, 200, 60],
    [7050, 5500, 2250, 1050, 475, 230, 70],
    [7200, 5750, 2400, 1150, 550, 260, 80],
    [7350, 6000, 2650, 1250, 650, 300, 90],
    [7400, 6250, 2800, 1350, 750, 350, 100],
    [7600, 6500, 2950, 1550, 825, 400, 115],
    [7800, 6750, 3100, 1750, 900, 450, 130],
    [8000, 7000, 3250, 2000, 1000, 500, 150],
]
TH_BRACKETS = [2400, 1500, 1000, 500, 100, 50, 0]


def drop_chance(rate, multiplier=1.0, th=0):
    """The chance in % a kill drops an item (or a group) of zone data rate `rate` (per mille: common = 150), as the
    map server rolls it: Treasure Hunter's bracket chance, times the drop rate (drop_multiplier), at most 100. An
    'always' drop has no bracket, but is multiplied too (2.58.1): below x1 it is no longer certain."""
    base = max(0, min(10000, int(rate * 10)))
    if base in (0, 10000):
        return round(min(100.0, base * multiplier / 100.0), 2)
    bracket = next(k for k, lo in enumerate(TH_BRACKETS) if base >= lo)
    return round(min(100.0, TH_TABLE[max(0, min(14, th))][bracket] * multiplier / 100.0), 2)


ERA_TIMERS_FILE = os.path.join("modules", "era", "lua", "globals", "old_nm_respawn_timers.lua")


def read_settings(server):
    texts = []
    for name in (os.path.join("settings", "main.lua"), os.path.join("settings", "default", "main.lua")):
        try:
            with open(os.path.join(server, name), "r", encoding="utf-8", errors="replace") as f:
                texts.append(f.read())
        except OSError:
            pass
    out = parse_settings(texts)
    # (2026-12-05) the era module's lottery cooldowns (Rampaging Ram, Lumbering Lambert: one hour) follow Lottery
    # cooldown only where the server's module reads that setting; an older module keeps the full hour
    try:
        with open(os.path.join(server, ERA_TIMERS_FILE), "r", encoding="utf-8", errors="replace") as f:
            out["ERA_COOLDOWN_SCALED"] = int("NM_LOTTERY_COOLDOWN" in f.read())
    except OSError:
        out["ERA_COOLDOWN_SCALED"] = 0
    return out


def nm_settings(settings):
    """The RULES behind the NM times, sent with the list and with each live answer: (1.17.0) the page asks for the
    list again when they differ, so a page left open never shows the old times after a server restart."""
    return {k: settings[k] for k in ("NM_TIMED_RESPAWN", "NM_LOTTERY_CHANCE", "NM_LOTTERY_COOLDOWN", "LAND_KINGS_TIMED",
                                     "NM_TIMER_MODE")}


def zone_on(zone, settings):
    """True when the area is part of this server: it is open and its expansion is switched on."""
    key = EXPANSION_SETTING.get(zone.get("exp"))
    return bool(zone.get("open")) and (key is None or settings.get(key, 1) != 0)


def content_on(tag, settings):
    """A monster tagged with content (rotz, wotg...) is loaded unless RESTRICT_CONTENT is on and its ENABLE_ switch is
    off (luautils::IsContentEnabled)."""
    if not tag:
        return True
    return not (settings.get("RESTRICT_CONTENT", 0) and not settings.get("ENABLE_%s" % tag.upper(), 1))


def load_data(path=DATA_FILE):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"zones": {}, "nms": []}


# (2.63.0, user 2026-12-13: "the Qulun Dome map should go after Beadeaux") An inner part of a dungeon, entered only from that
# dungeon (Qulun Dome from Beadeaux, Monastic Cavern from Davoi, a battlefield such as Horlais Peak from Yughott Grotto),
# is listed right after it on the NMs tab, not by name. Read from the atlas: its zone lines (exits.json) and area kinds.
ATLAS_EXITS = os.path.join(HERE, "atlas", "public", "game", "exits.json")
ATLAS_ZONES = os.path.join(HERE, "atlas", "public", "data", "zones.json")
INNER_KINDS = ("dungeon", "battlefield")


def inner_areas(exits, kinds):
    """{area: the dungeon it is entered from} for each dungeon or battlefield whose zone lines all lead to one dungeon.
    exits: {area: [[to, ...], ...]} (both ways are counted); kinds: {area: "dungeon" | "field" | ...}."""
    near = {}
    for a, lines in (exits or {}).items():
        for line in lines or []:
            if line and int(line[0]) != int(a):
                near.setdefault(int(a), set()).add(int(line[0]))
                near.setdefault(int(line[0]), set()).add(int(a))
    out = {}
    for a, ns in near.items():
        if len(ns) == 1 and kinds.get(a) in INNER_KINDS:
            p = next(iter(ns))
            if kinds.get(p) == "dungeon" and not (len(near.get(p, ())) == 1 and kinds.get(a) == "dungeon"):
                out[a] = p      # (two dungeons that only lead to each other: neither is inside the other)
    return out


def load_inner_areas(exits_path=ATLAS_EXITS, zones_path=ATLAS_ZONES):
    try:
        with open(exits_path, "r", encoding="utf-8") as f:
            exits = json.load(f)
        with open(zones_path, "r", encoding="utf-8") as f:
            kinds = {int(z["id"]): z.get("kind") for z in json.load(f).get("zones") or []}
    except (OSError, ValueError, TypeError, KeyError):
        return {}
    return inner_areas(exits, kinds)


# ---------------------------------------------------------------- how an NM spawns, in words (tested)
def dur(s):
    s = int(round(s))
    if s <= 0:
        return "0"
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d min" % round(s / 60)
    h, m = divmod(round(s / 60), 60)
    if s >= 172800:
        return "%g d" % round(s / 86400, 1)
    if s >= 86400 and m == 0 and h % 24 == 0:
        return "%d d" % (h // 24)
    return "%d h" % h if m == 0 else "%d h %d min" % (h, m)


def span(r):
    if not r:
        return None
    lo, hi = dur(r[0]), dur(r[1])
    return lo if lo == hi else "%s to %s" % (lo, hi)


def scaled_timer(r, settings):
    """Timed NM wait: setRespawnTime multiplies an NM's wait by NM_TIMED_RESPAWN, never under a minute."""
    rate = settings["NM_TIMED_RESPAWN"]
    if not r or rate <= 0 or rate == 1:
        return r
    return [max(60, r[0] * rate), max(60, r[1] * rate)]


def lottery_chance(c, settings):
    rate = settings["NM_LOTTERY_CHANCE"]
    if rate < 0:
        return 100
    return min(100, max(1, c * rate))


# the area script functions that can spawn a linked NM, in words (make_nm_data.py time.zoneFns)
ZONE_FN_WORDS = {"onGameHour": "checked every game hour", "onZoneWeatherChange": "when the weather changes",
                 "onInitialize": "when the area starts", "onZoneIn": "when a player enters the area",
                 "onZoneTick": "checked every few seconds", "onTriggerAreaEnter": "when a player walks into a spot",
                 "onGameDay": "at the start of each game day", "onConquestUpdate": "at a conquest update"}


def era_active(nm, settings):
    """(2026-12-05) True when the era module's timer for this NM runs: the module only loads while its expansion is
    restricted (xi.pre: RESTRICT_CONTENT on and ENABLE_<expansion> not 1)."""
    pre = (nm.get("era") or {}).get("pre")
    return bool(pre) and bool(settings.get("RESTRICT_CONTENT", 0)) and settings.get("ENABLE_%s" % pre.upper(), 1) != 1


def npc_label(npc):
    """qm2 / qm_behemoth -> ???, Rabbit_Footprint -> Rabbit Footprint (as nm_item_uses.npc_name)"""
    if re.match(r"qm(\d|_|$)", npc, re.I) or npc.startswith("???"):
        return "???"
    return npc.replace("_", " ").strip()


def describe(nm, settings):
    """{"retail": how it spawns on retail, "yours": with your RULES, "notes": [...], "kept": True when its timer or
    cooldown survives a server restart (nm_timers.lua), "ph": a lottery NM's placeholders [{"name", "lvl"}],
    "respawn": a lottery spot's respawn waits after a kill, retail ("" when unknown)}"""
    k, t = nm["kind"], nm.get("time") or {}
    cd_rate = settings["NM_LOTTERY_COOLDOWN"]
    era = nm.get("era") if era_active(nm, settings) else {}
    retail = yours = ""
    ph = []
    notes, kept, respawn = [], False, []
    if k == "king":
        retail = "every 21 to 24 h, in 30-minute windows"
        timed = bool(settings["LAND_KINGS_TIMED"])
        # (2026-12-08, user: "show what item need to use to trade to ??? to pop") the item its ??? takes
        pop = (t.get("pops") or [{}])[0]
        item = " or ".join(item_name(i.lower()) for i in pop.get("items") or []) or "the item"
        yours = "every 21 to 24 h" if timed else "trade %s to its ??? (Land Kings on a timer is off)" % item
        if timed and pop.get("items"):
            notes.append("its ??? takes %s" % item)
        kept = timed
    elif k == "lottery":
        parts_r, parts_y, phs = [], [], []
        for sl in t.get("slots", []):
            cd = sl.get("cooldown") or 0
            parts_r.append("%d%% a kill, cooldown %s" % (sl["chance"], dur(cd) if cd else "none"))
            cd_left = cd * cd_rate if cd_rate >= 0 else cd
            cd_yours = dur(cd_left) if cd_left else "none"
            chance = lottery_chance(sl["chance"], settings)
            parts_y.append("%g%% a kill, cooldown %s" % (chance, cd_yours))
            phs += [p.replace("_", " ") for p in sl.get("ph", [])]
            # (2026-12-05) when the roll comes (spawn_slot.cpp): only a kill in the slot opens it, and the slot
            # rolls when it respawns, after the killed monster's own respawn wait
            # (2026-12-14, user: "put that respawns 5 min later into separate field") the waits are the card's
            # Respawn line; the notes say what happens without repeating them
            again = sl.get("respawn")
            ph_wait = span(sl["wait"]) if sl.get("wait") else None
            nm_wait = dur(again) if again else None
            if ph_wait and ph_wait == nm_wait:
                respawn.append("%s after each kill, placeholder or NM" % ph_wait)
            else:
                respawn += [w for w in ("%s after a placeholder's kill" % ph_wait if ph_wait else None,
                                        "%s after the NM's kill" % nm_wait if nm_wait else None) if w]
            if ph_wait:
                notes.append("after you kill a placeholder, the NM can come in its place")
            if again:
                # (2026-12-14, user: "explain this in clearer way") what you do first, then what happens
                # (2026-12-24, user: "repeat the same word") short, one line a fact: chance, cooldown and waits have
                # rows of their own on the card, so the note does not say them again
                if cd > again:
                    notes.append("once beaten, it stays away until its cooldown is over")
                elif sl["chance"] >= 100:
                    notes.append("once beaten, it is back at every respawn")
                else:
                    notes.append("once beaten, it can be back at the next respawn")
        for c in t.get("calls", []):
            ch, cd = c.get("chance"), c.get("cooldown")
            parts_r.append("%s a kill, cooldown %s" % ("%g%%" % ch[0] if ch else "?%", span(cd) if cd else "?"))
            scaled = cd_rate >= 0
            # (2026-12-05) the era module puts back the cooldown from before the November 2013 update
            if era.get("cooldown"):
                cd = [era["cooldown"], era["cooldown"]]
                scaled = scaled and bool(settings.get("ERA_COOLDOWN_SCALED"))
            cd_yours = span([cd[0] * cd_rate, cd[1] * cd_rate]) if cd and scaled else (span(cd) if cd else "?")
            parts_y.append("%s a kill, cooldown %s" % ("%g%%" % lottery_chance(ch[0], settings) if ch else "?%", cd_yours))
            phs.append(c["ph"].replace("_", " "))
            if c.get("night"):
                notes.append("night only")
            if c.get("day"):
                notes.append("day only")
        if era.get("cooldown"):
            # (2026-12-14, user) notes say nothing about the server's own settings: those are the yours line
            notes.append("era timers: a %s cooldown, as before the November 2013 update" % dur(era["cooldown"]))
        retail = "; ".join(dict.fromkeys(parts_r)) or "chance set in its script"
        yours = "; ".join(dict.fromkeys(parts_y)) or retail
        # (2026-12-05) the placeholders are their own field (the card's Placeholder line, the list's column)
        lvls = nm.get("ph_lvl") or {}
        ph = [{"name": p, "lvl": lvls.get(p.replace(" ", "_"))} for p in sorted(set(phs)) if p != nm["name"]]
        kept = True
    elif k in ("timed", "condition"):
        if t.get("serverVar"):
            retail = yours = "back %s after its death" % span(t["timer"])
            notes.append("timer kept in a server variable")
            kept = True
        elif isinstance(t.get("timer"), list):
            retail, yours = span(t["timer"]), span(scaled_timer(t["timer"], settings))
            kept = True
        elif t.get("timer") == "script":
            retail = yours = "set by its script"
            kept = True
        elif t.get("data"):
            retail = yours = "%s (zone data)" % dur(t["data"])
            kept = t["data"] >= 300
        else:
            retail = yours = "respawns like a normal monster"
        if isinstance(t.get("first"), list):
            # (2026-12-24, user: "repeat the same word") the wait of the row above is not written out again
            same = t["first"] == t.get("timer") and not nm.get("how")
            notes.append("same wait after a fresh start" if same else
                         "first spawn after a fresh start: %s" % span(t["first"]))
    elif k == "forcepop":
        pops = t.get("pops") or []
        if pops:
            # (2026-12-08) "trade Glowstone to its ???", as the Land Kings; a key item is held, not traded
            p = pops[0]
            items = ", ".join(item_name(i) for i in p.get("items") or [])
            kis = ", ".join(item_name(i.lower()) for i in p.get("kis") or [])
            at = "its ???" if npc_label(p["npc"]) == "???" else npc_label(p["npc"])
            # (2.65.0) a ??? that only checks key items: "examine its ??? with the key items A, B"
            n_ki = len(p.get("kis") or [])
            if items:
                retail = "trade %s to %s" % (items, at) + (" (key item: %s)" % kis if kis else "")
            elif kis:
                retail = "examine %s with the key item%s %s" % (at, "s" if n_ki > 1 else "", kis)
            else:
                retail = "examine %s" % at
        else:
            retail = "from an NPC or ??? in the area"
        yours = retail
        if t.get("popVar"):
            notes.append("can be called again %s after its death" % span(t["popVar"]))
    elif k == "voidwalker":
        retail = "sensed with an Abyssite (Assai Nybaem, Ru'Lude Gardens): /heal in the area, then follow it"
        yours = retail if settings.get("ENABLE_VOIDWALKER", 1) != 0 else "never spawns: Voidwalker is off (ENABLE_VOIDWALKER)"
    elif k == "system":
        retail = yours = t.get("system", "")
    elif k == "linked":
        by = t.get("by") or []
        # (2026-12-03) what in the area's script calls it, when nm_how.json has no words for it
        when = [ZONE_FN_WORDS[f] for f in dict.fromkeys(t.get("zoneFns") or []) if f in ZONE_FN_WORDS]
        if by:
            retail = "spawned by %s" % ", ".join(by)
        elif when:
            retail = "spawned by its area's script, %s" % " or ".join(when)
        elif t.get("zoneScript"):
            retail = "spawned by its area's script"
        else:
            retail = "spawned by another script (a quest, mission, ??? or monster)"
        yours = retail
    elif k == "quest" and t.get("quests"):
        # (2.80.1) the quests whose NPC calls it (make_nm_data.py: nm_quest_pops.py), and where; the Pop item line
        # shows what that NPC needs
        named = ["the %s %s" % (kind, title) if title else "a %s" % kind for kind, title in t["quests"]]
        at = ["a door" if p["npc"].startswith("_") else "a ???" if npc_label(p["npc"]) == "???" else npc_label(p["npc"])
              for p in t.get("pops") or [] if p.get("npc")]
        retail = yours = "during %s" % " or ".join(named) + (", at %s" % " or ".join(dict.fromkeys(at)) if at else "")
    else:
        retail = yours = {"battlefield": "inside a battlefield", "instance": "inside instanced content",
                          "quest": "during a quest or mission", "other": "scripted: what calls it was not traced",
                          "unused": "never spawns"}.get(k, "")
        if k == "unused" and t.get("nowhere"):
            # (2.67.1) its zone data gives it no spot, area or route, so the map server never makes it
            retail = yours = "never spawns: the zone data gives it no spot and no script spawns it"
    # (2026-12-05) the era module's window from before the November 2013 update: set when the area starts and after
    # each death with setRespawnTime, which Timed NM wait scales
    if era.get("timer"):
        yours = "back %s after its death" % span(scaled_timer(era["timer"], settings))
        # (2026-12-14) one note at retail's wait: the first spawn after a fresh start is the same window
        notes = [n for n in notes if "after a fresh start" not in n]
        notes.append("era timers: %s after its death and after a fresh start, as before the November 2013 update"
                     % span(era["timer"]))
    # (2026-12-03) how it really comes out, read from its scripts by hand (tools/nm_how.json); a
    # {wait:lo-hi} in it is a setRespawnTime wait, which Timed NM wait scales
    if nm.get("how"):
        def waits(scale):
            return re.sub(r"\{wait:(\d+)-(\d+)\}", lambda m: span(scale([int(m.group(1)), int(m.group(2))])), nm["how"])

        retail, yours = waits(lambda r: r), waits(lambda r: scaled_timer(r, settings))
    if nm.get("note"):
        notes.append(nm["note"])
    notes += nm.get("cond") or []
    # (2.67.0) when its placeholders leave before the NM's own hours end: a placeholder sent away is not killed, so it
    # opens no roll
    ph_hours = [h for h in nm.get("ph_hours") or [] if h != nm.get("hours")]
    if ph_hours:
        notes.append("its placeholders are out only Vana'diel %s; one that leaves at the end of its hours"
                     " does not count as a kill" % " or ".join("%02d:00-%02d:00" % tuple(h) for h in ph_hours))
    if len(nm.get("ids") or []) > 1:
        notes.append("%d spawn points" % len(nm["ids"]))
    # (2.66.1) an NM with two spawn points in one shared slot (Black Triple Stars) lists that slot once per id, which
    # wrote every slot note twice: each note once
    notes = list(dict.fromkeys(notes))
    return {"retail": retail, "yours": yours, "notes": notes, "kept": kept, "ph": ph,
            "respawn": "; ".join(dict.fromkeys(respawn))}


# ---------------------------------------------------------------- the state now (tested)
def parse_live(text, now):
    """log/nm_status.json -> {"ok", "time", "age", "stale", "by_id": {id: [up, hpp, x, z, respawn, cooldown, lvl]}}"""
    try:
        d = json.loads(text)
    except ValueError as e:
        return {"ok": False, "reason": "the live NM file could not be read: %s" % e}
    by_id = {}
    for r in d.get("nms") or []:
        if isinstance(r, list) and len(r) >= 8:
            by_id[int(r[0])] = (list(r[1:9]) + [0])[:8]   # (max HP: from nm_status.lua 2026-12-03 on)
    # (2026-12-06) the placeholders: {id: [up, x, z, name]} (name: its mob name, "" from an add-on that does not send it)
    ph_by_id = {int(r[0]): (list(r[1:5]) + [""])[:4] for r in d.get("ph") or [] if isinstance(r, list) and len(r) >= 4}
    age = max(0, int(now - (d.get("time") or 0)))
    return {"ok": True, "time": d.get("time"), "every": d.get("every") or 10, "age": age, "stale": age > LIVE_STALE_S,
            "by_id": by_id, "ph_by_id": ph_by_id}


# ---------------------------------------------------------------- the NM log (tested)
# <server>/log/nm_events.jsonl, appended by the server (modules/custom/late/nm_events.lua, 2026-12-03): one JSON object
# a line for each NM spawn, death (with who killed it), despawn (why: "dawn" for a night-only NM sent away by day) and
# placeholder roll. Only the end is read.
EVENTS_TAIL_BYTES = 256 * 1024
EVENT_KINDS = ("spawn", "death", "despawn", "ph", "drop", "slain")   # (slain: your death to an NM, 2026-12-06)


def parse_events(text, since=0, limit=200):
    """Lines of nm_events.jsonl -> the newest events after `since` (at most `limit`, oldest first). A torn or broken
    line is skipped."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("e") in EVENT_KINDS and isinstance(ev.get("t"), (int, float)) \
                and ev["t"] > since:
            out.append(ev)
    return out[-limit:]


def read_events(server, since=0, limit=200):
    """The end of the server's NM log -> (events, None) or ([], why there is none)."""
    path = os.path.join(server, "log", "nm_events.jsonl")
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - EVENTS_TAIL_BYTES))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return [], site.NO_NM_LOG
    if size > EVENTS_TAIL_BYTES:
        text = text.split("\n", 1)[-1]   # (the first line may be cut in half)
    return parse_events(text, since, limit), None


def read_all_events(server):
    """Every event of the NM log, the older file (nm_events.jsonl.1) first, and the files' (size, time) signature."""
    texts, sig = [], []
    for name in ("nm_events.jsonl.1", "nm_events.jsonl"):
        path = os.path.join(server, "log", name)
        try:
            st = os.stat(path)
            with open(path, "rb") as f:
                texts.append(f.read().decode("utf-8", errors="replace"))
            sig.append((st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append(None)
    return parse_events("\n".join(texts), 0, 10 ** 9), tuple(sig)


def events_signature(server):
    """The NM log files' (size, time): the history is read again only when they change."""
    sig = []
    for name in ("nm_events.jsonl.1", "nm_events.jsonl"):
        try:
            st = os.stat(os.path.join(server, "log", name))
            sig.append((st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append(None)
    return tuple(sig)


def read_live(server, now):
    try:
        with open(os.path.join(server, "log", "nm_status.json"), "r", encoding="utf-8") as f:
            return parse_live(f.read(), now)
    except OSError:
        return {"ok": False, "reason": "no live NM file yet"}


def ask_live(server, now, ph_ids=()):
    """Asks the server for the live NM file for the next minute (nm_status.lua reads this). (2026-12-06) The second
    line lists the placeholders whose live state it should add ("ph")."""
    folder = os.path.join(server, "log")
    try:
        if os.path.isdir(folder):
            with open(os.path.join(folder, "nm_status.want"), "w", encoding="utf-8") as f:
                f.write("%d\n%s\n" % (int(now), ",".join(str(i) for i in ph_ids)))
    except OSError:
        pass


def ph_positions(nms, live):
    """(2026-12-06) {NM index: [[x, z, name], ...]}: where each lottery NM's placeholders stand now (the spawned ones)
    and their names ("Tremor Ram"; "" when the add-on does not send it), from a fresh live file; {} without one or
    from an add-on too old to send them."""
    if not live.get("ok") or live.get("stale"):
        return {}
    ph = live.get("ph_by_id") or {}
    out = {}
    for i, nm in enumerate(nms):
        at = [[ph[mid][1], ph[mid][2], str(ph[mid][3] or "").replace("_", " ")]
              for mid in nm.get("ph_ids") or [] if ph.get(mid, [0])[0]]
        if at:
            out[i] = at
    return out


def parse_saved(rows):
    """server_variables rows (name, value) -> {"beat": t, "timer": {id: v}, "cooldown": {id: end}}"""
    out = {"beat": 0, "timer": {}, "cooldown": {}}
    for name, value in rows:
        value = int(value or 0)
        if name == "[NMT]beat":
            out["beat"] = value
            continue
        m = re.match(r"^\[(NMT|NML|NMC)\](\d+)$", name or "")
        if not m:
            continue
        mid = int(m.group(2))
        if m.group(1) == "NMT":
            out["timer"][mid] = value
        elif value > 0:
            out["cooldown"][mid] = max(value, out["cooldown"].get(mid, 0))
    return out


def id_state(mid, live, saved, now, mode, server_up):
    """One mob id's state: {"s": state, "left": seconds, "src": "live" / "saved", ...}. States:
    up, respawn (its timer runs), cooldown (a lottery NM's placeholder may not roll it yet), ready (a lottery NM
    whose cooldown is over), down (not up, nothing running), waiting (its turn will come after its partner's),
    unknown (nothing is known)."""
    row = live.get("by_id", {}).get(mid) if live.get("ok") and not live.get("stale") and server_up is not False else None
    if row is not None:
        up, hpp, x, z, respawn, cooldown, lvl, maxhp = row
        if up:
            return {"s": "up", "hpp": hpp, "x": x, "z": z, "lvl": lvl, "maxhp": maxhp, "src": "live"}
        if respawn > 0:
            return {"s": "respawn", "left": respawn, "src": "live"}
        if cooldown > 0:
            return {"s": "cooldown", "left": cooldown, "src": "live"}
        if saved["timer"].get(mid) == -1:
            return {"s": "waiting", "src": "live"}
        return {"s": "down", "src": "live"}
    # (the server is off, or the live file is not there yet): the saved timers
    beat = saved.get("beat") or 0
    paused = mode == 1 and beat > 0 and server_up is False
    value = saved["timer"].get(mid)
    if value is not None and value > 0:
        left = value - (beat if paused else now)
        return {"s": "respawn", "left": max(0, left), "src": "saved", "paused": paused}
    if value == -2:
        return {"s": "up", "src": "saved"}
    if value == -1:
        return {"s": "waiting", "src": "saved"}
    end = saved["cooldown"].get(mid)
    if end:
        left = end - (beat if paused else now)
        if left > 0:
            return {"s": "cooldown", "left": left, "src": "saved", "paused": paused}
    return {"s": "unknown", "src": "saved"}


STATE_ORDER = {"up": 0, "respawn": 1, "cooldown": 2, "ready": 3, "hours": 4, "waiting": 5, "down": 6, "unknown": 7}

# (2.67.0, user 2026-12-13: "add the game clock") Vana'diel time, as the map server counts it (vana_time.h): it starts at
# this Earth second and runs 25 times as fast, so a game hour is 144 s and a game day 57.6 min
VANA_EPOCH = 1009810800
VANA_HOUR_S = 144


def vana_clock(now):
    """Earth unix seconds -> (game hour, game minute)"""
    m = int((now - VANA_EPOCH) * 25 // 60)
    return (m // 60) % 24, m % 60


def in_hours(hour, hours):
    """True when a game hour is inside [start, end), a window past midnight included (the spawn handler's hourInWindow)"""
    start, end = hours
    if start <= end:
        return start <= hour < end
    return hour >= start or hour < end


def until_hour(now, hour):
    """Earth seconds until the game clock next reads hour:00 (0 when it does now)"""
    into_day = (now - VANA_EPOCH) * 25 % 86400   # game seconds into the game day
    return ((hour * 3600 - into_day) % 86400) / 25


def nm_state(nm, states, now=None):
    """An NM's state from its mob ids' states: up when any is up, else the one coming first. A lottery NM that is
    not up with no cooldown running is "ready" (its placeholder may roll it). (2.67.0) An NM with game hours (`hours`)
    is "hours" outside them, with `left` the Earth seconds until they start, unless its timer or cooldown ends later;
    inside them a ready or due NM gets `closes`, the seconds until they end."""
    best = None
    for s in states:
        if best is None:
            best = s
            continue
        rank, best_rank = STATE_ORDER[s["s"]], STATE_ORDER[best["s"]]
        if rank < best_rank or (rank == best_rank and s.get("left", 0) < best.get("left", 0)):
            best = s
    best = dict(best or {"s": "unknown"})
    if nm["kind"] == "lottery" and best["s"] in ("down", "unknown") and best.get("src") == "live":
        best["s"] = "ready"
    if best["s"] == "up":
        best["count"] = sum(1 for s in states if s["s"] == "up")
    hours = nm.get("hours")
    if hours and now is not None and best["s"] not in ("up", "unknown"):
        hour = vana_clock(now)[0]
        timed = best["s"] in ("respawn", "cooldown")
        if not in_hours(hour, hours):
            opens = until_hour(now, hours[0])
            if not timed or best.get("left", 0) <= opens:
                best = {"s": "hours", "left": round(opens), "hours": hours, "src": best.get("src")}
        elif not timed or best.get("left", 0) <= 0:
            best["closes"] = round(until_hour(now, hours[1]))
            best["hours"] = hours
    return best


# ---------------------------------------------------------------- an NM's details (tested)
JOB_NAMES = ["WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN",
             "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"]
SLOTS = [(1, "main"), (2, "sub"), (4, "ranged"), (8, "ammo"), (16, "head"), (32, "body"), (64, "hands"), (128, "legs"),
         (256, "feet"), (512, "neck"), (1024, "waist"), (6144, "earring"), (24576, "ring"), (32768, "back")]


def job_text(mask):
    if not mask:
        return ""
    if mask & 0x3FFFF == 0x3FFFF:      # every job of the era (WAR to PUP)
        return "All jobs"
    return " / ".join(j for k, j in enumerate(JOB_NAMES) if mask & (1 << k))


def slot_text(mask):
    return next((name for bit, name in SLOTS if mask & bit), "")


def item_name(slug):
    """bounding_boots -> Bounding Boots (the item tables only have the lower-case name)"""
    return " ".join(w[:1].upper() + w[1:] for w in slug.replace("_", " ").split(" "))


def item_info(slug, items):
    """An item's card line: name, Japanese name, kind, Rare / Ex, level, jobs, slot, and whether it is a key drop
    (equipment, a weapon or a Rare item: what players hunt the NM for)."""
    row = items.get(slug)
    if row is None:
        return {"slug": slug, "name": item_name(slug), "kind": "item", "key": False}
    iid, ja, kind, rare, ex, lvl, jobs, slot = row
    return {"slug": slug, "id": iid, "name": item_name(slug), "ja": ja, "kind": kind, "rare": bool(rare),
            "ex": bool(ex), "lvl": lvl, "jobs": job_text(jobs), "slot": slot_text(slot),
            "key": kind in ("equip", "weapon") or bool(rare)}


def title_case(text):
    """horns of war -> Horns of War (a battlefield's script title)"""
    small = {"a", "an", "and", "at", "by", "for", "in", "is", "of", "on", "or", "the", "to"}
    return " ".join(w if k and w in small else w[:1].upper() + w[1:] for k, w in enumerate(text.split(" ")))


def item_link(name):
    """(2026-12-08) An item's BG-Wiki page: through the wiki's search, which opens the page when the name is a page
    title (the client's names are) and lists the near ones when it is not."""
    import urllib.parse
    return "https://www.bg-wiki.com/index.php?search=%s&title=Special%%3ASearch&go=Go" % urllib.parse.quote_plus(name)


# (2026-12-24) The server's names are not always the wikis': "NoMho Crimsonarmor" is No'Mho Crimsonarmor there, and
# "Kirin ER" is a copy of Kirin. tools/make_wiki_names.py lists what differs; the World map's cards read it too.
WIKI_NAMES = os.path.join(HERE, "atlas", "public", "game", "wiki.json")
# wiki -> (the key the page knows it by, a page's address, the search's address)
WIKIS = {"bg": ("bgwiki", "https://www.bg-wiki.com/ffxi/%s", "https://www.bg-wiki.com/index.php?search=%s"),
         "ffx": ("ffxiclopedia", "https://ffxiclopedia.fandom.com/wiki/%s",
                 "https://ffxiclopedia.fandom.com/wiki/Special:Search?query=%s")}
_WIKI_NAMES = {}


def wiki_names(path=None):
    """{NM name: {"ffx": page, "bg": page, "pic": file}} for the NMs whose wiki page is not simply their name ("" = the
    wiki has none). Read once; {} without the file."""
    path = path or WIKI_NAMES
    if path not in _WIKI_NAMES:
        try:
            with open(path, "r", encoding="utf-8") as f:
                _WIKI_NAMES[path] = json.load(f).get("nms") or {}
        except (OSError, ValueError, AttributeError):
            _WIKI_NAMES[path] = {}
    return _WIKI_NAMES[path]


def wiki_page(name, wiki):
    """The NM's page title on "ffx" or "bg", or "" when that wiki has no page for it."""
    return wiki_names().get(name, {}).get(wiki, name)


def page_url(wiki, title):
    import urllib.parse
    return WIKIS[wiki][1] % urllib.parse.quote(title.replace(" ", "_"), safe="'()!,:.")


def wiki_links(name):
    """{"bgwiki": url, "ffxiclopedia": url, "search": [keys]}: the NM's pages; a wiki without one gets its search, for
    the other wiki's spelling when there is one, and its key is in "search". With no page on either wiki there is a
    "google" search too."""
    import urllib.parse
    out, search = {}, []
    for wiki, (key, _, find) in WIKIS.items():
        title = wiki_page(name, wiki)
        if title:
            out[key] = page_url(wiki, title)
        else:
            words = wiki_page(name, "bg") or wiki_page(name, "ffx") or name
            out[key] = find % urllib.parse.quote_plus(words)
            search.append(key)
    out["search"] = search
    if len(search) == len(WIKIS):
        out["google"] = "https://www.google.com/search?q=" + urllib.parse.quote_plus("%s FFXI" % name)
    return out


# (2.113.0) The picture of an NM the wiki has no photo of: its monster family's, or its own from the World map's library
# (atlas/tools/make_fam_cards.py)
FAM_CARDS = os.path.join(HERE, "atlas", "public", "game", "famcard.json")
_FAM_CARDS = {}


def fam_cards(path=None):
    """famcard.json, read once; {} without the file."""
    path = path or FAM_CARDS
    if path not in _FAM_CARDS:
        try:
            with open(path, "r", encoding="utf-8") as f:
                _FAM_CARDS[path] = json.load(f)
        except (OSError, ValueError):
            _FAM_CARDS[path] = {}
    return _FAM_CARDS[path]


def family_picture(name, species):
    """{"src", "page", "by", "family"}: a picture to show without a photo of the NM, or None. "family" is the family's
    name, "" when the picture is of this very monster."""
    cards = fam_cards()
    row, family = cards.get("mob", {}).get(name), ""
    fam = cards.get("species", {}).get(species)
    if row and row[0] != "mob-%s.webp" % re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"):
        family = title_case((fam or "").replace("_", " "))     # (one borrowed from a monster like it)
    if not row:
        row, family = cards.get("fam", {}).get(fam), title_case((fam or "").replace("_", " "))
    if not row:
        return None
    wiki = "ffx" if "ffx" in row[2:] else "bg"
    return {"src": "/atlas/game/famcard/" + row[0], "page": page_url(wiki, row[1]),
            "by": "FFXIclopedia" if wiki == "ffx" else "BG Wiki", "family": family}


_PHOTO_QUERY = "https://ffxiclopedia.fandom.com/api.php?action=query&format=json&"
PHOTO_API = _PHOTO_QUERY + "prop=pageimages&pithumbsize=360&redirects=1&titles=%s"
PHOTO_FILE_API = _PHOTO_QUERY + "prop=imageinfo&iiprop=url&iiurlwidth=360&titles=%s"   # a picture by its file name
PHOTO_HOST = "https://static.wikia.nocookie.net/"
PHOTO_KEEP_MISSING_S = 7 * 86400   # a page with no photo is asked again after a week


def photo_source(name, cache_file, opener=None, now=None):
    """Where the NM's photo is: FFXIclopedia's page picture (pictures there are CC BY-SA), or the file wiki.json names
    when the page marks none. The World monitor only asks the wiki's API which picture it is (sending the NM's name); the
    page's browser loads the picture itself, as on the wiki. Answers are kept in cache_file. Returns {"src", "page"} or
    None (no page, no picture, or the internet is away)."""
    import urllib.parse
    import urllib.request
    title = wiki_page(name, "ffx")
    if not title:
        return None
    pic = wiki_names().get(name, {}).get("pic")
    page = page_url("ffx", title)
    now = time.time() if now is None else now
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    hit = cache.get(name)
    # (an answer about another page or file is from before the NM's page was known: ask again)
    if hit is not None and hit.get("page") == page and hit.get("pic") == pic and (
            hit.get("src") or now - hit.get("at", 0) < PHOTO_KEEP_MISSING_S):
        return {"src": hit["src"], "page": page} if hit.get("src") else None
    open_url = opener or (lambda url: urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": site.USER_AGENT}), timeout=8))
    url = PHOTO_FILE_API % urllib.parse.quote(pic) if pic else PHOTO_API % urllib.parse.quote(title.replace(" ", "_"))
    try:
        with open_url(url) as res:
            pages = (json.loads(res.read()).get("query") or {}).get("pages") or {}
    except Exception:
        return None          # (offline: ask again next time)
    if pic:
        src = next((i.get("thumburl") for p in pages.values() for i in p.get("imageinfo") or []), None)
    else:
        src = next((p.get("thumbnail", {}).get("source") for p in pages.values() if p.get("thumbnail")), None)
    if src and not src.startswith(PHOTO_HOST):
        src = None           # (only pictures from the wiki's own picture server are shown)
    cache[name] = {"src": src, "page": page, "at": int(now), **({"pic": pic} if pic else {})}
    try:
        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
        with open(cache_file + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cache, f)
        os.replace(cache_file + ".tmp", cache_file)
    except OSError:
        pass
    return {"src": src, "page": page} if src else None


# ---------------------------------------------------------------- the NM checklist (tested)
def nm_key(nm):
    """An NM's checklist key: "<zone>:<name>" (unique in nm_data.json, and kept when the file is made again)."""
    return "%d:%s" % (nm["zone"], nm["name"])


def drop_slugs(nm):
    """Every item an NM can drop, alone or as one of a group, in the order of its drop list."""
    out = []
    for dr in nm.get("drops") or []:
        for slug in ([dr[0]] if dr[0] else [k for k, _ in dr[2]]):
            if slug not in out:
                out.append(slug)
    return out


def clean_entry(body, nm, old=None, today=None):
    """A checklist entry from what the page sent ({"kills": n, "drops": [slug, ...]}) for this NM, or None when there
    is nothing left to keep (no kills, no drops). Drops must be this NM's own; a drop got means the NM was beaten at
    least once. "first" is the day of the first kill, "last" the day the kills last went up. Raises ValueError for a
    body that is not one."""
    if not isinstance(body, dict):
        raise ValueError("not an entry")
    kills = body.get("kills", 0)
    if isinstance(kills, bool) or not isinstance(kills, int) or not 0 <= kills <= KILLS_MOST:
        raise ValueError("kills must be a whole number from 0 to %d" % KILLS_MOST)
    drops = body.get("drops", [])
    if not isinstance(drops, list) or not all(isinstance(s, str) for s in drops):
        raise ValueError("drops must be a list of item names")
    own = drop_slugs(nm)
    bad = [s for s in drops if s not in own]
    if bad:
        raise ValueError("%s does not drop %s" % (nm["name"], ", ".join(bad)))
    drops = [s for s in own if s in drops]
    if drops and kills == 0:
        kills = 1
    if kills == 0:
        return None
    old = old or {}
    today = today or datetime.date.today().isoformat()
    entry = {"kills": kills, "drops": drops, "first": old.get("first") or today, "last": old.get("last") or today}
    if kills > (old.get("kills") or 0):
        entry["last"] = today
    return entry


def load_checklist(path):
    """{key: entry} from the checklist file; an empty list when it is missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    nms = d.get("nms") if isinstance(d, dict) else None
    return {k: v for k, v in nms.items() if isinstance(v, dict)} if isinstance(nms, dict) else {}


def save_checklist(path, entries):
    """Writes the whole checklist (a temporary file, then a rename: a crash never leaves half a file)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "nms": dict(sorted(entries.items()))}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------------------------------------------------------------- kill and drop history (2026-12-05, tested)
def load_history(path):
    """{"t": newest event kept, "nms": {key: {"kills": [[t, by, who, mine]], "drops": [[t, item id, to, mine]],
    "deaths": [[t, player, mine]], "jobs": {job_key: [me, job, lvl, sub, sub lvl]}}}} (deaths: your deaths to the NM,
    2026-12-06; jobs: 2.84.0, your character's jobs and levels at your kills and deaths, kept beside the rows so an older
    monitor still reads them), or None when there is no history file yet (the first run then reads the whole log in)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("nms"), dict):
        return None
    return {"t": int(d.get("t") or 0), "nms": {k: v for k, v in d["nms"].items() if isinstance(v, dict)}}


def save_history(path, hist):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "t": hist["t"], "nms": dict(sorted(hist["nms"].items()))}, f, ensure_ascii=False)
    os.replace(tmp, path)


def mine_of(ev):
    """1 when the event is yours: its "mine" field, or for a death logged before that field, killed by you."""
    if "mine" in ev:
        return 1 if ev.get("mine") else 0
    return 1 if ev.get("who") == "you" else 0


def job_key(kind, row):
    """(2.84.0) Which kill ("kill") or death ("slain") history row a "jobs" entry belongs to: its time and name."""
    return "%s|%d|%s" % ("k" if kind == "kill" else "d", row[0], row[1])


def jobs_of(ev):
    """(2.84.0, user 2026-12-22: "For each NM, your deaths and kills should also log the job/subjob and my lv at that
    time") [your character, main job, level, support job, its level] from an NM log line (death: "me", slain:
    "player"), or None when the line has no jobs (the add-on before 2.84.0, or not yours)."""
    job = ev.get("j")
    if not job or not isinstance(job, str):
        return None
    lvl, sub_lvl = ev.get("l"), ev.get("sl")
    return [str(ev.get("me") or ev.get("player") or ""), job, int(lvl) if isinstance(lvl, (int, float)) else None,
            str(ev.get("sj") or ""), int(sub_lvl) if isinstance(sub_lvl, (int, float)) else 0]


def add_history(hist, events, key_of):
    """Adds the NM log's kills, drops and your deaths to NMs that the history does not hold yet (from its newest
    second on; rows already kept for that second are not added twice). key_of(mob id) -> the NM's checklist key or
    None. Returns the new rows as [(key, "kill" / "drop" / "slain", row)]."""
    top = hist.get("t", 0)
    kept = {}   # (key, kind, row) -> how many rows of the newest second were kept already
    for key, rec in hist["nms"].items():
        for kind, rows in (("kill", rec.get("kills") or []), ("drop", rec.get("drops") or []),
                           ("slain", rec.get("deaths") or [])):
            for row in rows:
                if row and row[0] == top:
                    k = (key, kind, tuple(row))
                    kept[k] = kept.get(k, 0) + 1
    new = []
    for ev in events:
        if ev.get("e") not in ("death", "drop", "slain") or ev["t"] < top:
            continue
        key = key_of(ev.get("id"))
        if key is None:
            continue
        if ev["e"] == "death":
            kind, row = "kill", [int(ev["t"]), str(ev.get("by") or ""), str(ev.get("who") or ""), mine_of(ev)]
        elif ev["e"] == "slain":
            kind, row = "slain", [int(ev["t"]), str(ev.get("player") or ""), 1 if ev.get("mine") else 0]
        else:
            kind, row = "drop", [int(ev["t"]), int(ev.get("item") or 0), str(ev.get("to") or ""), mine_of(ev)]
        k = (key, kind, tuple(row))
        if kept.get(k):
            kept[k] -= 1
            continue
        rec = hist["nms"].setdefault(key, {"kills": [], "drops": []})
        rec.setdefault("kills", [])
        rec.setdefault("drops", [])
        rec.setdefault({"kill": "kills", "drop": "drops", "slain": "deaths"}[kind], []).append(row)
        jobs = jobs_of(ev) if kind != "drop" and row[-1] else None
        if jobs:
            rec.setdefault("jobs", {})[job_key(kind, row)] = jobs
        hist["t"] = max(hist.get("t", 0), row[0])
        new.append((key, kind, row))
    return new


def your_deaths(hist):
    """(2026-12-06, user: "show red X on NM name once died and not win ever") {NM key: how many times it killed your
    character} from the history ({} without one)."""
    out = {}
    for key, rec in ((hist or {}).get("nms") or {}).items():
        count = sum(1 for row in rec.get("deaths") or [] if row and row[2])
        if count:
            out[key] = count
    return out


def your_name(kind, row):
    """(2.84.0) Your character's name in a kill or death row when the row tells it: the dead player, your own kill's
    killer, your pet's master ("Kenny (Carbuncle)"); None for a squad member's or a party bot's kill."""
    if kind == "slain":
        return row[1] or None
    if row[2] == "you":
        return row[1] or None
    if row[2] == "pet" and " (" in row[1]:
        return row[1].split(" (", 1)[0] or None
    return None


def kill_day(t):
    """The local day (YYYY-MM-DD) of a log time."""
    return datetime.date.fromtimestamp(t).isoformat()


def mark_from_history(entries, new, nm_of_key, slug_of_item, backfill=False):
    """Marks the checklist from your new kills and drops (rows with mine = 1): each kill counts one more (on the
    first read of the whole log, the larger of your own count and the log's), first / last are the days of the
    kills, and a drop of the NM's own items is ticked. Returns the keys changed."""
    kills, drops = {}, {}
    for key, kind, row in new:
        if kind not in ("kill", "drop") or not row[3]:   # (your deaths do not mark the checklist)
            continue
        if kind == "kill":
            kills.setdefault(key, []).append(row[0])
        else:
            slug = slug_of_item(row[1])
            if slug:
                drops.setdefault(key, set()).add(slug)
    changed = []
    for key in sorted(set(kills) | set(drops)):
        nm = nm_of_key(key)
        if nm is None:
            continue
        old = dict(entries.get(key) or {})
        times = kills.get(key, [])
        count = (old.get("kills") or 0)
        count = max(count, len(times)) if backfill else count + len(times)
        own = drop_slugs(nm)
        got = set(old.get("drops") or []) | {d for d in drops.get(key, set()) if d in own}
        count = min(KILLS_MOST, max(count, 1 if got else 0))
        if count == 0:
            continue
        days = [kill_day(t) for t in times] or [datetime.date.today().isoformat()]
        entry = {"kills": count, "drops": [d for d in own if d in got],
                 "first": min([old["first"]] + days) if old.get("first") else min(days),
                 "last": max([old["last"]] + days) if old.get("last") else max(days)}
        if entry != old:
            entries[key] = entry
            changed.append(key)
    return changed


class Nms:
    def __init__(self, server, db=None, maps=None, data_path=DATA_FILE, checklist_path=None):
        self.server = server
        self.db = db
        self.maps = maps
        self.data_path = data_path
        self.checklist_path = checklist_path or paths.store(CHECKLIST_NAME)
        self.checklist_lock = threading.Lock()
        # (2026-12-05) the kill and drop history beside the checklist, and the log signature it was last read at
        self.history_path = os.path.join(os.path.dirname(self.checklist_path), HISTORY_NAME)
        self.history_sig = None
        self.history_stamp = ""
        self.history = None
        self.data, self.data_at = None, 0
        self.floors = None   # nm_floors.json, once read (known_floors)
        self.places = {}     # zone -> placements (cached: they need the map pictures)
        self.places_key = None   # (2.11.1) what the kept placements were worked out from (places_signature)
        self.places_lock = threading.Lock()
        self.db_retry_at = 0  # after a failed database read, the next try waits (a refused connect takes seconds)
        self.db_error = None

    def _data(self):
        try:
            at = os.path.getmtime(self.data_path)
        except OSError:
            at = 0
        if self.data is None or at != self.data_at:
            self.data, self.data_at, self.places, self.places_key = load_data(self.data_path), at, {}, None
        return self.data

    # (2.11.1) An area's placements take 0.3 s to work out (up to 3 s: every floor's picture is decoded and scored),
    # 60 s for all of them, and a region's cards waited for all its areas: kept on disk beside the map pictures, so
    # they are worked out once, not after every start. They depend only on the NM data, the map table and the client.
    # (2.40.1) Only on the NMs' order, areas and spawns of the NM data: the whole file was in the key, so a change to the
    # cards' text (2.38.1 and 2.39.0: pop items, where to get them) threw every placement away at the next start.
    # (2.60.4) The floor rules live in world_monitor_maps.py, so its text is in the key too: 2.60.3 changed them without
    # raising PLACES_FORMAT, and the NMs tab kept showing DeVyu Headhunter on Beadeaux's second map from the old file.
    PLACES_FORMAT = 3   # (2.50.4) floors from the ink each floor draws itself (Maps.scores)

    def places_path(self):
        return os.path.join(self.maps.cache_dir, "places.json") if self.maps else None

    @staticmethod
    def floor_rules_digest():
        """The text of world_monitor_maps.py, where the floor rules are, and of the spawns' known floors: any change to
        them works the places out again."""
        import world_monitor_maps as wm
        h = hashlib.sha1()
        for path in (wm.__file__, FLOORS_FILE):
            try:
                with open(path, "rb") as f:
                    h.update(f.read().replace(b"\r\n", b"\n"))
            except OSError:
                h.update(b"-")
        return h.hexdigest()

    def known_floors(self, zone):
        """{spawn id: map} of the NM spawns whose floor the areas' collision meshes told (nm_floors.json, made by
        tools/make_nm_floors.py); the others go by the pictures."""
        if self.floors is None:
            try:
                with open(FLOORS_FILE, "r", encoding="utf-8") as f:
                    self.floors = json.load(f).get("zones") or {}
            except (OSError, ValueError):
                self.floors = {}
        return {int(i): m for i, m in (self.floors.get(str(zone)) or {}).items() if m}

    def places_signature(self):
        h = hashlib.sha1(b"%d|%s|" % (self.PLACES_FORMAT, self.floor_rules_digest().encode("ascii")))
        # (what area() reads: an NM's index, its area and its spawns' ids, points and heights)
        spawns = [[nm.get("zone"), nm.get("spawn") or []] for nm in self._data().get("nms") or []]
        h.update(json.dumps(spawns, sort_keys=True, default=str).encode("utf-8"))
        h.update(json.dumps(self.maps.table if self.maps else None, sort_keys=True, default=str).encode("utf-8"))
        h.update(("|%s|%s" % (self.maps.game if self.maps else "", bool(self.maps and self.maps.available()))).encode("utf-8"))
        return h.hexdigest()

    def _load_places(self):
        """The kept placements, when they were worked out from the same data (once per data change)."""
        if self.places_key is not None:
            return
        self.places_key = self.places_signature()
        try:
            with open(self.places_path(), "r", encoding="utf-8") as f:
                kept = json.load(f)
        except (OSError, ValueError, TypeError):
            return
        if kept.get("key") == self.places_key:
            self.places.update({int(z): v for z, v in (kept.get("zones") or {}).items()})

    def _save_places(self):
        path = self.places_path()
        if not path:
            return
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"key": self.places_key, "zones": {str(z): v for z, v in self.places.items()}}, f,
                          separators=(",", ":"))
            os.replace(path + ".tmp", path)
        except OSError:
            pass

    def warm_places(self, pause=0.01):
        """Works out every area's placements and makes its map pictures, once, in the background (at start). The
        decoded pictures of each area are let go when it is done, so the whole world is never held in memory."""
        if not (self.maps and self.maps.available()):
            return 0
        self._data()
        with self.places_lock:
            self._load_places()
        zones = sorted({nm["zone"] for nm in self._data().get("nms") or []})
        made = 0
        for zone in zones:
            had = set(self.maps.decoded)
            if zone not in self.places:
                self.area(zone, save=False)
                made += 1
            for m in self.maps.maps_of(zone):
                self.maps.png(m["file"])
            for key in set(self.maps.decoded) - had:
                self.maps.decoded.pop(key, None)
            if made and made % 20 == 0:
                with self.places_lock:
                    self._save_places()
            time.sleep(pause)       # (lets the page's requests in between)
        if made:
            with self.places_lock:
                self._save_places()
        return made

    def catalogue(self):
        """Every NM with its words, without the spawn areas (the page asks for those per area)."""
        settings = read_settings(self.server)
        d = self._data()
        zones = {}
        if getattr(self, "inner", None) is None:
            self.inner = load_inner_areas()
        for zid, z in (d.get("zones") or {}).items():
            row = dict(z)
            row["on"] = zone_on(z, settings)
            row["maps"] = len(self.maps.maps_of(int(zid))) if self.maps else 0
            if int(zid) in self.inner:
                row["after"] = self.inner[int(zid)]     # (2.63.0) listed right after this area (inner_areas)
            zones[zid] = row
        nms = []
        for i, nm in enumerate(d.get("nms") or []):
            row = {k: nm.get(k) for k in ("zone", "name", "kind", "lvl", "species", "jobs", "ids", "cond", "big")}
            row["has_how"] = bool(nm.get("how"))   # (2026-12-03) hand-written spawn words: the NM log's spawn lines use them
            row["i"] = i
            row["key"] = nm_key(nm)
            row["on"] = zones.get(str(nm["zone"]), {}).get("on", False)
            row["area_exp"] = EXPANSION_ID.get(zones.get(str(nm["zone"]), {}).get("exp"), "orig")
            row["need"] = nm["content"] if nm.get("content") in CONTENT_TAGS else row["area_exp"]
            row["exp"] = row["need"]
            added = added_by_update(nm, row["key"], nm.get("content") in CONTENT_TAGS)
            if added:
                row["added"] = added
                row["exp"] = era_of(added["date"], row["need"])
            row["placed"] = bool(nm.get("spawn"))
            row.update(describe(nm, settings))
            if not content_on(nm.get("content"), settings):
                name = next((en for key, en, _, _, _ in EXPANSIONS if key == nm["content"]), nm["content"])
                row["on"] = False
                row["yours"] = "not on your server: %s content is off, so the server leaves it out" % name
            nms.append(row)
        game_ok = bool(self.maps and self.maps.available())
        expansions = [{"id": key, "en": en, "ja": ja, "date": date, "on": setting is None or settings.get(setting, 1) != 0,
                       "logo": game_ok and self.maps.logo(key) is not None} for key, en, ja, setting, date in EXPANSIONS]
        return {"kinds": KINDS, "open_world": sorted(OPEN_WORLD), "zones": zones, "nms": nms, "expansions": expansions,
                # (2.10.8) the world map's PNG (kept on disk), not its decoded picture: decoding it took 0.2 s
                "world_file": self.maps.WORLD if game_ok and self.maps.png(self.maps.WORLD) else None,
                # (2.25.0) the game's Near East map, for Aht Urhgan's map
                "east_file": self.maps.EAST if game_ok and self.maps.png(self.maps.EAST) else None,
                "settings": nm_settings(settings), "maps_ok": game_ok,
                # (2.16.0) a mark of the HD map packs in use, for the picture addresses
                "map_v": self.maps.version() if game_ok and hasattr(self.maps, "version") else "game"}

    def saved(self):
        empty = {"beat": 0, "timer": {}, "cooldown": {}}
        if self.db is None:
            return empty, None
        if time.time() < self.db_retry_at:
            return empty, self.db_error
        try:
            rows = self.db.query("SELECT name, value FROM server_variables WHERE name LIKE '[NM%'")
            self.db_error = None
            return parse_saved(rows), None
        except Exception as e:
            self.db_retry_at = time.time() + 30
            problem = getattr(self.db, "problem", None)
            self.db_error = problem(e) if problem else "database not reachable: %s" % e
            return empty, self.db_error

    def live_states(self, server_up, now=None):
        """The state of every NM that has one: {"states": {index: state}, "live": ..., "saved_ok": ...}"""
        now = time.time() if now is None else now
        nms = self._data().get("nms") or []
        if server_up is not False:
            ask_live(self.server, now, sorted({mid for nm in nms for mid in nm.get("ph_ids") or []}))
        live = read_live(self.server, now)
        saved, db_error = self.saved()
        settings = read_settings(self.server)
        mode = int(settings["NM_TIMER_MODE"])
        states = {}
        counts = {s: 0 for s in STATE_ORDER}
        for i, nm in enumerate(nms):
            st = nm_state(nm, [id_state(mid, live, saved, now, mode, server_up) for mid in nm.get("ids") or []], now)
            counts[st["s"]] += 1
            if st["s"] != "unknown":
                states[i] = st
        info = {k: live.get(k) for k in ("ok", "reason", "age", "stale", "time", "every")}
        if server_up is False:
            info["reason"] = "the server is stopped"
        phs = ph_positions(nms, live) if server_up is not False else {}
        return {"states": states, "phs": phs, "counts": counts, "live": info, "server_up": server_up,
                "db_error": db_error, "mode": mode, "beat": saved.get("beat"), "now": int(now), "settings": nm_settings(settings)}

    def _id_keys(self):
        """{mob id: the NM's checklist key} and {key: NM}"""
        nms = self._data().get("nms") or []
        keys, by_key = {}, {}
        for nm in nms:
            key = nm_key(nm)
            by_key.setdefault(key, nm)
            for mid in nm.get("ids") or []:
                keys.setdefault(int(mid), key)
        return keys, by_key

    def uses_of(self, slug):
        """(2026-12-07) What an item is used for, from nm_data.json's uses (tools/nm_item_uses.py), for the card:
        [{"k": "pop", "nm", "zone", "area", "npc", "i": the NM's index or None}, {"k": "battle" / "quest" / "mission" /
        "trade", "name", "area"}]."""
        return self.uses_rows((self._data().get("uses") or {}).get(slug))

    def uses_rows(self, uses):
        """uses_of for a list of uses as the data files hold them (the item box of the Character page has its own)."""
        zones = self._data().get("zones") or {}
        out = []
        for use in uses or []:
            if not isinstance(use, list) or len(use) < 3:
                continue
            if use[0] == "pop" and len(use) >= 4:
                z = use[2]
                out.append({"k": "pop", "nm": use[1], "zone": z, "area": (zones.get(str(z)) or {}).get("name", ""),
                            "npc": use[3], "i": self._nm_index().get((z, use[1]))})
            else:
                row = {"k": use[0], "name": use[1], "area": use[2]}
                if len(use) > 3 and isinstance(use[3], dict):
                    row.update(self._trade_summary(use[3]))
                out.append(row)
        return out

    def _item_brief(self, iid, slug):
        """(2.80.0) An item named in a trade's summary, for a link with its hover box: item_info (kind, gear) with the
        client's names, description and icon, and its BG-Wiki link; no uses (two items naming each other would never
        end)."""
        rows = self._data().get("items") or {}
        it = item_info(slug, rows) if slug else {"slug": "item-%d" % iid, "name": "Item #%d" % iid, "kind": "item", "key": False}
        it["id"] = iid
        reader = getattr(self, "items", None)
        client = reader.text(iid) if reader is not None else None
        if client:
            it["name"], it["desc"], it["icon"] = client["name"], client["desc"], True
        if not it.get("ja"):
            ja_reader = getattr(self, "items_ja", None)
            ja = ja_reader.text(iid) if ja_reader is not None else None
            it["ja"] = ja["name"] if ja else ""
        it["link"] = item_link(it["name"])
        return it

    def _trade_summary(self, d):
        """(2.79.0) A trade's summary for the card (nm_item_uses.trade_details): {"quest": {"name", "ja"}, "with":
        [item], "get": [item] (items as _item_brief), "gil": n or [lowest, highest], "ki": [names]}, each only when the script shows it. The
        quest's and items' names are the game client's own (English and Japanese) when it is there."""
        out = {}
        q = d.get("q")
        if isinstance(q, list) and len(q) >= 3:
            en, ja = q[2], ""
            namer = getattr(self, "quest_name", None)
            if namer is not None and q[0] is not None:
                try:
                    en, ja = namer(q[0], q[1])
                    en = en or q[2]
                except Exception:
                    en, ja = q[2], ""
            out["quest"] = {"name": en, "ja": ja}
        slugs = None
        for key, name in (("w", "with"), ("r", "get")):
            pairs = [p for p in d.get(key) or [] if isinstance(p, list) and len(p) == 2]
            if not pairs:
                continue
            slugs = slugs if slugs is not None else self._slug_of_item()
            out[name] = [self._item_brief(iid, slug or slugs.get(iid) or "") for iid, slug in pairs]
        if d.get("g"):
            out["gil"] = d["g"]
        if d.get("ki"):
            out["ki"] = list(d["ki"])
        return out

    def sources_of(self, slug):
        """(2026-12-08) Where to get a pop item, from nm_data.json's sources (tools/nm_item_sources.py), for the card:
        [{"k": "drop", "mob", "zone", "area", "rate", "i": its NM index or None}, {"k": "battle", "name", "area"},
        {"k": "zeni", "price": [min, max], "seals"}, {"k": "craft" / "desynth", "craft", "lvl", "with": [names]},
        {"k": "shop", "name", "area", "price"}, {"k": "fish", "area"}, {"k": "box", "item"}, {"k": "more", "n"}]."""
        data = self._data()
        zones = data.get("zones") or {}
        slugs = None
        out = []
        for src in (data.get("sources") or {}).get(slug) or []:
            if not isinstance(src, list) or not src:
                continue
            k = src[0]
            if k == "drop" and len(src) >= 4:
                out.append({"k": k, "mob": src[1], "zone": src[2], "rate": round(src[3] / 10.0, 2),
                            "area": src[4] if len(src) > 4 else (zones.get(str(src[2])) or {}).get("name", ""),
                            "i": self._nm_index().get((src[2], src[1]))})
            elif k == "battle" and len(src) >= 3:
                out.append({"k": k, "name": title_case(src[1]), "area": src[2]})
            elif k == "zeni" and len(src) >= 3:
                out.append({"k": k, "price": src[1], "seals": [item_name(x) for x in src[2] or []]})
            elif k in ("craft", "desynth") and len(src) >= 4:
                slugs = slugs if slugs is not None else self._slug_of_item()
                names = []
                for iid, sl in src[3]:
                    client = self.items.text(iid) if getattr(self, "items", None) is not None else None
                    names.append(client["name"] if client else item_name(sl) if sl else "Item #%d" % iid)
                out.append({"k": k, "craft": src[1], "lvl": src[2], "with": names})
            elif k == "shop" and len(src) >= 4:
                out.append({"k": k, "name": src[1], "area": src[2], "price": src[3]})
            elif k == "fish" and len(src) >= 2:
                out.append({"k": k, "area": src[1]})
            elif k == "box" and len(src) >= 2:
                iid, sl = src[1]
                client = self.items.text(iid) if getattr(self, "items", None) is not None else None
                out.append({"k": k, "item": client["name"] if client else item_name(sl)})
            elif k == "more" and len(src) >= 3:
                out.append({"k": k, "n": src[2]})
        return out

    def _nm_index(self):
        """(zone, name) -> the NM's index in nm_data.json, made again when the file changes"""
        data = self._data()
        if getattr(self, "_nm_index_of", (None,))[0] is not data:
            self._nm_index_of = (data, {(n["zone"], n["name"]): i for i, n in enumerate(data.get("nms") or [])})
        return self._nm_index_of[1]

    def _slug_of_item(self):
        """item id -> its slug in nm_data.json's items"""
        out = {}
        for slug, row in (self._data().get("items") or {}).items():
            if isinstance(row, list) and row:
                out.setdefault(row[0], slug)
        return out

    def item_name(self, item_id, slugs=None):
        """An item's name from its id: the client's own when it is there, else from nm_data.json, else "Item #id"."""
        reader = getattr(self, "items", None)
        client = reader.text(item_id) if reader is not None and item_id else None
        if client:
            return client["name"]
        slug = (slugs if slugs is not None else self._slug_of_item()).get(item_id)
        return item_name(slug) if slug else "Item #%d" % item_id

    def sync_history(self):
        """Reads new kills and drops from the NM log into the history (nm_history.json) and marks your checklist
        from yours. Cheap when the log has not changed. Returns a stamp that changes with the history."""
        sig = events_signature(self.server)
        if sig == self.history_sig:
            return self.history_stamp
        if not any(sig):
            # (no NM log at all, as a server that never ran the add-on: nothing is written, so the first real log
            # is still read in whole and counted against your own marks, never on top of them)
            self.history_sig = sig
            return self.history_stamp
        with self.checklist_lock:
            hist = load_history(self.history_path)
            # (a history that has seen nothing yet counts as none: its first kills are counted against your marks)
            backfill = hist is None or (not hist["t"] and not any(
                (r.get("kills") or r.get("drops")) for r in hist["nms"].values()))
            hist = hist or {"t": 0, "nms": {}}
            events, sig = read_all_events(self.server)
            keys, by_key = self._id_keys()
            new = add_history(hist, events, lambda mid: keys.get(int(mid)) if isinstance(mid, (int, float)) else None)
            try:
                if new or backfill:
                    save_history(self.history_path, hist)
                if new:
                    slugs = self._slug_of_item()
                    entries = load_checklist(self.checklist_path)
                    if mark_from_history(entries, new, by_key.get, slugs.get, backfill):
                        save_checklist(self.checklist_path, entries)
            except OSError:
                return self.history_stamp   # (the folder is not writable: try again next time)
            self.history_sig = sig
            rows = sum(len(r.get("kills") or []) + len(r.get("drops") or []) + len(r.get("deaths") or [])
                       for r in hist["nms"].values())
            self.history_stamp = "%d:%d" % (hist["t"], rows)
            self.history = hist
        return self.history_stamp

    def how_of(self, nm):
        """(2.37.0) How one NM comes out with this server's rules, for its card on the World map: {"how": words,
        "notes": [...], "on": False when the server leaves it out}. The same words as the NMs tab (describe)."""
        settings = read_settings(self.server)
        d = describe(nm, settings)
        zone = (self._data().get("zones") or {}).get(str(nm["zone"])) or {}
        out = {"how": d.get("yours") or d.get("retail") or "", "notes": d.get("notes") or [],
               "on": zone_on(zone, settings) if zone else True, "pops": self.pops_of(nm)}
        if not content_on(nm.get("content"), settings):
            name = next((en for key, en, _, _, _ in EXPANSIONS if key == nm["content"]), nm["content"])
            out.update({"on": False, "how": "not on your server: %s content is off, so the server leaves it out" % name})
        return out

    def history_of(self, nm):
        """An NM's kills, drops and your deaths to it, newest first (at most HISTORY_SHOWN of each), with item
        names. (2.84.0) Your kills and deaths carry "you": {name, job, lvl, sub, slvl, from}: from "log" (the NM log
        line had them) or "trail" (logged before 2.84.0: the main job and level from the travel history, through
        levels_at, which the monitor sets; no support job)."""
        self.sync_history()
        rec = (self.history or load_history(self.history_path) or {"nms": {}})["nms"].get(nm_key(nm)) or {}
        slugs = self._slug_of_item()
        kills = sorted(rec.get("kills") or [], key=lambda r: -r[0])
        drops = sorted(rec.get("drops") or [], key=lambda r: -r[0])
        deaths = sorted(rec.get("deaths") or [], key=lambda r: -r[0])
        out = {"kills": [{"t": r[0], "by": r[1], "who": r[2], "mine": bool(r[3])} for r in kills[:HISTORY_SHOWN]],
               "drops": [{"t": t, "item": iid, "slug": slugs.get(iid), "name": self.item_name(iid, slugs), "to": to,
                          "mine": bool(mine)} for t, iid, to, mine in drops[:HISTORY_SHOWN]],
               "deaths": [{"t": r[0], "player": r[1], "mine": bool(r[2])} for r in deaths[:HISTORY_SHOWN]],
               "kill_count": len(kills), "mine_count": sum(1 for r in kills if r[3]), "drop_count": len(drops),
               "death_count": len(deaths)}
        self._add_jobs(rec.get("jobs") or {}, out, kills, deaths)
        return out

    def _add_jobs(self, jobs, out, kills, deaths):
        """(2.84.0) Puts "you" on the history's own kills and deaths (see history_of)."""
        missing = []    # (row out, name or None, t, death?)
        for kind, rows, shown in (("kill", kills, out["kills"]), ("slain", deaths, out["deaths"])):
            for row, o in zip(rows, shown):
                if not o["mine"]:
                    continue
                got = jobs.get(job_key(kind, row))
                if got:
                    o["you"] = {"name": got[0], "job": got[1], "lvl": got[2], "sub": got[3], "slvl": got[4], "from": "log"}
                else:
                    missing.append((o, your_name(kind, row), row[0], kind == "slain"))
        ask = getattr(self, "levels_at", None)
        if not missing or ask is None:
            return
        try:
            found = ask([(name, t, death) for _, name, t, death in missing])
        except Exception as e:    # (the jobs are a help: the history still shows without them)
            print("[world monitor] levels from the travel history failed: %s" % e, file=sys.stderr)
            return
        for (o, _, _, _), got in zip(missing, found):
            if got:
                o["you"] = {"name": got["name"], "job": got["job"], "lvl": got["lvl"], "sub": "", "slvl": 0, "from": "trail"}

    def events(self, since=0, limit=200):
        """The NM log after `since`: each event with the NM's index in the list (i, None for a mob nm_data.json does
        not have) and its name as the list writes it; a placeholder's event names its NM. Oldest first."""
        nms = self._data().get("nms") or []
        index = {}
        for i, nm in enumerate(nms):
            for mid in nm.get("ids") or []:
                index.setdefault(int(mid), i)
        raw, why = read_events(self.server, since, limit)
        out, slugs = [], None
        for ev in raw:
            nm_id = ev.get("nm") if ev["e"] == "ph" else ev.get("id")
            i = index.get(int(nm_id)) if isinstance(nm_id, (int, float)) else None
            fallback = ev.get("nmname") if ev["e"] == "ph" else ev.get("name")
            row = {"t": int(ev["t"]), "e": ev["e"], "i": i, "zone": ev.get("zone"),
                   "name": nms[i]["name"] if i is not None else str(fallback or "?").replace("_", " ")}
            for key in ("by", "who", "roll", "lvl", "why", "up", "idle", "to", "mine", "player"):
                if ev.get(key) not in (None, ""):
                    row[key] = ev[key]
            if ev["e"] == "ph":
                row["ph"] = str(ev.get("name") or "").replace("_", " ")
            if ev["e"] == "drop":
                slugs = slugs or self._slug_of_item()
                row["item"] = self.item_name(int(ev.get("item") or 0), slugs)
            out.append(row)
        # (2026-12-05) the history stamp: the page reads the checklist and the open NM's history again when it changes
        try:
            stamp = self.sync_history()
        except Exception as e:  # (the log still shows without it)
            print("[nms] history: %s" % e)
            stamp = self.history_stamp
        return {"events": out, "reason": why, "now": int(time.time()), "history": stamp}

    def detail(self, i):
        """One NM's details for its card: HP / MP, behaviour, drops (with each item's name, rate and whether it is a
        key drop) and what can be stolen. None for an unknown index."""
        nms = self._data().get("nms") or []
        if not (0 <= i < len(nms)):
            return None
        nm = nms[i]
        info = self.item_card

        out = {"i": i, "hp": nm.get("hp"), "mp": nm.get("mp"), "behave": nm.get("behave") or [],
               "detects": nm.get("detects") or [], "steal": [info(k) for k in nm.get("steal") or []],
               "drops": [], "links": wiki_links(nm["name"]),
               "family_pic": family_picture(nm["name"], nm.get("species")), "jobs": [j.upper() for j in nm.get("jobs") or []],
               "job_default": bool(nm.get("job_default"))}
        if nm.get("stat"):
            rate = stat_multiplier(self.server)
            out["stat"] = {"names": ["STR", "DEX", "VIT", "AGI", "INT", "MND", "CHR"], "lvl": nm.get("lvl"),
                           "lo": [int(v * rate) for v in nm["stat"]["lo"]], "hi": [int(v * rate) for v in nm["stat"]["hi"]],
                           "ranks": nm["stat"].get("ranks", "").upper(), "rate": rate}
        # (2026-12-05) each chance as on retail ("rate") and on this world ("yours": the drop rate in RULES,
        # without Treasure Hunter; "th": with TH1 to TH4)
        # (2.58.1) "big" = in this list for its long timer, but not marked notorious: other monsters' rate
        mult, out["drop_rule"] = drop_multiplier(self.server, notorious=not nm.get("big"))
        out["drop_rate"] = mult

        def chances(rate, share=1.0):
            return {"rate": round(rate / 10.0 * share, 2), "yours": round(drop_chance(rate, mult) * share, 2),
                    "th": [round(drop_chance(rate, mult, th) * share, 2) for th in range(1, 5)]}

        # (2026-12-08, user: "combine item set for drop like World map") the server rolls every entry of the list, and
        # some list the same item or "one of" set again: Kirin's two identical groups, King Behemoth's Abjurations at
        # 100% and 10%. One row per item or set: "rolls" = each roll's chances, highest first; its own chances are the
        # highest roll's. A group holding a key drop is a key row too (listed first, as on the World map)
        for dr, rates in self.merged_drops(nm):
            if dr[0]:
                row = dict(info(dr[0]), **chances(rates[0]))
                shares = [(row, 1.0)]
            else:
                total = sum(w for _, w in dr[2]) or 1
                group = [dict(info(k), **chances(rates[0], w / total)) for k, w in dr[2]]
                row = dict({"group": True, "items": group, "key": any(g.get("key") for g in group)}, **chances(rates[0]))
                shares = [(row, 1.0)] + [(g, w / total) for g, (_, w) in zip(group, dr[2])]
            if len(rates) > 1:
                for it, share in shares:
                    it["rolls"] = [chances(r, share) for r in rates]
            out["drops"].append(row)
        out["drops"].sort(key=lambda d: (not d.get("key"), -d["rate"]))
        out["pops"] = self.pops_of(nm)
        out["history"] = self.history_of(nm)
        return out

    @staticmethod
    def merged_drops(nm):
        """An NM's drop list with an item or set listed again as one: [[the entry, its rolls' rates, highest first]]"""
        merged = []
        for dr in nm.get("drops") or []:
            same = next((m for m in merged if m[0][0] == dr[0] and (dr[0] or m[0][2] == dr[2])), None)
            if same:
                same[1].append(dr[1])
            else:
                merged.append([dr, [dr[1]]])
        for _, rates in merged:
            rates.sort(reverse=True)
        return merged

    LIST_DROPS = 8      # the most drops of one NM in a list; its card has them all

    def lists(self):
        """What a wide NM list shows besides the catalogue, asked for after it so the page is not held up: {"nms": {i:
        {"hp", "behave", "drops": [[slug, chance in % on retail, and here]]}}, "items": {slug: the item, for its icon and
        hover box}}. Drops: equipment and Rare items first, the rarest of them first, then the rest by their chance."""
        data = self._data()
        table, items, out = data.get("items") or {}, {}, {}
        mults = {big: drop_multiplier(self.server, notorious=not big)[0] for big in (False, True)}
        reader = getattr(self, "items", None)
        for i, nm in enumerate(data.get("nms") or []):
            mult, best = mults[bool(nm.get("big"))], {}
            for dr, rates in self.merged_drops(nm):
                total = sum(w for _, w in dr[2]) or 1 if not dr[0] else 1
                for slug, share in [(dr[0], 1.0)] if dr[0] else [(k, w / total) for k, w in dr[2]]:
                    row = [slug, round(rates[0] / 10.0 * share, 2), round(drop_chance(rates[0], mult) * share, 2)]
                    if slug not in best or best[slug][1] < row[1]:
                        best[slug] = row
            for slug in best:
                if slug not in items:
                    it = items[slug] = item_info(slug, table)
                    client = reader.text(it["id"]) if reader is not None and it.get("id") else None
                    if client:
                        it["name"], it["desc"], it["icon"] = client["name"], client["desc"], True
            drops = sorted(best.values(), key=lambda d: (0, d[1]) if items[d[0]]["key"] else (1, -d[1]))
            row = {"hp": nm.get("hp"), "behave": nm.get("behave"), "drops": drops[:self.LIST_DROPS]}
            row = {k: v for k, v in row.items() if v}
            if row:
                out[i] = row
        return {"nms": out, "items": items}

    def item_card(self, slug):
        """One item for a card: item_info with the client's own name and description when the client is there
        (2026-12-03) and what it is used for (2026-12-07: the NM it calls at a ???, quests, missions, battlefields,
        trades)."""
        row = item_info(slug, self._data().get("items") or {})
        reader = getattr(self, "items", None)
        client = reader.text(row["id"]) if reader is not None and row.get("id") else None
        if client:
            row["name"], row["desc"], row["icon"] = client["name"], client["desc"], True
        used = self.uses_of(slug)
        if used:
            row["uses"] = used
        return row

    def pops_of(self, nm):
        """(2026-12-08, user: "hover on the item will show what it is and where to get it, click on it link to online
        link") the items and key items an NM's ??? or NPC takes, each with where to get it and its wiki page: for the
        NMs tab's card (detail) and the World map's (how_of)."""
        out = []
        for p in (nm.get("time") or {}).get("pops") or []:
            row = {"npc": npc_label(p.get("npc") or ""), "items": [], "kis": []}
            for slug in p.get("items") or []:
                it = self.item_card(slug)
                it["sources"] = self.sources_of(slug)
                it["link"] = item_link(it["name"])
                row["items"].append(it)
            for ki in p.get("kis") or []:
                name = item_name(ki.lower())
                row["kis"].append({"name": name, "link": item_link(name)})
            out.append(row)
        return out

    def checklist(self):
        """{"nms": {key: {"kills", "drops", "first", "last"}}, "deaths": {key: count}}: the NMs you marked beaten, and
        how many times each NM killed your character (2026-12-06)."""
        self.sync_history()
        with self.checklist_lock:
            return {"nms": load_checklist(self.checklist_path), "history": self.history_stamp,
                    "deaths": your_deaths(self.history or load_history(self.history_path))}

    def mark(self, body):
        """Saves one NM's checklist entry from the page: {"key", "kills", "drops"}. Returns {"key", "entry"} (entry
        None when the NM is no longer marked). Raises ValueError for an unknown NM or a bad entry."""
        if not isinstance(body, dict) or not isinstance(body.get("key"), str):
            raise ValueError("no NM key")
        nm = next((n for n in self._data().get("nms") or [] if nm_key(n) == body["key"]), None)
        if nm is None:
            raise ValueError("no such NM: %s" % body["key"])
        with self.checklist_lock:
            entries = load_checklist(self.checklist_path)
            entry = clean_entry(body, nm, entries.get(body["key"]))
            if entry is None:
                entries.pop(body["key"], None)
            else:
                entries[body["key"]] = entry
            save_checklist(self.checklist_path, entries)
        return {"key": body["key"], "entry": entry}

    def photo(self, i):
        """{"src", "page"} of the NM's photo on FFXIclopedia (see photo_source), or None."""
        nms = self._data().get("nms") or []
        if not (0 <= i < len(nms)):
            return None
        return photo_source(nms[i]["name"], paths.store("photos.json"))

    def floor_heights(self, zone):
        """(2.17.0) The heights of an area's NM spawns by the floor the pictures put them on: {map: [y, ...]}, for
        placing a player on its floor (world_monitor_maps.place_players). Empty for an area without NMs or maps."""
        if not self.maps or len(self.maps.maps_of(int(zone))) < 2:
            return {}
        places = self.area(int(zone))["spawns"]
        ys = {}
        for i, nm in enumerate(self._data().get("nms") or []):
            if nm["zone"] == int(zone):
                for sp in nm.get("spawn") or []:
                    ys[(i, sp["id"])] = sp.get("y")
        out = {}
        for pl in places:
            y = ys.get((pl["i"], pl["id"]))
            if pl.get("map") is not None and y is not None:
                out.setdefault(pl["map"], []).append(y)
        return out

    def area(self, zone, save=True):
        """One area's maps and where each of its NMs spawns on them (pixels on the 512 x 512 picture)."""
        import world_monitor_maps as wm
        zone = int(zone)
        maps = self.maps.maps_of(zone) if self.maps else []
        self._data()
        with self.places_lock:
            self._load_places()
        if zone not in self.places:
            out = []
            # (the floor of each spawn area from the pictures, then put right by the heights: wm.by_height)
            spawns = [(i, sp) for i, nm in enumerate(self._data().get("nms") or []) if nm["zone"] == zone
                      for sp in nm.get("spawn") or []]
            known = self.known_floors(zone) if len(maps) > 1 else {}
            ranked = [{"y": sp.get("y"), "scores": [(known[sp["id"]], 0.0)] if sp["id"] in known
                       else self.maps.scores(zone, [tuple(p) for p in sp.get("area") or [sp["at"]]])
                       if self.maps else []} for i, sp in spawns]
            floors = wm.by_height(ranked)
            for (i, sp), idx in zip(spawns, floors):
                pts = sp.get("area") or [sp["at"]]
                m = next((mm for mm in maps if mm["map"] == idx), None)
                if m is None:
                    out.append({"i": i, "id": sp["id"], "map": None})
                    continue
                px = [wm.to_pixel(m, p[0], p[1]) for p in pts]
                cx, cy = sum(p[0] for p in px) / len(px), sum(p[1] for p in px) / len(px)
                out.append({"i": i, "id": sp["id"], "map": idx, "c": [round(cx, 1), round(cy, 1)],
                            "grid": wm.grid(cx, cy),
                            "poly": [[round(a, 1), round(b, 1)] for a, b in px] if sp.get("area") else None})
            with self.places_lock:
                self.places[zone] = out
                if save:
                    self._save_places()
        return {"zone": zone, "maps": maps, "spawns": self.places[zone]}
