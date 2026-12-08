"""The Voidwalker NMs' ladder and where they can stand, from the server's scripts.

Voidwalker NMs have no spawn point in the zone data: each stands hidden at one of an area's fixed spots
(scripts/globals/voidwalkerpos.lua) and moves to another free one after it dies. A player with an abyssite uses /heal
in the area; the abyssite points to the nearest one it calls, which appears within 4 yalms. Which abyssite calls which
NM is in each area's IDs.lua (mob.VOIDWALKER[keyItem] = {mob ids}):
    clear (1,000 gil from Assai Nybaem, Ru'Lude Gardens) -> tier 1, may turn colourful
    colourful -> tier 2, may turn into the path's colour (blue, orange, brown, yellow, grey, purple)
    the path's colour -> tier 3, the area's boss, may give black
    black -> tier 4, Yilbegan (in every Voidwalker area)
(scripts/globals/voidwalker.lua: each kill upgrades the abyssite 1 time in 10.)
"""
import re
from collections import Counter
from pathlib import Path

TIER = {"CLEAR": 1, "COLORFUL": 2, "BLACK": 4}   # any other colour: the path's own, tier 3


def zone_ids(server):
    src = (Path(server) / "scripts" / "enum" / "zone.codegen.lua").read_text(encoding="utf-8")
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^\s*([A-Z0-9_]+)\s*=\s*(\d+),", src, re.M)}


def spots(server):
    """{zone id: [(x, y, z), ...]}: where an area's Voidwalker NMs can stand."""
    ids = zone_ids(server)
    src = (Path(server) / "scripts" / "globals" / "voidwalkerpos.lua").read_text(encoding="utf-8")
    out, zone = {}, None
    for line in src.splitlines():
        m = re.match(r"\s*\[xi\.zone\.([A-Z0-9_]+)\]\s*=", line)
        if m:
            zone = ids.get(m.group(1))
            continue
        m = re.search(r"pos\s*=\s*\{\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\}", line)
        if m and zone is not None:
            out.setdefault(zone, []).append(tuple(float(v) for v in m.groups()))
    return out


def ladder(server):
    """{mob id: (tier, abyssite colour in lower case)} for every area with a VOIDWALKER table."""
    out = {}
    for f in sorted((Path(server) / "scripts" / "zones").glob("*/IDs.lua")):
        src = f.read_text(encoding="utf-8", errors="replace")
        at = src.find("VOIDWALKER")
        if at < 0:
            continue
        # the table runs to the first brace that closes it
        depth, i = 0, src.index("{", at)
        for j in range(i, len(src)):
            depth += {"{": 1, "}": -1}.get(src[j], 0)
            if depth == 0:
                break
        body = src[i:j]
        for m in re.finditer(r"\[xi\.keyItem\.([A-Z]+)_ABYSSITE\]\s*=\s*\{([^}]*)\}", body):
            colour = m.group(1)
            for mid in re.findall(r"\b(\d{6,})\b", m.group(2)):
                out[int(mid)] = (TIER.get(colour, 3), colour.lower())
    return out


def add_to(nms, server):
    """Gives each Voidwalker NM of the World monitor's list its spots ("spawn", one per spot, as the zone data's
    spawns are written) and "vw": [tier, abyssite colour, number of spots]."""
    where, tiers = spots(server), ladder(server)
    void = [nm for nm in nms if nm.get("kind") == "voidwalker"]
    own = {id(nm): next((tiers[i] for i in nm.get("ids") or [] if i in tiers), None) for nm in void}
    # an NM's tier is the one most areas give it: an area whose table names the wrong ids (Beaucedine Glacier [S] in
    # 2026-12: its colourful list holds Gjenganger's ids, its black one a Gorehound's) doesn't change it
    votes = {}
    for nm in void:
        if own[id(nm)]:
            votes.setdefault(nm["name"], Counter())[own[id(nm)]] += 1
    for nm in void:
        t = votes[nm["name"]].most_common(1)[0][0] if nm["name"] in votes else None
        pts = where.get(nm["zone"]) or []
        if t:
            nm["vw"] = [t[0], t[1], len(pts)]
        if pts and not nm.get("spawn"):
            nm["spawn"] = [{"at": [x, z], "y": y} for x, y, z in pts]
