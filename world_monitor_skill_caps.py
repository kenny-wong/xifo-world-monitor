"""How far your weapon, defence and magic skills can go with the jobs you have, from the game server's data/skills.yaml
(ranks per job, and each rank's cap per level). A server without that file: no caps."""
import os
import re

import world_monitor_skills as skills_info

NAMES = {1: "hand_to_hand", 2: "dagger", 3: "sword", 4: "great_sword", 5: "axe", 6: "great_axe", 7: "scythe", 8: "polearm",
         9: "katana", 10: "great_katana", 11: "club", 12: "staff", 25: "archery", 26: "marksmanship", 27: "throwing",
         28: "guard", 29: "evasion", 30: "shield", 31: "parry", 32: "divine_magic", 33: "healing_magic", 34: "enhancing_magic",
         35: "enfeebling_magic", 36: "elemental_magic", 37: "dark_magic", 38: "summoning_magic", 39: "ninjutsu",
         40: "singing", 41: "string_instrument", 42: "wind_instrument", 43: "blue_magic", 44: "geomancy", 45: "handbell"}
LINE = re.compile(r"^\s+(\w+):\s*\{([^}]*)\}")


def read_caps(server):
    """({skill: {job: rank}}, {level: {rank: cap}}); both empty when the file is not there."""
    ranks, caps = {}, {}
    try:
        with open(os.path.join(server, "data", "skills.yaml"), "r", encoding="utf-8") as f:
            for ln in f:
                m = LINE.match(ln)
                if not m:
                    continue
                pairs = dict((k.strip(), v.strip()) for k, v in (p.split(":", 1) for p in m.group(2).split(",") if ":" in p))
                if m.group(1).isdigit():
                    caps[int(m.group(1))] = {k: int(v) for k, v in pairs.items() if v.isdigit()}
                else:
                    ranks[m.group(1)] = pairs
    except (OSError, ValueError):
        return {}, {}
    return ranks, caps


def caps_for(jobs, table):
    """{key: (cap, "WAR60")} for each skill: the most any of your jobs (jobs: {job: level}) reaches at its level."""
    ranks, caps = table
    out = {}
    for skill_id, name in NAMES.items():
        best = max(((caps.get(lvl, {}).get(ranks.get(name, {}).get(job.lower())) or 0, "%s%d" % (job, lvl))
                    for job, lvl in jobs.items()), default=(0, ""))
        if best[0]:
            out[skills_info.skill_key(skill_id)] = best
    return out
