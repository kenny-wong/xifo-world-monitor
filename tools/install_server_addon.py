"""Installs the World monitor's server add-on (server-addon/: nm_status.lua, nm_events.lua, bots_status_basic.lua) into
a game server.

    python tools/install_server_addon.py <server folder>             install (or update) it
    python tools/install_server_addon.py <server folder> --status    which live feeds the server writes
    python tools/install_server_addon.py <server folder> --remove    take it out again

Installing copies the add-on's .lua files to <server>/modules/world_monitor/ and adds the line "world_monitor" to
<server>/modules/init.txt, so the map server loads them at its next start (Lua only: no rebuild). A file whose feed
the server already writes with its own module is left out: the XIFO custom server has all three (nm_status.lua and
nm_events.lua in modules/custom/late, bots_status.lua through bots.lua), so nothing is installed there. Two copies
of the NM files would put their listeners on every NM twice, and two world status writers would take turns.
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
    """The feeds the server writes with its own modules (not the add-on's folder)."""
    feats = features.server_features(server)
    return [k for k, f in feats.items() if f["on"] and f["via"] == "server"]


def feed_of(name):
    """The feed an add-on file writes (world_monitor_features.FEEDS addon_file), or None."""
    return next((k for k, f in features.FEEDS.items() if f.get("addon_file") == name), None)


def install(server, src=ADDON_SRC, out=print):
    """Returns 0 when installed (or already up to date), 1 when the server writes every feed itself, 2 on a bad folder."""
    if not os.path.isfile(init_path(server)):
        out("Not a game server folder (no modules/init.txt): %s" % server)
        return 2
    own = own_copies(server)
    names = [n for n in addon_files(src) if feed_of(n) not in own]
    skipped = [n for n in addon_files(src) if feed_of(n) in own]
    if not names:
        if os.path.isdir(os.path.join(server, "modules", FOLDER)):
            remove(server, out=lambda *_: None)
        out("This server already writes %s with its own modules: the add-on is not needed (nothing installed)."
            % " and ".join(features.FEEDS[k]["file"] for k in own if k in map(feed_of, skipped)))
        return 1
    dest = os.path.join(server, "modules", FOLDER)
    os.makedirs(dest, exist_ok=True)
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
    if skipped:
        out("Left out %s: the server writes that itself." % ", ".join(skipped))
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
        state = ("on (%s)" % ("the add-on, basic" if f["basic"] else "the add-on" if f["via"] == "addon"
                              else "the server's own module")) if f["on"] else "off"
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
