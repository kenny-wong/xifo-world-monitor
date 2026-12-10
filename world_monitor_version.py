"""Which version of the game server the Server tab's Map card shows (2.58.0).

Not what the files say but what the program is: the map server carries the commit it was built from ("dev (1a2b3c4d5e)",
its version string), and a program that runs cannot be overwritten on Windows, so the stamp in xi_map.exe is the running
one's. From it:

  a release download    VERSION.txt names the release: "v0.4.19"
  a source copy (git)   the newest release tag that commit holds, and, when the server has a version line of its own on
                        top of the release (OWN_VERSION.txt: version, by, upstream_by), that line as it was in that commit:
                        "v0.4.19 by Upstream + v0.1.0 by Someone"
  neither               the stamp itself: "dev (1a2b3c4d5e)"

Everything is read once per program file (its size and time) and per commit. Plain functions, git called without a window.
"""
import mmap
import os
import re
import subprocess

import world_monitor_perf as perf

STAMP = re.compile(rb"([A-Za-z0-9][\w./-]{0,80}) \(([0-9a-f]{7,40})(-dirty)?\)\x00")
OWN_FILE = "OWN_VERSION.txt"
OWN_NUMBER = re.compile(r"\d+\.\d+\.\d+")


def read_stamp(path):
    """{"branch", "commit", "dirty"} from a game server's program file, or None (no file, or no stamp in it)."""
    try:
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            found = STAMP.search(data)
            if not found:
                return None
            branch, commit, dirty = found.groups()
    except (OSError, ValueError):                    # (ValueError: an empty file cannot be mapped)
        return None
    return {"branch": branch.decode("ascii"), "commit": commit.decode("ascii"), "dirty": bool(dirty)}


def release_version(folder):
    """The release in VERSION.txt (release downloads have one), or None."""
    try:
        with open(os.path.join(folder, "VERSION.txt"), encoding="utf-8") as f:
            found = re.search(r"\bv\d[\w.\-]*", f.readline())
    except (OSError, UnicodeDecodeError):
        return None
    return found.group(0) if found else None


def parse_own(text):
    """OWN_VERSION.txt's "key = value" lines as {"version", "by", "upstream_by"}, or None without a version number."""
    out = {}
    for line in (text or "").splitlines():
        key, eq, value = line.partition("=")
        if eq and not line.lstrip().startswith("#"):
            out[key.strip()] = value.strip()
    return out if OWN_NUMBER.fullmatch(out.get("version", "")) else None


def run_git(folder, *args):
    """What git prints, or None (no git, not a git folder, no such commit)."""
    try:
        res = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=10, creationflags=perf.NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


def label(release, own):
    """"v0.4.19", or "v0.4.19 by Upstream + v0.1.0 by Someone" with a version line of its own."""
    if not own:
        return release or ""
    first = release or "unknown release"
    if own.get("upstream_by"):
        first += " by " + own["upstream_by"]
    return "%s + v%s%s" % (first, own["version"], " by " + own["by"] if own.get("by") else "")


class Version:
    """The version of one server folder's map server. git: run_git, or the tests' stand-in."""

    def __init__(self, folder, exe, git=run_git):
        self.folder, self.exe, self.git = folder, exe, git
        self.stamp_key = None                        # (size, time) of the program file the stamp was read from
        self.stamp = None
        self.by_commit = {}                          # commit -> (release tag, own line)

    def _stamp(self):
        try:
            st = os.stat(os.path.join(self.folder, self.exe))
        except OSError:
            return None
        key = (st.st_size, st.st_mtime_ns)
        if key != self.stamp_key:
            self.stamp_key, self.stamp = key, read_stamp(os.path.join(self.folder, self.exe))
        return self.stamp

    def _of_commit(self, commit):
        if commit not in self.by_commit:
            tag = self.git(self.folder, "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", commit)
            own = self.git(self.folder, "show", "%s:%s" % (commit, OWN_FILE)) if tag else None
            if not tag:
                return None, None                    # (not kept: git may be there next time)
            self.by_commit[commit] = (tag.strip(), parse_own(own))
        return self.by_commit[commit]

    def read(self):
        """{"text", "commit", "dirty", "files"} or None when nothing is known. files: the version the server's files
        have now, when it is not the program's (it was changed after the last build)."""
        if not self.folder:
            return None
        stamp = self._stamp()
        release = release_version(self.folder)
        if release:
            return {"text": release, "commit": (stamp or {}).get("commit"), "dirty": False, "files": None}
        if not stamp:
            return None
        tag, own = self._of_commit(stamp["commit"])
        if not tag:
            return {"text": "%s (%s)" % (stamp["branch"], stamp["commit"]), "commit": stamp["commit"],
                    "dirty": stamp["dirty"], "files": None}
        try:
            with open(os.path.join(self.folder, OWN_FILE), encoding="utf-8") as f:
                now = parse_own(f.read())
        except (OSError, UnicodeDecodeError):
            now = None
        changed = now and (not own or now["version"] != own["version"])
        return {"text": label(tag, own), "commit": stamp["commit"], "dirty": stamp["dirty"],
                "files": "v" + now["version"] if changed else None}
