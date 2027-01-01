"""World monitor 2.3.0: the server add-on's writers in LuaJIT (lupa), against stand-in bots, areas and players.
world_status.lua: what each bot is doing as the game shows it (basic) and by the plans a server publishes
(xi.bots.plans: full, with linkshells and crowds), the real players, the file it writes and how often, that it stands
aside for an older server's own bots_status.lua or a server without bots, and that the World monitor reads its file
(world_monitor.read_live / merge). party_feed.lua: the squad's lines through squadChatLog. Also the server's Lua style
check on every add-on file, when a game server folder is found.

    python tests/test_world_monitor_addon_feeds.py [<game server folder>]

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
import world_monitor_paths as wmp  # noqa: E402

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


ADDON = os.path.join(ROOT, "server-addon", "world_status.lua")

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
    t.getPos = function(self) return { x = self.x, y = self.y or 0.4, z = self.z } end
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

you = entity({ id = 100, name = 'Kenny', lvl = 30, job = 7, sub = 13, slvl = 15, anim = 44, zoneId = 102, x = 10, y = -19.6, z = 20 })
zones = {}
local walker = entity({ id = 16000005, name = 'Walker', lvl = 9, job = 1, zoneId = 102, x = 1, z = 2 })
zones[102] = zone(102, 'La_Theine_Plateau', 0, { you, walker })
zones[102].getFloorId = function(self, pos) return pos.y < -20 and 3 or 0 end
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
check(module is not None and module["name"] == "world_monitor_world_status", "loads as the module world_monitor_world_status")
check(lua.eval("overrides['xi.server.onTimeServerTick'] ~= nil"), "hooks the server's tick")

tmp = tempfile.mkdtemp(prefix="xifo-wm-basic-")
out = os.path.join(tmp, "world_status.json")
lua.globals().xi.worldStatus.file = out
lua.globals().xi.worldStatus.lastZone = 300

print("== one write")
check(lua.eval("xi.worldStatus.tick(1000)") is True, "writes at the first tick")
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
check(d["players"] == [{"name": "Kenny", "lvl": 30, "job": "PLD", "zone": 102, "area": "La Theine Plateau", "x": 10, "y": -20, "z": 20, "m": 3,
                       "sub": "NIN", "slvl": 15, "fight": False, "anim": 44}],
      "the real players, not the bots, with their height for the floor, support job and animation (%s)" % d["players"])

print("== how often")
check(lua.eval("xi.worldStatus.tick(1003)") is False, "not again within 5 s")
check(lua.eval("xi.worldStatus.tick(1005)") is True, "again after 5 s")
check(lua.eval("overrides['xi.server.onTimeServerTick']()") == "super", "the tick override returns the stock tick's result")

print("== it stands aside")
lua.execute("package.loaded['modules/custom/lua/bots_status'] = {}")
lua.execute("xi.worldStatus.reset()")
os.remove(out)
check(lua.eval("xi.worldStatus.tick(2000)") is False and not os.path.exists(out), "the server's own bots_status.lua is loaded: nothing")
lua.execute("package.loaded['modules/custom/lua/bots_status'] = nil; saved = BotList; BotList = nil")
check(lua.eval("xi.worldStatus.tick(2000)") is False and not os.path.exists(out), "no bot players on this server: nothing")
lua.execute("BotList = saved; xi.animation = nil")
check(lua.eval("xi.worldStatus.tick(2000)") is True, "without xi.animation it still writes")
with open(out, "r", encoding="utf-8") as f:
    d2 = json.load(f)
check({b["name"]: b["doing"] for b in d2["bots"]}["Rester"] == "in town", "  resting is then not told apart")
lua.execute("bots[16000002].getPos = function() error('gone') end")
lua.execute("xi.worldStatus.reset()")
check(lua.eval("xi.worldStatus.tick(3000)") is True, "a bot that fails to read")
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

print("== full: the server publishes its plans (xi.bots.plans), linkshells and crowds")
lua.execute("""
xi.animation = { NONE = 0, HEALING = 33 }
bots[16000002].getPos = function(self) return { x = self.x, y = 0.4, z = self.z } end
xi.bots.plans = {
    state = { [16000002] = { task = { kind = 'fish' } }, [16000003] = { quest = {} }, [16000006] = { bf = {} },
              [16000008] = { hunt = { leaderOf = true } }, [16000005] = {} },
    describe = function(st) return st.task and 'fishing (2 caught)' or nil end,
    realLeader = function(bot) return bot.id == 16000001 and you or nil end,
    linkshellOf = function(bot) return bot.id == 16000002 and 'Tarutaru Tea' or nil end,
}
xi.crowds = { status = function() return { ['235'] = { crowd = 12 }, ['102'] = { field = { { lvl = 15, jobs = 'WAR/WHM' } } } } end }
xi.worldStatus.reset()
""")
check(lua.eval("xi.worldStatus.tick(4000)") is True, "writes")
with open(out, "r", encoding="utf-8") as f:
    d4 = json.load(f)
full = {b["name"]: b for b in d4["bots"]}
check(d4["basic"] is False, "not basic")
check((full["Solo"]["kind"], full["Solo"]["doing"], full["Solo"].get("ls")) == ("fish", "fishing (2 caught)", "Tarutaru Tea"),
      "a plan in the bot's own words, its linkshell from the plans (%s)" % full["Solo"])
check((full["Ally"]["kind"], full["Ally"]["doing"]) == ("your party", "in a party with Kenny"), "your party, from the plans")
check(full["Rester"]["kind"] == "quest" and full["Shopper"]["kind"] == "battlefield", "a quest, a battlefield")
check((full["Lead"]["kind"], full["Lead"]["doing"]) == ("party hunt", "hunting in a bot party"), "leading a bot party hunt")
check((full["Walker"]["kind"], full["Walker"]["doing"]) == ("hunt", "out in the field"), "no plan right now: seen from the game")
check("mob" not in full["Solo"] and "work" not in full["Solo"] and "says" not in d4, "no monster and no bot_watch.lua: left out")
check("ls" not in full["Ally"], "no linkshell: none written (the plans' answer wins over xi.bots.lsName)")
check(d4["crowds"] == {"235": {"crowd": 12}, "102": {"field": [{"lvl": 15, "jobs": "WAR/WHM"}]}}, "crowds and field parties")

print("== the monster a bot fights, and what bot_watch.lua adds (2.135.0)")
lua.execute("""
xi.objType = { PC = 1, MOB = 4 }
local hare = { getObjType = function() return 4 end, getID = function() return 17187000 end, getName = function() return 'Forest_Hare' end,
               getMainLvl = function() return 9 end, getHPP = function() return 61 end }
bots[16000001].getTarget = function() return hare end
bots[16000002].getTarget = function() return you end
xi.botWatch = { work = function(id) return id == 16000002 and { caught = 2, skill = 7 } or nil end,
                says = function() return { { n = 1, t = 4990, id = 16000002, ch = 1, text = 'LFG' } } end,
                kills = function() return { { id = 17187000, t = 4995 } } end }
xi.worldStatus.reset()
""")
check(lua.eval("xi.worldStatus.tick(5000)") is True, "writes")
with open(out, "r", encoding="utf-8") as f:
    d5 = json.load(f)
more = {b["name"]: b for b in d5["bots"]}
check(more["Ally"]["mob"] == {"id": 17187000, "name": "Forest_Hare", "lvl": 9, "hpp": 61}, "its monster: name, level, HP (%s)" % more["Ally"])
check("mob" not in more["Solo"] and "mob" not in more["Lead"], "not a player it targets, nor one that does not fight")
check(more["Solo"]["work"] == {"caught": 2, "skill": 7} and d5["says"][0]["text"] == "LFG" and d5["kills"] == [{"id": 17187000, "t": 4995}],
      "what it catches, what bots say, what they beat")

print("== party_feed.lua")
feed = os.path.join(tmp, "squad_chat_feed.log")
lua.execute("xi.msg = { channel = { PARTY = 4, LINKSHELL = 5 } }; squadChatLog = function() end")
with open(os.path.join(ROOT, "server-addon", "party_feed.lua"), "r", encoding="utf-8") as f:
    lua.execute(f.read())
lua.globals().xi.partyFeed.file = feed
lua.execute("squadChatLog('ai', 'Ayame', 'Ready\\twhen you are\\nKenny', 5)")
lua.execute("squadChatLog('you', 'Kenny', 'pull')")
lua.execute("squadChatLog('line', 'Ayame', '')")
lua.execute("__SQUAD_TEST = true; squadChatLog('line', 'Ayame', 'from a test'); __SQUAD_TEST = nil")
with open(feed, "r", encoding="utf-8") as f:
    lines = f.read().splitlines()
check(lines == ["1000\tai\t5\tAyame\tReady when you are Kenny", "1000\tyou\t4\tKenny\tpull"],
      "one line each: time, kind, channel (party by default), name, text without tabs or new lines (%s)" % lines)
rows = wm.parse_feed(chr(10).join(lines))
check([r["kind"] for r in rows] == ["ai", "you"] and rows[0]["name"] == "Ayame", "the World monitor reads them (%s)" % rows)
lua.globals().xi.partyFeed.maxSize = 10
lua.execute("squadChatLog('line', 'Ayame', 'past the size')")
check(os.path.exists(feed + ".1") and open(feed, encoding="utf-8").read().count("past the size") == 1, "past its size: the old file becomes .1")

print("== the server's Lua style check")
server = (sys.argv[1] if len(sys.argv) > 1 else wmp.server_dir()) or ""
style = os.path.join(server, "tools", "ci", "sanity_checks", "lua_stylecheck.py")
if os.path.isfile(style):
    for name in sorted(os.listdir(os.path.join(ROOT, "server-addon"))):
        if name.endswith(".lua"):
            res = subprocess.run([sys.executable, style, os.path.join(ROOT, "server-addon", name)], capture_output=True, text=True, cwd=server)
            check(res.returncode == 0 and "####" not in res.stdout, "%s: clean%s" % (name, "" if "####" not in res.stdout else "\n" + res.stdout))
else:
    print("  (no game server folder: skipped)")

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
