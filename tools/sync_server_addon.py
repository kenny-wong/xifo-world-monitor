"""Copies nm_status.lua and nm_events.lua from the XIFO custom server into server-addon/ (where the add-on's files
come from), and says which changed.

    python tools/sync_server_addon.py [<XIFO custom server folder>]      (default: ../xifo-server beside this project)
    python tools/sync_server_addon.py [<folder>] --check                 only say whether they differ (exit 1 if so)
"""
import argparse
import os
import shutil
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
ADDON = os.path.join(ROOT_DIR, "server-addon")
SOURCE = os.path.join("modules", "custom", "late")
COPIES = ("nm_events.lua", "nm_status.lua")    # bots_status_basic.lua is the add-on's own (no copy in the server)


def differing(server, addon=ADDON):
    """The add-on files whose copy in <server>/modules/custom/late differs (or is missing there)."""
    out = []
    for name in COPIES:
        theirs = os.path.join(server, SOURCE, name)
        with open(os.path.join(addon, name), "rb") as f:
            ours = f.read().replace(b"\r\n", b"\n")
        try:
            with open(theirs, "rb") as f:
                same = f.read().replace(b"\r\n", b"\n") == ours
        except OSError:
            same = False
        if not same:
            out.append(name)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("server", nargs="?", default=os.path.join(os.path.dirname(ROOT_DIR), "xifo-server"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    changed = differing(args.server)
    if args.check:
        print("differ: " + ", ".join(changed) if changed else "in step")
        return 1 if changed else 0
    for name in changed:
        src = os.path.join(args.server, SOURCE, name)
        if not os.path.isfile(src):
            print("missing in the server: %s (kept as it is)" % src)
            continue
        shutil.copyfile(src, os.path.join(ADDON, name))
        print("copied " + name)
    if not changed:
        print("in step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
