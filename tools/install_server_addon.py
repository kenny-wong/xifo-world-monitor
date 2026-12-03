"""Installs the World monitor's server add-on (server-addon/: nm_status.lua, nm_events.lua) into a game server.

    python tools/install_server_addon.py <server folder>             install (or update) it
    python tools/install_server_addon.py <server folder> --status    which live feeds the server writes
    python tools/install_server_addon.py <server folder> --remove    take it out again

Installing copies the add-on's .lua files to <server>/modules/world_monitor/ and adds the line "world_monitor" to
<server>/modules/init.txt, so the map server loads them at its next start (Lua only: no rebuild). A server that
already loads its own nm_status.lua / nm_events.lua (the XIFO custom server, modules/custom/late) is left alone:
both copies would put their listeners on every NM.
"""
import argparse
import os
import shutil
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
sys.path.insert(0, ROOT_DIR)
import world_monitor_features as features  # noqa: E402

ADDON_SRC = os.path.join(ROOT_DIR, "server-addon")
FOLDER = features.ADDON_FOLDER
INIT_LINE = FOLDER
INIT_NOTE = "# World monitor server add-on: live NM state and the NM log (xifo-world-monitor tools/install_server_addon.py)"


def addon_files(src=ADDON_SRC):
    return sorted(n for n in os.listdir(src) if n.endswith(".lua"))


def init_path(server):
    return os.path.join(server, "modules", "init.txt")


def read_init(server):
    with open(init_path(server), "r", encoding="utf-8-sig") as f:
        return f.read().splitlines()


def write_init(server, lines):
    with open(init_path(server), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def listed(lines):
    return any(ln.split("#", 1)[0].strip().rstrip("/\\") == INIT_LINE for ln in lines)


def own_copies(server):
    """The NM feeds the server loads from somewhere other than the add-on's folder (its own copies)."""
    feats = features.server_features(server)
    return [k for k in ("nm_status", "nm_events") if feats[k]["on"] and feats[k]["via"] == "server"]


def install(server, src=ADDON_SRC, out=print):
    """Returns 0 when installed (or already up to date), 1 when the server has its own copies, 2 on a bad folder."""
    if not os.path.isfile(init_path(server)):
        out("Not a game server folder (no modules/init.txt): %s" % server)
        return 2
    own = own_copies(server)
    if own:
        out("This server already writes %s with its own modules: the add-on is not needed (nothing changed)."
            % " and ".join(features.FEEDS[k]["file"] for k in own))
        return 1
    dest = os.path.join(server, "modules", FOLDER)
    os.makedirs(dest, exist_ok=True)
    names = addon_files(src)
    for name in names:
        shutil.copyfile(os.path.join(src, name), os.path.join(dest, name))
    for name in sorted(os.listdir(dest)):      # files a newer add-on dropped
        if name.endswith(".lua") and name not in names:
            os.remove(os.path.join(dest, name))
    lines = read_init(server)
    if not listed(lines):
        write_init(server, lines + ["", INIT_NOTE, INIT_LINE])
    out("Installed %s in %s and listed it in modules/init.txt. Restart the game server to load it."
        % (", ".join(names), dest))
    return 0


def remove(server, out=print):
    if not os.path.isfile(init_path(server)):
        out("Not a game server folder (no modules/init.txt): %s" % server)
        return 2
    lines = read_init(server)
    kept = [ln for ln in lines if ln.strip() != INIT_NOTE and ln.split("#", 1)[0].strip().rstrip("/\\") != INIT_LINE]
    while kept and not kept[-1].strip() and len(kept) < len(lines):
        kept.pop()
    if kept != lines:
        write_init(server, kept)
    dest = os.path.join(server, "modules", FOLDER)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    out("Removed the World monitor add-on from %s. Restart the game server." % server)
    return 0


def status(server, out=print):
    feats = features.server_features(server)
    for key, f in feats.items():
        state = ("on (%s)" % ("the add-on" if f["via"] == "addon" else "the server's own module")) if f["on"] else "off"
        out("%-13s %-28s %s" % (key, state, "" if f["on"] else "from " + f["from"]))
        if f["twice"]:
            out("              warning: %s is loaded twice" % f["file"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("server", help="the game server folder (the one with modules/init.txt)")
    ap.add_argument("--remove", action="store_true", help="take the add-on out again")
    ap.add_argument("--status", action="store_true", help="only show which live feeds the server writes")
    args = ap.parse_args(argv)
    server = os.path.abspath(args.server)
    if args.status:
        return status(server)
    return remove(server) if args.remove else install(server)


if __name__ == "__main__":
    sys.exit(main())
