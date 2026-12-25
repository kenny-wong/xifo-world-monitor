"""Your jobs' levels, skills, gil and fame from before the monitor kept them, for the Timeline page of My stats: read
from the backups the launcher and the character editor keep in the kit's backups folder (whole databases, *.sql and world/*.sql.gz, and one
character's *.zip). Backups are only read, each one once: what it said is kept in logs/stats/level_backups.json, so it
stays when the backup itself is deleted. (Skills and the rest: skill_values.json, world_monitor_skills.SkillLog.)"""
import glob
import gzip
import json
import os
import re
import threading
import time
import zipfile

import world_monitor_atlas as atlas_info
import world_monitor_skills as skills_info

STAMP = re.compile(r"(\d{8}-\d{6})\.(?:sql|sql\.gz|zip)$")
JOBS = ("war", "mnk", "whm", "blm", "rdm", "thf", "pld", "drk", "bst", "brd", "rng", "sam", "nin", "drg", "smn", "blu",
        "cor", "pup", "dnc", "sch", "geo", "run")
MOST_ZIP = 20 * 1024 * 1024     # a character's backup unpacks to well under this


def made_at(path):
    """When a backup was made, from its name (this PC's time), or None."""
    m = STAMP.search(os.path.basename(path))
    try:
        return int(time.mktime(time.strptime(m.group(1), "%Y%m%d-%H%M%S"))) if m else None
    except (ValueError, OverflowError):
        return None


def _levels(cols, row):
    return {c.upper(): int(v) for c, v in zip(cols, row) if c in JOBS and int(v or 0) > 0}


def dump_levels(lines, ids):
    """{char id: {job: level}} from the lines (bytes) of a database dump, for these characters."""
    cols, state, out = [], "", {}
    for ln in lines:
        if state == "":
            if ln.startswith(b"CREATE TABLE `char_jobs`"):
                state = "cols"
        elif state == "cols":
            m = re.match(rb"\s+`(\w+)`", ln)
            if m:
                cols.append(m.group(1).decode())
            else:
                state = "rows"
        elif re.match(rb"(CREATE TABLE|DROP TABLE|UNLOCK TABLES)", ln):
            break
        else:
            for m in re.finditer(rb"\((\d+),([\d,]+)\)", ln):
                if int(m.group(1)) in ids:
                    out[int(m.group(1))] = _levels(cols[1:], m.group(2).split(b","))
    return out


def zip_levels(path):
    """(character's name, {job: level}) from one character's backup, or None."""
    with zipfile.ZipFile(path) as z:
        if z.getinfo("passport.json").file_size > MOST_ZIP:
            return None
        doc = json.loads(z.read("passport.json"))
    table = (doc.get("tables") or {}).get("char_jobs")
    if not table or not table.get("rows"):
        return None
    return doc.get("name"), _levels(table["cols"], table["rows"][0])


# ---------------------------------------------------------------- skills, gil, fame and so on (2.117.0)
NATION_CP = ("sandoria_cp", "bastok_cp", "windurst_cp")
NATION_RANK = ("rank_sandoria", "rank_bastok", "rank_windurst")
FAMES = ("fame_sandoria", "fame_bastok", "fame_windurst", "fame_norg")


def values_of(skills, profile, points, history, gil, nation):
    """One character's numbers as SkillLog keeps them, from its database rows. skills: [(id, tenths)]; the others: {column:
    number} or None; nation: 0-2."""
    out = {skills_info.skill_key(i): int(v) / 10 for i, v in skills or []}
    for col in FAMES:
        if profile and col in profile:
            out[col] = int(profile[col] or 0)
    if nation in (0, 1, 2):
        if profile and NATION_RANK[nation] in profile:
            out["rank"] = int(profile[NATION_RANK[nation]] or 0)
        if points and NATION_CP[nation] in points:
            out["cp"] = int(points[NATION_CP[nation]] or 0)
    if history:
        out["kills"], out["kos"] = int(history.get("enemies_defeated") or 0), int(history.get("times_knocked_out") or 0)
    if gil is not None:
        out["gil"] = int(gil)
    return out


ROW = {b"char_skills": re.compile(rb"\((\d+),(\d+),(\d+),\d+\)"), b"char_inventory": re.compile(rb"\((\d+),0,0,65535,(\d+),")}
NUMBERS = re.compile(rb"\((\d+),([\d,-]+)\)")
WIDE = (b"char_profile", b"char_points", b"char_history")


def dump_values(lines, nations):
    """{char id: values_of} from a database dump. nations: {char id: 0-2}, the characters wanted."""
    table, making, cols, got = None, False, {}, {i: {"skills": [], "gil": None} for i in nations}
    for ln in lines:
        if ln.startswith((b"CREATE TABLE `", b"INSERT INTO `")):
            name = ln.split(b"`", 2)[1]
            making = ln.startswith(b"CREATE")
            table = name if name in ROW or name in WIDE else None
            if making:
                if table:
                    cols[table] = []
                continue
        if table is None:
            continue
        if making:
            m = re.match(rb"\s+`(\w+)`", ln)
            if m:
                cols[table].append(m.group(1).decode())
            continue
        if table == b"char_inventory" and b",65535," not in ln:
            continue
        for m in (ROW.get(table) or NUMBERS).finditer(ln):
            rec = got.get(int(m.group(1)))
            if rec is None:
                continue
            if table == b"char_skills":
                rec["skills"].append((int(m.group(2)), int(m.group(3))))
            elif table == b"char_inventory":
                rec["gil"] = int(m.group(2))
            else:
                rec[table] = dict(zip(cols.get(table, [])[1:], map(int, m.group(2).split(b","))))
    return {i: values_of(r["skills"], r.get(b"char_profile"), r.get(b"char_points"), r.get(b"char_history"), r["gil"], nations[i])
            for i, r in got.items() if r["skills"] or r.get(b"char_profile")}


def zip_values(path, by_name):
    """(char id, values_of) from one character's backup, or None. by_name: {name: (char id, nation)}."""
    with zipfile.ZipFile(path) as z:
        if z.getinfo("passport.json").file_size > MOST_ZIP:
            return None
        doc = json.loads(z.read("passport.json"))
    if doc.get("name") not in by_name:
        return None
    char_id, nation = by_name[doc["name"]]
    tables = doc.get("tables") or {}

    def rows(name):
        t = tables.get(name) or {}
        return [dict(zip(t["cols"], r)) for r in t.get("rows") or []]
    one = lambda name: next(iter(rows(name)), None)
    gil = next((r.get("quantity") for r in rows("char_inventory")
                if r.get("itemId") == 65535 and not r.get("location") and not r.get("slot")), None)
    return char_id, values_of([(r["skillid"], r["value"]) for r in rows("char_skills")], one("char_profile"),
                              one("char_points"), one("char_history"), gil, nation)


def backups_in(folder):
    return sorted(p for pat in ("*.sql", "*.zip", os.path.join("world", "*.sql.gz")) for p in glob.glob(os.path.join(folder, pat)))


def read_values(folder, log, players):
    """Reads the backups log (a SkillLog) has not read yet into it. players: [{"id", "name", "nation"}]. Returns how many."""
    nations = {p["id"]: p["nation"] for p in players}
    by_name = {p["name"]: (p["id"], p["nation"]) for p in players}
    known, found, read = set(log.data["read"]), [], []
    lives = [(log.data["chars"].get(str(i)) or {}).get("live") for i in nations]
    done = max(lives) if lives and all(lives) else None     # from here on the log has looked for itself
    for path in backups_in(folder):
        name, t = os.path.basename(path), made_at(path)
        if t is None or name in known or (done and t >= done):
            continue
        try:
            if path.endswith(".zip"):
                one = zip_values(path, by_name)
                found += [(one[0], t, one[1])] if one else []
            else:
                with (gzip.open if path.endswith(".gz") else open)(path, "rb") as f:
                    found += [(i, t, v) for i, v in dump_values(f, nations).items()]
        except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile):
            pass                    # (a broken one: not tried again)
        read.append(name)
    if read:
        log.add_past(found, read)
    return len(read)


class LevelBackups:
    def __init__(self, folder, path):
        self.folder, self.path = folder, path
        self.lock = threading.Lock()
        self.data = atlas_info._load_json(path, None) or {"v": 1, "files": {}}

    def ingest(self, players, before):
        """Reads the backups made before that time and not read yet. players: [{"id", "name"}]. A backup that can't be
        read is kept as empty, so it is not tried again every minute."""
        ids = {p["id"] for p in players}
        by_name = {p["name"]: p["id"] for p in players}
        new = {}
        for path in backups_in(self.folder):
            name, t = os.path.basename(path), made_at(path)
            if t is None or t >= before or name in self.data["files"]:
                continue
            got = {}
            try:
                if path.endswith(".zip"):
                    one = zip_levels(path)
                    if one and one[0] in by_name:
                        got = {by_name[one[0]]: one[1]}
                else:
                    with (gzip.open if path.endswith(".gz") else open)(path, "rb") as f:
                        got = dump_levels(f, ids)
            except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile):
                got = {}
            new[name] = [t, {str(k): v for k, v in got.items()}]
        if new:
            with self.lock:
                self.data["files"].update(new)
                atlas_info._save_json(self.path, self.data)
        return len(new)

    def of(self, char_id, since, before):
        """[[t, {job: level}]], oldest first, of one character from its first day (since: an older backup is of another
        world) until the travel log begins; backups that say the same as the ones on both sides are left out."""
        with self.lock:
            rows = sorted([t, who[str(char_id)]] for t, who in self.data["files"].values()
                          if who.get(str(char_id)) and (since or 0) <= t < before)
        return [r for i, r in enumerate(rows) if not 0 < i < len(rows) - 1 or r[1] != rows[i - 1][1] or r[1] != rows[i + 1][1]]
