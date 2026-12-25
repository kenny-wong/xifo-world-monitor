"""Skills and other numbers of a character over time, for the Timeline page of My stats: crafts, fishing, weapon, defence
and magic skills, gil, rank and so on. The game keeps only what they are now, so SkillLog keeps each change."""
import threading

import world_monitor_atlas as atlas_info

# (the game's skill id, group, English, Japanese)
SKILLS = [
    (48, "craft", "Fishing", "釣り"), (49, "craft", "Woodworking", "木工"), (50, "craft", "Smithing", "鍛冶"),
    (51, "craft", "Goldsmithing", "彫金"), (52, "craft", "Clothcraft", "裁縫"), (53, "craft", "Leathercraft", "革細工"),
    (54, "craft", "Bonecraft", "骨細工"), (55, "craft", "Alchemy", "錬金術"), (56, "craft", "Cooking", "調理"),
    (57, "craft", "Synergy", "錬成"), (59, "craft", "Chocobo digging", "チョコボ掘り"),
    (1, "combat", "Hand-to-hand", "格闘"), (2, "combat", "Dagger", "短剣"), (3, "combat", "Sword", "片手剣"),
    (4, "combat", "Great sword", "両手剣"), (5, "combat", "Axe", "片手斧"), (6, "combat", "Great axe", "両手斧"),
    (7, "combat", "Scythe", "両手鎌"), (8, "combat", "Polearm", "両手槍"), (9, "combat", "Katana", "片手刀"),
    (10, "combat", "Great katana", "両手刀"), (11, "combat", "Club", "片手棍"), (12, "combat", "Staff", "両手棍"),
    (25, "combat", "Archery", "弓術"), (26, "combat", "Marksmanship", "射撃"), (27, "combat", "Throwing", "投てき"),
    (28, "combat", "Guard", "ガード"), (29, "combat", "Evasion", "回避"), (30, "combat", "Shield", "盾"),
    (31, "combat", "Parrying", "受け流し"),
    (32, "magic", "Divine magic", "神聖魔法"), (33, "magic", "Healing magic", "回復魔法"),
    (34, "magic", "Enhancing magic", "強化魔法"), (35, "magic", "Enfeebling magic", "弱体魔法"),
    (36, "magic", "Elemental magic", "精霊魔法"), (37, "magic", "Dark magic", "暗黒魔法"),
    (38, "magic", "Summoning magic", "召喚魔法"), (39, "magic", "Ninjutsu", "忍術"), (40, "magic", "Singing", "歌唱"),
    (41, "magic", "Stringed instrument", "弦楽器"), (42, "magic", "Wind instrument", "管楽器"),
    (43, "magic", "Blue magic", "青魔法"), (44, "magic", "Geomancy", "風水魔法"), (45, "magic", "Handbell", "風水鈴"),
]
ALWAYS = range(48, 57)          # listed before you start them: fishing and the eight guilds' crafts
OTHERS = [
    ("gil", "Gil", "ギル"), ("rank", "Nation rank", "ランク"), ("cp", "Conquest points", "個人戦績"),
    ("fame_sandoria", "Fame: San d'Oria", "名声: サンドリア"), ("fame_bastok", "Fame: Bastok", "名声: バストゥーク"),
    ("fame_windurst", "Fame: Windurst", "名声: ウィンダス"), ("fame_norg", "Fame: Norg", "名声: ノーグ"),
    ("kills", "Monsters defeated", ""), ("kos", "Knockouts", ""),
]
STEP_S = 600                    # one point per ten minutes at most: the last value in them
MOST = 300                      # points sent for one line


def skill_key(skill_id):
    return "s%d" % skill_id


def craft_cap(rank):
    """The skill a craft can reach before the guild's next test (rank 0 = amateur)."""
    return 10 * (int(rank or 0) + 1)


def _keeps_highest(key):
    """Weapon, defence and magic skills are never lost, only capped for a while (level sync)."""
    return key[0] == "s" and key[1:].isdigit() and int(key[1:]) < 48


def thin(pts, most=MOST):
    """At most about `most` points: the last one of each equal stretch of time, and always the first and last."""
    if len(pts) <= most:
        return pts
    t0, span = pts[0][0], max(1, pts[-1][0] - pts[0][0])
    out = {}
    for p in pts[1:]:
        out[int((p[0] - t0) * (most - 2) / span)] = p
    return [pts[0]] + list(out.values())


class SkillLog:
    """{"chars": {id: {"live": when it first looked, "s": {key: [[t, value], ...]}}}, "read": [backups read]}"""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = atlas_info._load_json(path, None) or {"v": 1, "chars": {}, "read": []}

    def _char(self, char_id):
        return self.data["chars"].setdefault(str(char_id), {"live": None, "s": {}})

    def look(self, char_id, values, t):
        """What a character has now: keeps what changed. Returns whether anything did."""
        t, changed = int(t), False
        with self.lock:
            rec = self._char(char_id)
            if rec["live"] is None:
                rec["live"], changed = t, True
            for key, v in values.items():
                if v is None:
                    continue
                pts = rec["s"].setdefault(key, [])
                last = pts[-1] if pts else None
                if last and (v == last[1] or t < last[0] or (v < last[1] and _keeps_highest(key))):
                    continue
                if not last and not v:
                    continue                        # (not begun)
                if len(pts) > 1 and pts[-1][0] >= rec["live"] and t // STEP_S == pts[-1][0] // STEP_S:
                    pts[-1] = [t, v]
                else:
                    pts.append([t, v])
                changed = True
            if changed:
                atlas_info._save_json(self.path, self.data)
        return changed

    def add_past(self, found, read):
        """Backups: found [(char id, t, values)] go in before the first look; read: their names, not to be read again."""
        with self.lock:
            for char_id, t, values in found:
                rec = self._char(char_id)
                if rec["live"] is not None and t >= rec["live"]:
                    continue
                for key, v in values.items():
                    pts = rec["s"].setdefault(key, [])
                    if v or pts:
                        pts.append([int(t), v])
            for rec in self.data["chars"].values():
                for key, pts in rec["s"].items():
                    pts.sort(key=lambda p: p[0])
                    # of a stretch with one value: its first and last
                    pts[:] = [p for i, p in enumerate(pts) if not 0 < i < len(pts) - 1
                              or p[1] != pts[i - 1][1] or p[1] != pts[i + 1][1]]
            self.data["read"] = sorted(set(self.data["read"]) | set(read))
            atlas_info._save_json(self.path, self.data)

    def of(self, char_id, caps=None, since=None):
        """The page's cards: {"live", "cards": [{"key", "group", "en", "ja", "v", "cap", "for", "pts"}]}. caps: {key: (cap,
        the job it is for or "")}; since: when the character was made (skills and fame were 0 then). A point from before
        that day is another character's."""
        caps = caps or {}
        with self.lock:
            rec = self.data["chars"].get(str(char_id)) or {"live": None, "s": {}}
            live, have = rec["live"], {k: [list(p) for p in pts if p[0] >= (since or 0)] for k, pts in rec["s"].items()}
        rows = [(skill_key(i), g, en, ja, i in ALWAYS) for i, g, en, ja in SKILLS] + [(k, "other", en, ja, False) for k, en, ja in OTHERS]
        cards = []
        for key, group, en, ja, always in rows:
            pts = have.get(key) or []
            if not always and not any(p[1] for p in pts):
                continue
            if since and pts and pts[0][1] and pts[0][0] > since and (group != "other" or key.startswith("fame") or key in ("kills", "kos")):
                pts.insert(0, [int(since), 0])
            cap = caps.get(key) or (None, "")
            cards.append({"key": key, "group": group, "en": en, "ja": ja, "v": pts[-1][1] if pts else 0, "cap": cap[0],
                          "for": cap[1], "pts": thin(pts)})
        return {"live": live, "cards": cards}
