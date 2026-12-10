"""(2.58.0) The version on the Server tab's Map card: world_monitor_version.py reads the commit stamped in the map
server's program file and works out the release and the server's own version line from it. A throwaway git folder and
a stand-in program file; no game server, kit or database needed.

    python tests/test_world_monitor_version.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
import world_monitor_version as ver  # noqa: E402

passed = failed = 0


def check(ok, what):
    global passed, failed
    if ok:
        passed += 1
        print("  ok   %s" % what)
    else:
        failed += 1
        print("  FAIL %s" % what)


tmp = tempfile.mkdtemp(prefix="wm-version-")
EXE = "xi_map.exe"


def program(folder, stamp):
    with open(os.path.join(folder, EXE), "wb") as f:
        f.write(b"MZ" + b"\x00" * 5000 + b"lambda (deadbeef1) x\x00" + (stamp.encode() if stamp else b"") + b"\x00" + b"\x01" * 3000)


def own(folder, number, by="Someone", upstream="Upstream"):
    with open(os.path.join(folder, "OWN_VERSION.txt"), "w", encoding="utf-8") as f:
        f.write("# a note = not a value\nversion = %s\n%s%s" % (number, "by = %s\n" % by if by else "", "upstream_by = %s\n" % upstream if upstream else ""))


print("== the stamp in the program file")
program(tmp, "dev (1a2b3c4d5e)")
check(ver.read_stamp(os.path.join(tmp, EXE)) == {"branch": "dev", "commit": "1a2b3c4d5e", "dirty": False}, "branch and commit")
program(tmp, "feature/x-1 (1a2b3c4d5e-dirty)")
check(ver.read_stamp(os.path.join(tmp, EXE)) == {"branch": "feature/x-1", "commit": "1a2b3c4d5e", "dirty": True}, "a build with uncommitted changes")
program(tmp, "")
check(ver.read_stamp(os.path.join(tmp, EXE)) is None, "a program without a stamp")
open(os.path.join(tmp, "empty"), "wb").close()
check(ver.read_stamp(os.path.join(tmp, "empty")) is None and ver.read_stamp(os.path.join(tmp, "none")) is None, "an empty file, no file")

print("== the words")
check(ver.label("v0.4.19", None) == "v0.4.19", "a plain server: the release")
check(ver.label("v0.4.19", {"version": "0.1.0", "by": "B", "upstream_by": "A"}) == "v0.4.19 by A + v0.1.0 by B", "both lines with their names")
check(ver.label("v0.4.19", {"version": "0.1.0"}) == "v0.4.19 + v0.1.0", "both lines without names")
check(ver.parse_own("version = soon\n") is None and ver.parse_own("") is None and ver.parse_own(None) is None, "no version number: no own line")

print("== a release download")
program(tmp, "release (1a2b3c4d5e)")
with open(os.path.join(tmp, "VERSION.txt"), "w", encoding="utf-8") as f:
    f.write("Server v0.4.19 (2026-12-09)\n")
got = ver.Version(tmp, EXE, git=lambda *a: None).read()
check(got == {"text": "v0.4.19", "commit": "1a2b3c4d5e", "dirty": False, "files": None}, "VERSION.txt names it: %s" % got)
os.remove(os.path.join(tmp, "VERSION.txt"))
check(ver.Version(tmp, EXE, git=lambda *a: None).read()["text"] == "release (1a2b3c4d5e)", "no VERSION.txt and no git: the stamp itself")
check(ver.Version(None, EXE).read() is None and ver.Version(os.path.join(tmp, "nowhere"), EXE).read() is None, "no server folder: nothing")

print("== a source copy (git)")
if shutil.which("git"):
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)

    def git(*args):
        res = subprocess.run(["git", "-C", repo, "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                             capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        return res.stdout.strip()

    def commit(what):
        git("add", "OWN_VERSION.txt") if os.path.exists(os.path.join(repo, "OWN_VERSION.txt")) else None
        git("commit", "-q", "--allow-empty", "-m", what)
        return git("rev-parse", "--short=10", "HEAD")

    git("init", "-q")
    first = commit("release")
    git("tag", "v1.2.0")
    git("tag", "backup/other")
    plain = commit("a change")
    own(repo, "0.1.0")
    built = commit("own line")
    own(repo, "0.2.0")
    commit("own line again")

    program(repo, "dev (%s)" % plain)
    v = ver.Version(repo, EXE)
    check(v.read() == {"text": "v1.2.0", "commit": plain, "dirty": False, "files": "v0.2.0"}, "built before there was an own line: the release, and the files' newer line: %s" % v.read())
    program(repo, "dev (%s-dirty)" % built)
    os.utime(os.path.join(repo, EXE), (1, 1))
    got = v.read()
    check(got == {"text": "v1.2.0 by Upstream + v0.1.0 by Someone", "commit": built, "dirty": True, "files": "v0.2.0"},
          "the program's own line, not the files' newer one: %s" % got)
    own(repo, "0.1.0")
    check(v.read()["files"] is None, "files at the program's version: nothing to say")
    calls = []
    v.git = lambda *a: calls.append(a)
    v.read()
    check(not calls, "git is asked once per commit")
    program(repo, "dev (0123456789)")
    os.utime(os.path.join(repo, EXE), (2, 2))
    check(ver.Version(repo, EXE).read()["text"] == "dev (0123456789)", "a commit this folder does not have: the stamp")
else:
    print("   (no git here: skipped)")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
