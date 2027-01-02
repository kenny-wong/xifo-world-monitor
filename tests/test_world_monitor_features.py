"""World monitor 2.3.0: the live feeds come from the server add-on. Which feeds a server writes and from where
(world_monitor_features.py), installing, updating, moving and removing the add-on (world_monitor_addon.py, also
tools/install_server_addon.py), the page's sentence when a feed is off (monitor-state.js featureMissing, Node), how the
monitor finds the kit (world_monitor_paths.py) and Stop / Restart with an older kit.

    python tests/test_world_monitor_features.py [<game server folder>]

Needs nothing else. With a game server's git checkout (argv[1] or XIFO_SERVER) it also checks that server (in a copy
of its modules folder), and, when that checkout has an upstream remote, a real plain XIFO server: upstream/dev's
modules folder taken out with git archive.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor_addon as addon  # noqa: E402
import world_monitor_features as feats  # noqa: E402
import world_monitor_paths as wmp  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def on(server):
    return {k: (v["on"], v["via"], v["basic"]) for k, v in feats.server_features(server).items()}


INIT = "custom/lua/squad.lua\ncustom/lua/bots.lua\ncustom/late\n"
ADDON_FILES = sorted(n for n in os.listdir(addon.ADDON_SRC) if n.endswith(".lua"))

tmp = tempfile.mkdtemp(prefix="xifo-wm-features-")
try:
    print("== a plain XIFO server: no live feeds")
    base = os.path.join(tmp, "base")
    write(os.path.join(base, "modules", "init.txt"), INIT)
    write(os.path.join(base, "modules", "custom", "lua", "squad.lua"), "-- the squad, no hook\n")
    write(os.path.join(base, "modules", "custom", "lua", "bots.lua"), "-- bots, plans kept to itself\n")
    write(os.path.join(base, "modules", "custom", "late", "fast_travel.lua"), "-- something else\n")
    f = feats.server_features(base)
    check(set(f) == {"world_status", "party_feed", "nm_status", "nm_events", "player_trail", "kill_log", "bot_work"}, "the seven feeds (%s)" % sorted(f))
    check(not any(v["on"] for v in f.values()), "all off (%s)" % on(base))
    check(f["nm_status"]["why"].startswith("This server does not write live NM state") and "add-on" in f["nm_status"]["why"],
          "why: the add-on is not installed (%s)" % f["nm_status"]["why"])
    check(feats.missing_text(f["party_feed"]) == f["party_feed"]["why"], "missing_text is the why")

    print("== install on the plain server")
    code, message, changed = addon.ensure(base)
    dest = os.path.join(base, "modules", "custom", "late", "world_monitor")
    check(code == 0 and sorted(os.listdir(dest)) == ADDON_FILES, "every add-on file in custom/late/world_monitor (%s)" % message)
    check(read(os.path.join(base, "modules", "init.txt")) == INIT, "init.txt untouched (custom/late loads the folder)")
    check("Restart the game server" in message, "says to restart the server")
    f = feats.server_features(base)
    check(f["nm_status"]["on"] and f["nm_events"]["on"] and f["nm_status"]["via"] == "addon" and not f["nm_status"]["twice"],
          "NM feeds on, from the add-on, once")
    check(f["world_status"]["on"] and f["world_status"]["basic"], "live bots on, basic (bots.lua publishes no plans)")
    check(not f["party_feed"]["on"] and "too old" in f["party_feed"]["why"],
          "party feed off: nothing to listen to (%s)" % f["party_feed"]["why"])
    code, message, changed = addon.ensure(base)
    check(code == 0 and changed == [] and "up to date" in message, "again: up to date, nothing written (%s)" % changed)
    write(os.path.join(dest, "nm_status.lua"), "-- an older copy\n")
    write(os.path.join(dest, "old_feed.lua"), "-- from an older add-on\n")
    code, message, changed = addon.ensure(base)
    check(changed == ["nm_status.lua", "-old_feed.lua"], "an older add-on: the changed file copied, the dropped one removed (%s)" % changed)
    lines = addon.status_lines(base)
    check(any(ln.startswith("world_status") and "the add-on, basic" in ln for ln in lines)
          and any(ln.startswith("party_feed") and "off:" in ln for ln in lines), "--status (%s)" % lines)
    code, message = addon.remove(base)
    check(code == 0 and not os.path.exists(dest) and read(os.path.join(base, "modules", "init.txt")) == INIT, "removed")
    check(addon.ensure(os.path.join(tmp, "nowhere"))[0] == 2, "not a server folder: 2")

    print("== a server that shares its bots' plans and squad lines: every feed from the add-on, full")
    hooks = os.path.join(tmp, "hooks")
    write(os.path.join(hooks, "modules", "init.txt"), INIT)
    write(os.path.join(hooks, "modules", "custom", "lua", "squad.lua"),
          "squadChatLog = squadChatLog or function()\nend\nsquadChatLog('line', name, text)\n")
    write(os.path.join(hooks, "modules", "custom", "lua", "bots.lua"), "xi.bots.plans = { state = state }\n")
    check(not any(v["on"] for v in feats.server_features(hooks).values()), "before the add-on: nothing")
    addon.ensure(hooks)
    f = feats.server_features(hooks)
    check(all(v["on"] and v["via"] == "addon" and not v["twice"] for v in f.values()), "after: all four, from the add-on (%s)" % on(hooks))
    check(not f["world_status"]["basic"], "live bots full (bots.lua publishes its plans)")

    print("== a server that shares only each bot's state and speaks through squadPartyEcho: full too (2.138.0)")
    state = os.path.join(tmp, "state")
    write(os.path.join(state, "modules", "init.txt"), INIT)
    write(os.path.join(state, "modules", "custom", "lua", "squad.lua"), "function squadPartyEcho(player, text, channel, name)\nend\n")
    write(os.path.join(state, "modules", "custom", "lua", "bots.lua"), "xi.bots.state = function(id)\n    return state[id]\nend\n")
    os.makedirs(os.path.join(state, "log"))
    addon.ensure(state)
    f = feats.server_features(state)
    check(all(v["on"] and v["via"] == "addon" and not v["basic"] for v in f.values()), "every feed, not basic (%s)" % on(state))
    rows = [ln.split(" ") for ln in read(os.path.join(state, "log", "nm_cooldowns.txt")).splitlines()]
    check(len(rows) > 200 and all(len(r) == 2 and int(r[0]) > 16777216 and int(r[1]) > 0 for r in rows),
          "the lottery NMs' cooldowns for nm_status.lua (%d)" % len(rows))
    check(addon.write_cooldowns(state) is False and addon.write_cooldowns(base) is False, "  not again, nor without a log folder")

    print("== a server with its own modules for the feeds: the add-on stands aside")
    old = os.path.join(tmp, "old")
    write(os.path.join(old, "modules", "init.txt"), INIT)
    write(os.path.join(old, "modules", "custom", "lua", "squad.lua"), "local path = 'log/squad_chat_feed.log'\n")
    write(os.path.join(old, "modules", "custom", "lua", "bots.lua"), "pcall(require, 'modules/custom/lua/bots_status')\n")
    write(os.path.join(old, "modules", "custom", "lua", "bots_status.lua"), "-- its own\n")
    for name in ("nm_status.lua", "nm_events.lua"):
        write(os.path.join(old, "modules", "custom", "late", name), "-- its own\n")
    write(os.path.join(old, "modules", "custom", "disabled", "nm_status.lua"), "-- not loaded\n")
    check(all(v["on"] and v["via"] == "server" and not v["twice"] for k, v in feats.server_features(old).items()
              if k not in ("player_trail", "kill_log", "bot_work")), "all four from its own modules (%s)" % on(old))
    # (2.31.0) such a server has no travel log of its own: the add-on brings just that one (2.70.0: and the kill log)
    code, message, changed = addon.ensure(old)
    dest = os.path.join(old, "modules", "custom", "late", "world_monitor")
    check(sorted(os.listdir(dest)) == ["bot_watch.lua", "kill_log.lua", "player_trail.lua"] and "Left out" in message,
          "only the travel and kill logs and the bots' work are installed, the rest is the server's own (%s)" % message)

    print("== moved from its 2.0.0-2.2.0 place (modules/world_monitor + a line in init.txt)")
    moved = os.path.join(tmp, "moved")
    write(os.path.join(moved, "modules", "init.txt"), INIT + "\n" + addon.INIT_NOTE + "\nworld_monitor\n")
    write(os.path.join(moved, "modules", "world_monitor", "nm_status.lua"), "-- old place\n")
    check(feats.server_features(moved)["nm_status"]["via"] == "addon", "the old place counts as the add-on")
    code, message, changed = addon.ensure(moved)
    check(not os.path.exists(os.path.join(moved, "modules", "world_monitor")) and "moved from modules/world_monitor" in changed
          and read(os.path.join(moved, "modules", "init.txt")) == INIT, "the old folder and its init.txt line gone")
    check(sorted(os.listdir(os.path.join(moved, "modules", "custom", "late", "world_monitor"))) == ADDON_FILES, "the new place filled")

    print("== a server without custom/late in init.txt: its own folder and an init.txt line")
    lone = os.path.join(tmp, "lone")
    write(os.path.join(lone, "modules", "init.txt"), "custom/lua/bots.lua\n")
    addon.ensure(lone)
    check(os.path.isdir(os.path.join(lone, "modules", "world_monitor"))
          and read(os.path.join(lone, "modules", "init.txt")).splitlines()[-1] == "world_monitor", "modules/world_monitor + world_monitor")
    check(feats.server_features(lone)["nm_status"]["on"], "  and it counts")
    addon.remove(lone)
    check(read(os.path.join(lone, "modules", "init.txt")) == "custom/lua/bots.lua\n", "removed again: init.txt as it was")

    print("== a git checkout of the server: the folder in .git/info/exclude")
    os.makedirs(os.path.join(hooks, ".git", "info"))
    write(os.path.join(hooks, ".git", "info", "exclude"), "# git's own\n")
    code, message, changed = addon.ensure(hooks)
    check(".git/info/exclude" in changed and addon.EXCLUDE_LINE in read(os.path.join(hooks, ".git", "info", "exclude")).splitlines(),
          "listed (%s)" % changed)
    code, message, changed = addon.ensure(hooks)
    check(changed == [] and read(os.path.join(hooks, ".git", "info", "exclude")).count(addon.EXCLUDE_LINE) == 1, "only once")

    print("== tools/install_server_addon.py")
    res = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "install_server_addon.py"), base, "--status"],
                         capture_output=True, text=True)
    check(res.returncode == 0 and "nm_status" in res.stdout and "off:" in res.stdout, "--status runs (%s)" % res.stdout[:80])

    print("== the page's sentence (monitor-state.js featureMissing, Node)")
    page = "file:///" + os.path.join(ROOT, "world_monitor", "monitor-state.js").replace(os.sep, "/").lstrip("/")
    off = feats.server_features(base)["party_feed"]
    script = ("import(%s).then((m) => console.log(JSON.stringify([m.featureMissing(%s), m.featureMissing(%s), "
              "m.featureMissing(null)])))" % (json.dumps(page), json.dumps(off), json.dumps({"on": True})))
    try:
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        got = json.loads(res.stdout.strip() or "null")
        check(got and got[0] == feats.missing_text(off), "off: the program's sentence (%s)" % (got and got[0]))
        check(got and got[1] == "" and got[2] == "", "on, or not said: nothing")
    except FileNotFoundError:
        print("  (no Node: skipped)")

    print("== world_monitor_paths: where the kit is")
    kit = os.path.join(tmp, "kit")
    write(os.path.join(kit, "launcher_core.py"), "")
    packed = os.path.join(kit, "world-monitor")
    os.makedirs(packed)
    check(wmp.find_kit(["x", "--kit", base], env={}, here=packed, defaults=()) == os.path.abspath(base), "--kit first")
    check(wmp.find_kit(["x", "--kit=" + base], env={}, here=packed, defaults=()) == os.path.abspath(base), "--kit=folder")
    check(wmp.find_kit([], env={"XIFO_KIT": old}, here=packed, defaults=()) == os.path.abspath(old), "then XIFO_KIT")
    check(wmp.find_kit([], env={}, here=packed, defaults=()) == os.path.abspath(kit), "packaged: the folder above")
    check(wmp.find_kit([], env={}, here=kit, defaults=()) == os.path.abspath(kit), "copied into a kit: its own folder")
    side = os.path.join(tmp, "side")
    write(os.path.join(side, "the-kit", "launcher_core.py"), "")
    os.makedirs(os.path.join(side, "another-folder"))
    os.makedirs(os.path.join(side, "xifo-world-monitor"))
    check(wmp.find_kit([], env={}, here=os.path.join(side, "xifo-world-monitor"), defaults=())
          == os.path.abspath(os.path.join(side, "the-kit")), "side by side: the kit folder beside it, whatever its name")
    check(wmp.find_kit([], env={}, here=os.path.join(tmp, "alone", "lonely"), defaults=(kit,)) == os.path.abspath(kit),
          "else the usual places")
    check(wmp.find_kit([], env={}, here=os.path.join(tmp, "alone", "lonely"), defaults=()) is None, "none: None")

    print("== Stop / Restart with a kit whose launcher_world.py takes no stop requests")
    if wmp.modules_kit():
        import types
        import world_monitor_control as ctl
        real = sys.modules.get("launcher_world")
        newer = types.ModuleType("launcher_world")                              # a kit with the stop request
        newer.STOP_REQUEST = ctl.STOP_REQUEST
        sys.modules["launcher_world"] = newer
        try:
            check(ctl.world_takes_stop_requests() is True, "a launcher_world.py with the stop request takes them")
            sys.modules["launcher_world"] = types.ModuleType("launcher_world")  # an older or official kit's
            check(ctl.world_takes_stop_requests() is False, "an older kit's does not")
        finally:
            if real is None:
                sys.modules.pop("launcher_world", None)
            else:
                sys.modules["launcher_world"] = real
        check("stop the world where it runs" in ctl.NO_STOP_REQUEST, "  and the page says how to stop it instead")
    else:
        print("  (no kit found: skipped)")

    server = (sys.argv[1] if len(sys.argv) > 1 else wmp.server_dir()) or ""
    if os.path.isfile(os.path.join(server, "modules", "init.txt")):
        print("== the real game server given (a copy of its modules folder)")
        real_copy = os.path.join(tmp, "real")
        shutil.copytree(os.path.join(server, "modules"), os.path.join(real_copy, "modules"),
                        ignore=shutil.ignore_patterns("world_monitor", "tests", "*.cpp", "*.sql"))
        f = feats.server_features(real_copy)
        check(not any(v["via"] == "server" for v in f.values()), "no feed from its own modules any more (%s)" % on(real_copy))
        code, message, changed = addon.ensure(real_copy)
        f = feats.server_features(real_copy)
        check(code == 0 and all(v["on"] and v["via"] == "addon" and not v["twice"] for v in f.values()),
              "with the add-on: all four, once each (%s)" % on(real_copy))
        check(not f["world_status"]["basic"], "live bots full: its bots.lua publishes the plans")

        upstream = subprocess.run(["git", "-C", server, "rev-parse", "--verify", "-q", "upstream/dev"],
                                  capture_output=True, text=True)
        if upstream.returncode == 0:
            print("== a real plain XIFO server (upstream/dev's modules)")
            plain = os.path.join(tmp, "plain")
            os.makedirs(plain)
            tar = subprocess.run(["git", "-C", server, "archive", "upstream/dev", "modules"], capture_output=True)
            with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
                t.extractall(plain, filter="data")
            check(not any(v["on"] for v in feats.server_features(plain).values()), "no live feeds (%s)" % on(plain))
            check(addon.ensure(plain)[0] == 0, "the add-on installs")
            f = feats.server_features(plain)
            check(f["nm_status"]["on"] and f["nm_events"]["on"] and not f["nm_status"]["twice"], "NM feeds on, once each")
            check(f["world_status"]["on"] and not f["world_status"]["basic"], "live bots full")
            check(f["party_feed"]["on"], "the party chat feed")
        else:
            print("  (no upstream remote: the plain server check skipped)")
    else:
        print("  (no game server at %s: skipped)" % server)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
