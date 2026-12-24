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
(2.79.0) A trade, quest or mission use may end with a summary of the trade, when the script shows one (trade_details):
    {"q": [quest log, quest id, title], "w": [item ids traded with it], "r": [item ids given], "g": gil given (or [lowest, highest]), "ki": [key items given]}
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
    # (2.80.1) the amount after xi.item.GIL ({ xi.item.GIL, 10000 }) is gil, not an item number
    # (2.102.0) and so is the one after 'gil' ({ 'gil', 5000 })
    text = re.sub(r"(xi\.item\.GIL|['\"]gil['\"])\s*,\s*\d+", r"\1", text)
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


# (2.79.0) The parts of one trade, for a short summary under the use: the if / elseif branch whose condition checks
# the item, the other items that condition checks, the quest it belongs to and what the event it starts gives.
BRANCH_TOKEN = re.compile(r"--\[(=*)\[|--[^\n]*|\[(=*)\[|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
                          r"|\b(function|elseif|else|if|then|do|repeat|end|until)\b")
QUEST_REF = re.compile(r"xi\.quest\.id\.(\w+)\.(\w+)")
QUEST_LOCAL = re.compile(r"local\s+(\w+)\s*=[^\n]*?xi\.quest\.id\.(\w+)\.(\w+)")
QUEST_LOGS = {"SANDORIA": 0, "BASTOK": 1, "WINDURST": 2, "JEUNO": 3, "OTHER_AREAS": 4, "OUTLANDS": 5, "AHT_URHGAN": 6,
              "CRYSTAL_WAR": 7, "ABYSSEA": 8, "ADOULIN": 9, "COALITION": 10}
EVENT_REF = re.compile(r"\b(?:startEvent|startCutscene|progressEvent|progressCutscene|event)\(\s*(\d+)")
GIVE_ITEM = re.compile(r"\b(?:addItem|giveItem)\(([^\n]*)")
REWARD_ITEM = re.compile(r"\bitem\s*=\s*(\{[^\n]*|[\w.]+)")
GIL = re.compile(r"giveCurrency\(\s*player\s*,\s*['\"]gil['\"]\s*,([^)\n]*)\)|\baddGil\(([^)\n]*)\)|\bgil\s*=\s*([^,}\n]*)")
KEY_ITEM = re.compile(r"(?:addKeyItem\(|giveKeyItem\(\s*player\s*,|keyItem\s*=)\s*xi\.(?:keyItem|ki)\.(\w+)")
SMALL_WORDS = {"a", "an", "and", "at", "by", "for", "from", "in", "is", "of", "on", "or", "the", "to", "with"}


def enum_title(name):
    """FISTFUL_OF_FURY -> Fistful of Fury (a quest or key item from its enum name)"""
    words = name.lower().split("_")
    return " ".join(w if k and w in SMALL_WORDS else w[:1].upper() + w[1:] for k, w in enumerate(words) if w)


def quest_table(src):
    """{(area key, NAME): (quest log, quest id)} from the server's scripts/globals/quests.lua: xi.quest.area names each
    log's key ("jeuno", as scripts write xi.quest.id.jeuno.NAME), xi.quest.id lists each log's quests under
    [xi.quest.area[xi.questLog.JEUNO]]."""
    keys = dict(re.findall(r"\[xi\.questLog\.(\w+)\]\s*=\s*'(\w+)'", src))
    out = {}
    for m in re.finditer(r"\[xi\.quest\.area\[xi\.questLog\.(\w+)\]\]\s*=\s*\{(.*?)^\s*\}", src, re.M | re.S):
        log = m.group(1)
        if log in keys and log in QUEST_LOGS:
            for name, qid in re.findall(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)", m.group(2), re.M):
                out[(keys[log], name)] = (QUEST_LOGS[log], int(qid))
    return out


def branches(src):
    """Every if / elseif branch of a piece of script: [(condition, body, [the conditions of the branches around it,
    innermost first])]. An else branch checks nothing, so it is left out (the branches inside it are kept)."""
    out, stack, i = [], [], 0

    def close(frame, at):
        if frame["cond"] is not None:
            outer = [f["cond"] for f in reversed(stack[:-1]) if f["kind"] == "if" and f["cond"]]
            out.append((frame["cond"], src[frame["body"]:at], outer))

    while True:
        m = BRANCH_TOKEN.search(src, i)
        if not m:
            return out
        i = m.end()
        if m.group(1) is not None or m.group(2) is not None:      # a long comment or string: skip to its close
            eq = m.group(1) if m.group(1) is not None else m.group(2)
            close_at = src.find("]%s]" % eq, i)
            i = len(src) if close_at < 0 else close_at + 2 + len(eq)
            continue
        word = m.group(3)
        if not word:
            continue
        top = stack[-1] if stack else None
        if word == "if":
            stack.append({"kind": "if", "cond_at": m.end(), "cond": None, "body": None})
        elif word in ("function", "do", "repeat"):
            stack.append({"kind": "block"})
        elif top is None:
            continue
        elif word == "then" and top["kind"] == "if" and top["cond_at"] is not None:
            top["cond"], top["body"], top["cond_at"] = src[top["cond_at"]:m.start()].strip(), m.end(), None
        elif word in ("elseif", "else") and top["kind"] == "if":
            close(top, m.start())
            top["cond"], top["body"] = None, m.end()
            top["cond_at"] = m.end() if word == "elseif" else None
        elif word in ("end", "until"):
            if top["kind"] == "if":
                close(top, m.start())
            stack.pop()


def handler_bodies(src, csids):
    """The script that runs after each event in csids: the branches of onEventUpdate / onEventFinish whose condition
    is csid == N, and a quest's [N] = function handlers."""
    out = []
    for n in csids:
        at = re.compile(r"\bcsid\s*==\s*%d\b" % n)
        for m in re.finditer(r"onEvent(?:Update|Finish)\s*=\s*function\b|function\s+[\w.:]*onEvent(?:Update|Finish)\s*\(", src):
            fn = src.find("function", m.start())
            out += [body for cond, body, _ in branches(src[fn:block_end(src, fn)]) if at.search(cond)]
        for m in re.finditer(r"\[\s*%d\s*\]\s*=\s*function\b" % n, src):
            fn = src.find("function", m.start())
            out.append(src[fn:block_end(src, fn)])
    return out


def reward_of(text, enum_ids, known_ids=None):
    """What a piece of script gives: (item ids, [gil amounts], key item enum names)."""
    items = []
    for args in GIVE_ITEM.findall(text) + REWARD_ITEM.findall(text):
        items += [enum_ids[n] for n in ITEM_REF.findall(args) if n in enum_ids]
        items += [int(n) for n in NUMBER.findall(args) if known_ids is not None and int(n) in known_ids]
    gil = []
    for parts in GIL.findall(text):
        gil += [int(n) for n in re.findall(r"\d+", "".join(parts)) if int(n) > 0]
    return list(dict.fromkeys(items)), gil, list(dict.fromkeys(KEY_ITEM.findall(text)))


def table_after(src, pattern):
    """The text of the { ... } table that follows a pattern ("quest.reward ="), braces matched; "" when none."""
    m = re.search(pattern + r"\s*\{", src)
    if not m:
        return ""
    depth, i = 0, m.end() - 1
    for k in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1]
    return src[i:]


def trade_details(src, bodies, item_id, enum_ids, known_ids=None, quest_reward=False, quests=None):
    """The summaries of the trades of one item in one script, one per quest (or one with no quest): a dict with any of
    q (the quest: [log, id, title] from quests, quest_table's result, else [None, None, title]), w (the other item ids traded with it), r (item ids given), g (gil given), ki (key items
    given, as titles). quest_reward: a quest file, whose quest.reward table is given when an event after the trade
    completes the quest."""
    locals_ = {v: (key, name) for v, key, name in QUEST_LOCAL.findall(src)}
    merged = {}
    for body in bodies:
        for cond, inner, outer in branches(body):
            checked = items_in(cond, enum_ids, known_ids)
            if item_id not in checked:
                continue
            handlers = handler_bodies(src, [int(n) for n in EVENT_REF.findall(inner)])
            quest = None
            for text in [cond] + outer + [inner] + handlers:
                m = QUEST_REF.search(text)
                if m:
                    quest = (m.group(1), m.group(2))
                    break
                var = next((v for v in locals_ if re.search(r"\b%s\b" % v, text)), None)
                if var:
                    quest = locals_[var]
                    break
            gives = "\n".join([inner] + handlers)
            if quest_reward and re.search(r"\bcomplete\(", gives):
                gives += "\n" + table_after(src, r"quest\.reward\s*=")
            items, gil, kis = reward_of(gives, enum_ids, known_ids)
            d = merged.setdefault(None if quest_reward else quest, {"q": quest, "w": [], "r": [], "g": [], "ki": []})
            # (2.80.1) gil traded with it (xi.item.GIL, A Moral Manifest's 10,000) is money, not an item to link
            d["w"] += [i for i in checked if i != item_id and i not in d["w"] and i != enum_ids.get("GIL")]
            d["r"] += [i for i in items if i not in checked and i not in d["r"]]
            d["g"] += gil
            d["ki"] += [k for k in kis if k not in d["ki"]]
    out = []
    for d in merged.values():
        q = d["q"] if not quest_reward else None
        q = list((quests or {}).get(q, (None, None))) + [enum_title(q[1])] if q else None
        # gil: one amount, or [lowest, highest] when the script pays by option (Vuntar: 800 to 3,000)
        gil = sorted(set(d["g"]))
        summary = {"q": q, "w": d["w"], "r": d["r"],
                   "g": (gil[0] if len(gil) == 1 else [gil[0], gil[-1]]) if gil else 0, "ki": [enum_title(k) for k in d["ki"]]}
        summary = {k: v for k, v in summary.items() if v}
        if summary:
            out.append(summary)
    return out


def scan(root, enum_ids, area_name, pops, known_ids=None, read=None, quests=None):
    """{item id: [use, ...]} for every item the server's scripts take in a trade or as a battlefield's entry item.
    pops: {(zone folder, npc file name): [(NM name, zone id)]}: the NPCs that call an NM (make_nm_data.py's force
    pops); a trade to one of them is a "pop" use. area_name: a zone script folder -> its name."""
    read = read or (lambda p: open(p, encoding="utf-8", errors="ignore").read())
    uses = {}
    P = lambda *a: os.path.join(root, "scripts", *a)
    for f in sorted(glob.glob(P("zones", "*", "npcs", "*.lua"))):
        npc = os.path.basename(f)[:-4]
        folder = os.path.basename(os.path.dirname(os.path.dirname(f)))
        src = read(f)
        bodies = trade_bodies(src)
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
                # (2.79.0) with a short summary of each trade when the script shows one: the quest, what goes with it,
                # what it gives
                for d in trade_details(src, bodies, iid, enum_ids, known_ids, quests=quests) or [None]:
                    add(uses, iid, ["trade", npc_name(npc), area_name(folder)] + ([d] if d else []))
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
                details = trade_details(src, bodies, iid, enum_ids, known_ids, quest_reward=kind == "quests")
                add(uses, iid, use + details[:1])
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
