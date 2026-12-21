"""(2.80.1) The NMs a quest or mission script calls, read by make_nm_data.py. A quest written in the server's
interaction style keeps its NPCs' handlers in the quest file, under each area's section ([xi.zone.ALTAR_ROOM] = {
['Stone_Lid'] = { onTrigger = ... }, onEventFinish = { [48] = function ... npcUtil.popFromQM(...) } }), so the area's
own npcs/ folder no longer names the NM (A Moral Manifest took the Altar Room's Stone Lid that way in December 2026).

A call counts when an NPC starts it: inside an NPC's handler, or inside the event handler [N] that an NPC's handler
starts (progressEvent(N)). Each call found is a dict:
    {"zone": "ALTAR_ROOM", "key": "YAGUDO_AVATAR", "off": 0, "npc": "Stone_Lid",
     "items": [xi.item names], "kis": [xi.keyItem names], "quest": ["quest" or "mission", title or None]}
"off" is N in ID.mob.KEY + N. items and kis are what the branch that starts it checks (a trade, a worn item, a held
key item); a key item it must not have is left out.
"""
import glob
import os
import re

import nm_item_uses as uses_mod

ALIAS = re.compile(r"local\s+(\w+)\s*=\s*zones\[\s*xi\.zone\.(\w+)\s*\]")
SECTION = re.compile(r"\[\s*xi\.zone\.(\w+)\s*\]\s*=\s*\{")
ENTRY = re.compile(r"\[\s*['\"](\w+)['\"]\s*\]\s*=\s*")
CALL = re.compile(r"\b(?:npcUtil\.popFromQM|SpawnMob)\s*\(")
EVENT_FN = re.compile(r"\[\s*(\d+)\s*\]\s*=\s*function\b")
MOB_FN = re.compile(r"\bonMob\w*\s*=\s*function\b")
MOB_REF = re.compile(r"(?:zones\[\s*xi\.zone\.(\w+)\s*\]|\b(\w+))\.mob\.(\w+)(?:\s*\+\s*(\d+))?")
HAS_KI = re.compile(r"(?<!not )(?<![\w.])\w+:hasKeyItem\(\s*xi\.(?:keyItem|ki)\.(\w+)")
# comments and strings are skipped; the brackets are counted
BRACKET = re.compile(r"--\[(=*)\[|--[^\n]*|\[(=*)\[|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|([{}()])")


def close_of(src, at):
    """The index just past the bracket that closes the { or ( at src[at]; len(src) when it never closes."""
    depth, i = 0, at
    while True:
        m = BRACKET.search(src, i)
        if not m:
            return len(src)
        i = m.end()
        eq = m.group(1) if m.group(1) is not None else m.group(2)
        if eq is not None:
            close = src.find("]%s]" % eq, i)
            i = len(src) if close < 0 else close + 2 + len(eq)
            continue
        if m.group(3):
            depth += 1 if m.group(3) in "{(" else -1
            if depth == 0:
                return i


def entries(src, start, end):
    """The named entries of an area's section: [(name, start, end)]. A table entry runs to its closing brace, any
    other (['Hooknox'] = quest:progressEvent(46)) to the end of its line."""
    out = []
    for m in ENTRY.finditer(src, start, end):
        if src[m.end():m.end() + 1] == "{":
            out.append((m.group(1), m.start(), close_of(src, m.end())))
        else:
            line_end = src.find("\n", m.end())
            out.append((m.group(1), m.start(), end if line_end < 0 else min(line_end, end)))
    return out


def inside_mob_handler(src, start, pos):
    """Whether pos is inside an onMob... = function of the entry that starts at start (a monster's own handler)."""
    for m in MOB_FN.finditer(src, start, pos):
        fn = src.find("function", m.start())
        if fn <= pos < uses_mod.block_end(src, fn):
            return True
    return False


def needs(conditions):
    """(items, key items) that the conditions of a branch check, as enum names; gil is no item."""
    text = "\n".join(conditions)
    items = [n for n in uses_mod.ITEM_REF.findall(text) if n != "GIL"]
    return list(dict.fromkeys(items)), list(dict.fromkeys(HAS_KI.findall(text)))


def branch_needs(text, hit):
    """What the innermost if / elseif branch of text whose body hit() matches checks; nothing when no branch does (the
    NPC starts it whatever the state)."""
    found = [(len(body), [cond] + outer) for cond, body, outer in uses_mod.branches(text) if hit(body)]
    return needs(min(found)[1]) if found else ([], [])


def title_of(path, src):
    """["quest" or "mission", its title from the script's header, None for a helper file]"""
    kind = "mission" if os.sep + "missions" + os.sep in path or "/missions/" in path.replace(os.sep, "/") else "quest"
    head = uses_mod.header(src)
    return [kind, head[0] if head and os.path.basename(path) != "helpers.lua" else None]


def calls_in(path, src):
    """Every NM call an NPC starts in one quest or mission script (see the module's docstring)."""
    aliases = dict(ALIAS.findall(src))
    quest = title_of(path, src)
    out = []
    for sec in SECTION.finditer(src):
        start, end = sec.end() - 1, close_of(src, sec.end() - 1)
        named = entries(src, start, end)
        events = []
        for m in EVENT_FN.finditer(src, start, end):
            fn = src.find("function", m.start())
            events.append((int(m.group(1)), fn, uses_mod.block_end(src, fn)))
        for call in CALL.finditer(src, start, end):
            pos = call.start()
            whole = src[pos:close_of(src, call.end() - 1)]
            mobs = []
            for zone, alias, key, off in MOB_REF.findall(whole):
                zone = zone or aliases.get(alias)
                if zone:
                    mobs.append((zone, key, int(off) if off else 0))
            if not mobs:
                continue
            starters = []      # (npc, items, kis)
            around = [(fn_end - fn, n) for n, fn, fn_end in events if fn <= pos < fn_end]
            if around:
                # an event handler: the NPCs whose handlers start that event (not one that holds the handler itself)
                csid = min(around)[1]
                ref = re.compile(r"\b(?:startEvent|startCutscene|progressEvent|progressCutscene|event)\(\s*%d\b" % csid)
                for name, e_start, e_end in named:
                    text = src[e_start:e_end]
                    if ref.search(text) and not e_start <= pos < e_end:
                        starters.append((name,) + branch_needs(text, ref.search))
            else:
                # the NPC's own handler (a monster's onMob... handler spawning its helpers is no pop)
                for name, e_start, e_end in named:
                    if e_start <= pos < e_end and not inside_mob_handler(src, e_start, pos):
                        starters.append((name,) + branch_needs(src[e_start:e_end], lambda body: whole in body))
            for npc, items, kis in starters:
                for zone, key, off in mobs:
                    out.append({"zone": zone, "key": key, "off": off, "npc": npc, "items": items, "kis": kis,
                                "quest": quest})
    return out


def scan(root, read=None):
    """Every NM call an NPC starts in the server's quest and mission scripts, in a fixed order."""
    read = read or (lambda p: open(p, encoding="utf-8", errors="ignore").read())
    out = []
    for kind in ("quests", "missions"):
        for f in sorted(glob.glob(os.path.join(root, "scripts", kind, "**", "*.lua"), recursive=True)):
            src = read(f)
            if CALL.search(src) and SECTION.search(src):
                out += calls_in(f, src)
    return out
