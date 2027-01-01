-- Stand-in test for the World monitor server add-on's nm_events.lua (server-addon/): the NM event log for the World monitor's NMs tab.
-- Checks: listeners go on every NM once, a spawn has the level and rounded position, a death says who killed it (you,
-- a bot, your squad, a pet with its master, a monster), the despawn after a death is not logged twice, a despawn
-- without a death is, a night-only NM gone by day says dawn (and not at night), a despawn has the time it was up and says idle (nobody fought
-- it for its idle despawn time, counted from its spawn or its last fight) or weather (a weather NM), a placeholder's roll is logged as pop / miss / cooldown / up, text is escaped, and the file is
-- renamed to .1 past its size limit. (2.84.0) Your kills and deaths carry your character's jobs and levels. No server; the files go to a temporary folder.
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
        listeners = {}, spawned = opts.spawned or false, vars = opts.vars or {}, zone = opts.zone or 100,
        idle = opts.idle or 0, weather = opts.weather or 1, job = opts.job or 6, sub = opts.sub or 0, subLvl = opts.subLvl or 0 }
    function e:getID() return self.id end
    function e:getName() return self.name end
    function e:getObjType() return self.objType end
    function e:getMaster() return self.master end
    function e:getAlliance() return self.alliance or { self } end
    function e:getZoneID() return self.zone end
    function e:getZoneName() return 'Gustaberg' end
    function e:getMainLvl() return 12 end
    function e:getMainJob() return self.job end
    function e:getSubJob() return self.sub end
    function e:getSubLvl() return self.subLvl end
    function e:getPos() return { x = -300.4, y = 0, z = 150.6 } end
    function e:isSpawned() return self.spawned end
    function e:getLocalVar(k) return self.vars[k] or 0 end
    function e:getMobMod(k) return k == xi.mobMod.IDLE_DESPAWN and self.idle or 0 end
    function e:getWeather() return self.weather end
    function e:getTarget() return self.target end
    function e:getNotorietyList() return self.noto or {} end
    function e:addListener(event, ident, fn)
        self.listeners[event] = self.listeners[event] or {}
        self.listeners[event][ident] = fn
    end

    return e
end

local lizzy = newEntity(1, { name = 'Leaping_Lizzy' })
local argus = newEntity(2, { name = 'Argus', zone = 200 })
local amsel = newEntity(3, { name = 'Asphyxiated_Amsel', zone = 196 })
local geyser = newEntity(4, { name = 'Geyser_Lizard', zone = 191, idle = 180 })
local odqan  = newEntity(5, { name = 'Odqan', zone = 25, weather = 4 })
local ph    = newEntity(50, { name = 'Rock_Lizard' })
local other = newEntity(51, { name = 'Rock_Lizard' })
local ph2   = newEntity(52, { name = 'Rock_Lizard' })
mobs[3], mobs[4], mobs[5] = amsel, geyser, odqan
mobs[1], mobs[2], mobs[50], mobs[51], mobs[52] = lizzy, argus, ph, other, ph2

function GetMobByID(id)
    return mobs[id]
end

xi = { objType = { PC = 0x01, NPC = 0x02, MOB = 0x04, PET = 0x08, TRUST = 0x20 },
    server = { onTimeServerTick = function() end }, mob = {}, mobMod = { IDLE_DESPAWN = 33 } }
xi.nmStatus = { ids = function() return { 1, 2, 3, 4, 5, 99 } end } -- (99: no such mob)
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

local you = newEntity(10, { name = 'Kenny', objType = 1, job = 1, sub = 13, subLvl = 6 })
lizzy.listeners.DEATH.NM_EVENTS_DEATH(lizzy, you)
ok(last():find('"e":"death","id":1,"zone":100,"name":"Leaping_Lizzy","by":"Kenny","who":"you"', 1, true) ~= nil,
    string.format('killed by you (%s)', last()))
ok(last():find('"mine":1,"x":-300,"z":151,', 1, true) ~= nil, string.format('a death says where the NM fell (%s)', last()))
ok(last():find('"z":151,"me":"Kenny","j":"WAR","l":12,"sj":"NIN","sl":6}', 1, true) ~= nil,
    string.format('your kill: your jobs and levels (%s)', last()))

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

-- why it left: nobody fought it for its idle despawn time (from its spawn, then from the end of each fight)
now = now + 100
geyser.listeners.SPAWN.NM_EVENTS_SPAWN(geyser)
now = now + 180
geyser.listeners.DESPAWN.NM_EVENTS_DESPAWN(geyser)
ok(last():find('"name":"Geyser_Lizard","up":180,"why":"idle","idle":180', 1, true) ~= nil,
    string.format('left alone for its idle time: up 180 s, why idle (%s)', last()))
now = now + 100
geyser.listeners.SPAWN.NM_EVENTS_SPAWN(geyser)
geyser.listeners.ENGAGE.NM_EVENTS_ENGAGE(geyser)
now = now + 200
geyser.listeners.DESPAWN.NM_EVENTS_DESPAWN(geyser)
ok(last():find('"name":"Geyser_Lizard","up":200}', 1, true) ~= nil, string.format('gone in a fight: no idle (%s)', last()))
geyser.listeners.SPAWN.NM_EVENTS_SPAWN(geyser)
geyser.listeners.ENGAGE.NM_EVENTS_ENGAGE(geyser)
now = now + 150
geyser.listeners.DISENGAGE.NM_EVENTS_DISENGAGE(geyser)
now = now + 100
geyser.listeners.DESPAWN.NM_EVENTS_DESPAWN(geyser)
ok(last():find('"up":250}', 1, true) ~= nil, string.format('100 s after its fight: not idle yet (%s)', last()))
geyser.listeners.SPAWN.NM_EVENTS_SPAWN(geyser)
geyser.listeners.ENGAGE.NM_EVENTS_ENGAGE(geyser)
now = now + 150
geyser.listeners.DISENGAGE.NM_EVENTS_DISENGAGE(geyser)
now = now + 180
geyser.listeners.DESPAWN.NM_EVENTS_DESPAWN(geyser)
ok(last():find('"up":330,"why":"idle","idle":180', 1, true) ~= nil, string.format('180 s after its fight: idle (%s)', last()))

-- why it left: a weather NM gone in other weather than it spawned in
odqan.listeners.SPAWN.NM_EVENTS_SPAWN(odqan)
now = now + 60
odqan.weather = 1
odqan.listeners.DESPAWN.NM_EVENTS_DESPAWN(odqan)
ok(last():find('"name":"Odqan","up":60,"why":"weather"', 1, true) ~= nil, string.format('weather NM: weather (%s)', last()))
odqan.listeners.SPAWN.NM_EVENTS_SPAWN(odqan)
now = now + 60
odqan.listeners.DESPAWN.NM_EVENTS_DESPAWN(odqan)
ok(last():find('"why"', 1, true) == nil, 'weather NM gone in the weather it spawned in: no reason')
lizzy.listeners.SPAWN.NM_EVENTS_SPAWN(lizzy)
now = now + 60
lizzy.weather = 4
lizzy.listeners.DESPAWN.NM_EVENTS_DESPAWN(lizzy)
ok(last():find('"why"', 1, true) == nil, 'an NM that is no weather NM: no weather reason')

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
ok(last():find('"by":"","who":"","mine":0,', 1, true) ~= nil, 'no killer known: not yours')
ok(last():find('"j":', 1, true) == nil and last():find('"me":', 1, true) == nil, 'not yours: no jobs')

-- (2026-12-05) mine: you, your squad member or your pet; not a bot, a bot's squad member or a monster
local function mineOf(killer)
    argus.listeners.DEATH.NM_EVENTS_DEATH(argus, killer)
    return last():match('"mine":(%d)[,}]')
end

local botty = newEntity(77, { name = 'Botty', objType = 1 })
ok(mineOf(you) == '1', 'mine: killed by you')
ok(mineOf(botty) == '0', 'mine: not a bot kill')
ok(mineOf(newEntity(11, { name = 'Shantotto', objType = 0x20, master = you })) == '1', 'mine: your squad member')
ok(mineOf(newEntity(12, { name = 'Carbuncle', objType = 0x08, master = you })) == '1', 'mine: your pet')
ok(mineOf(newEntity(14, { name = 'Ajido', objType = 0x20, master = botty })) == '0', 'mine: not a squad member of a bot')
ok(mineOf(newEntity(15, { name = 'Lost', objType = 0x08 })) == '0', 'mine: a pet with no master')
ok(mineOf(newEntity(13, { name = 'Goblin', objType = 0x04 })) == '0', 'mine: not a monster kill')
-- (2.65.2, Demonic Tiphia: the last blow was Chungy's, a bot in the player's party) a bot in your party or alliance
local partyBot = newEntity(78, { name = 'Chungy', objType = 1 })
bots[78] = true
partyBot.alliance = { you, partyBot }
ok(mineOf(partyBot) == '1', 'mine: a bot in your party')
ok(last():find('"by":"Chungy","who":"bot","mine":1', 1, true) ~= nil, string.format('a party bot kill still says bot (%s)', last()))
ok(last():find('"me":"Kenny","j":"WAR","l":12,"sj":"NIN","sl":6}', 1, true) ~= nil,
    string.format('a party bot kill: your jobs, not the bot\'s (%s)', last()))
ok(mineOf(newEntity(16, { name = 'Ayame', objType = 0x20, master = partyBot })) == '1', 'mine: a party bot\'s squad member')
local otherBot = newEntity(79, { name = 'Gubie', objType = 1 })
bots[79] = true
-- (2.135.0) who was with you: the bots of your party or alliance, not you and not another player
ok(last():find('"with"', 1, true) == nil, 'alone: nobody was with you')
you.alliance = { you, partyBot, newEntity(80, { name = 'Friend', objType = 1 }), otherBot }
ok(mineOf(you) == '1' and last():find('"with":"Chungy,Gubie"}', 1, true) ~= nil, string.format('the bots with you (%s)', last()))
you.alliance = nil
otherBot.alliance = { otherBot, botty }
ok(mineOf(otherBot) == '0', 'mine: a bot in a party of bots only')
ok(last():find('"j":', 1, true) == nil, 'a bot kill: no jobs')
local oldJob = you.getSubJob
you.getSubJob = function() error('no such call') end
mineOf(you)
ok(last():find('"mine":1,"x":-300,"z":151,"me":"Kenny"}', 1, true) ~= nil,
    string.format('jobs that cannot be read: the kill is logged without them (%s)', last()))
you.getSubJob = oldJob

-- (2026-12-05) drops: each item put in a treasure pool, to whose pool, and whether it is yours
ok(lizzy.listeners.TREASUREPOOL and lizzy.listeners.TREASUREPOOL.NM_EVENTS_DROP, 'every NM gets a drop listener')
lizzy.listeners.TREASUREPOOL.NM_EVENTS_DROP(lizzy, you, 15351)
ok(last() == string.format('{"t":%d,"e":"drop","id":1,"zone":100,"name":"Leaping_Lizzy","item":15351,"to":"Kenny","mine":1}', now),
    string.format('a drop to your pool (%s)', last()))
lizzy.listeners.TREASUREPOOL.NM_EVENTS_DROP(lizzy, botty, 926)
ok(last():find('"item":926,"to":"Botty","mine":0}', 1, true) ~= nil, string.format('a drop to a bot (%s)', last()))
lizzy.listeners.TREASUREPOOL.NM_EVENTS_DROP(lizzy, partyBot, 4508)
ok(last():find('"item":4508,"to":"Chungy","mine":1}', 1, true) ~= nil, string.format('a drop to your party bot (%s)', last()))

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

-- (2026-12-06) your deaths to an NM: the NM on your hate list that targets you, else the first NM on it, else an NM
-- of your area targeting you; a bot's death and a death with no NM about are not logged
local me     = newEntity(10, { name = 'Kenny', objType = xi.objType.PC, zone = 100, job = 4 })
local botPc  = newEntity(77, { name = 'Botty', objType = xi.objType.PC, zone = 100 })
local plain  = newEntity(60, { name = 'Goblin_Thug' })
lizzy.spawned, lizzy.target = true, me
argus.spawned, argus.target = true, nil
me.noto = { plain, argus, lizzy }
local count0 = #lines()
ok(xi.nmEvents.slain(me) == true, 'your death with NMs on your hate list is logged')
ok(last():find('"e":"slain","id":1,"zone":100,"name":"Leaping_Lizzy","player":"Kenny","mine":1', 1, true) ~= nil,
    string.format('the NM targeting you wins over one earlier on the list, a plain monster is skipped (%s)', last()))
ok(last():find('"mine":1,"j":"BLM","l":12,"sj":"","sl":0}', 1, true) ~= nil,
    string.format('your death: your jobs and levels, no support job (%s)', last()))
lizzy.target = nil
xi.nmEvents.slain(me)
ok(last():find('"id":2,', 1, true) ~= nil, string.format('no NM targets you: the first NM on the list (%s)', last()))
me.noto = {}
lizzy.target = me
xi.nmEvents.slain(me)
ok(last():find('"id":1,', 1, true) ~= nil and last():find('"e":"slain"', 1, true) ~= nil,
    string.format('an empty hate list: the NM of your area targeting you (%s)', last()))
lizzy.target = nil
local count1 = #lines()
ok(xi.nmEvents.slain(me) == false and #lines() == count1, 'no NM about: nothing logged')
botPc.noto = { lizzy }
ok(xi.nmEvents.slain(botPc) == false and #lines() == count1, 'a bot dying is not logged')
botPc.alliance = { me, botPc }
ok(xi.nmEvents.slain(botPc) == false and #lines() == count1, 'a bot of your party dying is not logged as yours')
ok(count1 == count0 + 3, 'three deaths logged')
local deathSuper = false
local deathOverride = overrides['xi.player.onPlayerDeath']
setfenv(deathOverride, setmetatable({ super = function()
    deathSuper = true
end }, { __index = _G }))
me.noto = { lizzy }
deathOverride(me)
ok(deathSuper and #lines() == count1 + 1, 'the death override calls the original and logs the death')
lizzy.spawned = false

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
