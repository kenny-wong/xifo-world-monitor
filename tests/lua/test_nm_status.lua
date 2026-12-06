-- Stand-in test for the World monitor server add-on's nm_status.lua (server-addon/): the live NM state file for the World monitor's NMs tab.
-- Checks: nothing is written without a recent request from the World monitor, an up NM has its HP, position and
-- level, a waiting one its respawn time, a lottery NM its cooldown (spawn slot or 'pop' local variable, the longer),
-- an ordinary monster and a Promyvion Stray or Slave Globe (flagged notorious) are left out, a map server without the slot cooldown call still works, and it writes at most
-- every 10 s. No server; the files go to a temporary folder.
--   luajit test_nm_status.lua <server dir> <server-addon dir>      (or python tests/test_world_monitor_addon_lua.py)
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

local mobs = {}
local function newMob(id, opts)
    local mob = { id = id, name = opts.name or 'Test_NM', nm = opts.nm ~= false, spawned = opts.spawned or false, respawn = opts.respawn or 0,
        vars = opts.vars or {}, hpp = opts.hpp or 100, pos = opts.pos or { x = 0, y = 0, z = 0 }, lvl = opts.lvl or 1 }
    function mob:getID() return self.id end
    function mob:getName() return self.name end
    function mob:isNM() return self.nm end
    function mob:isSpawned() return self.spawned end
    function mob:getHPP() return self.hpp end
    function mob:getPos() return self.pos end
    function mob:getMainLvl() return self.lvl end
    function mob:getMaxHP() return 4200 end
    function mob:getRespawnTime() return self.respawn end
    function mob:getLocalVar(k) return self.vars[k] or 0 end
    if opts.slotCooldown then
        function mob:getLotteryCooldown() return opts.slotCooldown end
    end

    mobs[id] = mob
    return mob
end

newMob(1, { spawned = true, hpp = 64, pos = { x = -300.4, y = -20, z = 150.6 }, lvl = 52 })
newMob(2, { respawn = 900 })
newMob(3, { slotCooldown = 600, vars = { pop = now + 100 } })
newMob(4, { vars = { pop = now + 300 } })
newMob(5, { nm = false, respawn = 330 })
newMob(6, {})
newMob(7, { name = 'Stray', spawned = true })
newMob(8, { name = 'Stray_Weeper' })
newMob(9, { name = 'Slave_Globe', spawned = true })

function GetMobByID(id)
    return mobs[id]
end

local zone = {}
function zone:getMobs()
    local out = {}
    for _, mob in pairs(mobs) do
        table.insert(out, mob)
    end

    return out
end

function GetZone(id)
    return id == 100 and zone or nil
end

function GetSystemTime()
    return now
end

xi = { server = { onTimeServerTick = function() end } }

local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = {}
    function Module:new(name)
        return { name = name, addOverride = function(self, target, fn) overrides[target] = fn end }
    end

    return true
end

dofile(string.format('%s/nm_status.lua', addon))

local dir = os.getenv('TEMP') or os.getenv('TMPDIR') or '/tmp'
xi.nmStatus.file = string.format('%s/test_nm_status.json', dir)
xi.nmStatus.want = string.format('%s/test_nm_status.want', dir)
os.remove(xi.nmStatus.file)
os.remove(xi.nmStatus.want)

local function readOut()
    local f = io.open(xi.nmStatus.file, 'r')
    if f == nil then
        return nil
    end

    local text = f:read('*a')
    f:close()
    return text
end

local function ask(t)
    local f = io.open(xi.nmStatus.want, 'w')
    f:write(string.format('%d\n', t))
    f:close()
end

ok(xi.nmStatus.tick(now) == false and readOut() == nil, 'no request file: nothing is written')

xi.nmStatus.reset()
ask(now - 120)
ok(xi.nmStatus.tick(now) == false and readOut() == nil, 'a request two minutes old: nothing is written')

xi.nmStatus.reset()
ask(now - 5)
ok(xi.nmStatus.tick(now) == true, 'a fresh request: the file is written')
local text = readOut() or ''
ok(text:find(string.format('"time":%d', now), 1, true) ~= nil, 'the file has the time')
ok(text:find('[1,1,64,-300,151,0,0,52,4200]', 1, true) ~= nil, 'an up NM: HP, rounded position, level and max HP')
ok(text:find('[2,0,0,0,0,900,0,0,0]', 1, true) ~= nil, 'a waiting NM: its respawn time')
ok(text:find('[3,0,0,0,0,0,600,0,0]', 1, true) ~= nil, 'a slot lottery NM: the longer cooldown (the slot one)')
ok(text:find('[4,0,0,0,0,0,300,0,0]', 1, true) ~= nil, 'a script lottery NM (no slot call): the pop cooldown')
ok(text:find('[5,', 1, true) == nil, 'an ordinary monster is left out')
ok(text:find('[7,', 1, true) == nil and text:find('[8,', 1, true) == nil, 'Promyvion Strays are left out')
ok(text:find('[9,', 1, true) == nil, 'Slave Globes (the Mother Globe adds) are left out')
ok(text:find('[6,0,0,0,0,0,0,0,0]', 1, true) ~= nil, 'an NM with nothing running: zeros')

mobs[2].respawn = 890
ok(xi.nmStatus.tick(now + 5) == false, 'not again within 10 s')
ok(xi.nmStatus.tick(now + 10) == true and (readOut() or ''):find('[2,0,0,0,0,890,0,0,0]', 1, true) ~= nil,
    'after 10 s it is written again with the new time')

-- (2026-12-06) placeholders: their ids on the request file's second line, their live state in "ph"
ok((readOut() or ''):find('"ph":[]', 1, true) ~= nil, 'no placeholder line: an empty ph list')
newMob(20, { nm = false, name = 'Tremor_Ram', spawned = true, pos = { x = -260.6, y = 50, z = 530.2 } })
newMob(21, { nm = false })
local f = io.open(xi.nmStatus.want, 'w')
f:write(string.format('%d\n20,21,22\n', now + 15))
f:close()
ok(xi.nmStatus.tick(now + 20) == true, 'written with a placeholder line')
text = readOut() or ''
ok(text:find('"ph":[[20,1,-261,530,"Tremor_Ram"],[21,0,0,0]]', 1, true) ~= nil,
    'placeholders: a spawned one with its rounded position and name, a dead one zeros, an unknown id left out: ' .. text)
ok(text:find('[20,1,', 1, true) == text:find('[20,1,-261', 1, true), 'a placeholder is not listed as an NM')

local superCalled = false
local tickOverride = overrides['xi.server.onTimeServerTick']
setfenv(tickOverride, setmetatable({ super = function()
    superCalled = true
end }, { __index = _G }))
tickOverride()
ok(superCalled, 'the tick override calls the original tick')

os.remove(xi.nmStatus.file)
os.remove(xi.nmStatus.want)
print(string.format('%d checks, %d failed', checks, failed))
return failed
