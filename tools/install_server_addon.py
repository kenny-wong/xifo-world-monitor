"""Installs the World monitor's server add-on (server-addon/*.lua) into a game server. The monitor also does this by
itself at every start (world_monitor.py, unless --no-addon); this is for doing it by hand.

    python tools/install_server_addon.py <server folder>             install or update it
    python tools/install_server_addon.py <server folder> --status    which live feeds the server writes
    python tools/install_server_addon.py <server folder> --remove    take it out again

See world_monitor_addon.py for where it goes and what is left out.
"""
import argparse
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
sys.path.insert(0, ROOT_DIR)
import world_monitor_addon as addon  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("server", help="the game server folder (the one with modules/init.txt)")
    ap.add_argument("--remove", action="store_true", help="take the add-on out again")
    ap.add_argument("--status", action="store_true", help="only show which live feeds the server writes")
    args = ap.parse_args(argv)
    server = os.path.abspath(args.server)
    if args.status:
        print("\n".join(addon.status_lines(server)))
        return 0
    if args.remove:
        code, message = addon.remove(server)
    else:
        code, message, _ = addon.ensure(server)
    print(message)
    return code


if __name__ == "__main__":
    sys.exit(main())
