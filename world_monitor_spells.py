"""World monitor: the Magic page of My stats. Every spell by job, with the avatars and spirits of a Summoner, a Blue
Mage's blue magic, a Corsair's Phantom Rolls and a Puppetmaster's automaton parts: which ones a character has, and where
to get the others.

spell_book.json.gz (tools/make_spell_book.py) says where each comes from. The names, and each spell's job levels, can be
read from the game client:
  * ROM/118/114.DAT, part "mgc_": 100 bytes a spell, the bytes rotated; id, skill, MP and a level for each job
    (-1 the job cannot learn it; over 99 it is a number of job points instead);
  * d_msg tables: spell names (file ids 55702 English, 55582 Japanese), ability names (55701, 55581; ability 512 + id).
"""
import gzip
import json
import os
import re
import struct

import world_monitor_key_spells as key_spells
import world_monitor_maps as maps_info
import world_monitor_stats as stats_info

JOBS = ("WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU",
        "COR", "PUP", "DNC", "SCH", "GEO", "RUN")                      # job id 1 ... 22
# the expansion each of these jobs came with: without it the job cannot be played
JOB_TAGS = {"SAM": "rotz", "NIN": "rotz", "DRG": "rotz", "SMN": "rotz", "BLU": "toau", "COR": "toau", "PUP": "toau",
            "DNC": "wotg", "SCH": "wotg", "GEO": "soa", "RUN": "soa"}
# what a list of traders needs, found by a word of its name
TRADE_TAGS = (("Eminence", "roe"), ("Unity", "roe"), ("Allied", "wotg"), ("Imperial", "toau"), ("Assault", "toau"),
              ("Abyssea", "abyssea"))
SPELL_FILE = 81
SPELL_NAMES = (55582, 55702)        # Japanese, English
ABILITY_NAMES = (55581, 55701)
ABILITY_OFFSET = 512                # the client numbers job abilities from here
RECORD = 100
TRUST_FROM = 896
# a spell the book does not know: its category by the magic skill
SKILL_CATEGORY = {32: "white", 33: "white", 34: "white", 35: "black", 36: "black", 37: "black", 38: "avatar", 39: "ninja",
                  40: "song", 41: "song", 42: "song", 43: "blue", 44: "geo", 45: "geo"}
PART_CATEGORY = {1: "head", 2: "frame", 3: "attach"}
_BITS = bytes(bin(i).count("1") for i in range(256))


def server_setting(server, key, default=None):
    """A number setting of the server: its own settings/main.lua, else the default one."""
    for name in (os.path.join("settings", "main.lua"), os.path.join("settings", "default", "main.lua")):
        try:
            with open(os.path.join(server, name), "r", encoding="utf-8", errors="replace") as f:
                m = re.search(r"^\s*%s\s*=\s*(-?[0-9]+)" % key, f.read(), re.M)
        except OSError:
            continue
        if m:
            return int(m.group(1))
    return default


def decode(record):
    """A spell record with its bytes turned back (the client rotates each by an amount its own bytes give)."""
    seed = _BITS[record[2]] - _BITS[record[11]] + _BITS[record[12]]
    shift = (7, 1, 6, 2, 5)[abs(seed) % 5]
    return bytes(((b >> shift) | (b << (8 - shift))) & 0xFF for b in record)


def spell_table(data):
    """{spell id: {"jobs": {job: level}, "skill": n}} of the client's menu file; {} when it has no spells."""
    at = 0
    while at + 16 <= len(data):
        size = ((struct.unpack_from("<I", data, at + 4)[0] >> 7) & 0x7FFFF) * 16
        if data[at:at + 4] == b"mgc_":
            break
        if not size:
            return {}
        at += size
    else:
        return {}
    out, body = {}, data[at + 16:at + size]
    for i in range(len(body) // RECORD):
        r = decode(body[i * RECORD:(i + 1) * RECORD])
        sid, = struct.unpack_from("<H", r, 0)
        levels = struct.unpack_from("<%dh" % len(JOBS), r, 16)          # (after the place of "no job")
        jobs = {JOBS[j]: lv for j, lv in enumerate(levels) if lv > 0}
        if sid == i and sid and jobs:
            out[sid] = {"jobs": jobs, "skill": struct.unpack_from("<H", r, 8)[0]}
    return out


class Client:
    """What the game client says about spells and abilities; every part is empty without a client."""

    def __init__(self, game, dat_path=maps_info.dat_path):
        self.spells, self.spell_names, self.ability_names = {}, {}, {}
        if not game:
            return
        path = dat_path(game, SPELL_FILE)
        try:
            with open(path, "rb") as f:
                self.spells = spell_table(f.read())
        except (OSError, TypeError, struct.error):
            pass
        for files, out in ((SPELL_NAMES, self.spell_names), (ABILITY_NAMES, self.ability_names)):
            ja, en = (stats_info.read_dmsg(dat_path(game, fid)) for fid in files)
            for i in set(ja) | set(en):
                out[i] = (en.get(i, ""), ja.get(i, ""))


class SpellBook:
    """spell_book.json.gz; empty when it is not there."""

    def __init__(self, path):
        try:
            with open(path, "rb") as f:
                book = json.loads(gzip.decompress(f.read()))
        except (OSError, ValueError, EOFError):
            book = {}
        self.spells = {int(k): v for k, v in (book.get("spells") or {}).items()}
        self.rolls = {int(k): v for k, v in (book.get("rolls") or {}).items()}
        self.puppet = {int(k): v for k, v in (book.get("puppet") or {}).items()}


def words(key):
    """A server's name as words, for what the client has no name of: "cure_ii" -> "Cure II"."""
    out = []
    for w in str(key).split("_"):
        out.append(w.upper() if w in ("ii", "iii", "iv", "v", "vi") else w[:1].upper() + w[1:])
    return " ".join(out)


def bit(blob, n):
    """Bit n of a blob of bits, the lowest first."""
    return bool(blob) and 0 <= n // 8 < len(blob) and bool(blob[n // 8] >> (n % 8) & 1)


def held_parts(parts, heads, frames, attachments):
    """The automaton part ids held, of `parts`: heads and frames are bits by the id's last 4 bits, attachments by its
    last 8 bits (attachments: the bytes of the eight 32-bit words)."""
    out = set()
    for iid, p in parts.items():
        if p["slot"] == 1:
            have = heads >> (iid & 0x0F) & 1
        elif p["slot"] == 2:
            have = frames >> (iid & 0x0F) & 1
        else:
            have = bit(attachments, iid & 0xFF)
        if have:
            out.add(iid)
    return out


def _known(held, i):
    return None if held is None else (1 if i in held else 0)


def page(book, client, spells=None, rolls=None, parts=None, *, client_levels=False, enabled=lambda tag: True,
         zone_ok=lambda zone: True, areas=None, item_name=lambda iid: {"en": "Item %d" % iid, "ja": ""},
         max_level=None, trusts=True):
    """What the Magic page draws.

    spells / rolls / parts: the ids held, None when that cannot be told. client_levels: the client's spells and job
    levels are the ones that count (else the book's, from the server). enabled(tag): an expansion's content is on.
    zone_ok(zone): the area is part of the world. areas: {zone id: {"en", "ja"}}. max_level: the highest level a job can
    reach (job point levels are over 99). trusts: Trusts can be called; without it only the ones held show.

    {"entries": [{"k": "s" spell | "r" roll | "p" automaton part, "id", "en", "ja", "c": category, "j": {job: level},
                  "i": the item that teaches it (its scroll, die or the part itself), 0 none,
                  "h": 1 | 0 | null, "w": [way, ...],
                  "key": {job: why} only on the ones worth learning first (world_monitor_key_spells.py)}],
     "areas": {zone id: [en, ja]}, "known": {"s", "r", "p"}}"""
    areas = areas or {}
    used = {}

    def area(zone):
        a = areas.get(zone) or {}
        used[str(zone)] = [a.get("en") or "Area %d" % zone, a.get("ja") or ""]

    def way_open(w):
        kind = w[0]
        if kind == "shop":
            return enabled(w[4]) and zone_ok(w[1])
        if kind == "chest":                             # a third part: the content the chest belongs to
            return zone_ok(w[1]) and (len(w) < 3 or enabled(w[2]))
        if kind in ("drop", "npc", "reservoir", "blue"):
            return zone_ok(w[1])
        if kind in ("quest", "mission"):
            return enabled(w[2])
        if kind == "battle":
            return zone_ok(w[2])
        if kind == "trade":
            return all(enabled(tag) for word, tag in TRADE_TAGS if word in w[1])
        return True

    def ways(found):
        out = []
        for w in found:
            if not way_open(w):
                continue
            if w[0] in ("shop", "drop", "npc", "chest", "reservoir", "blue"):
                area(w[1])
            elif w[0] == "battle":
                area(w[2])
            elif w[0] == "cipher":
                name = item_name(w[1])
                w = ["cipher", name["en"], name["ja"]]
            out.append(w)
        return out

    def jobs_open(jobs):
        return {j: lv for j, lv in jobs.items() if enabled(JOB_TAGS.get(j, ""))
                and (max_level is None or lv <= max_level)}

    def marked(entry, name):
        """The entry, saying which of its jobs should learn it first and why."""
        key = {j: why for j, why in key_spells.KEY.get(name, {}).items() if j in entry["j"]}
        if key:
            entry["key"] = key
        return entry

    entries = []
    for sid in sorted(client.spells if client_levels else book.spells):
        b = book.spells.get(sid) or {}
        c = client.spells.get(sid) or {}
        en, ja = client.spell_names.get(sid) or ("", "")
        cat = b.get("g") or ("trust" if sid >= TRUST_FROM else SKILL_CATEGORY.get(c.get("skill"), "black"))
        have = _known(spells, sid)
        if client_levels:
            jobs = c.get("jobs") or {}
            if not en:
                continue
        else:
            if not enabled(b.get("x", "")) and not have:
                continue
            jobs = jobs_open(b.get("jobs") or {})
        if cat == "trust" and not (trusts or have):
            continue
        if not jobs and not have:
            continue
        entries.append(marked({"k": "s", "id": sid, "en": en or words(b.get("n", "")), "ja": ja, "c": cat, "j": jobs,
                               "i": b.get("i") or 0, "h": have, "w": ways(b.get("w") or [])}, b.get("n")))
    for rid, b in sorted(book.rolls.items()):
        have = _known(rolls, rid)
        jobs = {"COR": b.get("lv") or 1}
        if not client_levels:
            jobs = jobs_open(jobs) if enabled(b.get("x", "")) else {}
        if not jobs and not have:
            continue
        en, ja = client.ability_names.get(ABILITY_OFFSET + rid) or ("", "")
        entries.append(marked({"k": "r", "id": rid, "en": en or words(b.get("n", "")), "ja": ja, "c": "roll", "j": jobs,
                               "i": b.get("item") or 0, "h": have, "w": ways(b.get("w") or [])}, b.get("n")))
    if client_levels or enabled(JOB_TAGS["PUP"]) or parts:
        for iid, b in sorted(book.puppet.items()):
            name = item_name(iid)
            entries.append({"k": "p", "id": iid, "en": name["en"] or words(b.get("n", "")), "ja": name["ja"],
                            "c": PART_CATEGORY.get(b.get("slot"), "attach"), "j": {"PUP": 1}, "i": iid,
                            "h": _known(parts, iid),
                            "w": ways(b.get("w") or [])})
    return {"entries": entries, "areas": used,
            "known": {"s": spells is not None, "r": rolls is not None, "p": parts is not None}}
