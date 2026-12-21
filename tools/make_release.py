"""Publishes the current World monitor version as a GitHub release, which running monitors then offer as an update
(world_monitor_update.py).

    python tools/make_release.py              tag vX.Y.Z (VERSION in world_monitor.py), push the tag, make the release
    python tools/make_release.py --dry-run    only show the tag and the notes
    python tools/make_release.py --attach v2.81.0    attach the zip to a release made before (when the upload failed)

The notes are that version's lines in the version list above VERSION in world_monitor.py. It refuses when there are
changes not committed, when main is not pushed, when the tag or release already exists, or when the notes contain a
word listed in .git/info/release-forbidden (one per line; a private file, never committed). The GitHub token comes from
Git Credential Manager and is never printed.

(2.81.0) Each release carries the tag's files as xifo-world-monitor-X.Y.Z.zip (`git archive`, the same layout as
GitHub's source zip). Monitors from 2.81.0 update from that file, and GitHub counts its downloads: how many copies
updated to each version (tools/traffic_history.py keeps the counts).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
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


def asset_name(version):
    """The zip's name; world_monitor_update.asset_name must give the same."""
    return "xifo-world-monitor-%s.zip" % version


def archive(tag):
    """The tag's (or any ref's) tracked files as a zip with one top folder, like GitHub's source zip (bytes)."""
    res = subprocess.run(["git", "-C", ROOT_DIR, "archive", "--format=zip", "--prefix=xifo-world-monitor-%s/" % tag.lstrip("v"), tag],
                         capture_output=True)
    if res.returncode != 0:
        raise SystemExit("git archive %s: %s" % (tag, res.stderr.decode("utf-8", "replace").strip()))
    return res.stdout


def github(url, data=None, method="GET", content_type="application/json"):
    """One GitHub API call with the token -> its JSON."""
    headers = {"Authorization": "Bearer %s" % token(), "Accept": "application/vnd.github+json",
               "User-Agent": "xifo-world-monitor-release"}
    if data is not None:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as res:
            return json.loads(res.read())
    except urllib.error.HTTPError as e:
        raise SystemExit("GitHub refused %s %s (HTTP %d): %s"
                         % (method, url.split("?")[0], e.code, e.read().decode("utf-8", "replace")[:300]))


def attach(release, tag):
    """Uploads the tag's zip to the release (a dict from GitHub) unless it already has it."""
    name = asset_name(tag[1:])
    if any(a.get("name") == name for a in release.get("assets") or []):
        print("the release already has %s" % name)
        return
    data = archive(tag)
    url = "%s?%s" % (release["upload_url"].split("{")[0], urllib.parse.urlencode({"name": name}))
    asset = github(url, data=data, method="POST", content_type="application/zip")
    print("attached: %s (%.1f MB)" % (asset.get("name"), len(data) / 1048576))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--attach", metavar="TAG", help="only attach the zip to the release of this tag")
    args = ap.parse_args(argv)
    if args.attach:
        attach(github("https://api.github.com/repos/%s/releases/tags/%s" % (REPO, args.attach)), args.attach)
        return 0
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
    release = github("https://api.github.com/repos/%s/releases" % REPO, data=body, method="POST")
    print("released: %s" % release.get("html_url"))
    attach(release, tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
