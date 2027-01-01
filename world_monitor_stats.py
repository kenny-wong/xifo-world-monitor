"""The My stats tab: monsters defeated (name and area), NMs, knockouts, time online and on the move, areas visited,
the limit break quests and when they were done, and the missions and quests finished. DOM-free.

Where each figure comes from:
  * your character's record (each program has its own reader): play time, nation and rank, the quest and mission logs.
  * the add-on's kill log (log/kill_log.jsonl): each monster your party defeats, read into stats/kills.json (Kills). Only kills seen since the add-on was installed.
  * the travel history (world_monitor_atlas.Store): time on the move, first visit to each area, knockouts with where
    and by what, level history (TrailStats keeps a summary per day in stats/trail_days.json).
  * Progress (stats/progress.json): the game keeps no dates, so the program looks at the logs every minute
    and keeps the time each quest, mission or area first showed. What was done before it started looking has no time.
"""
import json
import os
import re
import struct
import threading
import time

import world_monitor_atlas as atlas_info
import world_monitor_maps as maps_info
import world_monitor_site as site

NONE_MISSION = 0xFFFF
QUEST_AREA_BYTES = 64           # questlog_t: uint8 current[32], complete[32]
MISSION_FLAGS = 64              # missionlog_t: uint16 current, statusUpper, statusLower; bool complete[64]
MISSION_LOGS_N = 15
MOVE_GAP_S = 12                 # moving, the add-on writes a line every few seconds at most: two lines this close apart, 3 yalms or more apart, is walking
MOVE_FAR = 3
KILLS_RECENT = 200              # the newest kills kept one by one
KILL_LOG = "kill_log.jsonl"

QUEST_LOGS = [(0, "San d'Oria"), (1, "Bastok"), (2, "Windurst"), (3, "Jeuno"), (4, "Other Areas"), (5, "Outlands"),
              (6, "Aht Urhgan"), (7, "Crystal War"), (8, "Abyssea"), (9, "Adoulin"), (10, "Coalition")]
QUEST_LOG_KEYS = {"SANDORIA": 0, "BASTOK": 1, "WINDURST": 2, "JEUNO": 3, "OTHER_AREAS": 4, "OUTLANDS": 5,
                  "AHT_URHGAN": 6, "CRYSTAL_WAR": 7, "ABYSSEA": 8, "ADOULIN": 9, "COALITION": 10}
MISSION_LOGS = [(0, "San d'Oria"), (1, "Bastok"), (2, "Windurst"), (3, "Rise of the Zilart"),
                (6, "Chains of Promathia"), (4, "Treasures of Aht Urhgan"), (5, "Wings of the Goddess"),
                (9, "A Crystalline Prophecy"), (10, "A Moogle Kupo d'Etat"), (11, "A Shantotto Ascension"),
                (12, "Seekers of Adoulin"), (13, "Rhapsodies of Vana'diel"), (14, "The Voracious Resurgence")]
MISSION_LOG_KEYS = {"SANDORIA": 0, "BASTOK": 1, "WINDURST": 2, "ZILART": 3, "TOAU": 4, "WOTG": 5, "COP": 6,
                    "ASSAULT": 7, "CAMPAIGN": 8, "ACP": 9, "AMK": 10, "ASA": 11, "SOA": 12, "ROV": 13, "TVR": 14}
NATION_LOGS = (0, 1, 2)
# (2.71.0) the expansion each mission and quest log belongs to (None: the original game, always on); the server's
# ENABLE_<KEY> switch says whether it is on
MISSION_LOG_EXP = {3: "rotz", 6: "cop", 4: "toau", 5: "wotg", 9: "acp", 10: "amk", 11: "asa", 12: "soa", 13: "rov",
                   14: "tvr"}
QUEST_LOG_EXP = {6: "toau", 7: "wotg", 8: "abyssea", 9: "soa", 10: "soa"}
EXPANSION_NAMES = [("rotz", "Rise of the Zilart"), ("cop", "Chains of Promathia"), ("toau", "Treasures of Aht Urhgan"),
                   ("wotg", "Wings of the Goddess"), ("acp", "A Crystalline Prophecy"), ("amk", "A Moogle Kupo d'Etat"),
                   ("asa", "A Shantotto Ascension"), ("abyssea", "Abyssea"), ("soa", "Seekers of Adoulin"),
                   ("rov", "Rhapsodies of Vana'diel"), ("tvr", "The Voracious Resurgence")]
COP_LOG = 6

# The limit break quests (Jeuno log 3): quest id, name, the level cap before and after
LIMIT_BREAKS = [(128, "In Defiant Challenge", 50, 55), (129, "Atop the Highest Mountains", 55, 60),
                (130, "Whence Blows the Wind", 60, 65), (131, "Riding on the Clouds", 65, 70),
                (132, "Shattering Stars", 70, 75), (133, "New Worlds Await", 75, 80),
                (134, "Expanding Horizons", 80, 85), (135, "Beyond the Stars", 85, 90),
                (136, "Dormant Powers Dislodged", 90, 95), (137, "Beyond Infinity", 95, 99)]
LIMIT_SHOWN = site.LIMIT_SHOWN  # limit breaks always listed; later ones only once started

SMALL_WORDS = {"A", "AN", "AND", "AT", "BY", "FOR", "FROM", "IN", "OF", "ON", "OR", "THE", "TO", "WITH"}
ROMAN = re.compile(r"^[IVX]+$")


# ---------------------------------------------------------------- names
def pretty(enum_name):
    """A quest or mission enum name as a title: A_SQUIRES_TEST_II -> "A Squires Test II", JOURNEY_TO_BASTOK2 ->
    "Journey to Bastok 2"."""
    words = [w for w in str(enum_name).split("_") if w]
    out = []
    for i, w in enumerate(words):
        m = re.match(r"^([A-Z]+)(\d+)$", w)
        tail = ""
        if m and not ROMAN.match(m.group(1)):
            w, tail = m.group(1), " " + m.group(2)
        if ROMAN.match(w) and i > 0:
            out.append(w + tail)
        elif w in SMALL_WORDS and 0 < i < len(words) - 1:
            out.append(w.lower() + tail)
        else:
            out.append(w.capitalize() + tail)
    return " ".join(out)


def mob_name(name):
    return str(name or "").replace("_", " ")


def _sections(text, pattern, keys, chapters=None):
    """{log id: {id: name}} (in the file's order) from a Lua table of sections `[<pattern>] = { NAME = id, ... }`;
    commented lines and NONE left out, the first name of an id kept. chapters: a dict filled with {log id: {first id
    of a chapter: chapter title}} from the lines marked "-- Category" (Promathia's chapters; a commented one names the
    chapter that starts at the next id). "Sub-category" lines are not chapters."""
    out = {}
    heads = list(re.finditer(pattern, text))
    for i, m in enumerate(heads):
        log = keys.get(m.group(1))
        if log is None:
            continue
        body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        end = re.search(r"^\s*\},?\s*$", body, re.M)
        body = body[:end.start()] if end else body
        names = out.setdefault(log, {})
        pending = None
        for line in body.splitlines():
            if chapters is not None and re.search(r"--.*\bCategory\b", line) and "Sub-category" not in line:
                c = re.match(r"^\s*(?:--\s*)?([A-Z][A-Z0-9_]*)\s*=", line)
                if c:
                    pending = pretty(c.group(1))
            e = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)", line)
            if e and e.group(1) != "NONE":
                mid = int(e.group(2))
                names.setdefault(mid, pretty(e.group(1)))
                if pending:
                    chapters.setdefault(log, {})[mid] = pending
                    pending = None
    return out


def _read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def quest_names(server):
    """{quest log: {quest id: title}} from the server's scripts/globals/quests.lua ({} without one)."""
    text = _read(os.path.join(server or "", "scripts", "globals", "quests.lua"))
    return _sections(text, r"\[xi\.quest\.area\[xi\.questLog\.(\w+)\]\]\s*=\s*\{", QUEST_LOG_KEYS)


def mission_names(server, chapters=None):
    """{mission log: {mission id: title}} from the server's scripts/globals/missions.lua ({} without one); chapters:
    see _sections."""
    text = _read(os.path.join(server or "", "scripts", "globals", "missions.lua"))
    return _sections(text, r"\[xi\.mission\.area\[xi\.mission\.log_id\.(\w+)\]\]\s*=\s*\{", MISSION_LOG_KEYS, chapters)


# ---------------------------------------------------------------- names from the game client (2.72.0)
# (user, 2026-12-14: "add Jap version") The client's own quest and mission logs, in Japanese and English: "d_msg"
# tables (ROM/176/46-59 Japanese, 60-73 English), found by file id. Each entry starts with the quest or mission id
# (the files skip ids, and not the same ones in both languages, so the place in the file is not the id); ids the game
# has no quest for hold a placeholder ("SDクエスト32"). Promathia's log also holds its chapter titles.
CLIENT_QUESTS = {0: (55586, 55706), 1: (55587, 55707), 2: (55588, 55708), 3: (55589, 55709), 4: (55590, 55710),
                 5: (55591, 55711), 6: (55592, 55712), 7: (55602, 55722), 8: (55593, 55713), 9: (55619, 55739),
                 10: (55620, 55740)}                                   # quest log: (Japanese file id, English file id)
CLIENT_MISSIONS = {0: (55595, 55715), 1: (55596, 55716), 2: (55597, 55717), 3: (55598, 55718), 6: (55599, 55719),
                   7: (55600, 55720), 4: (55601, 55721)}               # mission log: the same
PLACEHOLDER = re.compile(r"シナリオ\d|ミッション\d|クエスト\d|Quest #?\d|を始めるには|^To (Begin|Commence) ")
CHAPTER_JA = re.compile(r"^第(\d+)章＜(.*)＞$")

# Where each quest starts: its text in the client's log names who gives it, the place and the area ("Client: Elki (Bat's
# Lair Inn, Bastok Mines)"). Words there that stand for an area, looked at first ("Throne Room, Imperial Ward"):
PLACE_ZONES = {"nsandoria": 231, "tavnazia": 26, "imperialward": 50, "salaheemssentinels": 50}
MOG_HOUSE = 0                   # (not an area of its own: every town has one)
# ... and the quests whose text names no area, or another one than where you accept it (read from LandSandBoat's scripts)
START_BY_HAND = {
    (0, 63): 100, (0, 64): 100, (0, 65): 100,           # the three Teamworks: Vilatroire stands in West Ronfaure
    (0, 88): 233, (0, 89): 233,                         # Prelude of Black and White, Pieuje's Decision: Chateau d'Oraguille
    (1, 28): 234, (1, 47): 234, (1, 59): 147,           # Blade of Darkness and of Death: Bastok Mines; of Evil: Beadeaux
    (1, 82): 245,                                       # Chips: Ghebi Damomohe, Lower Jeuno
    (4, 100): MOG_HOUSE, (4, 101): MOG_HOUSE, (4, 102): MOG_HOUSE,      # the Moogle's three
    (6, 22): 50, (6, 40): 50,                           # Omens, The Beast Within: the text says ???
    (7, 64): 230, (7, 68): 84, (7, 69): 80, (7, 70): 87, (7, 72): 230,  # Her Memories
}
PAST_LOG = 7                    # the Crystal War's log leaves out the "[S]" of its areas
# each log's own towns, listed first
HOME_ZONES = {0: (230, 231, 232, 233), 1: (234, 235, 236, 237), 2: (238, 239, 240, 241, 242), 3: (243, 244, 245, 246)}


def read_dmsg(path, every=False):
    """{id: first text} (every: {id: [all its texts]}) of a d_msg table (the client's message lists); {} when the file is not one. Header: "d_msg",
    u16 flags (the second: bytes inverted), u32 x 2, u32 file size, header size, table of contents size, entry size,
    data size, entry count. An entry: u32 field count, then (u32 offset, u32 kind) per field; kind 0 is a text at
    offset + 28, any other kind a number at offset (the first one: the entry's id; without one, its place)."""
    try:
        with open(path, "rb") as f:
            d = f.read()
    except (OSError, TypeError):
        return {}
    if d[:5] != b"d_msg" or len(d) < 0x40:
        return {}
    _, inverted, _, _, _, head, _, size, _, count = struct.unpack_from("<HHIIIIIIII", d, 8)
    if not size:
        return {}
    body = d[head:head + size * count]
    if inverted:
        body = bytes(b ^ 0xFF for b in body)
    out = {}
    for i in range(count):
        e = body[i * size:(i + 1) * size]
        texts, eid = [], None
        fields = struct.unpack_from("<I", e, 0)[0] if len(e) >= 4 else 0
        for k in range(min(fields, 20)):
            off, kind = struct.unpack_from("<II", e, 4 + 8 * k)
            if kind == 0 and off + 28 < len(e):
                texts.append(e[off + 28:].split(b"\0", 1)[0].decode("shift_jis", "replace").replace("\x07", "\n"))
            elif kind != 0 and eid is None and off + 4 <= len(e):
                eid = struct.unpack_from("<I", e, off)[0]
        if texts:
            out.setdefault(i if eid is None else eid, texts if every else texts[0])
    return out


def _key(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def _clean(text):
    """A log line without its indent marks (Promathia's "__") and the "+" some lines start with; "" for a
    placeholder."""
    text = re.sub(r"^[+_]+", "", str(text or "")).strip()
    return "" if PLACEHOLDER.search(text) else text


def client_lists(game, dat_path=maps_info.dat_path):
    """{"q": {quest log: ({id: Japanese}, {id: English})}, "m": {mission log: ...}} from the client ({} for the parts
    it lacks)."""
    out = {"q": {}, "m": {}}
    if not game:
        return out
    for kind, files in (("q", CLIENT_QUESTS), ("m", CLIENT_MISSIONS)):
        for log, (ja_id, en_id) in files.items():
            ja, en = read_dmsg(dat_path(game, ja_id)), read_dmsg(dat_path(game, en_id))
            if ja or en:
                out[kind][log] = (ja, en)
    return out


def localize(names, lists):
    """{log: {id: (English, Japanese)}} for the server's quests or missions ({log: {id: title}}): the client's own
    names of each id (the server's title where the client's English is missing; "" for a missing Japanese). A
    Promathia chapter's first mission shares the chapter's entry: its Japanese is the title inside 第N章＜...＞."""
    out = {}
    for log, ids in names.items():
        ja, en = lists.get(log) or ({}, {})
        got = {}
        for mid, title in ids.items():
            e, j = _clean(en.get(mid)), _clean(ja.get(mid))
            c = CHAPTER_JA.match(j)
            j = c.group(2) if c else j
            if e or j:
                got[mid] = (e or title, j)
        if got:
            out[log] = got
    return out


def chapter_ja(chapters, lists):
    """{log: {first id: Japanese chapter title "第2章 忘らるる聖者の島"}} for the chapters of mission_names(), found by
    their English title in the client's log."""
    out = {}
    for log, marks in (chapters or {}).items():
        ja, en = lists.get(log) or ({}, {})
        by_title = {_key(_clean(t)): i for i, t in en.items() if _clean(t)}
        for mid, title in marks.items():
            c = CHAPTER_JA.match(_clean(ja.get(by_title.get(_key(title)))))
            if c:
                out.setdefault(log, {})[mid] = "第%s章 %s" % (c.group(1), c.group(2))
    return out


_LETTERS = {c: None for c in range(128) if not chr(c).isalnum()}


def _place_key(text):
    """An area's name or a place as letters only, "[S]" kept: "The Eldieme Necropolis [S]" -> "eldiemenecropolis[s]"."""
    text = str(text or "").lower()
    past = "[s]" if "[s]" in text else ""
    return re.sub(r"^the ", "", re.sub(r"\s+", " ", text.replace("[s]", "")).strip()).translate(_LETTERS) + past


def zone_keys(zone_names):
    """{_place_key(name): zone id}."""
    out = {}
    for zone, name in sorted(zone_names.items()):
        if len(_place_key(name)) > 3:
            out.setdefault(_place_key(name), zone)
    return out


def start_zone(text, keys, past=False):
    """The area a quest starts in, from its text in the client's log, or None. The first place named there that is an area
    counts ("Eldieme Necropolis, Batallia Downs"), else the last one that ends with an area's name."""
    head, found, _ = str(text or "").partition("Summary")
    if not found:
        return None
    parts = [_place_key(p) for p in re.split(r"[,()]", head)]
    of = lambda key: (keys.get(key + "[s]") if past else None) or keys.get(key)
    for part in parts:
        if part in PLACE_ZONES:
            return PLACE_ZONES[part]
    for part in parts:
        if of(part):
            return of(part)
    names = {k.replace("[s]", "") for k in keys}
    for part in reversed(parts):
        ends = [k for k in names if part.endswith(k)]
        if ends:
            return of(max(ends, key=len))
    return None


def quest_starts(game, zone_names, dat_path=maps_info.dat_path):
    """{quest log: {quest id: the zone id it starts in}} from the client's English logs, with START_BY_HAND."""
    out = {}
    keys = zone_keys(zone_names)
    for log, (_, en_id) in CLIENT_QUESTS.items() if game else ():
        for qid, texts in read_dmsg(dat_path(game, en_id), every=True).items():
            zone = start_zone("\n".join(texts[1:]), keys, log == PAST_LOG)
            if zone is not None:
                out.setdefault(log, {})[qid] = zone
    for (log, qid), zone in START_BY_HAND.items():
        out.setdefault(log, {})[qid] = zone
    return out


def start_areas(log, items, zone_names):
    """The areas a log's quests start in, as the page lists them: [[zone id, name]]; its own towns first, then those with
    the most quests, [None, ""] last for quests whose area is not known. [] when none is known."""
    count = {}
    for it in items:
        count[it["zone"]] = count.get(it["zone"], 0) + 1
    home = HOME_ZONES.get(log, ())
    known = sorted((z for z in count if z is not None),
                   key=lambda z: (0, home.index(z), 0) if z in home else (1, -count[z], z))
    if not known:
        return []
    names = {**zone_names, MOG_HOUSE: "Mog House"}
    return [[z, names.get(z, "?")] for z in known] + ([[None, ""]] if None in count else [])


# ---------------------------------------------------------------- the database's bit fields
def _bytes(blob):
    if blob is None:
        return b""
    return bytes(blob)


def set_bits(data):
    """The numbers of the bits set in a byte string (bit n is byte n // 8, bit n % 8)."""
    return [i * 8 + b for i, byte in enumerate(data) for b in range(8) if byte >> b & 1]


def decode_quests(blob):
    """{quest log: {"done": [ids], "current": [ids]}} from chars.quests (logs with neither left out)."""
    data = _bytes(blob)
    out = {}
    for log in range(len(data) // QUEST_AREA_BYTES):
        part = data[log * QUEST_AREA_BYTES:(log + 1) * QUEST_AREA_BYTES]
        done, cur = set_bits(part[32:]), set_bits(part[:32])
        if done or cur:
            out[log] = {"done": done, "current": [q for q in cur if q not in done]}
    return out


def decode_missions(blob):
    """{mission log: {"current": id, "flags": [ids flagged complete]}} from chars.missions (NULL until a mission
    log is first saved)."""
    data = _bytes(blob)
    if len(data) < MISSION_LOGS_N * 6:
        return {}
    size = len(data) // MISSION_LOGS_N
    out = {}
    for log in range(MISSION_LOGS_N):
        off = log * size
        current = struct.unpack_from("<H", data, off)[0]
        flags = data[off + 6:off + 6 + MISSION_FLAGS]
        out[log] = {"current": current, "flags": [i for i, f in enumerate(flags) if f]}
    return out


def missions_done(log, rec, ids):
    """The missions of a log that are done: Chains of Promathia and ids from 64 on by the current mission (every one
    before it), the rest by its complete flag. flags None: the game only tells the current mission of this log, so
    every one before it is done. A log not started (current 0xFFFF) has none past 64."""
    current = rec.get("current", NONE_MISSION)
    by_current = rec.get("flags", []) is None
    flags = set(rec.get("flags") or [])
    out = []
    for mid in sorted(ids):
        if by_current or log == COP_LOG or mid >= MISSION_FLAGS:
            if current != NONE_MISSION and mid < current:
                out.append(mid)
        elif mid in flags:
            out.append(mid)
    return out


def decode_zones(blob):
    """The areas visited, from chars.zones."""
    return set_bits(_bytes(blob))


# ---------------------------------------------------------------- dates the database does not keep
class Progress:
    """The time each quest, mission and area first showed as done / visited, per character
    (logs/stats/progress.json): {"v": 1, "chars": {id: {"since": t, "q": {"log:id": t}, "m": {...}, "z": {zone: t}}}}.
    0 means it was done before the monitor started looking (since)."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = atlas_info._load_json(path, None) or {"v": 1, "chars": {}}

    def update(self, char_id, quests, missions, zones, now=None):
        """quests, missions: iterables of "log:id"; zones: of zone ids. Returns the character's record."""
        now = int(now if now is not None else time.time())
        with self.lock:
            chars = self.data.setdefault("chars", {})
            rec = chars.get(str(char_id))
            first = rec is None
            if first:
                rec = chars[str(char_id)] = {"since": now, "q": {}, "m": {}, "z": {}}
            changed = first
            for kind, keys in (("q", quests), ("m", missions), ("z", zones)):
                have = rec.setdefault(kind, {})
                for k in keys:
                    k = str(k)
                    if k not in have:
                        have[k] = 0 if first else now
                        changed = True
            if changed:
                atlas_info._save_json(self.path, self.data)
            return json.loads(json.dumps(rec))

    def of(self, char_id):
        with self.lock:
            rec = (self.data.get("chars") or {}).get(str(char_id))
            return json.loads(json.dumps(rec)) if rec else None


# ---------------------------------------------------------------- kills
def _blank_name():
    return {"total": 0, "me": 0, "first": 0, "last": 0, "mobs": {}, "days": {}, "recent": []}


def add_kill(rec, ev, day_of=atlas_info.local_day):
    """Counts one kill line into a player's record. mobs: {"zone|name": [count, lowest level, highest level, first,
    last, nm, yours (claim held)]}."""
    t = int(ev["t"])
    zone, mob, lvl = int(ev.get("zone") or 0), str(ev.get("mob") or "?"), int(ev.get("l") or 0)
    nm, me = 1 if ev.get("nm") else 0, 1 if ev.get("me") else 0
    rec["total"] += 1
    rec["me"] += me
    rec["first"] = min(rec["first"], t) if rec["first"] else t
    rec["last"] = max(rec["last"], t)
    key = "%d|%s" % (zone, mob)
    row = rec["mobs"].get(key)
    if row is None:
        rec["mobs"][key] = [1, lvl, lvl, t, t, nm, me]
    else:
        row[0] += 1
        row[1], row[2] = min(row[1], lvl), max(row[2], lvl)
        row[3], row[4] = min(row[3], t), max(row[4], t)
        row[5] = max(row[5], nm)
        row[6] += me
    day = day_of(t)
    rec["days"][day] = rec["days"].get(day, 0) + 1
    rec["recent"].append([t, zone, mob, lvl, nm, me, int(ev.get("pl") or 0), str(ev.get("j") or "")])
    del rec["recent"][:-KILLS_RECENT]


class Kills:
    """The kill log (log/kill_log.jsonl) counted per player into logs/stats/kills.json. A log read again from its
    start (state lost, a new file) adds nothing it added before: lines older than the newest second taken are
    skipped, and of that second as many as were taken."""

    def __init__(self, server, path, day_of=atlas_info.local_day):
        self.log = os.path.join(server or "", "log", KILL_LOG)
        self.path = path
        self.day_of = day_of
        self.lock = threading.Lock()
        self.data = atlas_info._load_json(path, None) or {"v": 1, "st": {}, "hw": [0, 0], "names": {}}

    def ingest(self):
        """Reads the new lines; True when any was counted."""
        with self.lock:
            st = self.data.setdefault("st", {})
            again = atlas_info.starts_over(self.log, st)
            events = []
            if not st.get("head") and os.path.isfile(self.log + ".1"):
                events = atlas_info.read_new(self.log + ".1", {})   # never read: the older file first
            events += atlas_info.read_new(self.log, st)
            hw_t, hw_n = self.data.get("hw") or [0, 0]
            skip_t, skip_n = (hw_t, hw_n) if again else (0, 0)
            taken = 0
            for ev in events:
                if ev.get("e") != "kill" or not isinstance(ev.get("n"), str):
                    continue
                t = int(ev["t"])
                if t < skip_t:
                    continue
                if t == skip_t and skip_n > 0:
                    skip_n -= 1
                    continue
                add_kill(self.data["names"].setdefault(ev["n"], _blank_name()), ev, self.day_of)
                if t > hw_t:
                    hw_t, hw_n = t, 1
                elif t == hw_t:
                    hw_n += 1
                taken += 1
            self.data["hw"] = [hw_t, hw_n]
            if taken or events:
                atlas_info._save_json(self.path, self.data)
            return taken > 0

    def of(self, name):
        with self.lock:
            rec = (self.data.get("names") or {}).get(name)
            return json.loads(json.dumps(rec)) if rec else None

    def log_exists(self):
        return os.path.isfile(self.log) or os.path.isfile(self.log + ".1")


# ---------------------------------------------------------------- the travel history
def day_summary(doc, name):
    """One day of the travel history for one player: {"play", "move" (seconds), "first": {zone: t}, "lv": [[t, lvl,
    job] the first time each level of each job showed], "ko": [[t, zone, lvl, job, by]], "jobs": job_time}."""
    pts = sorted((p for p in (doc.get("p") or {}).get(name, []) if isinstance(p, list) and len(p) >= 5),
                 key=lambda p: p[0])
    play = move = 0
    first = {}
    prev = None
    for p in pts:
        z = str(p[1])
        if z not in first:
            first[z] = p[0]
        if prev is not None:
            gap = p[0] - prev[0]
            if 0 < gap <= atlas_info.STAY_CAP_S:
                play += gap
            if 0 < gap <= MOVE_GAP_S and p[1] == prev[1] and (p[2] - prev[2]) ** 2 + (p[4] - prev[4]) ** 2 >= MOVE_FAR ** 2:
                move += gap
        prev = p
    lv, seen = [], set()
    for t, lvl, job in sorted((r for r in (doc.get("lv") or {}).get(name, []) if isinstance(r, list) and len(r) >= 3),
                              key=lambda r: r[0]):
        if (job, lvl) not in seen:
            seen.add((job, lvl))
            lv.append([t, lvl, job])
    ko = [[k[0], k[2], k[9] if len(k) > 9 else None, k[10] if len(k) > 10 else "", k[11] if len(k) > 11 else ""]
          for k in doc.get("ko") or [] if isinstance(k, list) and len(k) > 2 and k[1] == name]
    return {"play": play, "move": move, "first": first, "lv": lv, "ko": sorted(ko),
            "jobs": job_time(pts, (doc.get("lv") or {}).get(name, []))}


def job_time(pts, lv):
    """A day's play on each job: {job: [seconds, [[lvl, t, the job's seconds that day until then] the first time each
    level showed]]}. The time to the next point counts for the job at the point before."""
    at = {}
    for r in lv:
        if isinstance(r, list) and len(r) >= 3 and r[1] and r[2]:
            at.setdefault(r[0], []).append((r[1], r[2]))
    out, job, before = {}, None, None
    for p in pts:
        t = p[0]
        if job and before is not None and 0 < t - before <= atlas_info.STAY_CAP_S:
            out[job][0] += t - before
        before = t
        for lvl, job in at.pop(t, ()):
            rec = out.setdefault(job, [0, []])
            if all(r[0] != lvl for r in rec[1]):
                rec[1].append([lvl, t, rec[0]])
    return out


def job_levels(days):
    """How fast each job levelled, from the days' job_time in order: [{"job", "play", "steps": [[lvl, t, seconds played
    on the job until then]]}], in the order the jobs were first seen. Only a level above all before it is a step: a
    lower one is a level cap (a battlefield, a level sync) or a level lost."""
    out = {}
    for day in days:
        for job, (play, seen) in sorted(day.items(), key=lambda kv: kv[1][1][0][1] if kv[1][1] else 0):
            rec = out.setdefault(job, {"job": job, "play": 0, "steps": []})
            for lvl, t, sec in seen:
                if not rec["steps"] or lvl > rec["steps"][-1][0]:
                    rec["steps"].append([lvl, t, rec["play"] + sec])
            rec["play"] += play
    return list(out.values())


class TrailStats:
    """Day summaries of the travel history (day_summary), kept in logs/stats/trail_days.json and made again for a day
    whose point counts changed."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = atlas_info._load_json(path, None) or {"v": 1, "days": {}}

    def summary(self, store, name):
        """{"play", "move", "days", "first": {zone: t}, "lv": [...], "ko": [...], "jobs": job_levels, "job_days":
        [[day, {job: seconds}]], "since"} over every day kept."""
        with store.lock:
            index_days = {k: v for k, v in store.index.get("days", {}).items() if name in (v.get("n") or {})}
            sigs = {k: json.dumps(v.get("n", {}).get(name)) for k, v in index_days.items()}
            # (a day kept without "jobs" was summed up by an older version)
            want = [k for k in sorted(index_days) if (self.data["days"].get(k) or {}).get("sig", {}).get(name) != sigs[k]
                    or "jobs" not in self.data["days"][k]["names"].get(name, {})]
            docs = {k: store._doc_of(k) for k in want}
        with self.lock:
            changed = False
            for k, doc in docs.items():
                day = self.data["days"].setdefault(k, {"sig": {}, "names": {}})
                day["names"][name] = day_summary(doc, name)
                day["sig"][name] = sigs[k]
                changed = True
            if changed:
                atlas_info._save_json(self.path, self.data)
            out = {"play": 0, "move": 0, "days": 0, "first": {}, "lv": [], "ko": [], "since": None}
            jobs, used = [], []
            for k in sorted(index_days):
                s = (self.data["days"].get(k) or {}).get("names", {}).get(name)
                if not s:
                    continue
                out["days"] += 1 if s["play"] else 0
                out["play"] += s["play"]
                out["move"] += s["move"]
                for z, t in s["first"].items():
                    if z not in out["first"] or t < out["first"][z]:
                        out["first"][z] = t
                have = {(r[2], r[1]) for r in out["lv"]}
                # (r[1], r[2]: an old day may hold level 0 with no job, read while changing areas)
                out["lv"] += [r for r in s["lv"] if r[1] and r[2] and (r[2], r[1]) not in have]
                out["ko"] += s["ko"]
                jobs.append(s["jobs"])
                used.append(k)
                if out["since"] is None and s["first"]:
                    out["since"] = min(s["first"].values())
            out["jobs"] = job_levels(jobs)
            out["job_days"] = [[k, {j: r[0] for j, r in day.items() if r[0]}] for k, day in zip(used, jobs)]
            return out


def level_above(lv, cap):
    """The first time a level above cap showed in the level history, else None."""
    times = [t for t, lvl, _ in lv if lvl > cap]
    return min(times) if times else None


# ---------------------------------------------------------------- the page's figures
def limit_breaks(quests, progress, lv, genkai, local=None):
    """The limit break quests: [{"n", "id", "name", "from", "to", "done", "current", "at", "by"}]. at: when the
    monitor saw it done (None when before it looked); by: the first level above its old cap in the travel log."""
    jeuno = quests.get(3) or {"done": [], "current": []}
    seen = (progress or {}).get("q") or {}
    out = []
    for n, (qid, name, lo, hi) in enumerate(LIMIT_BREAKS, 1):
        done, cur = qid in jeuno["done"], qid in jeuno["current"]
        if n > LIMIT_SHOWN and not (done or cur):
            continue
        at = seen.get("3:%d" % qid) or None
        en, ja = ((local or {}).get(3) or {}).get(qid) or (name, "")
        out.append({"n": n, "id": qid, "name": en, "ja": ja, "from": lo, "to": hi, "done": done, "current": cur,
                    "at": at, "by": level_above(lv, lo) if done else None})
    return out


def quest_lists(quests, names, progress, enabled=lambda key: True, local=None, starts=None, zone_names=None):
    """(2.71.0, user 2026-12-14: "Show all ... with tick when it is done") Every quest of each quest log whose
    expansion is on (and of any log with a quest done or begun), in the file's order:
    [{"log", "name", "exp", "done_n", "of", "areas": start_areas(), "items": [{"id", "name", "done", "current", "at",
    "zone": where it starts (None: not known)}]}]. starts: quest_starts()."""
    seen = (progress or {}).get("q") or {}
    out = []
    for log, log_name in QUEST_LOGS:
        rec = quests.get(log) or {"done": [], "current": []}
        exp = QUEST_LOG_EXP.get(log)
        ln = dict(names.get(log) or {})
        for q in rec["done"] + rec["current"]:
            ln.setdefault(q, "Quest %d" % q)
        if not ln or not (enabled(exp) or rec["done"] or rec["current"]):
            continue
        done, cur = set(rec["done"]), set(rec["current"])
        loc = (local or {}).get(log) or {}
        at = (starts or {}).get(log) or {}
        items = [{"id": q, "name": (loc.get(q) or (n, ""))[0], "ja": (loc.get(q) or (n, ""))[1], "done": q in done,
                  "current": q in cur, "at": seen.get("%d:%d" % (log, q)) or None, "zone": at.get(q)} for q, n in ln.items()]
        out.append({"log": log, "name": log_name, "exp": exp, "done_n": len(done), "of": len(items),
                    "areas": start_areas(log, items, zone_names or {}), "items": items})
    return out


def nation_groups(ids):
    """A nation's missions by rank, as the game numbers them (the same layout in all three): [(rank, [(number,
    id)])]; the journey to the other nations (ids 6-9) are legs of 2-3 (number None)."""
    layout = [(1, [0, 1, 2]), (2, [3, 4, 5, 6, 7, 8, 9]), (3, [10, 11, 12]), (4, [13]), (5, [14, 15]), (6, [16, 17]),
              (7, [18, 19]), (8, [20, 21]), (9, [22, 23])]
    out, placed = [], set()
    for rank, members in layout:
        rows, n = [], 0
        for mid in members:
            if mid not in ids:
                continue
            placed.add(mid)
            if rank == 2 and mid > 5:
                rows.append((None, mid))
            else:
                n += 1
                rows.append(("%d-%d" % (rank, n), mid))
        if rows:
            out.append((rank, rows))
    rest = [m for m in ids if m not in placed]
    if rest:
        out.append((None, [(None, m) for m in rest]))
    return out


# 2-3 sends you to the two other nations in the order you like, and each order has missions of its own in the log:
# (the nation visited first: which of the pair, [its missions in order]). The same ids in all three nations.
JOURNEY_ROUTES = [(0, [6, 9]), (1, [7, 8])]
JOURNEY_NATIONS = {0: ("Bastok", "Windurst"), 1: ("San d'Oria", "Windurst"), 2: ("San d'Oria", "Bastok")}


def journey_rows(log, ids, begun):
    """The missions under a nation's 2-3 to show: [(id, "1st" / "2nd", route)]. Once you began one of the two routes
    (begun: the ids done or current) only that one, route None; before that both, each with route = the nation it
    visits first. Both too in the odd case that both were begun."""
    routes = [(JOURNEY_NATIONS[log][first], [m for m in members if m in ids]) for first, members in JOURNEY_ROUTES]
    routes = [r for r in routes if r[1]]
    mine = [r for r in routes if any(m in begun for m in r[1])]
    if len(mine) == 1:
        return [(m, step, None) for m, step in zip(mine[0][1], ("1st", "2nd"))]
    return [(m, step, name) for name, members in routes for m, step in zip(members, ("1st", "2nd"))]


def mission_lists(missions, names, progress, nation=None, enabled=lambda key: True, chapters=None, local=None,
                  chapters_ja=None):
    """(2.71.0, user 2026-12-14: "Show all missions within my expansion and with tick when it is done") Every mission
    of the three nations' stories and of each expansion that is on, by rank (nations), chapter (Promathia) or in order:
    [{"log", "name", "exp", "other", "done_n", "of", "groups": [{"name", "items": [{"id", "no", "name", "done",
    "current", "leg", "route", "at"}]}]}]. (2.87.0) Your nation comes first, then the other two ("other": True).
    The missions under 2-3 ("leg") are your route's only, see journey_rows; "of" counts one route, as you need one."""
    seen = (progress or {}).get("m") or {}
    out = []
    mine_first = sorted(MISSION_LOGS, key=lambda m: 0 if m[0] == nation else 1 if m[0] in NATION_LOGS else 2)
    for log, log_name in mine_first:
        rec = missions.get(log) or {"current": NONE_MISSION, "flags": []}
        ln = names.get(log) or {}
        exp = MISSION_LOG_EXP.get(log)
        if not ln:
            continue
        done = set(missions_done(log, rec, ln))
        if log not in NATION_LOGS and not (enabled(exp) or done):
            continue
        current = rec.get("current", NONE_MISSION)
        started = bool(done) or (log in NATION_LOGS and current != NONE_MISSION)

        loc = (local or {}).get(log) or {}

        def item(mid, no=None, leg=False, route=None):
            en, ja = loc.get(mid) or (ln[mid], "")
            return {"id": mid, "no": no, "name": en, "ja": ja, "done": mid in done, "leg": leg, "route": route,
                    "current": started and mid == current and mid not in done,
                    "at": seen.get("%d:%d" % (log, mid)) or None}

        of = len(ln)
        if log in NATION_LOGS:
            begun = done | ({current} if started else set())
            groups = []
            for rank, rows in nation_groups(list(ln)):
                items = [item(mid, no) for no, mid in rows if no or rank != 2]
                if rank == 2:
                    legs = [mid for no, mid in rows if no is None]
                    shown = journey_rows(log, legs, begun)
                    items += [item(mid, step, True, route) for mid, step, route in shown]
                    both = all(any(m in begun for m in members) for _, members in JOURNEY_ROUTES)
                    of -= 0 if both else len(legs) // 2
                groups.append({"name": "Rank %d" % rank if rank else "Other", "ja": "", "items": items})
        else:
            marks = (chapters or {}).get(log) or {}
            marks_ja = (chapters_ja or {}).get(log) or {}
            groups, n = [], 0
            for mid in ln:
                if mid in marks or not groups:
                    groups.append({"name": "Chapter %d: %s" % (len(groups) + 1, marks[mid]) if mid in marks else "",
                                   "ja": marks_ja.get(mid, ""), "items": []})
                n += 1
                groups[-1]["items"].append(item(mid, None if marks else str(n)))
        out.append({"log": log, "name": log_name, "exp": exp, "other": log in NATION_LOGS and log != nation,
                    "done_n": len(done), "of": of, "groups": groups})
    return out


def expansions_off(enabled):
    """The expansions with missions or quests that are switched off on this server (names)."""
    return [name for key, name in EXPANSION_NAMES if not enabled(key)]


def done_keys(quests, missions, mission_ids):
    """("log:id" of every quest done, of every mission done) for Progress."""
    q = ["%d:%d" % (log, i) for log, rec in quests.items() for i in rec["done"]]
    m = ["%d:%d" % (log, i) for log, rec in missions.items() for i in missions_done(log, rec, mission_ids.get(log) or {})]
    return q, m


def kill_summary(rec, zone_names):
    """The page's kills: totals, each monster (most first), the newest kills, kills per day."""
    if not rec:
        return None
    mobs = []
    for key, (count, lo, hi, first, last, nm, me) in rec["mobs"].items():
        zone, name = key.split("|", 1)
        mobs.append({"zone": int(zone), "area": zone_names.get(int(zone), ""), "name": mob_name(name), "count": count,
                     "lo": lo, "hi": hi, "first": first, "last": last, "nm": bool(nm), "me": me})
    mobs.sort(key=lambda r: (-r["count"], r["name"]))
    recent = [{"t": t, "zone": z, "area": zone_names.get(z, ""), "name": mob_name(n), "lvl": l, "nm": bool(nm),
               "me": bool(me), "pl": pl, "job": j} for t, z, n, l, nm, me, pl, j in reversed(rec["recent"])]
    return {"total": rec["total"], "me": rec["me"], "since": rec["first"], "last": rec["last"], "mobs": mobs,
            "kinds": len(mobs), "recent": recent, "days": rec["days"]}


def nm_kills(history, kill_rec, zone_names):
    """The NMs you beat: from the NM history (kills marked yours) and the kill log's NMs; the larger count of the two
    for an NM in both (they overlap since the kill log started)."""
    out = {}
    for key, rec in ((history or {}).get("nms") or {}).items():
        rows = [r for r in rec.get("kills") or [] if r and r[-1]]
        if not rows:
            continue
        zone, name = key.split(":", 1)
        out[(int(zone), name)] = {"count": len(rows), "first": min(r[0] for r in rows), "last": max(r[0] for r in rows)}
    for key, row in ((kill_rec or {}).get("mobs") or {}).items():
        if not row[5]:
            continue
        zone, name = key.split("|", 1)
        k = (int(zone), name)
        have = out.get(k)
        if have is None:
            out[k] = {"count": row[0], "first": row[3], "last": row[4]}
        else:
            have.update({"count": max(have["count"], row[0]), "first": min(have["first"], row[3]),
                         "last": max(have["last"], row[4])})
    rows = [{"zone": z, "area": zone_names.get(z, ""), "name": mob_name(n), **v} for (z, n), v in out.items()]
    rows.sort(key=lambda r: -r["last"])
    return rows


def places(zones, progress, trail, heat, zone_names):
    """Every area visited: [{"zone", "area", "first", "seconds"}], the most played first. first: the first point in
    the travel log, else when the monitor first saw it visited (None when before both)."""
    seen = (progress or {}).get("z") or {}
    first = (trail or {}).get("first") or {}
    secs = {str(z): v[0] for z, v in ((heat or {}).get("zones") or {}).items()}
    out = []
    for z in sorted(set(zones) | {int(k) for k in first} | {int(k) for k in secs}):
        if z == 0:
            continue
        t = first.get(str(z))
        t = t if t is not None else (seen.get(str(z)) or None)
        out.append({"zone": z, "area": zone_names.get(z, "Area %d" % z), "first": t,
                    "seconds": int(secs.get(str(z), 0))})
    out.sort(key=lambda r: (-r["seconds"], r["area"]))
    return out
