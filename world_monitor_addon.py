"""The World monitor's server add-on: install, update, check and remove it (DOM-free; tools/install_server_addon.py is
its command line, and world_monitor.py runs ensure() at every start so the add-on follows the monitor's version).

The add-on (server-addon/*.lua) is copied to <server>/modules/custom/late/world_monitor/. Every XI: Forever Offline
server's modules/init.txt loads the custom/late folder and the folders in it, so nothing else in the server changes;
a server without custom/late in init.txt gets modules/world_monitor/ and one line in init.txt instead. In a git
checkout of the server the folder is listed in .git/info/exclude, so it never shows as a change there and is never
packed into the server's own release (package_server.py packs only what git tracks).

A file whose feed the server writes with its own (older) module is left out: two copies of the NM files would put
their listeners on every NM twice. The map server loads the files at its next start (Lua only: no rebuild).
"""
import json
import os
import shutil

import world_monitor_features as features
import world_monitor_paths as paths

ADDON_SRC = os.path.join(paths.HERE, "server-addon")
LATE_DIR = os.path.join("modules", "custom", "late", "world_monitor")
OWN_DIR = os.path.join("modules", "world_monitor")
INIT_LINE = "world_monitor"
INIT_NOTE = "# World monitor server add-on (xifo-world-monitor world_monitor_addon.py)"
EXCLUDE_LINE = "/modules/custom/late/world_monitor/"
NM_DATA = os.path.join(paths.HERE, "world_monitor", "nm_data.json")
COOLDOWNS = os.path.join("log", "nm_cooldowns.txt")


def addon_files(src=ADDON_SRC):
    return sorted(n for n in os.listdir(src) if n.endswith(".lua"))


def feed_of(name):
    """The feed an add-on file writes, or None."""
    return next((k for k, f in features.FEEDS.items() if f["addon"] == name), None)


def init_path(server):
    return os.path.join(server, "modules", "init.txt")


def read_init(server):
    with open(init_path(server), "r", encoding="utf-8-sig") as f:
        return f.read().splitlines()


def write_init(server, lines):
    with open(init_path(server), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def entries(lines):
    return [ln.split("#", 1)[0].strip().rstrip("/\\").replace("\\", "/") for ln in lines]


def target(server):
    """(folder, needs an init.txt line): custom/late/world_monitor when init.txt loads custom/late, else world_monitor."""
    if "custom/late" in entries(read_init(server)):
        return os.path.join(server, LATE_DIR), False
    return os.path.join(server, OWN_DIR), True


def own_feeds(server):
    """The feeds the server writes with its own modules (not the add-on's)."""
    return [k for k, f in features.server_features(server).items() if f["on"] and f["via"] == "server"]


def _same(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def _exclude(server):
    """Lists the add-on folder in the server checkout's .git/info/exclude (a plain folder or a release: nothing)."""
    git = os.path.join(server, ".git")
    if not os.path.isdir(git):
        return False
    path = os.path.join(git, "info", "exclude")
    try:
        with open(path, "r", encoding="utf-8") as f:
            if EXCLUDE_LINE in f.read().splitlines():
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n# the World monitor's server add-on (not part of this repo)\n%s\n" % EXCLUDE_LINE)
    return True


def _drop_init_line(server):
    lines = read_init(server)
    kept = [ln for ln, e in zip(lines, entries(lines)) if ln.strip() != INIT_NOTE and e != INIT_LINE]
    while kept and not kept[-1].strip() and len(kept) < len(lines):
        kept.pop()
    if kept != lines:
        write_init(server, kept)


def write_cooldowns(server, data=NM_DATA):
    """(2.138.0) log/nm_cooldowns.txt: "mob id, seconds" for each NM whose spawn slot has a cooldown. nm_status.lua counts
    with it on a map server that cannot say a slot's cooldown. True when it was written."""
    folder = os.path.join(server, os.path.dirname(COOLDOWNS))
    if not os.path.isdir(folder):
        return False
    try:
        with open(data, "r", encoding="utf-8") as f:
            nms = json.load(f).get("nms") or []
        rows = {}
        for nm in nms:
            length = max([s.get("cooldown") or 0 for s in (nm.get("time") or {}).get("slots") or []] or [0])
            if length:
                rows.update({int(i): int(length) for i in nm.get("ids") or []})
        text = "".join("%d %d\n" % row for row in sorted(rows.items()))
        path = os.path.join(server, COOLDOWNS)
        if os.path.isfile(path):
            with open(path, "r", encoding="ascii", errors="replace") as f:
                if f.read() == text:
                    return False
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(text)
        return True
    except (OSError, ValueError):
        return False       # (the NMs tab then shows no cooldown on such a server, as before)


def ensure(server, src=ADDON_SRC):
    """Installs or updates the add-on. Returns (code, message, changed): code 0 installed or up to date, 1 nothing
    needed (the server writes every feed itself), 2 not a game server folder."""
    if not os.path.isfile(init_path(server)):
        return 2, "Not a game server folder (no modules/init.txt): %s" % server, []
    own = own_feeds(server)
    names = [n for n in addon_files(src) if feed_of(n) not in own]
    skipped = [n for n in addon_files(src) if feed_of(n) in own]
    dest, needs_line = target(server)
    changed = []
    if not dest.startswith(os.path.join(server, OWN_DIR)) and os.path.isdir(os.path.join(server, OWN_DIR)):
        shutil.rmtree(os.path.join(server, OWN_DIR))        # (moved from its 2.0.0-2.2.0 place)
        _drop_init_line(server)
        changed.append("moved from modules/world_monitor")
    if not names:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
            changed.append("removed")
        return 1, ("This server writes %s with its own modules: the add-on is not needed."
                   % ", ".join(features.FEEDS[k]["own"] for k in own)), changed
    write_cooldowns(server)
    os.makedirs(dest, exist_ok=True)
    for name in names:
        if not _same(os.path.join(src, name), os.path.join(dest, name)):
            shutil.copyfile(os.path.join(src, name), os.path.join(dest, name))
            changed.append(name)
    for name in sorted(os.listdir(dest)):      # files this add-on no longer has, or the server now writes itself
        if name.endswith(".lua") and name not in names:
            os.remove(os.path.join(dest, name))
            changed.append("-" + name)
    if needs_line and INIT_LINE not in entries(read_init(server)):
        write_init(server, read_init(server) + ["", INIT_NOTE, INIT_LINE])
        changed.append("init.txt")
    if _exclude(server):
        changed.append(".git/info/exclude")
    where = os.path.relpath(dest, server).replace(os.sep, "/")
    if not changed:
        message = "The server add-on is up to date (%s)." % where
    else:
        message = "Installed the server add-on in %s (%s). Restart the game server to load it." % (where, ", ".join(names))
    if skipped:
        message += " Left out %s: the server writes that itself." % ", ".join(skipped)
    return 0, message, changed


def remove(server):
    """Takes the add-on out (both places, and its init.txt line). Returns (code, message)."""
    if not os.path.isfile(init_path(server)):
        return 2, "Not a game server folder (no modules/init.txt): %s" % server
    for folder in (LATE_DIR, OWN_DIR):
        if os.path.isdir(os.path.join(server, folder)):
            shutil.rmtree(os.path.join(server, folder))
    _drop_init_line(server)
    return 0, "Removed the World monitor server add-on from %s. Restart the game server." % server


def status_lines(server):
    """One line per feed: on (from where) or off and why."""
    out = []
    for key, f in features.server_features(server).items():
        if f["on"]:
            state = "on (the server's own module)" if f["via"] == "server" else (
                "on (the add-on, basic)" if f["basic"] else "on (the add-on)")
        else:
            state = "off: %s" % f["why"]
        out.append("%-13s %s" % (key, state))
        if f["twice"]:
            out.append("              warning: written twice")
    return out
