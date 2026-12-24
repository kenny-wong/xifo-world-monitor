"""The files this program shares with another one (core_files.json) are as the shared copy has them.

A failure means one of them was changed here only: bring the change into the shared copy, or put the file back.

    python tests/test_core_files.py
"""
import hashlib
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def checksum(path):
    with open(path, "rb") as f:
        data = f.read()
    return hashlib.sha256(data if b"\0" in data else data.replace(b"\r\n", b"\n")).hexdigest()


def main():
    with open(os.path.join(ROOT, "core_files.json"), encoding="utf-8") as f:
        files = json.load(f)["files"]
    bad = [] if "tests/test_core_files.py" in files else ["core_files.json does not list this test"]
    for rel, want in files.items():
        path = os.path.join(ROOT, *rel.split("/"))
        if not os.path.isfile(path):
            bad.append("%s is missing" % rel)
        elif checksum(path) != want:
            bad.append("%s was changed here only" % rel)
    for line in bad:
        print("FAIL  " + line)
    print("%d passed, %d failed" % (len(files) - min(len(bad), len(files)), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
