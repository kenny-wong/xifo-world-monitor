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


def parse_notes(text, release):
    """One release's part of the kit's PATCH-NOTES.md ("## v0.4.19 <dot> 9 December 2026", "### New", bullet lines):
    {"date", "groups": [{"title", "items"}]}, or None when the file has no such release."""
    out = None
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("## "):
            if out is not None:
                break
            found = re.match(r"##\s+(v\d[\w.\-]*)\s*(.*)", line)
            if found and found.group(1) == release:
                out = {"date": found.group(2).strip(" \u00b7-"), "groups": []}
        elif out is not None and line.startswith("### "):
            out["groups"].append({"title": line[4:].strip(), "items": []})
        elif out is not None and line and not line.startswith("#"):
            if not out["groups"]:
                out["groups"].append({"title": "", "items": []})
            out["groups"][-1]["items"].append(re.sub(r"^[\u2022*-]\s*", "", line))
    return out


def version_key(number):
    return tuple(int(n) for n in re.findall(r"\d+", number or ""))


def own_history(git, folder, release, commit, by):
    """The changes a server (or kit) with its own version line made on top of a release, by the version they came out
    in: [{"version", "date", "changes"}], oldest first. A version holds the commits up to the one that set its number.
    by: only this author's commits (the rest came from upstream after its release), everyone's when they have none."""
    commits = git(folder, "log", "--no-merges", "--topo-order", "--reverse", "--date=short",
                  "--format=%H%x09%ad%x09%an%x09%s", "%s..%s" % (release, commit))
    numbers = git(folder, "log", "--no-merges", "--topo-order", "--reverse", "--format=%x01%H", "-p", "-U0",
                  "%s..%s" % (release, commit), "--", OWN_FILE)
    if not commits or not numbers:
        return []
    set_by, at = {}, None
    for line in numbers.splitlines():
        if line.startswith("\x01"):
            at = line[1:].strip()
        elif at and (found := re.match(r"\+version\s*=\s*(\d+\.\d+\.\d+)\s*$", line)):
            set_by[at] = found.group(1)
    rows = [line.split("\t", 3) for line in commits.splitlines()]
    rows = [r for r in rows if len(r) == 4]
    if by and any(r[2] == by for r in rows):
        rows = [r for r in rows if r[2] == by]
    out, waiting = [], []
    for sha, date, _, subject in rows:
        number = set_by.get(sha)
        # "Own 0.4.4: what changed" keeps what changed; "Own 0.4.4 (...)" only sets the number
        subject = re.sub(r"^Own (version line )?\d+\.\d+\.\d+\s*(:\s*|\(.*\)$|$)", "", subject).strip()
        if subject:
            plain = re.match(r"[a-z]+[ ,:]", subject)          # (a file or command name keeps its small letter)
            waiting.append(subject[0].upper() + subject[1:] if plain else subject)
        if number:
            out.append({"version": number, "date": date, "changes": waiting})
            waiting = []
    return out


def merge_history(parts, newest):
    """The server's and the kit's own versions as one list, newest first, none after `newest` (the running one).
    parts: [(where, own_history)]. Every change says where it is."""
    by_number = {}
    for where, versions in parts:
        for v in versions:
            if version_key(v["version"]) > version_key(newest):
                continue
            row = by_number.setdefault(v["version"], {"version": v["version"], "date": v["date"], "changes": []})
            row["date"] = max(row["date"], v["date"])
            row["changes"] += [{"where": where, "text": text} for text in v["changes"]]
    return [by_number[n] for n in sorted(by_number, key=version_key, reverse=True)]


class Version:
    """The version of one server folder's map server. git: run_git, or the tests' stand-in."""

    def __init__(self, folder, exe, git=run_git, kit=None):
        self.folder, self.exe, self.git, self.kit = folder, exe, git, kit
        self.patch_key = self.patch_kept = None      # what patch() was worked out from, and its answer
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

    def _release_and_own(self):
        """(release tag, own line, commit) of the program, each None when unknown."""
        stamp = self._stamp() if self.folder else None
        commit = (stamp or {}).get("commit")
        release = release_version(self.folder) if self.folder else None
        if release or not commit:
            return release, None, commit
        tag, own = self._of_commit(commit)
        return tag, own, commit

    def patch(self):
        """(2.59.0) What is in the version that runs, for the Server tab's two lists:
        {"release": {"version", "by", "date", "groups"}, "own": {"version", "by", "versions"} or None}. The release's
        notes come from the kit's PATCH-NOTES.md, the server's own changes from its git history and the kit's."""
        release, own, commit = self._release_and_own()
        notes_file = os.path.join(self.kit, "PATCH-NOTES.md") if self.kit else None
        try:
            notes_time = os.stat(notes_file).st_mtime_ns if notes_file else None
        except OSError:
            notes_time = None
        head = (self.git(self.kit, "rev-parse", "HEAD") or "").strip() if self.kit and own else ""
        key = (release, commit, notes_time, head, (own or {}).get("version"))
        if key == self.patch_key:
            return self.patch_kept
        notes = None
        if notes_time and release:
            try:
                with open(notes_file, encoding="utf-8") as f:
                    notes = parse_notes(f.read(), release)
            except (OSError, UnicodeDecodeError):
                notes = None
        out = {"release": None, "own": None}
        if release:
            out["release"] = {"version": release, "by": (own or {}).get("upstream_by") or "",
                              "date": (notes or {}).get("date") or "", "groups": (notes or {}).get("groups") or []}
        if own:
            parts = [("server", own_history(self.git, self.folder, release, commit, own.get("by")))]
            if head:
                parts.append(("launcher", own_history(self.git, self.kit, release, head, own.get("by"))))
            out["own"] = {"version": own["version"], "by": own.get("by") or "", "versions": merge_history(parts, own["version"])}
        self.patch_key, self.patch_kept = key, out
        return out
