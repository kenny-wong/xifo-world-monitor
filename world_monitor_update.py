"""World monitor updates: is there a newer version, and updating to it in one click (tested by
tests/test_world_monitor_update.py with a stand-in GitHub).

Each version of the monitor is published as a GitHub release of github.com/kenny-wong/xifo-world-monitor (tag vX.Y.Z,
its notes; tools/make_release.py). The running monitor asks GitHub for the newest release at most once a day (one small
request, no data about you), keeps the answer in the kit's logs/world_monitor_update.json, and the page shows a notice
with the release notes and an Update button.

Updating downloads that release's source zip from GitHub, checks it holds world_monitor.py with the release's version,
copies the files it replaces into the kit's logs/world_monitor_updates/backup-<old version>/, puts the new files in
place one by one (each written beside its target first, then moved over it), and the monitor restarts itself. Your NM
checklist, logs and settings live in the kit folder and are not touched. Files the new version no longer has are left
where they are.

A copy that is a git checkout (a .git folder beside world_monitor.py) is told about new versions but never updated by
the page: `git pull` updates it without overwriting work in progress.
"""
import io
import json
import os
import re
import shutil
import ssl
import threading
import time
import urllib.parse
import urllib.request
import zipfile

import world_monitor_paths as paths

REPO = "kenny-wong/xifo-world-monitor"
API = "https://api.github.com"
CHECK_EVERY_S = 24 * 3600       # GitHub is asked at most this often (a failed ask is tried again after an hour)
RETRY_S = 3600
ALLOWED_HOSTS = ("api.github.com", "codeload.github.com", "github.com")
MAX_ZIP_BYTES = 60 * 1024 * 1024


def parse_version(text):
    """'v2.6.0' or '2.6.0' -> (2, 6, 0); anything else -> None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


def update_blocker(here=paths.HERE):
    """Why the page may not update this copy itself, or None when it may."""
    if os.path.exists(os.path.join(here, ".git")):
        return "this copy is a git checkout: update it with git pull"
    if not os.access(here, os.W_OK):
        return "this copy's folder cannot be written to (%s)" % here
    return None


def _context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def fetch(url, version, limit=MAX_ZIP_BYTES, timeout=30):
    """GET url (following GitHub's redirects to codeload) -> bytes. Only GitHub's hosts are accepted."""
    if urllib.parse.urlparse(url).hostname not in ALLOWED_HOSTS:
        raise ValueError("not a GitHub address: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "xifo-world-monitor/%s" % version,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout, context=_context()) as res:
        if urllib.parse.urlparse(res.geturl()).hostname not in ALLOWED_HOSTS:
            raise ValueError("GitHub sent the download elsewhere: %s" % res.geturl())
        data = res.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the download is larger than %d MB" % (limit // (1024 * 1024)))
    return data


def release_info(data):
    """GitHub's latest-release JSON -> {version, tag, name, notes, url, zip, published} or None when it is no version."""
    tag = data.get("tag_name") or ""
    if not parse_version(tag) or data.get("draft") or data.get("prerelease"):
        return None
    return {"version": ".".join(str(x) for x in parse_version(tag)), "tag": tag, "name": data.get("name") or tag,
            "notes": (data.get("body") or "").strip()[:4000], "url": data.get("html_url") or "",
            "zip": data.get("zipball_url") or "", "published": data.get("published_at") or ""}


def zip_members(data):
    """The files of a GitHub source zip as {relative path: bytes}, without its top folder. Entries that would land outside
    the folder (absolute paths, '..') are refused."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = info.filename.replace("\\", "/").split("/")[1:]     # (GitHub puts everything in owner-repo-sha/)
            if not parts or any(p in ("", ".", "..") for p in parts) or ":" in parts[0]:
                raise ValueError("an unsafe path in the download: %s" % info.filename)
            out["/".join(parts)] = z.read(info)
    return out


def version_in(files):
    """The VERSION written in a download's world_monitor.py, or None."""
    text = files.get("world_monitor.py", b"").decode("utf-8", errors="replace")
    m = re.search(r'^VERSION = "([^"]+)"', text, re.M)
    return m.group(1) if m else None


def install(files, here, backup_dir):
    """Puts the files in place under here, after copying each one it replaces into backup_dir. Returns how many."""
    for rel in files:
        target = os.path.join(here, *rel.split("/"))
        if os.path.isfile(target):
            keep = os.path.join(backup_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copy2(target, keep)
    for rel, data in files.items():
        target = os.path.join(here, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "%s.new" % target
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, target)
    return len(files)


class Updater:
    """The page's view of updates. status() never waits for GitHub: a stale answer is refreshed in the background."""

    def __init__(self, current, here=paths.HERE, cache_path=None, api=API, fetcher=None, now=time.time, backup_root=None):
        self.current = current
        self.here = here
        self.cache_path = cache_path or paths.kit_file("logs", "world_monitor_update.json")
        self.backup_root = backup_root or paths.kit_file("logs", "world_monitor_updates")
        self.api = api
        self.fetcher = fetcher or (lambda url: fetch(url, current))
        self.now = now
        self.lock = threading.Lock()
        self.checking = False
        self.busy = None            # "updating" while an update runs
        self.cache = self._load()

    def _load(self):
        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self.cache, f)
        except OSError:
            pass

    def check(self):
        """Asks GitHub now (waits for the answer). Returns the status."""
        with self.lock:
            self.checking = True
        try:
            data = json.loads(self.fetcher("%s/repos/%s/releases/latest" % (self.api, REPO)).decode("utf-8"))
            self.cache = {"checked": self.now(), "latest": release_info(data), "error": None}
        except Exception as e:
            self.cache = {"checked": self.now(), "latest": self.cache.get("latest"), "error": str(e)[:300]}
        finally:
            self._save()
            with self.lock:
                self.checking = False
        return self.status(refresh=False)

    def status(self, refresh=True):
        """{current, latest, available, can_update, why_not, checked, error, checking, busy}."""
        age = self.now() - (self.cache.get("checked") or 0)
        stale = age > (RETRY_S if self.cache.get("error") else CHECK_EVERY_S)
        if refresh and stale and not self.checking:
            with self.lock:
                self.checking = True
            threading.Thread(target=self.check, daemon=True).start()
        latest = self.cache.get("latest")
        available = bool(latest and is_newer(latest["version"], self.current))
        why_not = update_blocker(self.here)
        return {"current": self.current, "latest": latest, "available": available,
                "can_update": available and why_not is None and self.busy is None, "why_not": why_not,
                "checked": self.cache.get("checked"), "error": self.cache.get("error"), "checking": self.checking,
                "busy": self.busy}

    def apply(self):
        """Downloads the newest release and puts it in place. Returns {"ok": True, "version"} or {"ok": False, "error"}."""
        st = self.status(refresh=False)
        if not st["available"]:
            return {"ok": False, "error": "there is no newer version"}
        if st["why_not"]:
            return {"ok": False, "error": st["why_not"]}
        if self.busy:
            return {"ok": False, "error": "an update is already under way"}
        latest = st["latest"]
        self.busy = "updating"
        try:
            files = zip_members(self.fetcher(latest["zip"]))
            found = version_in(files)
            if found != latest["version"]:
                return {"ok": False, "error": "the download is not version %s (its world_monitor.py says %s)"
                                              % (latest["version"], found)}
            backup = os.path.join(self.backup_root, "backup-%s" % self.current)
            count = install(files, self.here, backup)
            return {"ok": True, "version": latest["version"], "files": count, "backup": backup}
        except Exception as e:
            return {"ok": False, "error": "the update did not finish: %s" % e}
        finally:
            self.busy = None
