"""Where the World monitor's files are, and where the XI: Forever Offline kit is.

The World monitor is its own project (xifo-world-monitor). Its program and page live in HERE; everything it reads or
keeps about your game lives in the kit: config.json (server_dir, db_port, ffxi_client_dir), logs/ (its own log, the
performance CSV, the map and photo caches), nm_checklist.json, squad-chat/config.json, and the launcher's modules that
start and stop a world (launcher_core.py, launcher_world.py).

The kit is the first of these that holds launcher_core.py:
  1. --kit <folder> on the command line
  2. the XIFO_KIT environment variable
  3. the folder above this one (the kit's release carries the monitor in <kit>/world-monitor/)
  4. this folder itself (the monitor's files copied straight into a kit, as before it was split out)
  5. a kit folder beside this one (both checked out side by side)
  6. C:\\FFXISOLO (the kit's usual place on Windows)
When none does, KIT is None: the pages that need only the game server still work once a config.json is found, and
the Start / Stop buttons say that no kit was found.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_DIR = os.path.join(HERE, "world_monitor")
DEFAULT_KITS = (r"C:\FFXISOLO",)


def is_kit(folder):
    return bool(folder) and os.path.isfile(os.path.join(folder, "launcher_core.py"))


def kit_from_argv(argv):
    """The folder after --kit (or --kit=folder) in argv, else None."""
    argv = list(argv or [])
    for i, arg in enumerate(argv):
        if arg == "--kit" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--kit="):
            return arg.split("=", 1)[1]
    return None


def find_kit(argv=None, env=None, here=HERE, defaults=DEFAULT_KITS):
    """The kit folder (see the module's notes for the order), or None. An explicit --kit or XIFO_KIT is taken as
    given even when it holds no launcher_core.py (a test's own folder, or a kit that only has config.json)."""
    env = os.environ if env is None else env
    given = kit_from_argv(sys.argv if argv is None else argv) or env.get("XIFO_KIT")
    if given:
        return os.path.abspath(given)
    parent = os.path.dirname(here)
    try:
        beside = sorted(os.path.join(parent, n) for n in os.listdir(parent))
    except OSError:
        beside = []
    for folder in [parent, here] + [b for b in beside if os.path.normcase(b) != os.path.normcase(here)] + list(defaults):
        if is_kit(folder):
            return os.path.abspath(folder)
    return None


KIT = find_kit()


def kit_dir():
    """The kit folder, or this folder when no kit was found (so config.json and logs/ still have a place)."""
    return KIT or HERE


def kit_file(*parts):
    return os.path.join(kit_dir(), *parts)


STORES = {"maps": ("logs", "world_monitor_maps"), "items": ("logs", "world_monitor_items"),
          "photos.json": ("logs", "world_monitor_photos.json"), "nm_checklist.json": ("nm_checklist.json",),
          "atlas": ("logs", "atlas"), "lan.json": ("logs", "world_monitor_lan.json")}


def store(name):
    """Where a shared module keeps a file or folder of its own, by name."""
    return kit_file(*STORES[name])


def server_dir():
    """The game server folder: XIFO_SERVER, else the kit's config.json server_dir, else None (tests and tools)."""
    if os.environ.get("XIFO_SERVER"):
        return os.environ["XIFO_SERVER"]
    try:
        import json
        with open(kit_file("config.json"), "r", encoding="utf-8-sig") as f:
            return json.load(f).get("server_dir") or None
    except (OSError, ValueError):
        return None


def set_kit(folder):
    """Points the monitor at another kit (main()'s --kit; tests)."""
    global KIT
    KIT = os.path.abspath(folder) if folder else None
    use_kit_modules()


def modules_kit():
    """The kit whose launcher modules the Server tab uses: KIT, or, when KIT holds only a config.json (--kit pointed at
    a folder of settings), the first real kit in the usual places."""
    if is_kit(KIT):
        return KIT
    return find_kit(argv=[], env={})


def use_kit_modules():
    """Lets `import launcher_core` / `import launcher_world` find the kit's own modules (the Server tab's buttons).
    The packaged launcher's --run mode puts the kit on sys.path itself."""
    folder = modules_kit()
    if folder and folder not in sys.path:
        sys.path.append(folder)


use_kit_modules()
