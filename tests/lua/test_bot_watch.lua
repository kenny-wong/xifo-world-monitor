-- Stand-in test for the World monitor server add-on's bot_watch.lua (server-addon/): what the Bots tab's Watch view
-- shows. Checks: what a fishing bot caught (by what came into its bag), the recipe a crafting bot starts and what it
-- makes, the lines the bots say (heard once however often the file is read again), the monsters their parties beat, and
-- that old ones are dropped. No server; files go to a temp folder.
--   luajit test_bot_watch.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
local addon = arg[2] or 'server-addon'

local checks, failed = 0, 0
local function ok(cond, what)
    checks = checks + 1
    if not cond then
        failed = failed + 1
        print(string.format('FAIL: %s', what))
    end
end

local now = 1800000000
function GetSystemTime()
    return now
end

local people = {}
function GetPlayerByID(id)
    return people[id]
end

local function newBot(id, name, zone)
    local e = { id = id, name = name, zone = zone, bag = {} }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getZoneID() return self.zone end
    function e:getItemCount(item) return self.bag[item] or 0 end
    function e:getCharSkillLevel() return 214 end
    people[id] = e
    return e
end

xi = { mob = {}, bots = {} }
local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

package.preload['modules/custom/lua/bots_craft_data'] = function()
    return { fishing = { [236] = { { 4401, 10, 50 }, { 4443, 7, 90 }, { 65535, 0, 5 } }, [240] = { { 4401, 10, 50 } } } }
end

local sent = {}
local chat = function(id, kind, text)
    table.insert(sent, text)
    return text ~= 'refused'
end

super = function() return 'orig' end
dofile(string.format('%s/bot_watch.lua', addon))

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
xi.botWatch.file = string.format('%s/test_bot_work.jsonl', dir)
os.remove(xi.botWatch.file)
os.remove(string.format('%s.1', xi.botWatch.file))

local function lines()
    local out = {}
    local f = io.open(xi.botWatch.file, 'r')
    if f == nil then
        return out
    end

    for line in f:lines() do
        table.insert(out, line)
    end

    f:close()
    return out
end

local function last()
    local all = lines()
    return all[#all] or ''
end

-- without the bots' plans: nothing, and no error
xi.botWatch.look(now)
ok(#lines() == 0 and xi.botWatch.work(16000001) == nil, 'no plans: nothing')

-- fishing
local fisher = newBot(16000001, 'Fin', 236)
local fish   = { kind = 'fish', zone = 236, caught = 0 }
xi.bots.plans = { state = { [16000001] = { task = fish }, [16000009] = { task = { kind = 'fish', zone = 236, caught = 1 } } } }
fisher.bag[4401] = 3
xi.botWatch.look(now)
ok(#lines() == 0 and xi.botWatch.work(16000001).caught == 0 and xi.botWatch.work(16000001).skill == 21,
    'the first look writes nothing')
now = now + 30
fisher.bag[4443], fish.caught = 1, 1
xi.botWatch.look(now)
ok(last() == string.format('{"t":%d,"e":"fish","id":16000001,"n":"Fin","zone":236,"item":4443,"c":1,"skill":21}', now),
    string.format('a catch, by what came into the bag (%s)', last()))
ok(xi.botWatch.work(16000001).item == 4443, 'its last catch')
xi.botWatch.look(now + 2)
ok(#lines() == 1, 'once')
fish.caught = 2
xi.botWatch.look(now + 4)
ok(last():find('"item":65535,"c":2', 1, true) ~= nil, 'nothing new in the bag where gil bites: gil')
fisher.zone, fish = 240, { kind = 'fish', zone = 240, caught = 0 }
xi.bots.plans.state[16000001].task = fish
xi.botWatch.look(now + 6)
ok(xi.botWatch.work(16000001).caught == 0 and xi.botWatch.work(16000001).item == nil, 'a new trip starts again')
fish.caught = 1
xi.botWatch.look(now + 8)
ok(last():find('"zone":240,"item":0,"c":1', 1, true) ~= nil, 'nothing new in the bag and no gil there: not known')

-- crafting
local smith = newBot(16000002, 'Smi"th', 235)
local craft = { kind = 'craft', left = 4, startLvl = 12, craft = 2, recipe = { 2, 14, 4096, { 649, 649, 708 }, 16450, 1, 'Dagger' } }
xi.bots.plans.state = { [16000002] = { task = craft } }
now = now + 60
local began = now
xi.botWatch.look(now)
ok(last() == string.format('{"t":%d,"e":"craft","id":16000002,"n":"Smi\\u0022th","zone":235,"craft":2,"skill":12,"need":14,'
    .. '"item":16450,"q":1,"crystal":4096,"parts":"649,649,708","left":4}', began), string.format('a recipe (%s)', last()))
ok(xi.botWatch.work(16000001) == nil, 'the one that stopped fishing is forgotten')
craft.left, now = 3, now + 20
xi.botWatch.look(now)
ok(last():find('"e":"craft"', 1, true) ~= nil, 'a synthesis that runs: nothing yet')
smith.bag[16450], now = 1, now + 16
xi.botWatch.look(now)
ok(last() == string.format('{"t":%d,"e":"made","id":16000002,"s":%d,"item":16450,"k":1}', now, began),
    string.format('one made (%s)', last()))
local work = xi.botWatch.work(16000002)
ok(work.made == 1 and work.left == 3 and work.plan == 4 and work.item == 16450, 'how far it is')
smith.bag[16450] = 0
xi.botWatch.look(now + 2)
smith.bag[16450] = 2
xi.botWatch.look(now + 4)
ok(last():find('"k":2}', 1, true) ~= nil and xi.botWatch.work(16000002).made == 3, 'sold some, made two more')

-- what they say
ok(xi.botWatch.listen() == false, 'no BotChat yet')
BotChat = chat
ok(overrides['xi.server.onTimeServerTick']() == 'orig' and BotChat ~= chat, 'the tick puts the listener on')
local mine = BotChat
dofile(string.format('%s/bot_watch.lua', addon))
overrides['xi.server.onTimeServerTick']()
ok(BotChat == mine, 'read again: no second listener')
ok(BotChat(16000001, 1, 'LFG anyone?') == true and sent[#sent] == 'LFG anyone?', 'the line still goes out')
BotChat(16000001, 5, 'hi shell')
BotChat(16000001, 0, 'refused')
BotChat(16000002, 4, 'nice one')
local says = xi.botWatch.says(now)
ok(#says == 2 and says[1].text == 'LFG anyone?' and says[1].ch == 1 and says[1].id == 16000001 and says[2].n == says[1].n + 1,
    string.format('a shout and a party line; not the linkshell, nor one that was not said (%d)', #says))
ok(#xi.botWatch.says(now + 31) == 0, 'gone after half a minute')

-- the monsters they beat
local hare = { getID = function() return 17187000 end }
ok(overrides['xi.mob.onMobDeathEx'](hare, fisher, true, false) == 'orig', 'the override returns what the original returns')
local you = newBot(10, 'Kenny', 236)
overrides['xi.mob.onMobDeathEx']({ getID = function() return 17187001 end }, you, true, false)
local kills = xi.botWatch.kills(now)
ok(#kills == 1 and kills[1].id == 17187000 and kills[1].t == now, 'a bot\'s kill, not yours alone')
ok(#xi.botWatch.kills(now + 31) == 0, 'gone after half a minute')

os.remove(xi.botWatch.file)
os.remove(string.format('%s.1', xi.botWatch.file))
print(string.format('%d checks, %d failed', checks, failed))
return failed
