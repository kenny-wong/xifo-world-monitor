"""World monitor 2.0.0: a plain XIFO server and the XIFO custom server. Which live feeds a server writes
(world_monitor_features.py), the page's sentence when one is missing (monitor-state.js featureMissing, Node), the
server add-on's installer (tools/install_server_addon.py) and its copies against the custom server
(tools/sync_server_addon.py), and how the monitor finds the kit (world_monitor_paths.py).

    python tests/test_world_monitor_features.py [<XIFO custom server folder>]

Needs nothing else. With the custom server's git checkout (argv[1], XIFO_SERVER or ../xifo-server) it also checks the
real server, and, when that checkout has the upstream remote, a real plain XIFO server: upstream/dev's modules folder
taken out with git archive.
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
sys.path.insert(0, os.path.join(ROOT, "tools"))
import world_monitor_features as feats  # noqa: E402
import world_monitor_paths as wmp  # noqa: E402
import install_server_addon as installer  # noqa: E402
import sync_server_addon as sync  # noqa: E402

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


def quiet(*_):
    pass


tmp = tempfile.mkdtemp(prefix="xifo-wm-features-")
try:
    print("== a plain XIFO server: none of the four live feeds")
    base = os.path.join(tmp, "base")
    init = "custom/lua/squad.lua\ncustom/lua/bots.lua\ncustom/late\n"
    write(os.path.join(base, "modules", "init.txt"), init)
    write(os.path.join(base, "modules", "custom", "lua", "squad.lua"), "-- the squad, without a chat feed\n")
    write(os.path.join(base, "modules", "custom", "lua", "bots.lua"), "-- bots, without a status file\n")
    write(os.path.join(base, "modules", "custom", "late", "fast_travel.lua"), "-- something else\n")
    f = feats.server_features(base)
    check(set(f) == {"world_status", "party_feed", "nm_status", "nm_events"}, "the four feeds (%s)" % sorted(f))
    check(not any(v["on"] for v in f.values()), "all off on a plain server (%s)" % {k: v["on"] for k, v in f.items()})
    check("xifo-server" in f["world_status"]["from"] and "basic version from the World monitor's server add-on" in f["world_status"]["from"],
          "live bot status: the custom server, or a basic version from the add-on")
    check("add-on" not in f["party_feed"]["from"], "party chat feed: only from the custom server")
    check("add-on" in f["nm_status"]["from"] and "add-on" in f["nm_events"]["from"], "NM feeds: the add-on can add them")
    check(feats.missing_text(f["party_feed"]).startswith("This server does not write the squad's party chat feed"),
          "the sentence: %s" % feats.missing_text(f["party_feed"]))

    print("== the XIFO custom server: all four, from its own modules")
    fork = os.path.join(tmp, "fork")
    write(os.path.join(fork, "modules", "init.txt"), init)
    write(os.path.join(fork, "modules", "custom", "lua", "squad.lua"), "local path = 'log/squad_chat_feed.log'\n")
    write(os.path.join(fork, "modules", "custom", "lua", "bots.lua"),
          "local ok, s = pcall(require, 'modules/custom/lua/bots_status')\n")
    write(os.path.join(fork, "modules", "custom", "lua", "bots_status.lua"), "-- status\n")
    for name in ("nm_status.lua", "nm_events.lua"):
        write(os.path.join(fork, "modules", "custom", "late", name), "-- " + name + "\n")
    f = feats.server_features(fork)
    check(all(v["on"] and v["via"] == "server" for v in f.values()), "all on, from the server (%s)" % f)
    check(f["world_status"]["on"], "bots_status.lua found through bots.lua's require")
    write(os.path.join(fork, "modules", "custom", "disabled", "nm_status.lua"), "-- a file init.txt does not load\n")
    check(not feats.server_features(fork)["nm_status"]["twice"], "a file init.txt does not load is not counted")

    print("== tools/install_server_addon.py")
    lines = []
    check(installer.install(fork, out=lines.append) == 1 and "not needed" in lines[-1],
          "the custom server: refused (%s)" % lines[-1:])
    check(not os.path.exists(os.path.join(fork, "modules", "world_monitor")), "  and nothing written there")
    with open(os.path.join(fork, "modules", "init.txt"), encoding="utf-8") as fh:
        check(fh.read() == init, "  its init.txt as it was")

    check(installer.install(base, out=quiet) == 0, "a plain server: installed")
    addon_dir = os.path.join(base, "modules", "world_monitor")
    check(sorted(os.listdir(addon_dir)) == ["bots_status_basic.lua", "nm_events.lua", "nm_status.lua"],
          "the three files copied (%s)" % os.listdir(addon_dir))
    with open(os.path.join(base, "modules", "init.txt"), encoding="utf-8") as fh:
        after = fh.read()
    check(after.splitlines()[-1] == "world_monitor" and after.startswith(init), "init.txt: one line added at the end")
    f = feats.server_features(base)
    check(f["nm_status"]["on"] and f["nm_status"]["via"] == "addon" and f["nm_events"]["via"] == "addon",
          "the NM feeds now on, from the add-on")
    check(f["world_status"]["on"] and f["world_status"]["via"] == "addon" and f["world_status"]["basic"],
          "live bot status on: the add-on's basic one")
    check(not f["party_feed"]["on"], "the party chat feed still off")
    write(os.path.join(addon_dir, "old_feed.lua"), "-- from an older add-on\n")
    check(installer.install(base, out=quiet) == 0, "installed again")
    with open(os.path.join(base, "modules", "init.txt"), encoding="utf-8") as fh:
        check(fh.read() == after, "  init.txt not listed twice")
    check(not os.path.exists(os.path.join(addon_dir, "old_feed.lua")), "  a file the add-on no longer has is removed")
    out = []
    installer.status(base, out=out.append)
    check(any(ln.startswith("nm_status") and "the add-on" in ln for ln in out), "--status: %s" % out)
    check(any(ln.startswith("world_status") and "the add-on, basic" in ln for ln in out), "--status: basic")
    check(installer.remove(base, out=quiet) == 0 and not os.path.exists(addon_dir), "removed: the folder gone")
    with open(os.path.join(base, "modules", "init.txt"), encoding="utf-8") as fh:
        check(fh.read() == init, "  init.txt back as it was")
    check(installer.install(os.path.join(tmp, "nowhere"), out=quiet) == 2, "not a server folder: 2")

    print("== a server with its own NM files but no live bot status: only the basic status")
    half = os.path.join(tmp, "half")
    write(os.path.join(half, "modules", "init.txt"), init)
    write(os.path.join(half, "modules", "custom", "lua", "bots.lua"), "-- bots\n")
    for name in ("nm_status.lua", "nm_events.lua"):
        write(os.path.join(half, "modules", "custom", "late", name), "-- " + name + "\n")
    lines = []
    check(installer.install(half, out=lines.append) == 0, "installed")
    check(os.listdir(os.path.join(half, "modules", "world_monitor")) == ["bots_status_basic.lua"],
          "only bots_status_basic.lua (%s)" % os.listdir(os.path.join(half, "modules", "world_monitor")))
    check(any("Left out" in ln and "nm_status.lua" in ln for ln in lines), "says what it left out (%s)" % lines)
    f = feats.server_features(half)
    check(f["nm_status"]["via"] == "server" and not f["nm_status"]["twice"] and f["world_status"]["basic"],
          "NM feeds the server's own, once; live status basic")

    print("== the server gets its own bots_status.lua later: the basic one is not counted, and is taken out")
    write(os.path.join(half, "modules", "custom", "lua", "bots.lua"), "pcall(require, 'modules/custom/lua/bots_status')\n")
    write(os.path.join(half, "modules", "custom", "lua", "bots_status.lua"), "-- full\n")
    f = feats.server_features(half)
    check(f["world_status"]["via"] == "server" and not f["world_status"]["basic"] and not f["world_status"]["twice"],
          "the full one wins (%s)" % f["world_status"])
    check(installer.install(half, out=quiet) == 1 and not os.path.exists(os.path.join(half, "modules", "world_monitor")),
          "installing again: nothing needed, the add-on folder taken out")
    with open(os.path.join(half, "modules", "init.txt"), encoding="utf-8") as fh:
        check(fh.read() == init, "  and its init.txt line")

    print("== the page's sentence (monitor-state.js featureMissing, Node)")
    page = "file:///" + os.path.join(ROOT, "world_monitor", "monitor-state.js").replace(os.sep, "/").lstrip("/")
    script = ("import(%s).then((m) => console.log(JSON.stringify([m.featureMissing(%s), m.featureMissing(%s), "
              "m.featureMissing(null)])))" % (json.dumps(page), json.dumps(feats.server_features(base)["party_feed"]),
                                              json.dumps({"on": True})))
    try:
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        got = json.loads(res.stdout.strip() or "null")
        check(got and got[0] == feats.missing_text(feats.server_features(base)["party_feed"]),
              "off: the same sentence as the program's (%s)" % (got and got[0]))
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
    check(wmp.find_kit([], env={"XIFO_KIT": fork}, here=packed, defaults=()) == os.path.abspath(fork), "then XIFO_KIT")
    check(wmp.find_kit([], env={}, here=packed, defaults=()) == os.path.abspath(kit), "packaged: the folder above")
    check(wmp.find_kit([], env={}, here=kit, defaults=()) == os.path.abspath(kit), "copied into a kit: its own folder")
    side = os.path.join(tmp, "side")
    write(os.path.join(side, "xifo-kit", "launcher_core.py"), "")
    os.makedirs(os.path.join(side, "xifo-world-monitor"))
    check(wmp.find_kit([], env={}, here=os.path.join(side, "xifo-world-monitor"), defaults=())
          == os.path.abspath(os.path.join(side, "xifo-kit")), "side by side: ../xifo-kit")
    check(wmp.find_kit([], env={}, here=os.path.join(tmp, "lonely"), defaults=(kit,)) == os.path.abspath(kit),
          "else the usual places")
    check(wmp.find_kit([], env={}, here=os.path.join(tmp, "lonely"), defaults=()) is None, "none: None")

    print("== Stop / Restart with a kit whose launcher_world.py takes no stop requests")
    if wmp.modules_kit():
        import types
        import world_monitor_control as ctl
        check(ctl.world_takes_stop_requests() is True, "this kit's launcher_world.py takes them")
        real = sys.modules.get("launcher_world")
        sys.modules["launcher_world"] = types.ModuleType("launcher_world")     # an older or plain kit's
        try:
            check(ctl.world_takes_stop_requests() is False, "an older kit's does not")
        finally:
            if real is None:
                sys.modules.pop("launcher_world", None)
            else:
                sys.modules["launcher_world"] = real
        check("xifo-kit" in ctl.NO_STOP_REQUEST, "  and the page is told where it comes from")
    else:
        print("  (no kit found: skipped)")

    print("== the add-on's copies against the XIFO custom server")
    server = os.environ.get("XIFO_SERVER") or (sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "..", "xifo-server"))
    if os.path.isfile(os.path.join(server, "modules", "custom", "late", "nm_status.lua")):
        diff = sync.differing(server)
        check(diff == [], "server-addon/ is in step with %s (differ: %s; run tools/sync_server_addon.py)" % (server, diff))

        print("== the real XIFO custom server")
        f = feats.server_features(server)
        check(all(v["on"] and v["via"] == "server" and not v["twice"] for v in f.values()),
              "all four feeds, once each (%s)" % {k: (v["on"], v["via"], v["twice"]) for k, v in f.items()})

        upstream = subprocess.run(["git", "-C", server, "rev-parse", "--verify", "-q", "upstream/dev"],
                                  capture_output=True, text=True)
        if upstream.returncode == 0:
            print("== a real plain XIFO server (upstream/dev's modules)")
            plain = os.path.join(tmp, "plain")
            os.makedirs(plain)
            tar = subprocess.run(["git", "-C", server, "archive", "upstream/dev", "modules"], capture_output=True)
            with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
                t.extractall(plain, filter="data")
            f = feats.server_features(plain)
            check(not any(v["on"] for v in f.values()), "no live feeds (%s)" % {k: v["on"] for k, v in f.items()})
            check(installer.install(plain, out=quiet) == 0, "the add-on installs")
            f = feats.server_features(plain)
            check(f["nm_status"]["on"] and f["nm_events"]["on"] and not f["nm_status"]["twice"],
                  "then the NM feeds are on, once each")
            check(f["world_status"]["on"] and f["world_status"]["basic"], "and the basic live bot status")
        else:
            print("  (no upstream remote: the plain server check skipped)")
    else:
        print("  (no XIFO custom server at %s: skipped)" % server)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
