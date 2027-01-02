-- Stand-in test for the World monitor server add-on on a server that shares nothing by itself (2.138.0). Checks: the
-- bots' plans put together from xi.bots.state (what each one does in its own words, whose party it is in), what they
-- catch and make from them, the town crowds and field parties, the squad's lines heard through the functions it speaks
-- with (each still does its work, gives back the same and is listened to once), a server that reports its lines itself
-- is left alone, and a lottery NM's cooldown counted from its death. No server; files go to a temp folder.
--   luajit test_any_server.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
local addon = arg[2] or 'server-addon'

local checks, failed = 0, 0
local function ok(cond, what)
    checks = checks + 1
    if not cond then
        failed = failed + 1
        print(string.format('FAIL: %s', what))
    end
end

local now = os.time()
function GetSystemTime()
    return now
end

local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

super = function() return 'orig' end
bit = bit or require('bit')
xi = { mob = {}, bots = {}, squad = {}, commands = {}, server = {}, msg = { channel = { PARTY = 4, LINKSHELL = 5 } },
    settings = { main = { NM_LOTTERY_COOLDOWN = 0.5 } } }

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
local function temp(name)
    local path = string.format('%s/test_any_%s', dir, name)
    os.remove(path)
    return path
end

local function readAll(path)
    local f = io.open(path, 'r')
    if f == nil then
        return ''
    end

    local text = f:read('*a')
    f:close()
    return text
end

-----------------------------------
-- the bots' plans
-----------------------------------
local people = {}
local function person(id, name, leader, alliance)
    local e = { id = id, name = name, bag = {} }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getPartyLeader() return leader end
    function e:getAlliance() return alliance or {} end
    function e:getZoneID() return 236 end
    function e:getItemCount(item) return self.bag[item] or 0 end
    function e:getCharSkillLevel() return 214 end
    people[id] = e
    return e
end

function GetPlayerByID(id)
    return people[id]
end

local you    = person(100, 'You')
local fisher = person(16000001, 'Fisher')
local friend = person(16000002, 'Friend', you)
local host   = person(16000003, 'Host')
local guest  = person(16000004, 'Guest', host)
local second = person(16000005, 'Second', fisher, { you, fisher })
local state  = {
    [16000001] = { task = { kind = 'fish', zone = 236, caught = 2 } },
    [16000003] = { hunt = { leaderOf = true } },
    [16000006] = { quest = {} },
}
function BotList()
    local out = {}
    for id in pairs(people) do
        out[id] = id > 16000000 and { online = true } or nil
    end

    out[16000006] = { online = false }
    return out
end

package.loaded['modules/custom/lua/bots_craft_data'] = { fishing = { [236] = { { 4401, 10, 50 } } } }
package.loaded['modules/custom/lua/bots_quests'] = { describe = function(st) return st.quest and 'on a quest' or nil end }
package.loaded['modules/custom/lua/bots_craft'] = { describe = function(st) return st.task and 'fishing (2 caught)' or nil end }

dofile(string.format('%s/world_status.lua', addon))
dofile(string.format('%s/bot_watch.lua', addon))
xi.botWatch.file = temp('work.jsonl')

ok(xi.worldStatus.plans() == nil, 'a server that says nothing about its bots: no plans')
xi.bots.state = function(id) return state[id] end
xi.bots.lsName = function(bot) return bot.id == 16000001 and 'Tea' or nil end
local plans = xi.worldStatus.plans()
ok(plans ~= nil and plans.state[16000001] == state[16000001] and plans.state[16000006] == nil, 'the state of each bot that is online')
local kind, words = xi.worldStatus.planned(plans, fisher)
ok(kind == 'fish' and words == 'fishing (2 caught)', 'what it does, in its own words')
ok(plans.linkshellOf(fisher) == 'Tea', 'its linkshell')
ok(plans.realLeader(friend) == you, 'out with you')
ok(plans.realLeader(guest) == nil and plans.realLeader(fisher) == nil, 'in a party a bot leads, or alone: not yours')
xi.alliance = { controllerOf = function(bot) return bot == second and you or nil end }
ok(plans.realLeader(second) == you and plans.realLeader(guest) == nil, 'in the second party of your alliance: yours')

xi.botWatch.look(now)
state[16000001].task.caught = 3
fisher.bag[4401] = 1
xi.botWatch.look(now + 3)
ok(string.find(readAll(xi.botWatch.file), '"e":"fish","id":16000001', 1, true) ~= nil, 'a catch is written down')
ok(xi.botWatch.work(16000001).item == 4401, 'and goes out with its row')

local shared = { state = {} }
xi.bots.plans = shared
ok(xi.worldStatus.plans() == shared, 'plans the server shares are used as they are')

-----------------------------------
-- crowds and field parties
-----------------------------------
ok(next(xi.worldStatus.crowds()) == nil, 'no crowds on this server: none')
local crowds = { [235] = { count = 12 }, [230] = { count = 0 } }
xi.commands.crowd = { onTrigger = function() return crowds end }
package.loaded['modules/custom/lua/crowds_field'] = { parties = { [102] = { list = {
    { lvl = 15, state = 'fight', kills = 3, members = { { job = 'WAR' }, { job = 'WHM', dead = true } } } } } } }
local seen = xi.worldStatus.crowds()
ok(seen['235'].crowd == 12 and seen['230'] == nil, 'the town crowds')
local party = seen['102'].field[1]
ok(party.jobs == 'WAR/WHM' and party.alive == 1 and party.kills == 3 and party.lvl == 15 and party.state == 'fight', 'a field party')
xi.crowds = { status = function() return { ['1'] = { crowd = 1 } } end }
ok(xi.worldStatus.crowds()['1'].crowd == 1, 'crowds the server shares are used as they are')

-----------------------------------
-- the squad's lines
-----------------------------------
local work = {}
local function did(what)
    table.insert(work, what)
end

local chatOn, hush = true, false
local function chatEnabled() return chatOn end
local function chatHasActive() return true end
local function campSay(player, mate, text) did(text) end
local function sayNow(player, name, text) did(text) end
SQUAD_CAMPX = { nameOf = function(mate) return mate.name end, say = campSay }
function squadPartyEcho(player, text, channel, name) did(text) end

local function loadSquad()
    xi.squad.onPartyChat = function(player, text)
        if chatEnabled(player) and chatHasActive(player) then
            did(text)
        end
    end
end

loadSquad()
xi.squad.quiet = function() return hush end
xi.squad.shellToAI = function(player, text) return text ~= 'no' end
xi.squad.pull = function(player) campSay(player, { name = 'Bob' }, 'Pulling >> Hare <<') end
xi.squad.pack = { tick = function(player) sayNow(player, 'Ann', 'nice day') end }
xi.squad.shell =
{
    channel = function() return 27 end,
    say     = function(player, mate, text) return text ~= 'no' end,
    sayReal = function() return false end,
}

local function loadFeed(squadFile)
    dofile(string.format('%s/party_feed.lua', addon))
    xi.partyFeed.file    = temp('feed.log')
    xi.partyFeed.squad   = squadFile
    xi.partyFeed.reports = nil
end

local function talk()
    work = {}
    squadPartyEcho(you, 'ready', 4, 'Ann')
    xi.squad.aiSaidAt = now
    squadPartyEcho(you, 'hello there', 4, 'Ann')
    xi.squad.aiSaidAt = nil
    xi.squad.onPartyChat(you, 'pull')
    xi.squad.pull(you)
    SQUAD_CAMPX.say(you, { name = 'Bob' }, 'waiting')
    xi.squad.pack.tick(you)
    return xi.squad.shellToAI(you, 'evening'), xi.squad.shellToAI(you, 'no'), xi.squad.shell.say(you, { name = 'Cat' }, 'hey'),
        xi.squad.shell.say(you, { name = 'Cat' }, 'no')
end

local function heard()
    return (string.gsub(readAll(xi.partyFeed.file), '%d+\t(%a+)\t(%d+)\t(%a+)\t([^\n]*)\n', '%1 %2 %3: %4|'))
end

local all = 'line 4 Ann: ready|ai 4 Ann: hello there|you 4 You: pull|call 4 Bob: Pulling >> Hare <<|call 4 Bob: waiting|'
    .. 'line 4 Ann: nice day|'
    .. 'you 5 You: evening|line 27 Cat: hey|'

local reporting = temp('squad.lua')
local f = io.open(reporting, 'w')
f:write('squadChatLog(1)\n')
f:close()
loadFeed(reporting)
ok(xi.partyFeed.listen(now) == false, 'a server that reports its lines itself is left alone')
talk()
ok(heard() == '', '  nothing is put on its functions')
os.remove(reporting)

loadFeed(temp('none.lua'))
ok(xi.partyFeed.listen(now) == true, 'any other: the listeners are put on')
local a, b, c, d = talk()
ok(heard() == all, string.format('every line, its kind, channel and name (%s)', heard()))
ok(a == true and b == false and c == true and d == false, 'what the functions give back is unchanged')
ok(table.concat(work, '|') == 'ready|hello there|pull|Pulling >> Hare <<|waiting|nice day', 'and each still does its work')

ok(xi.partyFeed.listen(now + 1) == false, 'not looked at again at once')
xi.partyFeed.listen(now + 60)
loadFeed(temp('none.lua'))
xi.partyFeed.listen(now + 120)
talk()
ok(heard() == all, 'looked at again, and the file loaded again: each line still once')
loadSquad()
loadFeed(temp('none.lua'))
xi.partyFeed.listen(now + 180)
talk()
ok(heard() == all, 'the squad\'s file loaded again: still heard, once')

chatOn, hush = false, true
loadFeed(temp('none.lua'))
talk()
ok(string.find(heard(), 'you 4', 1, true) == nil and string.find(heard(), 'call', 1, true) == nil and string.find(heard(), 'nice', 1, true) == nil,
    'chat off and quiet mates: only what is said')

-----------------------------------
-- a lottery NM's cooldown
-----------------------------------
local nm = { id = 17000001 }
function nm:getID() return self.id end
function nm:getName() return 'Lizzy' end
function nm:isNM() return true end
function nm:isSpawned() return false end
function nm:getRespawnTime() return 0 end
function nm:getLocalVar() return 0 end
function GetMobByID(id) return id == nm.id and nm or nil end
function GetZone(id)
    return id == 100 and { getMobs = function() return { nm } end } or nil
end

dofile(string.format('%s/nm_status.lua', addon))
xi.nmStatus.file    = temp('nm.json')
xi.nmStatus.want    = temp('nm.want')
xi.nmStatus.lengths = temp('nm_cooldowns.txt')
local function cooldown(at)
    f = io.open(xi.nmStatus.want, 'w')
    f:write(string.format('%d\n\n', at))
    f:close()
    xi.nmStatus.reset()
    xi.nmStatus.tick(at)
    return string.match(readAll(xi.nmStatus.file), '%[17000001,0,0,0,0,0,(%d+),0,0%]')
end

ok(xi.nmStatus.died(nm.id, now) == nil and cooldown(now) == '0', 'no list of cooldowns: none')
f = io.open(xi.nmStatus.lengths, 'w')
f:write('17000000 60\n17000001 7200\n')
f:close()
ok(xi.nmStatus.died(nm.id, now) == now + 3600, 'its length times the Lottery cooldown setting')
ok(cooldown(now + 600) == '3000' and cooldown(now + 4000) == '0', 'counted down from its death')
xi.settings.main.NM_LOTTERY_COOLDOWN = -1
ok(xi.nmStatus.died(nm.id, now) == now + 7200, 'a negative setting leaves it as it is')
ok(xi.nmStatus.died(17000009, now) == nil, 'an NM without one: none')
nm.getLotteryCooldown = function() return 5 end
ok(cooldown(now + 600) == '5', 'a map server that can say it is believed')

print(string.format('%d checks, %d failed', checks, failed))
return failed
