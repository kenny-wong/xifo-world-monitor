"""What an NM's drop is used for (2026-12-07), read from the server's scripts by make_nm_data.py: the ??? or NPC it is
traded to to call another NM, the quests and missions that take it, the battlefields it opens, and the other NPCs that
take it in a trade.

An item counts only where a script's onTrade takes it (or a battlefield's requiredItems lists it), so quest rewards and
items a script only gives out are not counted. Each use is a list:
    ["pop", NM name, zone id, NPC]       traded to NPC (a ??? is written "???") to call that NM
    ["quest", quest name, quest area]     a quest takes it
    ["mission", mission name, label]      a mission takes it ("Zilart M2")
    ["battle", battlefield name, area]    it opens that battlefield (an orb, a seal, a chip...)
    ["trade", NPC name, area]             another NPC takes it in a trade (an old-style quest, an exchange)
"""
import glob
import os
import re

# Lua tokens that matter for finding where a block ends: comments and strings (skipped) and the block keywords
TOKEN = re.compile(r"--\[(=*)\[|--[^\n]*|\[(=*)\[|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
                   r"|\b(function|if|do|repeat|end|until)\b")
OPENERS = ("function", "if", "do", "repeat")
TRADE = re.compile(r"onTrade\s*=\s*function\b|function\s+[\w.:]*onTrade\s*\(")
ITEM_REF = re.compile(r"xi\.item\.(\w+)")
TRADE_CALL = re.compile(r"(?:tradeHas\w*\(\s*trade\s*,|hasItemQty\s*\()([^)]*)\)")
NUMBER = re.compile(r"(?<![\w.])(\d{3,5})(?![\w.])")
QUEST_AREAS = {"sandoria": "San d'Oria", "bastok": "Bastok", "windurst": "Windurst", "jeuno": "Jeuno",
               "otherAreas": "Other areas", "outlands": "Outlands", "ahtUrhgan": "Aht Urhgan", "crystalWar": "Crystal War",
               "abyssea": "Abyssea", "adoulin": "Adoulin", "coalition": "Coalitions"}
KINDS = ("pop", "battle", "quest", "mission", "trade")


def block_end(src, start):
    """The index just past the `end` that closes the block whose opening keyword (function, if, do, repeat) starts at
    `start`; len(src) when it never closes."""
    depth, i = 0, start
    while True:
        m = TOKEN.search(src, i)
        if not m:
            return len(src)
        i = m.end()
        if m.group(1) is not None or m.group(2) is not None:      # a long comment or string: skip to its close
            close = src.find("]%s]" % (m.group(1) if m.group(1) is not None else m.group(2)), i)
            i = len(src) if close < 0 else close + 2 + len(m.group(1) or m.group(2) or "")
            continue
        word = m.group(3)
        if not word:
            continue
        depth += 1 if word in OPENERS else -1
        if depth == 0:
            return i


def trade_bodies(src):
    """The text of every onTrade function in a script (entity.onTrade = function ..., and a quest's per-NPC
    onTrade = function ...)."""
    out = []
    for m in TRADE.finditer(src):
        at = src.find("function", m.start())
        out.append(src[at:block_end(src, at)])
    return out


def items_in(text, enum_ids, known_ids=None):
    """The item ids a piece of script names: xi.item.NAME (through the enum) and plain numbers inside a trade check
    (npcUtil.tradeHas(trade, { 4373, { 1187, 3 } }), trade:hasItemQty(1126, 1)); numbers under 100 are counts."""
    ids = [enum_ids[n] for n in ITEM_REF.findall(text) if n in enum_ids]
    for args in TRADE_CALL.findall(text):
        ids += [int(n) for n in NUMBER.findall(args) if known_ids is None or int(n) in known_ids]
    return list(dict.fromkeys(ids))


def header(src):
    """A script's title lines: the comment lines under its first ---- rule ("Charming Trio", "Zilart M2"). A
    "Name: x" line comes first as x; "Area: x" and "!pos" lines are left out."""
    lines, named = [], []
    for line in src.splitlines()[1:6]:
        text = line.strip()
        if not text.startswith("--") or text.strip("-") == "":
            break
        text = text.lstrip("-").strip()
        if text.startswith("Name:"):
            named.append(text[5:].strip())
        elif not text.startswith(("Area:", "!pos")) and text:
            lines.append(text)
    return named + lines


def required_items(src):
    """The requiredItems of a battlefield script (the entry items: an orb, a seal, a chip...), as xi.item names."""
    m = re.search(r"requiredItems\s*=\s*\{([^}]*)\}", src)
    return ITEM_REF.findall(m.group(1)) if m else []


def npc_name(file_name):
    """qm_deviator / qm2 -> ???, _4e2 (a door or other object) -> a door, Rabbit_Footprint -> Rabbit Footprint,
    relic -> Relic"""
    if re.match(r"qm(\d|_|$)", file_name, re.I) or file_name.startswith("???"):
        return "???"
    if file_name.startswith("_"):
        return "a door"
    name = file_name.replace("_", " ").strip()
    return name[:1].upper() + name[1:]


def add(uses, item_id, use):
    rows = uses.setdefault(item_id, [])
    if use not in rows:
        rows.append(use)


def scan(root, enum_ids, area_name, pops, known_ids=None, read=None):
    """{item id: [use, ...]} for every item the server's scripts take in a trade or as a battlefield's entry item.
    pops: {(zone folder, npc file name): [(NM name, zone id)]}: the NPCs that call an NM (make_nm_data.py's force
    pops); a trade to one of them is a "pop" use. area_name: a zone script folder -> its name."""
    read = read or (lambda p: open(p, encoding="utf-8", errors="ignore").read())
    uses = {}
    P = lambda *a: os.path.join(root, "scripts", *a)
    for f in sorted(glob.glob(P("zones", "*", "npcs", "*.lua"))):
        npc = os.path.basename(f)[:-4]
        folder = os.path.basename(os.path.dirname(os.path.dirname(f)))
        bodies = trade_bodies(read(f))
        ids = items_in("\n".join(bodies), enum_ids, known_ids) if bodies else []
        called = pops.get((folder, npc))
        for iid in ids:
            if called:
                # (2026-12-08) an entry may carry the item ids that call that NM there (one ??? for Behemoth and
                # King Behemoth): the item is a pop only for its own NM
                for nm, zid, *own in called:
                    if not own or own[0] is None or iid in own[0]:
                        add(uses, iid, ["pop", nm, zid, npc_name(npc)])
            else:
                add(uses, iid, ["trade", npc_name(npc), area_name(folder)])
    for kind in ("quests", "missions"):
        for f in sorted(glob.glob(P(kind, "**", "*.lua"), recursive=True)):
            src = read(f)
            bodies = trade_bodies(src)
            if not bodies:
                continue
            head = header(src)
            name = head[0] if head else re.sub(r"^\d+_", "", os.path.basename(f)[:-4]).replace("_", " ")
            area = os.path.basename(os.path.dirname(f))
            if kind == "quests":
                use = ["quest", name, QUEST_AREAS.get(area, area[:1].upper() + area[1:])]
            else:
                use = ["mission", name, head[1] if len(head) > 1 else area.upper()]
            for iid in items_in("\n".join(bodies), enum_ids, known_ids):
                add(uses, iid, use)
    for f in sorted(glob.glob(P("battlefields", "*", "*.lua"))):
        src = read(f)
        head = header(src)
        name = head[0] if head else os.path.basename(f)[:-4].replace("_", " ")
        for n in required_items(src):
            if n in enum_ids:
                add(uses, enum_ids[n], ["battle", name, area_name(os.path.basename(os.path.dirname(f)))])
    for rows in uses.values():     # pops first, then battlefields, quests, missions, other trades
        rows.sort(key=lambda u: KINDS.index(u[0]))
    return uses


def enum_ids(enum_src):
    """xi.item names -> ids, from scripts/enum/item.lua"""
    return {n: int(v) for n, v in re.findall(r"^\s*(\w+)\s*=\s*(\d+)\s*,", enum_src, re.M)}
