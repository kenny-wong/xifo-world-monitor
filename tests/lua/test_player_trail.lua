-- Stand-in test for the World monitor server add-on's player_trail.lua (server-addon/): the travel log for the World
-- monitor's World map. Checks: a real player's first look writes a move line with level and job, standing still writes
-- nothing until a minute has passed, a move of 4 yalms (or a height change) writes a line without level and job, a
-- new area or a level change brings them back, bots are left out, a player gone for 30 s gets "out" (and zoning for
-- a few seconds does not), nothing is written mid zone change, a knockout says where and by which monster, the tick
-- only looks once a second, text is escaped, the file is renamed .1 past 16 MB, and both overrides call the original. No
-- server; files go to a temp folder.
--   luajit test_player_trail.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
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
    local e = { id = id, name = opts.name or 'Thing', objType = opts.objType or 1, pos = opts.pos or { x = 0, y = 0, z = 0 },
        lvl = opts.lvl or 37, job = opts.job or 1, zone = opts.zone or 100, noto = opts.noto or {} }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getObjType() return self.objType end
    function e:getPos() return self.pos end
    function e:getMainLvl() return self.lvl end
    function e:getMainJob() return self.job end
    function e:getZoneID() return self.zone end
    function e:getStatus() return self.status or 0 end
    function e:getNotorietyList() return self.noto end
    return e
end

local me  = newEntity(10, { name = 'Kenny', pos = { x = -300.4, y = 2.2, z = 150.6 } })
local bot = newEntity(77, { name = 'Botty' })
local meshFloor = 0 -- what the area's collision mesh says (0: nothing)
local askedAt = nil
local inZone = { [100] = { me, bot } }

function GetZone(id)
    if id > 120 then
        return nil
    end

    return {
        getPlayers = function()
            return inZone[id] or {}
        end,
        getFloorId = function(self, pos)
            askedAt = pos
            return meshFloor
        end,
    }
end

xi = { objType = { PC = 0x01, NPC = 0x02, MOB = 0x04, PET = 0x08, TRUST = 0x20 }, status = { NORMAL = 0, DISAPPEAR = 2 },
    server = { onTimeServerTick = function() end }, player = { onPlayerDeath = function() end } }

local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

dofile(string.format('%s/player_trail.lua', addon))

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
xi.playerTrail.file = string.format('%s/test_player_trail.jsonl', dir)
xi.playerTrail.lastZone = 130
os.remove(xi.playerTrail.file)
os.remove(string.format('%s.1', xi.playerTrail.file))

local function lines()
    local out = {}
    local f = io.open(xi.playerTrail.file, 'r')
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

ok(xi.playerTrail.tick(now) == 1, 'the first look writes one line (the bot is left out)')
ok(last() == string.format('{"t":%d,"e":"m","n":"Kenny","zone":100,"x":-300,"y":2,"z":151,"l":37,"j":"WAR"}', now),
    string.format('a first line: area, rounded position, level and job (%s)', last()))
ok(xi.playerTrail.tick(now) == false, 'no second look within the same second')

now = now + 5
ok(xi.playerTrail.tick(now) == 0, 'standing still writes nothing')
now = now + 5
me.pos = { x = -297, y = 2.2, z = 150.6 }
ok(xi.playerTrail.tick(now) == 0, 'a step under 4 yalms writes nothing')
now = now + 5
me.pos = { x = -295, y = 2.2, z = 153 }
ok(xi.playerTrail.tick(now) == 1, 'a move of 4 yalms or more writes a line')
ok(last() == string.format('{"t":%d,"e":"m","n":"Kenny","zone":100,"x":-295,"y":2,"z":153}', now),
    string.format('a move line has no level or job when they did not change (%s)', last()))
now = now + 5
me.pos = { x = -295, y = 7.5, z = 153 }
ok(xi.playerTrail.tick(now) == 1, 'climbing 4 yalms writes a line')

now = now + 59
ok(xi.playerTrail.tick(now) == 0, 'still for 59 s: nothing')
now = now + 5
ok(xi.playerTrail.tick(now) == 1, 'still for a minute: a line so the monitor knows you are there')

now = now + 5
me.lvl = 38
ok(xi.playerTrail.tick(now) == 1 and last():find('"l":38,"j":"WAR"}', 1, true) ~= nil,
    string.format('a level up brings level and job back (%s)', last()))

-- zoning: still listed in the old area but already at the next area's spot (status DISAPPEAR): no line
me.status = xi.status.DISAPPEAR
me.pos = { x = 900, y = 2.2, z = -900 }
now = now + 5
ok(xi.playerTrail.tick(now) == 0, 'mid zone change: nothing written (the position is the next area\'s)')
me.status = nil
me.pos = { x = -295, y = 7.5, z = 153 }

-- zoning: gone for a few seconds, then in another area
inZone[100] = { bot }
now = now + 5
ok(xi.playerTrail.tick(now) == 0, 'zoning for a few seconds is no "out"')
inZone[101] = { me }
now = now + 5
ok(xi.playerTrail.tick(now) == 1 and last():find('"zone":101,', 1, true) ~= nil and last():find('"l":38', 1, true) ~= nil,
    string.format('a new area writes a line with level and job (%s)', last()))

-- logged out
inZone[101] = {}
now = now + 5
xi.playerTrail.tick(now)
now = now + 30
ok(xi.playerTrail.tick(now) == 1 and last() == string.format('{"t":%d,"e":"out","n":"Kenny"}', now),
    string.format('30 s in no area: out (%s)', last()))
now = now + 5
ok(xi.playerTrail.tick(now) == 0, 'out is written once')

-- knockouts
local lizzy = newEntity(1, { name = 'Leaping_Lizzy', objType = 4 })
local tarut = newEntity(11, { name = 'Taru', objType = 0x20 })
me.noto = { tarut, lizzy }
me.zone = 101
ok(xi.playerTrail.ko(me) == true, 'a knockout is logged')
ok(last() == string.format('{"t":%d,"e":"ko","n":"Kenny","zone":101,"x":-295,"y":8,"z":153,"l":38,"j":"WAR","by":"Leaping_Lizzy"}', now),
    string.format('a knockout: where, level, job, by the first monster on the hate list (%s)', last()))
ok(xi.playerTrail.ko(bot) == false, 'a bot knocked out is not logged')
me.noto = {}
xi.playerTrail.ko(me)
ok(last():find('"by":""}', 1, true) ~= nil, 'no monster about: by is empty')

local odd = newEntity(12, { name = 'Odd"Name\\x', pos = { x = 1, y = 1, z = 1 } })
inZone[100] = { odd }
now = now + 5
xi.playerTrail.tick(now)
ok(last():find('"n":"Odd\\u0022Name\\u005cx"', 1, true) ~= nil, string.format('text is escaped (%s)', last()))

-- the size limit
local big = io.open(xi.playerTrail.file, 'a')
big:write(string.rep('x', 16 * 1024 * 1024 + 10))
big:close()
xi.playerTrail.ko(me)
ok(#lines() == 1 and io.open(string.format('%s.1', xi.playerTrail.file), 'r') ~= nil,
    'past 16 MB the file is renamed .1 and a new one started')

-- overrides
local superCalled = false
local tickOverride = overrides['xi.server.onTimeServerTick']
setfenv(tickOverride, setmetatable({ super = function()
    superCalled = true
end }, { __index = _G }))
tickOverride()
ok(superCalled, 'the tick override calls the original tick')

local deathSuper = false
local deathOverride = overrides['xi.player.onPlayerDeath']
setfenv(deathOverride, setmetatable({ super = function()
    deathSuper = true
end }, { __index = _G }))
local count = #lines()
deathOverride(me)
ok(deathSuper and #lines() == count + 1, 'the death override calls the original and logs the knockout')

xi.playerTrail.reset()
inZone[100] = { me }
ok(xi.playerTrail.tick(now) == 1, 'after reset the next look starts again')
ok(last():find('"m":', 1, true) == nil, 'no floor in the line while the server cannot say')

meshFloor = 2
now = now + 60
ok(xi.playerTrail.tick(now) == 1 and last():find('"m":2', 1, true) ~= nil,
    string.format('the floor the collision mesh gives (%s)', last()))
ok(askedAt.y == me.pos.y - 1, 'asked from a yalm above the feet')

os.remove(xi.playerTrail.file)
os.remove(string.format('%s.1', xi.playerTrail.file))
print(string.format('%d checks, %d failed', checks, failed))
return failed
