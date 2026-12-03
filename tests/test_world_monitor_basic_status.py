"""World monitor 2.2.0: the server add-on's basic live status (server-addon/bots_status_basic.lua) in LuaJIT (lupa),
against stand-in bots, areas and players: what each bot is doing, the real players, the file it writes and how
often, that it stands aside for a server's own bots_status.lua or a server without bots, and that the World monitor
reads its file (world_monitor.read_live / merge). Also the server's Lua style check on it, when xifo-server is found.

    python tests/test_world_monitor_basic_status.py [<xifo-server folder>]

Needs `pip install lupa` (LuaJIT 2.1, as the map server).
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
import world_monitor as wm  # noqa: E402

try:
    from lupa import luajit21 as lupa_lua
except ImportError:
    try:
        import lupa as lupa_lua
    except ImportError:
        print("lupa is not installed (pip install lupa): skipped")
        sys.exit(0)

passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


ADDON = os.path.join(ROOT, "server-addon", "bots_status_basic.lua")

STANDS_IN = r"""
xi = { animation = { NONE = 0, HEALING = 33 }, server = {}, bots = {} }
package.preload['modules/module_utils'] = function() end
overrides = {}
Module = { new = function(_, name) return { name = name, addOverride = function(self, path, fn) overrides[path] = fn end } end }
super = function() return 'super' end
GetSystemTime = function() return 1000 end
if not bit then bit = { band = function(a, b) return (a % (2 * b)) >= b and b or 0 end } end

local function zone(id, name, mask, players)
    return { getID = function() return id end, getName = function() return name end,
             getTypeMask = function() return mask end, getPlayers = function() return players end }
end

function entity(t)
    t.getID = function(self) return self.id end
    t.getName = function(self) return self.name end
    t.getMainLvl = function(self) return self.lvl end
    t.getMainJob = function(self) return self.job end
    t.getSubJob = function(self) return self.sub or 0 end
    t.getSubLvl = function(self) return self.slvl or 0 end
    t.getZoneID = function(self) return self.zoneId end
    t.getZone = function(self) return zones[self.zoneId] end
    t.getPos = function(self) return { x = self.x, y = 0.4, z = self.z } end
    t.getHPP = function(self) return self.hpp or 100 end
    t.getMPP = function(self) return self.mpp or 100 end
    t.isEngaged = function(self) return self.engaged or false end
    t.isDead = function(self) return self.dead or false end
    t.getAnimation = function(self) return self.anim or 0 end
    t.getPartyLeader = function(self) return self.leader end
    t.getPartySize = function(self) return self.partySize or 1 end
    t.getGil = function(self) return self.gil or 0 end
    t.getRace = function(self) return 1 end
    t.getNation = function(self) return 1 end
    t.getRank = function(self) return 3 end
    return t
end

you = entity({ id = 100, name = 'Kenny', lvl = 30, job = 7, zoneId = 102, x = 10, z = 20 })
zones = {}
local walker = entity({ id = 16000005, name = 'Walker', lvl = 9, job = 1, zoneId = 102, x = 1, z = 2 })
zones[102] = zone(102, 'La_Theine_Plateau', 0, { you, walker })
zones[235] = zone(235, 'Bastok_Markets', 1, {})

bots = {
    [16000001] = entity({ id = 16000001, name = 'Ally', lvl = 28, job = 3, sub = 5, slvl = 14, zoneId = 102, x = -100.6, z = 50.2,
                          leader = you, partySize = 3, engaged = true, hpp = 80, mpp = 55, gil = 1234 }),
    [16000002] = entity({ id = 16000002, name = 'Solo', lvl = 12, job = 1, zoneId = 102, x = 5, z = 6, engaged = true }),
    [16000003] = entity({ id = 16000003, name = 'Rester', lvl = 40, job = 4, zoneId = 235, x = 0, z = 0, anim = 33 }),
    [16000004] = entity({ id = 16000004, name = 'Fallen "One"', lvl = 20, job = 2, zoneId = 102, x = 0, z = 0, dead = true }),
    [16000005] = walker,
    [16000006] = entity({ id = 16000006, name = 'Shopper', lvl = 50, job = 6, zoneId = 235, x = 3, z = 4 }),
    [16000007] = entity({ id = 16000007, name = 'Away', lvl = 1, job = 1, zoneId = 235, x = 0, z = 0 }),
}
local partyLead = entity({ id = 16000008, name = 'Lead', lvl = 22, job = 1, zoneId = 102, x = 7, z = 7, partySize = 3 })
bots[16000008] = partyLead
bots[16000009] = entity({ id = 16000009, name = 'Member', lvl = 21, job = 3, zoneId = 102, x = 8, z = 8, leader = partyLead, partySize = 3 })

BotList = function()
    local t = {}
    for id in pairs(bots) do t[id] = { online = id ~= 16000007, name = bots[id].name, zone = bots[id].zoneId } end
    t[16000099] = { online = true, name = 'Ghost', zone = 1 }      -- online in the list, no entity (zoning)
    return t
end
GetPlayerByID = function(id) return bots[id] end
GetZone = function(id) return zones[id] end
xi.bots.lsName = function(bot) return bot.id == 16000001 and 'Crystal_Guard' or nil end
"""

lua = lupa_lua.LuaRuntime(unpack_returned_tuples=True)
print("== in LuaJIT: %s" % lua.eval("jit and jit.version or _VERSION"))
lua.execute(STANDS_IN)
with open(ADDON, "r", encoding="utf-8") as f:
    module = lua.execute(f.read())
check(module is not None and module["name"] == "bots_status_basic", "loads as the module bots_status_basic")
check(lua.eval("overrides['xi.server.onTimeServerTick'] ~= nil"), "hooks the server's tick")

tmp = tempfile.mkdtemp(prefix="xifo-wm-basic-")
out = os.path.join(tmp, "world_status.json")
lua.globals().xi.botsStatusBasic.file = out
lua.globals().xi.botsStatusBasic.lastZone = 300

print("== one write")
check(lua.eval("xi.botsStatusBasic.tick(1000)") is True, "writes at the first tick")
with open(out, "r", encoding="utf-8") as f:
    d = json.load(f)
check(not os.path.exists(out + ".tmp"), "no .tmp left behind")
check(d["time"] == 1000 and d["every"] == 5 and d["basic"] is True and d["crowds"] == [], "time, every 5 s, basic, no crowds")
by = {b["name"]: b for b in d["bots"]}
check(sorted(by) == ["Ally", 'Fallen "One"', "Lead", "Member", "Rester", "Shopper", "Solo", "Walker"],
      "the online bots with an entity, not the offline one or one zoning (%s)" % sorted(by))
check([b["id"] for b in d["bots"]] == sorted(b["id"] for b in d["bots"]), "in id order")

a = by["Ally"]
check((a["kind"], a["doing"], a["leader"]) == ("your party", "in a party with Kenny", "Kenny"), "in your party (%s)" % a)
check((a["lvl"], a["job"], a["sub"], a["slvl"], a["zone"], a["area"]) == (28, "WHM", "RDM", 14, 102, "La Theine Plateau"),
      "level, jobs, area with spaces")
check((a["x"], a["y"], a["z"], a["hpp"], a["mpp"], a["gil"], a["ls"], a["fight"]) == (-101, 0, 50, 80, 55, 1234, "Crystal_Guard", True),
      "position rounded, HP/MP, gil, linkshell, fighting")
check(a["race"] == "Hume" and a["nation"] == "Bastok" and a["rank"] == 3, "race, nation, rank")
check((by["Solo"]["kind"], by["Solo"]["doing"]) == ("hunt", "fighting"), "fighting alone in the field")
check((by["Rester"]["kind"], by["Rester"]["doing"]) == ("town", "resting in town"), "resting in a town (%s)" % by["Rester"])
check((by['Fallen "One"']["kind"], by['Fallen "One"']["doing"]) == ("hunt", "knocked out"), "knocked out in the field")
check((by["Walker"]["kind"], by["Walker"]["doing"]) == ("hunt", "out in the field"), "alone in the field")
check((by["Shopper"]["kind"], by["Shopper"]["doing"]) == ("town", "in town"), "in town")
check((by["Lead"]["kind"], by["Lead"]["doing"]) == ("party hunt", "out in the field with a bot party") and "leader" not in by["Lead"],
      "leading a bot party: no leader of its own")
check((by["Member"]["kind"], by["Member"]["leader"]) == ("party hunt", "Lead"), "in a bot party")
check(all(b["kind"] in ("your party", "hunt", "party hunt", "town") for b in d["bots"]),
      "only kinds the page knows")
check(d["players"] == [{"name": "Kenny", "lvl": 30, "job": "PLD", "zone": 102, "area": "La Theine Plateau", "x": 10, "z": 20}],
      "the real players, not the bots (%s)" % d["players"])

print("== how often")
check(lua.eval("xi.botsStatusBasic.tick(1003)") is False, "not again within 5 s")
check(lua.eval("xi.botsStatusBasic.tick(1005)") is True, "again after 5 s")
check(lua.eval("overrides['xi.server.onTimeServerTick']()") == "super", "the tick override returns the stock tick's result")

print("== it stands aside")
lua.execute("package.loaded['modules/custom/lua/bots_status'] = {}")
lua.execute("xi.botsStatusBasic.reset()")
os.remove(out)
check(lua.eval("xi.botsStatusBasic.tick(2000)") is False and not os.path.exists(out), "the server's own bots_status.lua is loaded: nothing")
lua.execute("package.loaded['modules/custom/lua/bots_status'] = nil; saved = BotList; BotList = nil")
check(lua.eval("xi.botsStatusBasic.tick(2000)") is False and not os.path.exists(out), "no bot players on this server: nothing")
lua.execute("BotList = saved; xi.animation = nil")
check(lua.eval("xi.botsStatusBasic.tick(2000)") is True, "without xi.animation it still writes")
with open(out, "r", encoding="utf-8") as f:
    d2 = json.load(f)
check({b["name"]: b["doing"] for b in d2["bots"]}["Rester"] == "in town", "  resting is then not told apart")
lua.execute("bots[16000002].getPos = function() error('gone') end")
lua.execute("xi.botsStatusBasic.reset()")
check(lua.eval("xi.botsStatusBasic.tick(3000)") is True, "a bot that fails to read")
with open(out, "r", encoding="utf-8") as f:
    d3 = json.load(f)
check("Solo" not in {b["name"] for b in d3["bots"]} and len(d3["bots"]) == 7, "  is left out, the others written")

print("== the World monitor reads it")
live = wm.read_live(out, now=3002)
check(live["ok"] and live["basic"] and not live["stale"], "read_live: ok, basic, fresh")
roster = [{"id": 16000001, "name": "Ally", "lvl": 27, "session": True}, {"id": 16000007, "name": "Away", "lvl": 1}]
rows = {r["name"]: r for r in wm.merge(roster, live, set(), True)}
check(rows["Ally"]["online"] and rows["Ally"]["kind"] == "your party" and rows["Ally"]["x"] == -101 and rows["Ally"]["lvl"] == 28,
      "merge: the live row over the database's")
check(not rows["Away"]["online"], "merge: an offline bot stays offline")
totals, zones = wm.summarize(list(rows.values()), live, {})
check(totals.get("online", 0) >= 6, "summarize counts them online (%s)" % totals.get("online"))

print("== the server's Lua style check")
server = os.environ.get("XIFO_SERVER") or (sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "..", "xifo-server"))
style = os.path.join(server, "tools", "ci", "sanity_checks", "lua_stylecheck.py")
if os.path.isfile(style):
    res = subprocess.run([sys.executable, style, ADDON], capture_output=True, text=True, cwd=server)
    check(res.returncode == 0 and "####" not in res.stdout, "lua_stylecheck.py: clean%s" % ("" if "####" not in res.stdout else "\n" + res.stdout))
else:
    print("  (no xifo-server: skipped)")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
