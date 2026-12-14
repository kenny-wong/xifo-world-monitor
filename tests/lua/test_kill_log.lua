-- Stand-in test for the World monitor server add-on's kill_log.lua (server-addon/): the monsters you defeat, for the
-- World monitor's My stats tab. Checks: a real player's share of a kill writes one line with the monster's name, id,
-- area and level, NM or not, whether the player held the claim, and the player's level and job; bots, pets and
-- trusts are left out; text is escaped; the file is renamed .1 past 4 MB; the override calls the original and still
-- logs when isNM fails. No server; files go to a temp folder.
--   luajit test_kill_log.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
local server = arg[1] or '.'
local addon  = arg[2] or 'server-addon'
package.path = server .. '/?.lua;' .. package.path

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

local bots = { [77] = true }
function BotIsBot(id)
    return bots[id] == true
end

local function newEntity(id, opts)
    local e = { id = id, name = opts.name or 'Thing', objType = opts.objType or 1, lvl = opts.lvl or 37,
        job = opts.job or 1, zone = opts.zone or 100, nm = opts.nm }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getObjType() return self.objType end
    function e:getMainLvl() return self.lvl end
    function e:getMainJob() return self.job end
    function e:getZoneID() return self.zone end
    function e:isNM()
        if self.nm == 'error' then
            error('not a mob')
        end

        return self.nm == true
    end

    return e
end

xi = { objType = { PC = 0x01, NPC = 0x02, MOB = 0x04, PET = 0x08, TRUST = 0x20 },
    mob = { onMobDeathEx = function() end } }

local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

dofile(string.format('%s/kill_log.lua', addon))

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
xi.killLog.file = string.format('%s/test_kill_log.jsonl', dir)
os.remove(xi.killLog.file)
os.remove(string.format('%s.1', xi.killLog.file))

local function lines()
    local out = {}
    local f = io.open(xi.killLog.file, 'r')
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

local me    = newEntity(10, { name = 'Kenny', lvl = 7, job = 1 })
local bot   = newEntity(77, { name = 'Botty' })
local trust = newEntity(900, { name = 'Ayame', objType = xi.objType.TRUST })
local hare  = newEntity(17187000, { name = 'Forest_Hare', objType = xi.objType.MOB, lvl = 5, zone = 100 })
local nm    = newEntity(17187100, { name = 'Bloodtear_Baldurf', objType = xi.objType.MOB, lvl = 33, zone = 101,
    nm = true })

ok(xi.killLog.kill(hare, me, true) == true, 'your kill is logged')
ok(last() == string.format('{"t":%d,"e":"kill","n":"Kenny","mob":"Forest_Hare","id":17187000,"zone":100,"l":5,'
    .. '"nm":0,"me":1,"pl":7,"j":"WAR"}', now), string.format('a kill line (%s)', last()))
ok(xi.killLog.kill(nm, me, false) == true and last():find('"nm":1,"me":0', 1, true) ~= nil,
    string.format('an NM a party member claimed: nm 1, me 0 (%s)', last()))
ok(xi.killLog.kill(hare, bot, true) == false, 'a bot\'s share is left out')
ok(xi.killLog.kill(hare, trust, true) == false, 'a trust is left out')
ok(xi.killLog.kill(nil, me, true) == false and xi.killLog.kill(hare, nil, true) == false, 'nothing without both')
ok(#lines() == 2, 'two lines so far')

local odd = newEntity(17187001, { name = 'Odd"Mob\\x', objType = xi.objType.MOB, nm = 'error' })
xi.killLog.kill(odd, me, true)
ok(last():find('"mob":"Odd\\u0022Mob\\u005cx"', 1, true) ~= nil, string.format('text is escaped (%s)', last()))
ok(last():find('"nm":0', 1, true) ~= nil, 'isNM failing counts as not an NM')

-- the size limit
local big = io.open(xi.killLog.file, 'a')
big:write(string.rep('x', 4 * 1024 * 1024 + 10))
big:close()
xi.killLog.kill(hare, me, true)
ok(#lines() == 1 and io.open(string.format('%s.1', xi.killLog.file), 'r') ~= nil,
    'past 4 MB the file is renamed .1 and a new one started')

-- the override
local superArgs = nil
local deathOverride = overrides['xi.mob.onMobDeathEx']
ok(deathOverride ~= nil, 'xi.mob.onMobDeathEx is overridden')
setfenv(deathOverride, setmetatable({ super = function(...)
    superArgs = { ... }
    return 'orig'
end }, { __index = _G }))
local count = #lines()
ok(deathOverride(hare, me, true, false) == 'orig', 'the override returns what the original returns')
ok(superArgs ~= nil and superArgs[1] == hare and superArgs[2] == me and superArgs[3] == true,
    'the override passes its arguments to the original')
ok(#lines() == count + 1, 'the override logs the kill')
deathOverride(hare, bot, true, false)
ok(#lines() == count + 1, 'and not a bot\'s')

os.remove(xi.killLog.file)
os.remove(string.format('%s.1', xi.killLog.file))
print(string.format('%d checks, %d failed', checks, failed))
return failed
