"""Your jobs' levels from before the travel log, for the Timeline page of My stats: read from the backups the launcher
and the character editor keep in the kit's backups folder (whole databases, *.sql and world/*.sql.gz, and one
character's *.zip). Backups are only read, each one once: what it said is kept in logs/stats/level_backups.json, so it
stays when the backup itself is deleted."""
import glob
import gzip
import json
import os
import re
import threading
import time
import zipfile

import world_monitor_atlas as atlas_info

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
        found = [p for pat in ("*.sql", "*.zip", os.path.join("world", "*.sql.gz")) for p in glob.glob(os.path.join(self.folder, pat))]
        new = {}
        for path in sorted(found):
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
