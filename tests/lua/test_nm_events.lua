-- Stand-in test for the World monitor server add-on's nm_events.lua (server-addon/): the NM event log for the World monitor's NMs tab.
-- Checks: listeners go on every NM once, a spawn has the level and rounded position, a death says who killed it (you,
-- a bot, your squad, a pet with its master, a monster), the despawn after a death is not logged twice, a despawn
-- without a death is, a night-only NM gone by day says dawn (and not at night), a placeholder's roll is logged as pop / miss / cooldown / up, text is escaped, and the file is
-- renamed to .1 past its size limit. No server; the files go to a temporary folder.
--   luajit test_nm_events.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
-- The server folder gives modules/module_utils.lua; the add-on folder the file under test.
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
local bots = { [77] = true }

function GetSystemTime()
    return now
end

local vanaHour = 22
function VanadielHour()
    return vanaHour
end

function BotIsBot(id)
    return bots[id] == true
end

local mobs = {}
local function newEntity(id, opts)
    local e = { id = id, name = opts.name or 'Thing', objType = opts.objType or 4, master = opts.master,
        listeners = {}, spawned = opts.spawned or false, vars = opts.vars or {}, zone = opts.zone or 100 }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getObjType() return self.objType end
    function e:getMaster() return self.master end
    function e:getZoneID() return self.zone end
    function e:getZoneName() return 'Gustaberg' end
    function e:getMainLvl() return 12 end
    function e:getPos() return { x = -300.4, y = 0, z = 150.6 } end
    function e:isSpawned() return self.spawned end
    function e:getLocalVar(k) return self.vars[k] or 0 end
    function e:addListener(event, ident, fn)
        self.listeners[event] = self.listeners[event] or {}
        self.listeners[event][ident] = fn
    end

    return e
end

local lizzy = newEntity(1, { name = 'Leaping_Lizzy' })
local argus = newEntity(2, { name = 'Argus', zone = 200 })
local amsel = newEntity(3, { name = 'Asphyxiated_Amsel', zone = 196 })
local ph    = newEntity(50, { name = 'Rock_Lizard' })
local other = newEntity(51, { name = 'Rock_Lizard' })
local ph2   = newEntity(52, { name = 'Rock_Lizard' })
mobs[3] = amsel
mobs[1], mobs[2], mobs[50], mobs[51], mobs[52] = lizzy, argus, ph, other, ph2

function GetMobByID(id)
    return mobs[id]
end

xi = { objType = { PC = 0x01, NPC = 0x02, MOB = 0x04, PET = 0x08, TRUST = 0x20 },
    server = { onTimeServerTick = function() end }, mob = {} }
xi.nmStatus = { ids = function() return { 1, 2, 3, 99 } end } -- (99: no such mob)
-- (the NM scripts' placeholder lists: 50 is Lizzy's placeholder, 52 one of a list of NMs; 51 is no placeholder)
xi.zones = { Gustaberg = { mobs = { Leaping_Lizzy = { phList = { [50] = 1, [52] = { 2, 1 } } } } } }

local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

dofile(string.format('%s/nm_events.lua', addon))

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
xi.nmEvents.file = string.format('%s/test_nm_events.jsonl', dir)
os.remove(xi.nmEvents.file)
os.remove(string.format('%s.1', xi.nmEvents.file))

local function lines()
    local out = {}
    local f = io.open(xi.nmEvents.file, 'r')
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

ok(xi.nmEvents.attach() == true, 'the listeners go on')
ok(xi.nmEvents.attach() == false, 'only once')
ok(lizzy.listeners.SPAWN and lizzy.listeners.DEATH and lizzy.listeners.DESPAWN and argus.listeners.DEATH,
    'every NM gets spawn, death and despawn listeners')
ok(ph.listeners.SPAWN == nil, 'a placeholder gets none')

lizzy.listeners.SPAWN.NM_EVENTS_SPAWN(lizzy)
ok(last() == string.format('{"t":%d,"e":"spawn","id":1,"zone":100,"name":"Leaping_Lizzy","lvl":12,"x":-300,"z":151}', now),
    string.format('a spawn: level and rounded position (%s)', last()))

local you = newEntity(10, { name = 'Kenny', objType = 1 })
lizzy.listeners.DEATH.NM_EVENTS_DEATH(lizzy, you)
ok(last():find('"e":"death","id":1,"zone":100,"name":"Leaping_Lizzy","by":"Kenny","who":"you"', 1, true) ~= nil,
    string.format('killed by you (%s)', last()))

local count = #lines()
now = now + 30
lizzy.listeners.DESPAWN.NM_EVENTS_DESPAWN(lizzy)
ok(#lines() == count, 'the despawn after a death is not logged')

now = now + 600
argus.listeners.DESPAWN.NM_EVENTS_DESPAWN(argus)
ok(last():find('"e":"despawn","id":2,"zone":200,"name":"Argus"', 1, true) ~= nil, 'a despawn without a death')
count = #lines()
argus.listeners.DESPAWN.NM_EVENTS_DESPAWN(argus)
ok(#lines() == count, 'a second despawn at once is not logged again')
ok(last():find('"why"', 1, true) == nil, 'an NM not on the night-only list gives no reason')

amsel.listeners.DESPAWN.NM_EVENTS_DESPAWN(amsel)
ok(last():find('"name":"Asphyxiated_Amsel"}', 1, true) ~= nil, 'a night-only NM gone at night: no dawn')
now = now + 10
vanaHour = 6
amsel.listeners.DESPAWN.NM_EVENTS_DESPAWN(amsel)
ok(last():find('"name":"Asphyxiated_Amsel","why":"dawn"', 1, true) ~= nil, 'a night-only NM gone by day: left at dawn')
vanaHour = 22

argus.listeners.DEATH.NM_EVENTS_DEATH(argus, newEntity(77, { name = 'Botty', objType = 1 }))
ok(last():find('"by":"Botty","who":"bot"', 1, true) ~= nil, 'killed by a bot')
argus.listeners.DEATH.NM_EVENTS_DEATH(argus, newEntity(11, { name = 'Shantotto', objType = 0x20, master = you }))
ok(last():find('"by":"Shantotto","who":"squad"', 1, true) ~= nil, 'killed by a squad member')
argus.listeners.DEATH.NM_EVENTS_DEATH(argus, newEntity(12, { name = 'Carbuncle', objType = 0x08, master = you }))
ok(last():find('"by":"Kenny (Carbuncle)","who":"pet"', 1, true) ~= nil, 'killed by a pet: its master named')
argus.listeners.DEATH.NM_EVENTS_DEATH(argus, newEntity(13, { name = 'Goblin "Pathfinder"', objType = 0x04 }))
ok(last():find('"by":"Goblin \\u0022Pathfinder\\u0022","who":"mob"', 1, true) ~= nil,
    string.format('killed by a monster, quotes escaped (%s)', last()))
argus.listeners.DEATH.NM_EVENTS_DEATH(argus, nil)
ok(last():find('"by":"","who":""', 1, true) ~= nil, 'no killer known')

-- placeholders
local rollResult = false
local phOverride = overrides['xi.mob.phOnDespawn']
setfenv(phOverride, setmetatable({ super = function()
    return rollResult
end }, { __index = _G }))

rollResult = true
ok(phOverride(ph, 1, 5, 3600) == true, 'the roll result is passed on')
ok(last():find('"e":"ph","id":50,"zone":100,"name":"Rock_Lizard","nm":1,"nmname":"Leaping_Lizzy","roll":"pop"', 1,
    true) ~= nil, string.format('a placeholder that pops its NM (%s)', last()))
rollResult = false
phOverride(ph, 1, 5, 3600)
ok(last():find('"roll":"miss"', 1, true) ~= nil, 'a placeholder with no luck')
lizzy.vars.pop = now + 100
phOverride(ph, 1, 5, 3600)
ok(last():find('"roll":"cooldown"', 1, true) ~= nil, 'a placeholder while the NM cools down')
lizzy.spawned = true
phOverride(ph, 1, 5, 3600)
ok(last():find('"roll":"up"', 1, true) ~= nil, 'a placeholder while the NM is up')
count = #lines()
ok(phOverride(ph, 99, 5, 3600) == false and #lines() == count, 'not a known NM: nothing logged')
ok(phOverride(other, 1, 5, 3600) == false and #lines() == count, 'a mob not in the placeholder list of the NM: nothing logged')
phOverride(ph2, { 1, 2 }, 5, 3600)
ok(last():find('"id":52,"zone":100,"name":"Rock_Lizard","nm":2,"nmname":"Argus"', 1, true) ~= nil,
    string.format('a list of NMs: the first NM of the placeholder (%s)', last()))

-- the size limit
local big = io.open(xi.nmEvents.file, 'a')
big:write(string.rep('x', 1024 * 1024 + 10))
big:close()
lizzy.listeners.SPAWN.NM_EVENTS_SPAWN(lizzy)
ok(#lines() == 1 and io.open(string.format('%s.1', xi.nmEvents.file), 'r') ~= nil,
    'past 1 MB the file is renamed .1 and a new one started')

local superCalled = false
local tickOverride = overrides['xi.server.onTimeServerTick']
setfenv(tickOverride, setmetatable({ super = function()
    superCalled = true
end }, { __index = _G }))
tickOverride()
ok(superCalled, 'the tick override calls the original tick')

os.remove(xi.nmEvents.file)
os.remove(string.format('%s.1', xi.nmEvents.file))
print(string.format('%d checks, %d failed', checks, failed))
return failed
