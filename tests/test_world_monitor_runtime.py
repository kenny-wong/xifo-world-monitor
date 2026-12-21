"""World monitor 2.80.2: the monitor starts with the Python players run it on.

In the XI: Forever Offline kit the monitor does not run on the player's Python: it runs inside the launcher exe's own
Python (XI Forever Offline.exe --run world_monitor.py), which carries only what its build put in, and that build used
Python 3.12 (the Linux release; the Windows one is built the same way). Monitor 2.73.0 imported html.parser, which the
exe did not carry until the kit's v0.4.29, and monitors that updated themselves stopped starting. This test checks:

  * every module the monitor's own Python files import is in the standard library (and not one the release build
    leaves out), the monitor's own, or one of the few named in KNOWN, each with why it is there;
  * `world_monitor.py --self-check` (import every module, then end) passes with this Python and with the oldest
    Python 3.10-3.12 on this PC (the py launcher's list, or python3.1x on the path; skipped when there is none);
  * the updater's try of a downloaded version (world_monitor_update.try_new) passes on this copy's own files and stops
    a version that does not start.

No game server, database, kit or network needed.

    python tests/test_world_monitor_runtime.py
"""
import ast
import glob
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_update as up  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


# Modules outside the standard library that the monitor may import, and why each one is safe there. A new one fails
# this test: use the standard library instead, or make sure the launcher exe carries it and name it here.
KNOWN = {
    "mariadb": "the database driver: the launcher exe carries it (its build names it), as the kit's own tools use it",
    "certifi": "CA certificates for the update check, imported in a try (the system's are used without it)",
    "launcher_core": "the kit's own launcher modules: in the exe, or in the kit folder its --run mode puts on the path",
    "launcher_world": "the kit's own launcher module (see launcher_core)",
    "launcher_setup": "the kit's own launcher module (see launcher_core)",
}
# standard modules the release build leaves out (the kit's build_release.ps1 / build_release.sh skip list)
LEFT_OUT = {"idlelib", "test", "lib2to3", "ensurepip", "turtledemo", "turtle", "pydoc_data", "venv", "distutils", "msilib"}
OLDEST = (3, 10)        # the oldest Python tried; the release builds use 3.12
NEWEST_OLD = (3, 12)


def runtime_files():
    """The Python files the running monitor uses: the top folder's .py / .pyw (tools/, tests/ and atlas/ are run by
    hand)."""
    return sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "*.pyw")))


def imports_of(path):
    """[(module name, line)] of every import in a file (relative imports left out)."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.append((node.module, node.lineno))
    return out


def problem_of(name, local):
    """Why an import may not work inside the launcher exe, or None."""
    parts = name.split(".")
    top = parts[0]
    if top in local or top in KNOWN:
        return None
    if top not in sys.stdlib_module_names:
        return "not in the standard library"
    if top in LEFT_OUT:
        return "a standard module the release build leaves out"
    if any(p.startswith("_") and p != "__main__" for p in parts[1:]):
        return "a private part of a standard package, which the release build leaves out"
    return None


# ----------------------------------------------------------------- imports
print("== what the monitor's own files import")
files = runtime_files()
local = {os.path.splitext(os.path.basename(f))[0] for f in files}
check(len(files) >= 15 and "world_monitor" in local, "the monitor's own files found (%d)" % len(files))
bad = []
for f in files:
    for name, line in imports_of(f):
        why = problem_of(name, local)
        if why:
            bad.append("%s:%d imports %s: %s" % (os.path.basename(f), line, name, why))
check(not bad, "imports the launcher exe may not carry:\n  " + "\n  ".join(bad))
check(problem_of("yaml", local) and problem_of("turtle", local) and problem_of("json._private", local)
      and problem_of("html.parser", local) is None and problem_of("launcher_core", local) is None,
      "the rule itself: a package, a left-out standard module and a private part refused; html.parser and the kit's "
      "modules allowed")

# ----------------------------------------------------------------- --self-check with this Python and an older one
print("== world_monitor.py --self-check")


def self_check(python):
    res = subprocess.run([python, os.path.join(ROOT, "world_monitor.py"), "--self-check"], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=180, creationflags=up.NO_WINDOW,
                         env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return res.returncode, (res.stdout + res.stderr).strip()


code, out = self_check(sys.executable)
check(code == 0 and "self-check: ok" in out, "with this Python (%s): %s" % (sys.version.split()[0], out[-300:]))


def older_pythons():
    """{(major, minor): path} of the Pythons 3.10-3.12 on this PC."""
    found = {}
    launcher = shutil.which("py")
    if launcher:
        try:
            listed = subprocess.run([launcher, "-0p"], capture_output=True, text=True, timeout=30,
                                    creationflags=up.NO_WINDOW).stdout
        except (OSError, subprocess.SubprocessError):
            listed = ""
        for major, minor, path in re.findall(r"-V:(\d+)\.(\d+)\S*\s+\*?\s*(\S.*\.exe)", listed):
            found[(int(major), int(minor))] = path.strip()
    for minor in range(OLDEST[1], NEWEST_OLD[1] + 1):
        path = shutil.which("python3.%d" % minor)
        if path:
            found.setdefault((3, minor), path)
    return {v: p for v, p in found.items() if OLDEST <= v <= NEWEST_OLD and os.path.isfile(p)}


old = older_pythons()
if old:
    version = min(old)
    code, out = self_check(old[version])
    check(code == 0 and "self-check: ok" in out,
          "with the oldest Python here, %d.%d, no newer than the release builds' 3.12: %s" % (version + (out[-300:],)))
else:
    print("  (no Python 3.10-3.12 on this PC: the older Python's self-check skipped)")

# ----------------------------------------------------------------- the updater's try
print("== the updater tries a download before it puts it in place")
own = {}
for f in files:
    with open(f, "rb") as src:
        own[os.path.basename(f)] = src.read()
own["world_monitor/app.js"] = b"// a page file, not written for the try\n"
check(up.try_new(own) is None, "this copy's own files start from a folder holding nothing else")
broken = dict(own, **{"world_monitor_guide.py": b"import html.no_such_part\n"})
why = up.try_new(broken)
check(why and why.startswith("ModuleNotFoundError") and "html.no_such_part" in why,
      "a module this Python lacks: the reason is the error's own line: %s" % why)
if old and min(old) < (3, 12):
    # the oldest Python here stands in for a launcher on an older Python than the one the monitor was written on
    newer = dict(own, **{"world_monitor_stats.py": b"type Point = tuple[int, int]\n"})
    mine, sys.executable = sys.executable, old[min(old)]
    try:
        why = up.try_new(newer)
        same = up.try_new(own)
    finally:
        sys.executable = mine
    check(why and "SyntaxError" in why, "a newer Python's syntax (3.12's type statement) on Python %d.%d: %s"
          % (min(old) + (why,)))
    check(same is None, "  while this copy's own files start on it: %s" % same)
else:
    print("  (no Python older than 3.12 on this PC: the newer-syntax try skipped)")
calls = []
check(up.try_new({"world_monitor.py": b'VERSION = "2.80.1"\n'}, runner=lambda *a, **k: calls.append(a)) is None
      and not calls, "a version before the self-check existed is not tried")


def slow(*a, **k):
    raise subprocess.TimeoutExpired(a[0], 1)


check("did not finish within" in up.try_new(own, runner=slow, timeout=1), "a self-check that hangs is a reason")
cmd = up.self_check_cmd("C:/x/world_monitor.py")
check(cmd == [sys.executable, "C:/x/world_monitor.py", "--self-check"], "run with this Python: %s" % cmd)
sys.frozen = True
try:
    cmd = up.self_check_cmd("C:/x/world_monitor.py", "C:/kit")
    check(cmd == [sys.executable, "--run", "C:/x/world_monitor.py", "--kit", "C:/kit", "--self-check"],
          "inside the launcher exe: its --run mode, as a fresh copy starts: %s" % cmd)
    check(up.runtime_label().startswith("the launcher's Python "), "named as the launcher's Python")
finally:
    del sys.frozen

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
