"""Which new features the page still has to introduce after an update (world_monitor/whats-new.js, features.js).

The page introduces a feature once: to someone who comes from a version older than the feature. So this keeps the
version everything up to which is known ("from"), and the features already introduced since ("seen"), in the kit's logs
folder: the same for every browser. At the first start with this file the version before is read from what earlier ones
left behind: the line each start writes into logs/world_monitor.log, and the backups of Update now. Nothing found: from
is null (a first install, or its logs are gone).
"""
import json
import os
import re
import threading

from world_monitor_update import is_newer, parse_version

STARTED = re.compile(rb"^World monitor (\d+\.\d+\.\d+): http")
BACKUP = re.compile(r"backup-(\d+\.\d+\.\d+)")
SEEN_MAX = 200


def version_before(current, log, backups):
    """The newest version older than `current` that ran here, or None."""
    found = set()
    try:
        with open(log, "rb") as f:
            for line in f:
                m = STARTED.match(line)
                if m:
                    found.add(m.group(1).decode("ascii"))
    except OSError:
        pass
    try:
        found.update(m.group(1) for m in map(BACKUP.fullmatch, os.listdir(backups)) if m)
    except OSError:
        pass
    older = [v for v in found if is_newer(current, v)]
    return max(older, key=parse_version) if older else None


class Intro:
    def __init__(self, version, store, log, backups):
        self.version, self.store = version, store
        self.lock = threading.Lock()
        kept = self._read()
        if kept:
            self.came_from, self.seen = kept
            return
        self.came_from, self.seen = version_before(version, log, backups), []
        try:
            self._save()        # (now: after the next update this version would hide the one before it)
        except OSError:
            pass                # the page keeps what it introduced in the browser too

    def _read(self):
        """(from, seen) as kept, or None."""
        try:
            with open(self.store, encoding="utf-8") as f:
                d = json.load(f)
            came_from, seen = d["from"], d["seen"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not (came_from is None or (isinstance(came_from, str) and parse_version(came_from))) or not isinstance(seen, list):
            return None
        return came_from, [s for s in seen if isinstance(s, str)]

    def _save(self):
        os.makedirs(os.path.dirname(self.store) or ".", exist_ok=True)
        tmp = self.store + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"from": self.came_from, "seen": self.seen}, f)
        os.replace(tmp, self.store)

    def report(self):
        with self.lock:
            return {"version": self.version, "from": self.came_from, "seen": list(self.seen)}

    def change(self, body):
        """{"seen": [ids]}: these were introduced. {"done": true}: nothing is left up to this version.
        ValueError for anything else, OSError when it cannot be kept."""
        body = body if isinstance(body, dict) else {}
        ids = body.get("seen")
        with self.lock:
            if body.get("done") is True:
                self.came_from, self.seen = self.version, []
            elif isinstance(ids, list) and ids and all(isinstance(i, str) and re.fullmatch(r"[a-z0-9-]{1,40}", i) for i in ids):
                self.seen = list(dict.fromkeys(self.seen + ids))[-SEEN_MAX:]
            else:
                raise ValueError('give "seen", a list of features, or "done": true')
            self._save()
        return self.report()
