"""Runs every test in tests/ one file at a time and sums them up, then the Vana'diel Atlas's own tests (atlas/tests,
Node's test runner) and the Live Players tab's shared service's (online-service/tests) when Node is installed.

    python tools/run_tests.py [<game server folder>]     (also XIFO_SERVER)
"""
import glob
import os
import re
import shutil
import subprocess
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main(argv):
    extra = argv[1:2]
    bad = []
    for path in sorted(glob.glob(os.path.join(ROOT_DIR, "tests", "test_*.py"))):
        res = subprocess.run([sys.executable, path] + extra, cwd=ROOT_DIR, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        last = (res.stdout.strip().splitlines() or ["(no output)"])[-1]
        print("%-40s %s" % (os.path.basename(path), last))
        if res.returncode != 0:
            bad.append(path)
            print("\n".join(ln for ln in (res.stdout + res.stderr).splitlines() if "FAIL" in ln or "Error" in ln)[:2000])
    node = shutil.which("node")
    for folder in ("atlas", "online-service"):
        files = sorted(glob.glob(os.path.join(ROOT_DIR, folder, "tests", "*.test.js")))
        label = "%s/tests (node)" % folder
        if files and node:
            res = subprocess.run([node, "--test"] + files, cwd=os.path.join(ROOT_DIR, folder), capture_output=True,
                                 text=True, encoding="utf-8", errors="replace")
            counts = dict(re.findall(r"^\S+ (pass|fail) (\d+)$", res.stdout, re.M))
            print("%-40s %s passed, %s failed" % (label, counts.get("pass", "?"), counts.get("fail", "?")))
            if res.returncode != 0:
                bad.append(folder + "/tests")
                print("\n".join(ln for ln in res.stdout.splitlines() if "not ok" in ln or "Error" in ln)[:2000])
        elif files:
            print("%-40s skipped (Node is not installed)" % label)
    print("\n%s" % ("all test files passed" if not bad else "%d test file(s) failed" % len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
