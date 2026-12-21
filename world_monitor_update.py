"""World monitor updates: is there a newer version, and updating to it in one click (tested by
tests/test_world_monitor_update.py with a stand-in GitHub).

Each version of the monitor is published as a GitHub release of github.com/kenny-wong/xifo-world-monitor (tag vX.Y.Z,
its notes; tools/make_release.py). The running monitor asks GitHub for the newest release at most once a day (one small
request, no data about you), keeps the answer in the kit's logs/world_monitor_update.json, and the page shows a notice
with the release notes and an Update button.

Updating downloads that release's zip from GitHub (the file attached to it since 2.81.0, else its source zip), checks it holds world_monitor.py with the release's version,
(2.80.2) starts it once from a temporary folder with this monitor's own Python (`world_monitor.py --self-check`: the
launcher exe's --run mode in a packaged kit) and stops there, leaving this version in place, when it does not start:
a module that Python lacks (html.parser and the launcher builds before v0.4.29) or a feature of a newer Python. Then it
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
import subprocess
import sys
import tempfile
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
ALLOWED_HOSTS = ("api.github.com", "codeload.github.com", "github.com",
                 # (2.81.0) where github.com sends a release file's download
                 "release-assets.githubusercontent.com", "objects.githubusercontent.com")
MAX_ZIP_BYTES = 60 * 1024 * 1024
SELF_CHECK_S = 120              # (2.80.2) how long a downloaded version may take to import its modules
NO_WINDOW = 0x08000000 if os.name == "nt" else 0     # no console window flashing up under pythonw / the exe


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


def asset_name(version):
    """(2.81.0) The zip tools/make_release.py attaches to each release: xifo-world-monitor-X.Y.Z.zip."""
    return "xifo-world-monitor-%s.zip" % version


def release_info(data):
    """GitHub's latest-release JSON -> {version, tag, name, notes, url, zip, published} or None when it is no version.
    (2.81.0) zip is the release's attached zip when it has one (GitHub counts its downloads, so the project sees how
    many copies update; nothing else is sent), else the source zip (releases before 2.81.0)."""
    tag = data.get("tag_name") or ""
    if not parse_version(tag) or data.get("draft") or data.get("prerelease"):
        return None
    version = ".".join(str(x) for x in parse_version(tag))
    attached = next((a.get("browser_download_url") for a in data.get("assets") or []
                     if a.get("name") == asset_name(version) and a.get("browser_download_url")), None)
    return {"version": version, "tag": tag, "name": data.get("name") or tag,
            "notes": (data.get("body") or "").strip()[:4000], "url": data.get("html_url") or "",
            "zip": attached or data.get("zipball_url") or "", "published": data.get("published_at") or ""}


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


def self_check_cmd(script, kit=None):
    """(2.80.2) The command that runs a world_monitor.py's --self-check with the Python running this monitor: python
    world_monitor.py, or the packaged launcher exe's --run mode (as world_monitor.child_cmd starts a fresh copy). kit:
    this monitor's kit folder, which a copy in a temporary folder cannot find beside itself."""
    head = [sys.executable, "--run", script] if getattr(sys, "frozen", False) else [sys.executable, script]
    return head + (["--kit", kit] if kit else []) + ["--self-check"]


def runtime_label():
    """(2.80.2) The Python running this monitor, in words: "the launcher's Python 3.12.7" when packaged."""
    version = ".".join(str(x) for x in sys.version_info[:3])
    if getattr(sys, "frozen", False):
        return "the launcher's Python %s" % version
    return "Python %s (%s)" % (version, sys.executable)


def try_new(files, runner=subprocess.run, timeout=SELF_CHECK_S, kit=None):
    """(2.80.2) None when a downloaded version starts with this monitor's Python, else why it does not (one line). Its
    own Python files (the top folder's .py / .pyw) are written to a temporary folder and its world_monitor.py runs
    --self-check there. A download with no --self-check (a version before 2.80.2) is not tried: None."""
    if b"--self-check" not in files.get("world_monitor.py", b""):
        return None
    tmp = tempfile.mkdtemp(prefix="wm-check-")
    try:
        for rel, data in files.items():
            if "/" not in rel and rel.endswith((".py", ".pyw")):
                with open(os.path.join(tmp, rel), "wb") as f:
                    f.write(data)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        try:
            res = runner(self_check_cmd(os.path.join(tmp, "world_monitor.py"), kit or paths.KIT), cwd=tmp, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=timeout, env=env, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return "its self-check did not finish within %d s" % timeout
        except OSError as e:
            return "its self-check could not start: %s" % e
        if res.returncode == 0:
            return None
        lines = [ln.strip() for ln in ((res.stderr or "") + "\n" + (res.stdout or "")).splitlines() if ln.strip()]
        why = next((ln for ln in reversed(lines) if re.match(r"\w*(Error|Exception)\b", ln)), None)
        return (why or (lines[-1] if lines else "its self-check ended with code %d" % res.returncode))[:300]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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

    def __init__(self, current, here=paths.HERE, cache_path=None, api=API, fetcher=None, now=time.time, backup_root=None,
                 tryer=try_new):
        self.current = current
        self.tryer = tryer          # (2.80.2) starts a download once before it is put in place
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
            # (2.80.2) only a version that starts with this Python replaces this one
            why = self.tryer(files)
            if why:
                return {"ok": False, "error": "World monitor %s was not installed: it does not start with %s (%s). "
                                              "Update XI: Forever Offline, then try again; you keep %s."
                                              % (latest["version"], runtime_label(), why, self.current)}
            backup = os.path.join(self.backup_root, "backup-%s" % self.current)
            count = install(files, self.here, backup)
            return {"ok": True, "version": latest["version"], "files": count, "backup": backup}
        except Exception as e:
            return {"ok": False, "error": "the update did not finish: %s" % e}
        finally:
            self.busy = None
