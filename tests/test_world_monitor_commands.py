"""World monitor, Commands page (world_monitor_commands.py, world_monitor/commands-view.js, /api/commands).

Reads a small stand-in server folder: stock commands, module commands (loaded by init.txt, a disabled one, one under
two names, one loaded through require), the !help lines and the notes file. The page's DOM-free helpers are checked
through Node when it is installed. With a server folder given, the real one is read as well.

    python dev/launcher-tests/test_world_monitor_commands.py [<server folder>]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, KIT)
import world_monitor as wm  # noqa: E402
import world_monitor_commands as wmc  # noqa: E402

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


def write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


server = tempfile.mkdtemp()
write(server, "scripts/commands/zone.lua", """-----------------------------------
-- func: zone
-- desc: Teleports a player to the given zone.
-----------------------------------
---@type TCommand
local commandObj = {}

commandObj.cmdprops =
{
    permission = 1,
    parameters = 'b'
}

local function error(player, msg)
    player:printToPlayer(msg)
    player:printToPlayer('!zone <zone ID or autotranslate phrase>')
end
""")
write(server, "scripts/commands/additem.lua", """-----------------------------------
-- func: additem <itemId> <quantity>
-- desc: Adds an item to the GMs inventory.
-----------------------------------
local commandObj = {}
commandObj.cmdprops = { permission = 1, parameters = 'si' }
commandObj.onTrigger = function(player)
    player:printToPlayer('!additem is not a word you can say here.')
end
""")
write(server, "scripts/commands/crash.lua", """-----------------------------------
-- func: crash
-- desc: force the server process to crash
-----------------------------------
local commandObj = {}
commandObj.cmdprops = { permission = 5, parameters = '' }
""")
write(server, "scripts/commands/build.lua", """-----------------------------------
-- func: build
-- desc: Print the server's current build information
-----------------------------------
local commandObj = {}
commandObj.cmdprops = { permission = 0, parameters = '' }
""")
write(server, "modules/init.txt", """# comment line
custom/lua/gearup.lua   # an end-of-line comment
custom/late
phoenix/lua
""")
write(server, "modules/custom/lua/gearup.lua", """-----------------------------------
-- XI: Forever Offline: !gearup (the best ordinary gear for your job and level)
--   !gearup                    put it on
-----------------------------------
local command = {}
command.cmdprops =
{
    permission = 0,
    parameters = 'ss',
}
xi.module.registerCommand('gearup', command)
""")
write(server, "modules/custom/late/zone_override.lua", """-----------------------------------
-- Our own !zone, with a menu.
-----------------------------------
require('modules/custom/lua/extras')
local cmd = {}
cmd.cmdprops = { permission = 1, parameters = 's' }
xi.module.registerCommand('zone', cmd)
""")
write(server, "modules/custom/lua/extras.lua", """-----------------------------------
-- The living-world switches.
-----------------------------------
local cmd = {}
cmd.cmdprops = { permission = 0, parameters = 'ss' }
pcall(xi.module.registerCommand, 'extras', cmd)
""")
write(server, "modules/custom/disabled/nmcheck.lua", """local c = {}
c.cmdprops = { permission = 0, parameters = '' }
xi.module.registerCommand('nmcheck', c)
""")
write(server, "modules/phoenix/lua/commands/th.lua", """-----------------------------------
-- func: TH
-- desc: Shows the target mob's current Treasure Hunter level.
-----------------------------------
---@type TCommand
local commandObj = {}
commandObj.cmdprops = { permission = 0, parameters = '' }
xi.module.registerCommand('TH', commandObj)
xi.module.registerCommand('th', commandObj)
""")
write(server, "modules/phoenix/lua/commands/tests/test_x.lua", "xi.module.registerCommand('intest', {cmdprops={permission=0}})\n")
write(server, "modules/phoenix/lua/commands/two.lua", """local jail = {}
jail.cmdprops = { permission = 2, parameters = 'sis' }
-- Lets every character of the account out.
local pardon = {}
pardon.cmdprops = { permission = 3, parameters = 's' }
xi.module.registerCommand('jailaccount', jail)
xi.module.registerCommand('pardonaccount', pardon)
""")
write(server, "modules/custom/late/help_command.lua", """local TOPICS =
{
    { 'gear', 'dressing your squad', {
        '!gearup [preview] [weapon type]  the best ordinary gear for your job and level, put on you now',
    } },
    { 'me', 'your character', {
        '!extras  the living-world switches  |  !extras <name> on | off',
    } },
    { 'gm', 'GM commands (GM characters only)', {
        'GM commands start with ! too, e.g. !pos.',
    }, gmOnly = true },
}
""")

notes = {"levels": [{"level": n, "title": "L%d" % n, "who": "", "adds": "", "extra": []} for n in range(6)],
         "groups": {"Games and events": ["crash"]},
         "commands": {"gearup": {"what": "Puts on better gear.", "how": [["!gearup", "do it"]]}}}

print("== the parser")
r = wmc.read_commands(server, notes)
by = {c["name"]: c for c in r["commands"]}
check(r["errors"] == [], "no errors on a good folder")
check(set(by) == {"zone", "additem", "crash", "build", "gearup", "extras", "th", "jailaccount", "pardonaccount"},
      "stock + loaded module commands; not the disabled folder, not tests (got %s)" % sorted(by))
check(by["zone"]["kind"] == "module" and by["zone"]["replaces"] == "scripts/commands/zone.lua",
      "a module command replaces the stock one of the same name, and says so")
check(by["additem"]["level"] == 1 and by["additem"]["params"] == "si" and by["additem"]["param_kinds"] == ["word", "number"],
      "level and parameters from cmdprops")
check(by["additem"]["usage"] == ["!additem <itemId> <quantity>"], "usage from the func line; a message is not a usage line")
check(by["additem"]["summary"] == "Adds an item to the GMs inventory.", "summary from desc:")
check(by["crash"]["level"] == 5 and by["crash"]["group"] == "Games and events", "level 5, and the notes' group wins")
check(by["th"].get("aliases") == ["TH"] and by["th"]["level"] == 0, "one table under two names: one entry, lowercase name")
check(by["extras"]["level"] == 0, "pcall(xi.module.registerCommand, ...) in a file loaded through require")
check(by["jailaccount"]["level"] == 2 and by["pardonaccount"]["level"] == 3, "two commands in one file keep their own levels")
check(by["pardonaccount"]["summary"] == "Lets every character of the account out.", "the comment above its own table")
check(by["gearup"]["note"]["what"] == "Puts on better gear." and by["gearup"]["topic"] == "gear", "notes and !help topic attached")
check(by["extras"]["help"] == ["!extras  the living-world switches", "!extras <name> on | off"], "!help lines split at |")
check([c["level"] for c in r["commands"]] == sorted(c["level"] for c in r["commands"]), "sorted by level")
check(by["build"]["group"] == "Look-ups (read only)", "a read-only command is grouped as a look-up")
check(wmc.looks_like_usage("!gearup is not for hardcore characters.") is None, "a sentence is not usage")
check(wmc.looks_like_usage("!tmgive <card id> [count]: GM testing") == "!tmgive <card id> [count]", "a ': meaning' tail is cut")
check(wmc.looks_like_usage("!bots list - who exists") == "!bots list", "a ' - meaning' tail is cut")
r2 = wmc.read_commands(os.path.join(server, "missing"), notes)
check(r2["commands"] == [] and r2["errors"], "a wrong server folder: nothing, and an error that says so")

print("== the notes file")
real_notes = wmc.load_notes()
check([lv["level"] for lv in real_notes.get("levels", [])] == [0, 1, 2, 3, 4, 5], "the notes explain all six GM levels")
check(all(isinstance(v.get("what"), str) and v["what"] for v in real_notes["commands"].values()), "every note says what it does")
bad = [k for k, v in real_notes["commands"].items() for h in v.get("how", []) if not (isinstance(h, list) and len(h) == 2)]
check(not bad, "every 'how' line is [usage, meaning] (%s)" % bad)
text = json.dumps(real_notes, ensure_ascii=False)
check(all(ord(ch) < 128 for ch in text), "the notes are plain ASCII")

print("== /api/commands")


class FakeDb:
    def players(self):
        return [{"id": 1, "name": "Naruto", "gm": 0}]


mon = wm.Monitor({"server_dir": server}, perf_csv=os.path.join(server, "perf.csv"))
mon.db = FakeDb()
httpd = ThreadingHTTPServer(("127.0.0.1", 0), wm.make_handler(mon))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % httpd.server_address[1]
with urllib.request.urlopen(base + "/api/commands", timeout=10) as res:
    api = json.loads(res.read())
check(api["players"] == [{"id": 1, "name": "Naruto", "gm": 0}] and api["db_error"] is None, "your characters and GM levels")
check(len(api["commands"]) == 9 and api["version"] == wm.VERSION, "the commands and the monitor's version")
check(len(api["levels"]) == 6 and api["set_level"] and api["group_order"], "levels, how to set one, group order")
for page in ("/commands.html", "/commands.js", "/commands-view.js"):
    with urllib.request.urlopen(base + page, timeout=5) as res:
        check(res.status == 200, "the page file %s is served" % page)
with urllib.request.urlopen(base + "/", timeout=5) as res:
    check(b'href="commands.html"' in res.read(), "the World page links to the Commands page")


class DeadDb:
    def players(self):
        raise RuntimeError("no database")


mon.db = DeadDb()
with urllib.request.urlopen(base + "/api/commands", timeout=10) as res:
    api = json.loads(res.read())
check(api["players"] == [] and "no database" in api["db_error"] and len(api["commands"]) == 9,
      "no database: the commands still come, with a note")
httpd.shutdown()

print("== commands-view.js (Node)")
node = shutil.which("node")
if not node:
    print("  (Node is not installed: skipped)")
else:
    view = os.path.join(KIT, "world_monitor", "commands-view.js").replace("\\", "/")
    script = """
import { filterCommands, groupCommands, howLines, levelCounts } from 'file:///%s';
const cmds = [
  { name: 'gearup', level: 0, group: 'Items and gil', summary: 'gear', note: { what: 'Puts on better gear', how: [['!gearup', 'do it']] } },
  { name: 'zone', level: 1, group: 'Travel and position', summary: 'Teleports a player', usage: ['!zone <id>'] },
  { name: 'th', aliases: ['TH'], level: 0, group: 'Monsters and battle', summary: 'Treasure Hunter', help: ['!th  target a monster'] },
  { name: 'crash', level: 5, group: 'Server and debug', summary: 'crash' },
];
const out = {
  q: filterCommands(cmds, { q: '!tele' }).map((c) => c.name),
  alias: filterCommands(cmds, { q: 'TH' }).map((c) => c.name),
  level: filterCommands(cmds, { level: 0 }).map((c) => c.name),
  mine: filterCommands(cmds, { mine: true, gm: 1 }).map((c) => c.name),
  groups: groupCommands(cmds, ['Travel and position', 'Items and gil']).map(([g]) => g),
  how: [howLines(cmds[0]), howLines(cmds[1]), howLines(cmds[2])],
  counts: levelCounts(cmds),
};
console.log(JSON.stringify(out));
""" % view
    run = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    if run.returncode != 0:
        check(False, "node ran the checks: " + run.stderr.strip()[:300])
    else:
        o = json.loads(run.stdout)
        check(o["q"] == ["zone"], "search ignores a leading ! and matches the description")
        check(o["alias"] == ["th"], "search finds a command by its other name")
        check(o["level"] == ["gearup", "th"], "a level card lists only that level")
        check(o["mine"] == ["gearup", "zone", "th"], "only what a GM 1 character can use")
        check(o["groups"] == ["Travel and position", "Items and gil", "Monsters and battle", "Server and debug"],
              "groups in the given order, the rest by name")
        check(o["how"][0] == [["!gearup", "do it"]] and o["how"][1] == [["!zone <id>", ""]]
              and o["how"][2] == [["!th", "target a monster"]], "how-to lines: notes, usage, then help split at two spaces")
        check(o["counts"] == {"at": [2, 1, 0, 0, 0, 1], "upTo": [2, 3, 3, 3, 3, 4]}, "counts per level and usable in all")

if len(sys.argv) > 1:
    print("== the real server folder")
    real = wmc.read_commands(sys.argv[1])
    names = {c["name"] for c in real["commands"]}
    check(not real["errors"], "no errors: %s" % real["errors"][:3])
    check({"zone", "additem", "reset", "help", "squad", "gearup"} <= names, "the usual commands are there")
    check(all(0 <= c["level"] <= 5 for c in real["commands"]), "every level is 0-5")
    missing = sorted(set(wmc.load_notes()["commands"]) - names)
    check(not missing, "every note belongs to a command that exists (%s)" % missing)
    print("  %d commands" % len(real["commands"]))

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
