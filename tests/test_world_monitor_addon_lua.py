"""The server add-on's Lua tests (tests/lua/test_*.lua: nm_status.lua, nm_events.lua) in LuaJIT through lupa, as the map
server runs them. Each test is given the game server folder (for modules/module_utils.lua) and server-addon/.

    python tests/test_world_monitor_addon_lua.py [<game server folder>]

Needs `pip install lupa` and a game server folder (argv[1] or XIFO_SERVER); skipped without either.
"""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
ADDON = os.path.join(ROOT, "server-addon")
sys.path.insert(0, ROOT)
from world_monitor_paths import server_dir  # noqa: E402


def run_one(path, server):
    """Child mode: runs one Lua test; its return value is how many checks failed."""
    try:
        from lupa.luajit21 import LuaRuntime
    except ImportError:
        from lupa import LuaRuntime
    rt = LuaRuntime(unpack_returned_tuples=True)
    args = [path, server, ADDON]
    rt.globals().arg = rt.table_from({i: v.replace("\\", "/") for i, v in enumerate(args)})
    with open(path, encoding="utf-8") as f:
        failed = rt.execute(f.read())
    return int(failed or 0) if isinstance(failed, (int, float)) else 0


def main(argv):
    if len(argv) == 4 and argv[1] == "--lua":
        return 1 if run_one(argv[2], argv[3]) else 0
    try:
        import lupa  # noqa: F401
    except ImportError:
        print("lupa is not installed (pip install lupa): skipped\n\n0 passed, 0 failed")
        return 0
    server = (argv[1] if len(argv) > 1 else server_dir()) or ""
    if not os.path.isfile(os.path.join(server, "modules", "module_utils.lua")):
        print("no game server folder at %s (modules/module_utils.lua): skipped\n\n0 passed, 0 failed" % server)
        return 0
    passed = failed = 0
    for path in sorted(glob.glob(os.path.join(HERE, "lua", "test_*.lua"))):
        res = subprocess.run([sys.executable, os.path.abspath(__file__), "--lua", path, os.path.abspath(server)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        name = os.path.basename(path)
        if res.returncode == 0:
            passed += 1
            print("PASS  %s  %s" % (name, (res.stdout.strip().splitlines() or [""])[-1]))
        else:
            failed += 1
            print("FAIL: %s\n%s" % (name, "\n".join((res.stdout + res.stderr).strip().splitlines()[-15:])))
    print("\n%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
