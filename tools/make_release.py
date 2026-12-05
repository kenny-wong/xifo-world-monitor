"""Publishes the current World monitor version as a GitHub release, which running monitors then offer as an update
(world_monitor_update.py).

    python tools/make_release.py              tag vX.Y.Z (VERSION in world_monitor.py), push the tag, make the release
    python tools/make_release.py --dry-run    only show the tag and the notes

The notes are that version's lines in the version list above VERSION in world_monitor.py. It refuses when there are
changes not committed, when main is not pushed, when the tag or release already exists, or when the notes contain a
word listed in .git/info/release-forbidden (one per line; a private file, never committed). The GitHub token comes from
Git Credential Manager and is never printed.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
REPO = "kenny-wong/xifo-world-monitor"
FORBIDDEN_FILE = os.path.join(ROOT_DIR, ".git", "info", "release-forbidden")


def forbidden(path=FORBIDDEN_FILE):
    """A pattern of the words that must not be public (from the private list), or None when there is no list."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            words = [w.strip() for w in f if w.strip() and not w.startswith("#")]
    except OSError:
        return None
    return re.compile("|".join(re.escape(w) for w in words), re.I) if words else None


def git(*args, check=True):
    res = subprocess.run(["git", "-C", ROOT_DIR] + list(args), capture_output=True, text=True, encoding="utf-8")
    if check and res.returncode != 0:
        raise SystemExit("git %s: %s" % (" ".join(args), res.stderr.strip()))
    return res.stdout.strip()


def vtuple(v):
    return tuple(int(n) for n in v.split("."))


def public(note):
    """(2.17.6) A note as players read it: the list's "(user, 2026-12-04)" markers left out, "(user, date: why)" -> "(why)"."""
    note = re.sub(r"\s*\(user, \d{4}-\d\d-\d\d\)", "", note)
    return re.sub(r"\(user, \d{4}-\d\d-\d\d: ", "(", note)


def version_and_notes(text, since=None):
    """(VERSION, its notes) from world_monitor.py: the '#   X.Y.Z ...' line of the version list and the lines under it.
    (2.17.6) since: the last released version; then every version after it up to VERSION, newest first, one
    "- X.Y.Z: notes" line each (a release that skips versions says what each of them brought)."""
    version = re.search(r'^VERSION = "([^"]+)"', text, re.M).group(1)
    notes, current = {}, None
    for line in text.splitlines():
        m = re.match(r"#   (\d+\.\d+\.\d+) (.*)", line)
        if m:
            current = m.group(1)
            notes.setdefault(current, []).append(m.group(2).strip())
            continue
        if current and line.startswith("#         "):
            notes[current].append(line[1:].strip())
        else:
            current = None
    if since is None:
        return version, " ".join(notes.get(version, []))
    shown = sorted((v for v in notes if vtuple(since) < vtuple(v) <= vtuple(version)), key=vtuple, reverse=True)
    if version not in shown:
        return version, ""
    return version, "\n".join("- %s: %s" % (v, public(" ".join(notes[v]))) for v in shown)


def last_release(version):
    """The newest release tag below this version (vX.Y.Z), as X.Y.Z, or None."""
    found = [t[1:] for t in git("tag", "-l", "v*").split() if re.match(r"^v\d+\.\d+\.\d+$", t)]
    older = [v for v in found if vtuple(v) < vtuple(version)]
    return max(older, key=vtuple) if older else None


def token():
    res = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True,
                         text=True, env=dict(os.environ, GCM_INTERACTIVE="never"))
    found = re.search(r"^password=(.+)$", res.stdout, re.M)
    if not found:
        raise SystemExit("no GitHub token in Git Credential Manager")
    return found.group(1).strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    with open(os.path.join(ROOT_DIR, "world_monitor.py"), encoding="utf-8") as f:
        text = f.read()
    git("fetch", "-q", "--tags", "origin", check=False)
    version, _ = version_and_notes(text)
    since = last_release(version)
    version, notes = version_and_notes(text, since)
    tag = "v%s" % version
    print("tag:   %s (last release: %s)\nnotes:\n%s" % (tag, since or "none", notes or "(none in the version list)"))
    if not notes:
        raise SystemExit("write the version's line in world_monitor.py's version list first")
    bad = forbidden()
    if bad and bad.search(notes):
        raise SystemExit("the notes name something that must not be public: %s" % bad.search(notes).group(0))
    if args.dry_run:
        return 0
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("commit the changes first")
    git("fetch", "-q", "origin")
    if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
        raise SystemExit("push main first (HEAD is not origin/main)")
    if git("tag", "-l", tag):
        raise SystemExit("the tag %s already exists" % tag)
    git("tag", "-a", tag, "-m", "World monitor %s\n\n%s" % (version, notes))
    git("push", "-q", "origin", tag)
    body = json.dumps({"tag_name": tag, "name": "World monitor %s" % version, "body": notes}).encode("utf-8")
    req = urllib.request.Request("https://api.github.com/repos/%s/releases" % REPO, data=body, method="POST",
                                 headers={"Authorization": "Bearer %s" % token(), "Accept": "application/vnd.github+json",
                                          "User-Agent": "xifo-world-monitor-release"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            print("released: %s" % json.loads(res.read()).get("html_url"))
    except urllib.error.HTTPError as e:
        raise SystemExit("GitHub refused the release (HTTP %d): %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
