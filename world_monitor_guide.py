"""The My stats tab's quest and mission guide: how to do a quest or mission, with its text and pictures, and the items and
key items it needs as a checklist of what you own and how to get the rest. DOM-free.

What a guide holds, and where it comes from:
  * the game's own quest log text (who gives it, what to do), English and Japanese: the client's d_msg logs (the
    second text of each entry; world_monitor_stats.read_dmsg).
  * the script of the quest or mission (ScriptIndex reads LandSandBoat's scripts/quests/** and scripts/missions/**, the
    "interaction framework" ones): the places (the "!pos" lines at its top), the NPCs in each area, the items traded and
    checked, the key items checked and handed out (and where), what is taken back, and the reward. Read with patterns,
    not run.
  * whether you have each: every bag, your key items and gil (the caller gives them).
  * how to get each: for a key item, where a script hands it out; for an item, the monsters that drop it, the shops that
    sell it (the NPC scripts' stock tables), the recipes that make it, and where this script hands it out.
  * the walkthrough from the wikis, fetched when asked and kept in the folder given to Wiki: BG Wiki (English, its
    MediaWiki API) and FF11用語辞典 (Japanese, its title search). Their HTML is cut down to plain tags here and their
    pictures are served through the program (/api/guide/img), so the page keeps its strict content policy.
"""
import hashlib
import html
import html.parser
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import world_monitor_atlas as atlas_info
import world_monitor_maps as maps_info
import world_monitor_site as site
import world_monitor_stats as stats_info

WIKI_KEEP_S = 30 * 86400        # a wiki page kept this long before it is fetched again
WIKI_CLEAN_V = 3                # pages kept by an older _Cleaner are fetched again (3: hover boxes' big pictures)
WIKI_TIMEOUT_S = 12
IMG_MOST = 4 * 1024 * 1024
WIKI_HOSTS = {"www.bg-wiki.com": "https://www.bg-wiki.com", "bg-wiki.com": "https://www.bg-wiki.com",
              "wiki.ffo.jp": "https://wiki.ffo.jp"}
KEY_ITEM_FILES = (55594, 55714)  # ROM/175/34 Japanese, 35 English: every key item's name and description
BAGS = {0: "Inventory", 1: "Mog Safe", 2: "Storage", 3: "Temporary", 4: "Mog Locker", 5: "Mog Satchel",
        6: "Mog Sack", 7: "Mog Case", 8: "Mog Wardrobe", 9: "Mog Safe 2", 10: "Mog Wardrobe 2",
        11: "Mog Wardrobe 3", 12: "Mog Wardrobe 4", 13: "Mog Wardrobe 5", 14: "Mog Wardrobe 6",
        15: "Mog Wardrobe 7", 16: "Mog Wardrobe 8", 17: "Recycle Bin"}
# the bags in the order the game lists them; the last two are listed only while they hold something
BAG_ORDER = (0, 1, 9, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16, 3, 17)
BAGS_WHEN_USED = (3, 17)
GIL = 65535
CRAFTS = ["Woodworking", "Smithing", "Goldsmithing", "Clothcraft", "Leathercraft", "Bonecraft", "Alchemy", "Cooking"]
DROP_KINDS = {0: "drop", 1: "drop", 2: "steal", 4: "despoil"}
# instanced areas (Limbus, Dynamis, Assault, Nyzul Isle): their drops go after the open world's
INSTANCED = {37, 38, 39, 40, 41, 42, 55, 56, 63, 66, 69, 77, 134, 135, 185, 186, 187, 188}
KEY_ITEM_BITS, KEY_TABLE_BYTES = 512, 128   # chars.keyitems: tables of 512 (64 bytes owned + 64 bytes seen)

KI_REF = r"xi\.(?:keyItem|ki)\.([A-Z0-9_]+)"

ITEM_REF = r"xi\.item\.([A-Z0-9_]+)"
TRADE_CALL = r"(?:tradeHasExactly|tradeHas|tradeHasOnly|tradeMatches)\s*\("


# ---------------------------------------------------------------- the server's enums
def enum_ids(path):
    """{NAME: number} of a Lua enum file (NAME = number lines)."""
    out = {}
    for line in stats_info._read(path).splitlines():
        m = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)", line)
        if m:
            out.setdefault(m.group(1), int(m.group(2)))
    return out


def log_ids(server):
    """({quest area key ("jeuno"): {NAME: id}}, {mission area key: {NAME: id}}) with the area keys to log numbers:
    ({area: log}, {area: log}) as quests.lua and missions.lua name them."""
    out = []
    for name, area_re, head_re, keys in (
            ("quests.lua", r"\[xi\.questLog\.(\w+)\]\s*=\s*'(\w+)'", r"\[xi\.quest\.area\[xi\.questLog\.(\w+)\]\]\s*=\s*\{",
             stats_info.QUEST_LOG_KEYS),
            ("missions.lua", r"\[xi\.mission\.log_id\.(\w+)\]\s*=\s*'(\w+)'",
             r"\[xi\.mission\.area\[xi\.mission\.log_id\.(\w+)\]\]\s*=\s*\{", stats_info.MISSION_LOG_KEYS)):
        text = stats_info._read(os.path.join(server or "", "scripts", "globals", name))
        area_log = {a: keys[k] for k, a in re.findall(area_re, text) if k in keys}
        names = {}
        heads = list(re.finditer(head_re, text))
        for i, m in enumerate(heads):
            log = keys.get(m.group(1))
            body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            end = re.search(r"^\s*\},?\s*$", body, re.M)
            body = body[:end.start()] if end else body
            for e in re.finditer(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)", body, re.M):
                if log is not None and e.group(1) != "NONE":
                    names.setdefault(log, {}).setdefault(e.group(1), int(e.group(2)))
        out.append((area_log, names))
    return out


# ---------------------------------------------------------------- reading a script
def _code(line):
    """A line without its comment (a "--" outside a string)."""
    out, quote = [], None
    i = 0
    while i < len(line):
        c = line[i]
        if quote:
            out.append(c)
            if c == "\\":
                out.append(line[i + 1:i + 2])
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
            out.append(c)
        elif line.startswith("--", i):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _balanced(text, start):
    """The text from start (an opening bracket) to its closing one."""
    pairs = {"(": ")", "{": "}"}
    stack = []
    for i in range(start, len(text)):
        c = text[i]
        if c in pairs:
            stack.append(pairs[c])
        elif stack and c == stack[-1]:
            stack.pop()
            if not stack:
                return text[start:i + 1]
    return text[start:]


def places(text):
    """The places listed at a script's top: [{"name", "x", "y", "z", "zone"}] from "-- Maat : !pos 8 3 118 243" and the
    other ways it is written ("-- NPC: Maat: !pos 8 3 118 243", "-- Qutiba, Whitegate, !pos 92 -7 -130 50")."""
    out = []
    num = r"(-?\d*\.?\d+)"
    for m in re.finditer(r"^--[ \t]*(?:NPC[ \t]*:[ \t]*)?(\S.*?)[ \t]*[:,]?[ \t]*!pos:?[ \t]+" + r"[ \t,]+".join([num] * 3)
                         + r"[ \t]+(\d+)", text, re.M):
        name = re.split(r"\s*[,:]", m.group(1))[0].strip()
        if name.endswith(" Region"):        # (an area to walk into, not somebody to talk to)
            continue
        out.append({"name": name, "x": round(float(m.group(2))), "y": round(float(m.group(3))),
                    "z": round(float(m.group(4))), "zone": int(m.group(5))})
    return out


def filled_in(text, classes):
    """A script that only fills in a class several quests share ("local params = { questId = ... }" and
    "xi.jeuno.helpers.GobbiebagQuest:new(params)") as one script: the class's own code with the values in place of
    params.<name>. classes: {class name: its code} (shared_classes). Any other script comes back as it is."""
    code = "\n".join(_code(line) for line in text.splitlines())
    m = re.search(r"xi\.(\w+\.helpers\.\w+):new\s*\(\s*params\s*\)", code)
    body = classes.get(m.group(1)) if m else None
    at = re.search(r"\blocal\s+params\s*=\s*\{", code)
    if not body or not at:
        return text
    table = _balanced(code, at.end() - 1)[1:-1]
    values, depth, i = {}, 0, 0
    while i < len(table):                   # (only the table's own names, not those of a table inside it)
        m = re.compile(r"(\w+)\s*=\s*").match(table, i) if depth == 0 else None
        if m:
            i = m.end()
            value = _balanced(table, i) if table[i:i + 1] == "{" else re.match(r"[^,\n]*", table[i:]).group(0)
            values[m.group(1)] = " ".join(value.split())
            i += len(value)
            continue
        depth += {"{": 1, "}": -1}.get(table[i], 0)
        i += 1
    top = "\n".join(line for line in text.splitlines() if line.startswith("--"))
    return top + "\n" + re.sub(r"\bparams\.(\w+)", lambda p: values.get(p.group(1), "nil"), body)


def shared_classes(text):
    """{"jeuno.helpers.GobbiebagQuest": the code of its new(params)} of a helpers.lua."""
    return {m.group(1): m.group(2) for m in
            re.finditer(r"^function\s+xi\.(\w+\.helpers\.\w+):new\s*\(\s*params\s*\)\n(.*?)^end\b", text, re.M | re.S)}


def read_script(text, zones=None):
    """What a quest or mission script asks for and hands out:
    {"places", "who": [[name, where in words]] ("-- Moogle : (Mog House, Home Nation)"), "npcs": [[zone name, npc]],
     "trade": {ITEM: count}, "instead": {ITEM: count} (taken in place of those), "fame": n (the rank asked for first)
     or 0, "gil": n, "items_checked": [ITEM],
     "ki_checked": [KI], "ki_given": {KI: [[zone, npc]]}, "item_given": {ITEM: [[zone, npc]]}, "ki_taken": [KI],
     "reward": {"items": [ITEM], "gil", "ki": [KI], "title", "exp", "fame"}}
    Names are the enum names (xi.item.X, xi.keyItem.X, xi.zone.X); zones and NPCs come from the "[xi.zone.X] = {
    ['NPC'] = {" blocks a line sits in. A key item named in an NPC block other than as a check or a take is taken to
    be handed out there (scripts pass it to a helper that gives it)."""
    out = {"places": places(text), "who": [[m.group(1), m.group(2)] for m in re.finditer(
        r"^--[ \t]*(\w[\w' ]*?)[ \t]*:[ \t]*\(([^()\n]+)\)[ \t]*$", text, re.M)], "npcs": [], "trade": {}, "instead": {}, "fame": 0, "gil": 0, "items_checked": [], "ki_checked": [],
           "ki_given": {}, "item_given": {}, "ki_taken": [], "made_from": {}, "reward": {}}
    code_lines = [_code(line) for line in text.splitlines()]
    code = "\n".join(code_lines)
    depth = 0
    zone_at = npc_at = None             # [name, depth it opened at, entered its braces yet]
    for line in code_lines:
        # (a block's head only: "[xi.zone.X] =" or "['NPC'] =" with nothing but a "{" after it; a table row such as
        # "[xi.zone.X] = { xi.item.A, ... }" is data)
        z = re.match(r"^\s*\[xi\.zone\.([A-Z0-9_]+)\s*\]\s*=\s*\{?\s*$", line)
        n = re.match(r"^\s*\[\s*['\"]([^'\"]+)['\"]\s*\]\s*=\s*\{?\s*$", line)
        if z:
            zone_at, npc_at = [z.group(1), depth, False], None
        elif n and zone_at:
            npc_at = [n.group(1), depth, False]
            if [zone_at[0], n.group(1)] not in out["npcs"]:
                out["npcs"].append([zone_at[0], n.group(1)])
        where = [zone_at[0] if zone_at else None, npc_at[0] if npc_at else None]
        checked = re.search(r"hasKeyItem\s*\(", line)
        taken = re.search(r"delKeyItem\s*\(", line)
        for ki in re.findall(KI_REF, line):
            if checked and not re.search(r"not\s+player:hasKeyItem\s*\(\s*" + re.escape("xi.keyItem." + ki), line) \
                    and not re.search(r"not\s+player:hasKeyItem\s*\(\s*xi\.ki\." + ki, line):
                if ki not in out["ki_checked"]:
                    out["ki_checked"].append(ki)
            elif taken:
                if ki not in out["ki_taken"]:
                    out["ki_taken"].append(ki)
            elif npc_at or re.search(r"(giveKeyItem|addKeyItem)\s*\(", line):
                if where not in out["ki_given"].setdefault(ki, []):
                    out["ki_given"][ki].append(where)
        if re.search(r"giveItem\s*\(|addItem\s*\(", line):
            for item in re.findall(ITEM_REF, line):
                if where not in out["item_given"].setdefault(item, []):
                    out["item_given"][item].append(where)
        if re.search(r"hasItem\s*\(", line):
            for item in re.findall(r"hasItem\s*\(\s*" + ITEM_REF, line):
                if item not in out["items_checked"]:
                    out["items_checked"].append(item)
        # (a table of an item and the key items it is made of, outside the NPC blocks: "{ xi.item.X, ..., xi.keyItem.A,
        # xi.keyItem.B, xi.keyItem.C }", as In Defiant Challenge has)
        if not zone_at:
            items, kis = re.findall(ITEM_REF, line), re.findall(KI_REF, line)
            if len(items) == 1 and len(kis) >= 2:
                out["made_from"][items[0]] = kis
        depth += line.count("{") - line.count("}")
        for at in (npc_at, zone_at):
            if at and depth > at[1]:
                at[2] = True
        if npc_at and npc_at[2] and depth <= npc_at[1]:
            npc_at = None
        if zone_at and zone_at[2] and depth <= zone_at[1]:
            zone_at, npc_at = None, None
    last = 0                            # where the trade check before this one ended
    for m in re.finditer(TRADE_CALL, code):
        call = _balanced(code, m.end() - 1)
        gil = re.search(r"\{\s*(?:['\"]gil['\"]|xi\.item\.GIL)\s*,\s*(\d+)\s*\}", call)
        if gil:
            out["gil"] = max(out["gil"], int(gil.group(1)))
            call = call.replace(gil.group(0), "")
        # ("tradeHasExactly(trade, all of these) or tradeHasExactly(trade, that one)")
        other = last and re.fullmatch(r"\s*or\s+(?:npcUtil\.)?", code[last:m.start()])
        last = m.start() + len(m.group(0)) - 1 + len(_balanced(code, m.end() - 1))
        into = out["instead" if other else "trade"]
        for item, count in re.findall(r"\{\s*" + ITEM_REF + r"\s*,\s*(\d+)\s*\}", call):
            into[item] = max(into.get(item, 0), int(count))
        rest = re.sub(r"\{\s*" + ITEM_REF + r"\s*,\s*\d+\s*\}", "", call)
        for item in re.findall(ITEM_REF, rest):
            into.setdefault(item, 1)
    out["instead"] = {k: n for k, n in out["instead"].items() if k not in out["trade"]}
    fame = re.search(r"getFameLevel\s*\((?:[^()]|\([^()]*\))*\)\s*>=\s*(\d+)", code)
    if fame:
        out["fame"] = int(fame.group(1))
    for item, count in re.findall(r"hasItemQty\s*\(\s*" + ITEM_REF + r"\s*,\s*(\d+)", code):
        out["trade"][item] = max(out["trade"].get(item, 0), int(count))
    m = re.search(r"\b(?:quest|mission)\.reward\s*=\s*\{", code)
    if m:
        block = _balanced(code, m.end() - 1)
        r = {}
        item = re.search(r"\bitem\s*=\s*(\{[^}]*\}|" + ITEM_REF + ")", block)
        if item:
            r["items"] = re.findall(ITEM_REF, item.group(1))
        for key, pat in (("gil", r"\bgil\s*=\s*(\d+)"), ("exp", r"\bexp\s*=\s*(\d+)"), ("fame", r"\bfame\s*=\s*(\d+)")):
            v = re.search(pat, block)
            if v:
                r[key] = int(v.group(1))
        ki = re.search(r"\bkeyItem\s*=\s*(\{[^}]*\}|" + KI_REF + ")", block)
        if ki:
            r["ki"] = re.findall(KI_REF, ki.group(1))
        title = re.search(r"\btitle\s*=\s*xi\.title\.([A-Z0-9_]+)", block)
        if title:
            r["title"] = title.group(1)
        out["reward"] = r
    return out


def asked_items(rec):
    """The items a read script asks for, in the order its guide lists them: enum names, numbers for furniture."""
    rec = rec or {}
    return list(dict.fromkeys(list(rec.get("placed") or []) + list(rec.get("trade") or {})
                              + list(rec.get("items_checked") or []) + list(rec.get("instead") or {})))


def item_ids(rec, items):
    """The numbers of asked_items(rec). items: {NAME: id}."""
    return [i for i in (n if isinstance(n, int) else items.get(n) for n in asked_items(rec)) if i is not None]


def script_owner(text, quest_names, mission_names):
    """("q" | "m", log, id) of a script from its Quest:new / Mission:new line, or None. quest_names, mission_names:
    log_ids()."""
    m = re.search(r"Quest:new\s*\(\s*xi\.questLog\.\w+\s*,\s*xi\.quest\.id\.(\w+)\.([A-Z0-9_]+)", text)
    if m:
        area_log, names = quest_names
        log = area_log.get(m.group(1))
        qid = (names.get(log) or {}).get(m.group(2))
        return ("q", log, qid) if qid is not None else None
    m = re.search(r"Mission:new\s*\(\s*xi\.mission\.log_id\.\w+\s*,\s*xi\.mission\.id\.(\w+)\.([A-Z0-9_]+)", text)
    if m:
        area_log, names = mission_names
        log = area_log.get(m.group(1))
        mid = (names.get(log) or {}).get(m.group(2))
        return ("m", log, mid) if mid is not None else None
    return None


# ---------------------------------------------------------------- where every NPC stands
def read_npcs(text):
    """{(zone, script name): {"name": display name, "pos": [x, y, z]}} of a zone's data/zones/<zone>/npcs.yaml (the
    zone is in the NPC's id: (id >> 12) & 0xFFF). An NPC at 0, 0, 0 (placed by a script when it appears) has no pos."""
    out = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^\s{2}(\d{7,9}):\s*$", line)
        if m:
            cur = {"zone": (int(m.group(1)) >> 12) & 0xFFF}
            continue
        if cur is None:
            continue
        m = re.match(r"^\s+script:\s*(\S+)", line)
        if m:
            cur["script"] = m.group(1)
        m = re.match(r"^\s+display_name:\s*(.+?)\s*$", line)
        if m:
            cur["name"] = m.group(1).strip("'\"")
        m = re.match(r"^\s+at:\s*\[\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)", line)
        if m:
            pos = [round(float(m.group(i))) for i in (1, 2, 3)]
            cur["pos"] = pos if any(pos) else None
        if "script" in cur and "pos" in cur:
            out.setdefault((cur["zone"], cur["script"]), {"name": cur.get("name") or cur["script"], "pos": cur["pos"]})
            cur = None
    return out


# ---------------------------------------------------------------- every script, once
class ScriptIndex:
    """The server's quest and mission scripts read once: by (kind, log, id); and where each key item is handed out
    and each item sold, over all scripts."""

    def __init__(self, server):
        self.server = server or ""
        self.lock = threading.Lock()
        self.ready = False
        self.scripts = {}       # (kind, log, id) -> read_script() + "file"
        self.ki_sources = {}    # KI name -> [{"kind": "q" | "m" | "npc" | "mob", ...}]
        self.shops = {}         # ITEM name -> [{"zone": folder, "npc", "price"}]
        self.npc_at = {}        # (zone id, NPC script name) -> {"name", "pos"} (data/zones/*/npcs.yaml)
        self.kept_texts = {}    # path -> text of the scripts site.KEPT_SCRIPTS finds something in, for other readers

    def _keep(self, path, text):
        if site.KEPT_SCRIPTS and re.search(site.KEPT_SCRIPTS, text):
            self.kept_texts[os.path.relpath(path, self.server).replace("\\", "/")] = text

    def _furniture(self, folder, quest_names):
        """Furniture whose own script counts placing it for a quest (the beds of the Moogle quests): its item numbers in
        rec["placed"] (the enum does not name every one)."""
        area_log, names = quest_names
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            text = stats_info._read(os.path.join(folder, f)) if f.endswith(".lua") else ""
            if "onFurniturePlaced" not in text:
                continue
            head = re.search(r"^--\s*ID:\s*(\d+)", text, re.M)
            if not head:
                continue
            for area, name in dict.fromkeys(re.findall(r"xi\.quest\.id\.(\w+)\.([A-Z0-9_]+)", text)):
                log = area_log.get(area)
                rec = self.scripts.get(("q", log, (names.get(log) or {}).get(name)))
                if rec is not None:
                    rec.setdefault("placed", []).append(int(head.group(1)))

    def build(self):
        with self.lock:
            if self.ready:
                return self
            root = os.path.join(self.server, "scripts")
            qn, mn = log_ids(self.server)
            classes = {}
            for dirpath, _, files in os.walk(os.path.join(root, "quests")):
                if "helpers.lua" in files:
                    classes.update(shared_classes(stats_info._read(os.path.join(dirpath, "helpers.lua"))))
            for sub in ("quests", "missions"):
                for dirpath, _, files in os.walk(os.path.join(root, sub)):
                    for f in files:
                        if not f.endswith(".lua"):
                            continue
                        path = os.path.join(dirpath, f)
                        text = stats_info._read(path)
                        whole = filled_in(text, classes)
                        owner = script_owner(whole, qn, mn)
                        if owner is None:
                            continue
                        rec = read_script(whole)
                        rec["file"] = os.path.relpath(path, self.server).replace("\\", "/")
                        self._keep(path, text)
                        self.scripts.setdefault(owner, rec)
                        for ki, wheres in rec["ki_given"].items():
                            for where in wheres:
                                self.ki_sources.setdefault(ki, []).append(
                                    {"kind": owner[0], "log": owner[1], "id": owner[2], "zone": where[0], "npc": where[1]})
            self._furniture(os.path.join(root, "items"), qn)
            data_zones = os.path.join(self.server, "data", "zones")
            for z in (os.listdir(data_zones) if os.path.isdir(data_zones) else []):
                self.npc_at.update(read_npcs(stats_info._read(os.path.join(data_zones, z, "npcs.yaml"))))
            zones_dir = os.path.join(root, "zones")
            for dirpath, _, files in os.walk(zones_dir):
                part = os.path.relpath(dirpath, zones_dir).replace("\\", "/").split("/")
                if len(part) != 2 or part[1] not in ("npcs", "mobs"):
                    continue
                for f in files:
                    if not f.endswith(".lua"):
                        continue
                    text = stats_info._read(os.path.join(dirpath, f))
                    if part[1] == "npcs":
                        self._keep(os.path.join(dirpath, f), text)
                    who = f[:-4]
                    if part[1] == "npcs" and "xi.shop." in text:
                        for item, price in re.findall(r"\{\s*" + ITEM_REF + r"\s*,\s*(\d+)", text):
                            self.shops.setdefault(item, []).append({"zone": part[0], "npc": who, "price": int(price)})
                    for line in text.splitlines():
                        line = _code(line)
                        if re.search(r"(giveKeyItem|addKeyItem)\s*\(", line):
                            for ki in re.findall(KI_REF, line):
                                src = {"kind": "npc" if part[1] == "npcs" else "mob", "zone": part[0], "npc": who}
                                if src not in self.ki_sources.setdefault(ki, []):
                                    self.ki_sources[ki].append(src)
            self.ready = True
            return self


# ---------------------------------------------------------------- the client's texts
def client_texts(game, files, dat_path=maps_info.dat_path):
    """{log: ({id: [Japanese texts]}, {id: [English texts]})} of the client's quest or mission logs
    (stats_info.CLIENT_QUESTS / CLIENT_MISSIONS)."""
    out = {}
    if not game:
        return out
    for log, (ja_id, en_id) in files.items():
        ja = stats_info.read_dmsg(dat_path(game, ja_id), every=True)
        en = stats_info.read_dmsg(dat_path(game, en_id), every=True)
        if ja or en:
            out[log] = (ja, en)
    return out


def log_text(texts):
    """The quest log's own text of an entry (its texts after the name), "" when it is a placeholder."""
    rest = [t for t in (texts or [])[1:] if t and t.strip()]
    text = "\n".join(rest).strip()
    return "" if not text or stats_info.PLACEHOLDER.search((texts or [""])[0] or "") else text


def key_item_names(game, dat_path=maps_info.dat_path):
    """{key item id: {"en", "ja", "desc_en", "desc_ja"}} from the client (ROM/175/34-35)."""
    out = {}
    if not game:
        return out
    ja = stats_info.read_dmsg(dat_path(game, KEY_ITEM_FILES[0]), every=True)
    en = stats_info.read_dmsg(dat_path(game, KEY_ITEM_FILES[1]), every=True)
    for kid in set(ja) | set(en):
        e = [t for t in en.get(kid, []) if t and t.strip()]
        j = [t for t in ja.get(kid, []) if t and t.strip()]
        name_en = e[0] if e else ""
        name_ja = j[0] if j else ""
        if stats_info.PLACEHOLDER.search(name_ja) or name_ja.startswith("だいじなもの"):
            name_ja = ""
        out[kid] = {"en": name_en, "ja": name_ja, "desc_en": e[-1].strip() if len(e) > 1 else "",
                    "desc_ja": j[-1].strip() if len(j) > 1 else ""}
    return out


def open_bags(used, sizes):
    """The bags a character has, empty ones too: [{"bag", "used", "size" (None: not known)}] in the game's order.
    used: {bag: slots taken}; sizes: {bag: its slots}, 0 for a bag that is not open."""
    out = []
    for bag in BAG_ORDER:
        n, size = used.get(bag, 0), sizes.get(bag, 0)
        if n or (size and bag not in BAGS_WHEN_USED):
            out.append({"bag": BAGS[bag], "used": n, "size": size or None})
    return out


def has_key_item(blob, ki):
    data = bytes(blob or b"")
    at = (ki // KEY_ITEM_BITS) * KEY_TABLE_BYTES + (ki % KEY_ITEM_BITS) // 8
    return at < len(data) and bool(data[at] >> (ki % 8) & 1)


# ---------------------------------------------------------------- the wikis
class _Cleaner(html.parser.HTMLParser):
    """A wiki page's HTML cut down to plain tags: no scripts, styles, frames, forms, edit links or ads; links made
    absolute and opened in a new tab; pictures through the monitor; headings from FF11用語辞典's "row h2" blocks.
    What the wiki hides (class "hidden" or display: none) is left out, but for BG Wiki's picture hover boxes: a
    thumbnail in an element with id X and a full-size copy in a hidden one with id "X-tooltip". With the classes gone
    both showed, the same map twice (2.83.2); now the full-size copy is shown in place of the thumbnail (2.83.3).
    big: the ids X whose element and "X-tooltip" both hold a picture (_hover_pictures)."""
    KEEP = {"p", "br", "ul", "ol", "li", "b", "strong", "i", "em", "table", "thead", "tbody", "tr", "th", "td", "h2",
            "h3", "h4", "h5", "dl", "dt", "dd", "span", "div", "a", "img", "sup", "sub", "hr", "caption", "blockquote",
            "small", "center", "font", "u", "s", "code", "pre"}
    DROP = {"script", "style", "iframe", "form", "input", "noscript", "svg", "button", "select", "textarea", "ins",
            "object", "embed", "video", "audio", "template", "head", "nav", "footer"}
    DROP_CLASSES = ("mw-editsection", "navbox", "toc", "offcanvas", "adsbygoogle", "noprint", "printfooter",
                    "catlinks", "mw-jump-link")
    VOID = {"br", "img", "hr"}

    def __init__(self, base, big=()):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.big = set(big)
        self.out = []
        self.skip = 0           # depth inside a dropped element
        self.noimg = 0          # depth inside a hover box's thumbnail (its pictures left out)
        self.stack = []         # the tags opened (what each one was written as, or None)

    def _url(self, href):
        url = urllib.parse.urljoin(self.base, href or "")
        return url if urllib.parse.urlparse(url).scheme in ("http", "https") else ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if self.skip:
            if tag not in self.VOID:
                self.skip += 1
            return
        dropped = tag in self.DROP or any(c in cls for c in self.DROP_CLASSES) \
            or (tag == "a" and "Command=" in (a.get("href") or "")) or a.get("id") == "toc" \
            or "hidden" in cls.split() or re.search(r"display\s*:\s*none", a.get("style") or "")
        box = a.get("id") or ""
        if box.endswith("-tooltip") and box[:-len("-tooltip")] in self.big and tag not in self.DROP:
            dropped = False
        if dropped:
            if tag not in self.VOID:
                self.skip = 1
            return
        if tag not in self.VOID and (self.noimg or box in self.big):
            self.noimg += 1
        if tag == "div" and any(t in ("h3", "h4", "h5") for t in self.stack):
            self.stack.append(None)       # (the blocks inside a FF11用語辞典 heading are not kept)
            return
        if tag not in self.KEEP:
            if tag not in self.VOID:
                self.stack.append(None)
            return
        if tag == "div" and re.search(r"\brow\b.*\bh([234])\b", cls):
            level = "h%d" % (int(re.search(r"\bh([234])\b", cls).group(1)) + 1)
            self.out.append("<%s>" % level)
            self.stack.append(level)
            return
        if tag == "a":
            url = self._url(a.get("href"))
            self.out.append('<a href="%s" target="_blank" rel="noopener noreferrer">' % html.escape(url) if url else "<a>")
        elif tag == "img":
            url = self._url(a.get("src"))
            if url and not self.noimg and urllib.parse.urlparse(url).hostname in WIKI_HOSTS:
                size = "".join(' %s="%s"' % (k, html.escape(a[k])) for k in ("width", "height")
                               if re.fullmatch(r"\d{1,4}", a.get(k) or ""))
                self.out.append('<img src="/api/guide/img?u=%s" alt="%s" loading="lazy"%s>'
                                % (urllib.parse.quote(url, safe=""), html.escape(a.get("alt") or ""), size))
            return
        elif tag in ("td", "th"):
            span = "".join(' %s="%s"' % (k, a[k]) for k in ("colspan", "rowspan") if re.fullmatch(r"\d{1,2}", a.get(k) or ""))
            self.out.append("<%s%s>" % (tag, span))
        elif tag == "div" and "bd-callout" in cls:
            self.out.append("<blockquote>")
            self.stack.append("blockquote")
            return
        elif tag in self.VOID:
            self.out.append("<%s>" % tag)
            return
        else:
            self.out.append("<%s>" % tag)
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.skip:
            self.skip -= 1
            return
        if self.noimg:
            self.noimg -= 1
        if self.stack:
            was = self.stack.pop()
            if was:
                self.out.append("</%s>" % was)

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def result(self):
        while self.stack:
            was = self.stack.pop()
            if was:
                self.out.append("</%s>" % was)
        text = "".join(self.out)
        text = re.sub(r"(<br>\s*){3,}", "<br><br>", text)
        return re.sub(r"<(p|div|span|li|td)>\s*</\1>", "", text).strip()


class _HoverPictures(html.parser.HTMLParser):
    """The ids of the elements that hold a picture (read before cleaning, for BG Wiki's hover boxes)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.open = []          # (id, depth) of the open elements that have an id
        self.depth = 0
        self.found = set()

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.found.update(box for box, _ in self.open)
            return
        if tag in _Cleaner.VOID:
            return
        self.depth += 1
        box = dict(attrs).get("id")
        if box:
            self.open.append((box, self.depth))

    def handle_endtag(self, tag):
        if tag in _Cleaner.VOID:
            return
        if self.open and self.open[-1][1] == self.depth:
            self.open.pop()
        self.depth -= 1


def _hover_pictures(raw):
    """The ids X where both the element X and the element "X-tooltip" hold a picture."""
    p = _HoverPictures()
    p.feed(raw)
    p.close()
    return {box for box in p.found if box + "-tooltip" in p.found}


def clean_html(raw, base):
    p = _Cleaner(base, _hover_pictures(raw or "") if "-tooltip" in (raw or "") else ())
    p.feed(raw or "")
    p.close()
    return p.result()


def ffo_article(page):
    """The article of a FF11用語辞典 page: from its first "col" block after the ad box to the comments."""
    start = page.find('<div class="my-3"')
    start = page.find('<div class="col">', start if start >= 0 else 0)
    end = page.find('<hr class="comment"', start)
    if start < 0:
        return ""
    return page[start:end if end > start else len(page)]


class Wiki:
    """Wiki pages fetched when asked and kept in folder (logs/stats/wiki/): {"title", "url", "html", "t"}."""

    def __init__(self, folder, fetch=None, now=time.time):
        self.folder = folder
        self.fetch = fetch or self._fetch
        self.now = now
        self.lock = threading.Lock()

    @staticmethod
    def _fetch(url):
        req = urllib.request.Request(url, headers={"User-Agent": site.GUIDE_AGENT, "Accept-Language": "en,ja"})
        with urllib.request.urlopen(req, timeout=WIKI_TIMEOUT_S) as r:
            return r.geturl(), r.read(IMG_MOST + 1), r.headers.get("Content-Type", "")

    def _path(self, lang, key):
        return os.path.join(self.folder, lang, hashlib.sha1(key.encode("utf-8")).hexdigest()[:20] + ".json")

    def page(self, lang, title, alt=None, refresh=False):
        """The cleaned page about title (English: BG Wiki; Japanese: FF11用語辞典), alt: another title to try.
        {"title", "url", "html"} or {"error"}."""
        if not title:
            return {"error": "no name to look up"}
        key = "%s|%s" % (title, alt or "")
        path = self._path(lang, key)
        kept = atlas_info._load_json(path, None)
        if kept and not refresh and kept.get("v") == WIKI_CLEAN_V and self.now() - kept.get("t", 0) < WIKI_KEEP_S:
            return kept
        try:
            doc = self._bg(title, alt) if lang == "en" else self._ffo(title, alt)
        except (urllib.error.URLError, OSError, ValueError) as e:
            if kept:
                return dict(kept, stale=True)
            return {"error": "could not reach the wiki: %s" % getattr(e, "reason", e)}
        if doc.get("html"):
            doc["t"] = int(self.now())
            doc["v"] = WIKI_CLEAN_V
            atlas_info._save_json(path, doc)
        return doc

    def _bg(self, title, alt):
        api = "https://www.bg-wiki.com/api.php?"
        for name in [title] + ([alt] if alt else []):
            q = urllib.parse.urlencode({"action": "parse", "page": name, "prop": "text", "format": "json",
                                        "formatversion": 2, "redirects": 1, "disableeditsection": 1})
            _, body, _ = self.fetch(api + q)
            data = json.loads(body.decode("utf-8", "replace"))
            if "parse" in data:
                p = data["parse"]
                url = "https://www.bg-wiki.com/ffxi/" + urllib.parse.quote(p["title"].replace(" ", "_"))
                return {"title": p["title"], "url": url, "html": clean_html(p.get("text") or "", url)}
        q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": title, "srlimit": 1,
                                    "format": "json", "formatversion": 2})
        _, body, _ = self.fetch(api + q)
        hits = (json.loads(body.decode("utf-8", "replace")).get("query") or {}).get("search") or []
        if hits:
            return self._bg(hits[0]["title"], None) if hits[0]["title"] != title else {"error": "no page"}
        return {"error": "BG Wiki has no page for %s" % title}

    def _ffo(self, title, alt):
        for name in [title] + ([alt] if alt else []):
            url = "https://wiki.ffo.jp/search.cgi?" + urllib.parse.urlencode(
                {"CCC": "愛", "Command": "Search", "qf": name, "order": "match", "ffotype": "title", "type": "title"})
            final, body, _ = self.fetch(url)
            page = body.decode("utf-8", "replace")
            if "/html/" not in final:
                first = re.search(r'href="(?:https://wiki\.ffo\.jp)?(/html/\d+\.html)"[^>]*>\s*' + re.escape(html.escape(name, quote=False)), page)
                if not first:
                    continue
                final, body, _ = self.fetch("https://wiki.ffo.jp" + first.group(1))
                page = body.decode("utf-8", "replace")
            head = re.search(r"<title>(.*?)</title>", page, re.S)
            name_found = html.unescape(head.group(1)).split("/FF11")[0].strip() if head else name
            return {"title": name_found, "url": final, "html": clean_html(ffo_article(page), final)}
        return {"error": "FF11用語辞典 has no page for %s" % title}

    def image(self, url):
        """(bytes, content type) of a wiki picture, kept in folder/img/; None for another site or a failure."""
        u = urllib.parse.urlparse(url or "")
        if u.scheme != "https" or u.hostname not in WIKI_HOSTS:
            return None
        ext = os.path.splitext(u.path)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            return None
        kind = {".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext, "image/" + ext[1:])
        path = os.path.join(self.folder, "img", hashlib.sha1(url.encode("utf-8")).hexdigest()[:24] + ext)
        try:
            with open(path, "rb") as f:
                return f.read(), kind
        except OSError:
            pass
        try:
            _, body, ctype = self.fetch(url)
        except (urllib.error.URLError, OSError, ValueError):
            return None
        if len(body) > IMG_MOST or not ctype.startswith("image/"):
            return None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(body)
        return body, kind


# ---------------------------------------------------------------- one guide
def npc_label(npc):
    """An NPC key as the game shows it: the "???" spots (qm1, qm_xyz) as ???, underscores as spaces."""
    if not npc:
        return ""
    if re.fullmatch(r"qm\w*|_\w+", npc):
        return "???"
    return npc.replace("_", " ")


def zone_of(name, zone_ids):
    """A zone's number from its enum name (CRAWLERS_NEST) or script folder (Crawlers_Nest), or None."""
    if not name:
        return None
    return zone_ids.get(str(name).upper().replace("'", ""))


def _pos(places_list, npc, zone):
    for p in places_list:
        if p["name"].lower() == (npc or "").lower() and (zone is None or p["zone"] == zone):
            return [p["x"], p["y"], p["z"]]
    return None


def build_guide(kind, log, qid, *, rec, title, state, texts, enums, names, owned, gil, ki_owned, item_sources,
                ki_sources, shops, zone_names, npc_at=None, place=None):
    """A quest's or mission's guide for one character (see the module's docstring), from what the monitor gathered:
    rec: read_script() or None; title: (English, Japanese); state: {"done", "current", "at"}; texts: (Japanese log
    text, English log text); enums: {"item", "ki", "zone": {NAME: id}}; names: {"item": id -> (en, ja), "ki": id ->
    {"en", "ja", "desc_en", "desc_ja"}, "story": (kind, log, id) -> (en, ja)}; owned: {item id: {bag: count}}; gil;
    ki_owned: id -> bool; item_sources: id -> {"drops", "crafts", "ah"}; ki_sources / shops: ScriptIndex's;
    zone_names: {zone id: English}; npc_at: ScriptIndex.npc_at (where each NPC stands);
    place: (zone id, [x, height, north]) -> {"map", "c", "grid"} on the area's map, {} where no map has it."""
    npc_at = npc_at or {}
    zone_ids = enums.get("zone") or {}
    rec = rec or {}
    place_list = rec.get("places") or []

    def area(zone_id):
        return {"zone": zone_id, "area": zone_names.get(zone_id, "") if zone_id is not None else ""}

    def spot(zid, npc):
        """(the NPC's name as the game shows it, where it stands): the zone data, else the script's own list."""
        at = npc_at.get((zid, npc)) if npc else None
        label = (at or {}).get("name") or npc_label(npc)
        return (label.replace("_", " ") if label != "???" else label), ((at or {}).get("pos") or _pos(place_list, npc, zid))

    def stand(zid, pos):
        """A spot's fields: its position, and where that is on the area's map."""
        on_map = place(zid, pos) if place and pos and zid is not None else None
        return dict(on_map or {}, pos=pos)

    def source(zid, npc):
        """The same for an NPC named outside this script, nothing when nobody knows where it stands."""
        pos = spot(zid, npc)[1] if npc else None
        return stand(zid, pos) if pos else {}

    def here(where):
        zid = zone_of(where[0], zone_ids)
        label, pos = spot(zid, where[1])
        return dict(area(zid), kind="here", npc=label, **stand(zid, pos))

    def heres(wheres):
        """Where this script hands a thing out; a place with no NPC (an event's end) only when no NPC is named in
        that area."""
        rows = [here(w) for w in wheres]
        return [r for r in rows if r["npc"] or not any(o["npc"] and o["zone"] == r["zone"] for o in rows)]

    def ki_need(ki):
        """A key item's checklist row: owned or not, and where to get it (this script first, else any other)."""
        kid = (enums.get("ki") or {}).get(ki)
        if kid is None:
            return None
        info = names["ki"](kid) or {}
        how = heres((rec.get("ki_given") or {}).get(ki, []))
        if not how:
            for s in (ki_sources.get(ki) or [])[:6]:
                if s["kind"] in ("q", "m"):
                    if (s["kind"], s["log"], s["id"]) == (kind, log, qid):
                        continue
                    en, ja = names["story"](s["kind"], s["log"], s["id"])
                    zid = zone_of(s.get("zone"), zone_ids)
                    how.append(dict(area(zid), kind="quest" if s["kind"] == "q" else "mission", story=en, story_ja=ja,
                                    log=s["log"], id=s["id"], npc=npc_label(s.get("npc")), **source(zid, s.get("npc"))))
                else:
                    zid = zone_of(s["zone"], zone_ids)
                    how.append(dict(area(zid), kind=s["kind"], npc=npc_label(s["npc"]),
                                    **(source(zid, s["npc"]) if s["kind"] == "npc" else {})))
        return {"type": "ki", "id": kid, "name": info.get("en") or stats_info.pretty(ki), "ja": info.get("ja", ""),
                "desc": info.get("desc_en", ""), "desc_ja": info.get("desc_ja", ""), "count": 1,
                "owned": bool(ki_owned(kid)), "collect": bool((rec.get("ki_given") or {}).get(ki)),
                "taken": ki in (rec.get("ki_taken") or []), "how": how}

    needs, instead = [], []
    if rec.get("gil"):
        needs.append({"type": "gil", "name": "Gil", "ja": "ギル", "count": rec["gil"], "have": gil,
                      "owned": gil >= rec["gil"], "how": []})
    reward = rec.get("reward") or {}
    for item in asked_items(rec):
        iid = item if isinstance(item, int) else (enums.get("item") or {}).get(item)
        if iid is None:
            continue
        other = item in (rec.get("instead") or {})
        count = (rec.get("instead" if other else "trade") or {}).get(item, 1)
        bags = owned.get(iid) or {}
        have = sum(bags.values())
        en, ja = names["item"](iid)
        how = heres((rec.get("item_given") or {}).get(item, []))
        parts = [ki_need(k) for k in (rec.get("made_from") or {}).get(item, [])]
        parts = [p for p in parts if p]
        if parts:
            how.insert(0, {"kind": "combine", "parts": len(parts)})
        src = item_sources(iid) or {}
        how += [dict(area(d["zone"]), kind=d.get("kind", "drop"), mob=d["mob"], rate=d.get("rate")) for d in src.get("drops") or []]
        for s in (shops.get(item) or [])[:6]:
            zid = zone_of(s["zone"], zone_ids)
            how.append(dict(area(zid), kind="shop", npc=npc_label(s["npc"]), price=s["price"], **source(zid, s["npc"])))
        how += [{"kind": "craft", "craft": craft, "level": level} for craft, level in
                dict.fromkeys((c["craft"], c["level"]) for c in src.get("crafts") or [])]   # (recipes alike: one row)
        if (src.get("ah") or {}).get("count"):
            how.append(dict(src["ah"], kind="ah"))
        need = {"type": "item", "id": iid, "name": en, "ja": ja, "count": count, "have": have,
                "owned": have >= count, "bags": [{"bag": BAGS.get(b, "Bag %d" % b), "count": n}
                                                 for b, n in sorted(bags.items())], "how": how, "parts": parts}
        if item in (rec.get("placed") or []):
            need["place"] = True            # (furniture to set out at home, not to hand over)
        (instead if other else needs).append(need)
    reward_kis = set(reward.get("ki") or [])
    part_kis = {k for kis_ in (rec.get("made_from") or {}).values() for k in kis_}
    kis = [k for k in (rec.get("ki_checked") or []) + list(rec.get("ki_given") or {})
           if k not in reward_kis and k not in part_kis]
    seen = set()
    for ki in kis:
        need = ki_need(ki)
        if need and need["id"] not in seen:
            seen.add(need["id"])
            needs.append(need)
    # where to go: the NPCs of the script (where they stand), then the script's own list of places not one of them
    where = []
    for zname, npc in rec.get("npcs") or []:
        zid = zone_of(zname, zone_ids)
        label, pos = spot(zid, npc)
        where.append(dict(area(zid), name=label, **stand(zid, pos)))
    for p in place_list:
        near = any(w["zone"] == p["zone"] and w["pos"] and abs(w["pos"][0] - p["x"]) + abs(w["pos"][2] - p["z"]) < 30
                   for w in where)
        if not near:
            where.append(dict(area(p["zone"]), name=npc_label(p["name"]), **stand(p["zone"], [p["x"], p["y"], p["z"]])))
    where += [{"zone": None, "area": words, "name": name, "pos": None} for name, words in rec.get("who") or []]
    seen, uniq = set(), []
    for w in where:
        k = (w["zone"], w["name"], tuple(w["pos"] or ()))
        if k not in seen:
            seen.add(k)
            uniq.append(w)
    rw = {}
    if reward.get("items"):
        rw["items"] = [dict(zip(("name", "ja"), names["item"](iid)), id=iid)
                       for iid in ((enums.get("item") or {}).get(i) for i in reward["items"]) if iid is not None]
    if reward.get("ki"):
        rw["ki"] = [{"id": kid, "name": (names["ki"](kid) or {}).get("en") or stats_info.pretty(k),
                     "ja": (names["ki"](kid) or {}).get("ja", "")}
                    for k, kid in ((k, (enums.get("ki") or {}).get(k)) for k in reward["ki"]) if kid is not None]
    for key in ("gil", "exp", "fame"):
        if reward.get(key):
            rw[key] = reward[key]
    if reward.get("title"):
        rw["title"] = stats_info.pretty(reward["title"])
    return {"kind": kind, "log": log, "id": qid, "name": title[0], "ja": title[1], "state": state,
            "log_text": {"en": texts[1], "ja": texts[0]}, "scripted": bool(rec), "file": rec.get("file", ""),
            "needs": needs, "instead": instead, "where": uniq, "reward": rw}
