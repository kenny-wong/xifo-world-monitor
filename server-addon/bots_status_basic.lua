-----------------------------------
-- World monitor server add-on (xifo-world-monitor): a basic live world status for a server without the XIFO custom
-- server's bots_status.lua.
--
-- Every 5 s it writes log/world_status.json, in the same form as bots_status.lua:
--   * each online bot player: its area and position, level, jobs, HP/MP, gil, linkshell, party leader
--   * the real players who are logged in
-- with "basic": true. What a bot is doing is worked out from what the game shows (knocked out, in your party,
-- fighting, resting, in town or out in the field), as the bot's own plans (crafting, a quest, a battlefield) live
-- inside bots.lua, where no other module can read them. Town crowds and field parties are not written.
--
-- The bots come from BotList() (bots.cpp). A server without bot players writes nothing. A server that loads its own
-- bots_status.lua (the XIFO custom server) keeps that one: this file then does nothing.
-- The file is written to a .tmp file first and then renamed, so the page never reads half a file.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('bots_status_basic')

xi = xi or {}
xi.botsStatusBasic = xi.botsStatusBasic or {}
xi.botsStatusBasic.file = 'log/world_status.json' -- (relative to the server folder; the tests point it elsewhere)
xi.botsStatusBasic.lastZone = 300

local writeEvery = 5        -- seconds between two writes
local botIdBase  = 16000000 -- bot characters have ids from here (bots.cpp), real players below
local cityBit    = 1        -- zone_settings type CITY: the first bit of zone:getTypeMask()
local fullModule = 'modules/custom/lua/bots_status'

local jobNames    = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP' }
local raceNames   = { 'Hume', 'Hume', 'Elvaan', 'Elvaan', 'Tarutaru', 'Tarutaru', 'Mithra', 'Galka' }
local nationNames = { [0] = 'San d\'Oria', [1] = 'Bastok', [2] = 'Windurst' }
local escapes     = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }

local nextAt    = 0
local zoneNames = {}

-- JSON of strings, numbers, booleans, arrays and objects (all this file writes)
local function encode(v)
    local t = type(v)
    if t == 'string' then
        return string.format('"%s"', (v:gsub('[%c"\\]', function(c)
            return escapes[c] or string.format('\\u%04x', c:byte())
        end)))
    elseif t == 'number' then
        if v ~= v or v == math.huge or v == -math.huge then
            return 'null'
        end

        return math.floor(v) == v and string.format('%d', v) or string.format('%.2f', v)
    elseif t == 'boolean' then
        return v and 'true' or 'false'
    elseif t == 'table' then
        local parts = {}
        if v[1] ~= nil or next(v) == nil then
            for _, item in ipairs(v) do
                table.insert(parts, encode(item))
            end

            return string.format('[%s]', table.concat(parts, ','))
        end

        for k, item in pairs(v) do
            table.insert(parts, string.format('%s:%s', encode(tostring(k)), encode(item)))
        end

        return string.format('{%s}', table.concat(parts, ','))
    end

    return 'null'
end

xi.botsStatusBasic.encode = encode -- (for the tests)

-- an area's name, read once per area
local function zoneName(zone)
    local id = zone:getID()
    if not zoneNames[id] then
        zoneNames[id] = (zone:getName():gsub('_', ' '))
    end

    return zoneNames[id]
end

-- What a bot is doing, as far as the game shows it: a kind for the page's filters and a short sentence.
-- leader: its party leader (nil when alone or leading); town: it stands in a town
function xi.botsStatusBasic.activity(bot, leader, town)
    if bot:isDead() then
        return town and 'town' or 'hunt', 'knocked out'
    end

    if leader and leader:getID() < botIdBase then
        return 'your party', string.format('in a party with %s', leader:getName())
    end

    local inParty = leader ~= nil or bot:getPartySize() > 1
    local resting = xi.animation ~= nil and bot:getAnimation() == xi.animation.HEALING
    if bot:isEngaged() then
        return inParty and 'party hunt' or 'hunt', inParty and 'fighting in a bot party' or 'fighting'
    end

    if town then
        return 'town', resting and 'resting in town' or 'in town'
    end

    if resting then
        return inParty and 'party hunt' or 'hunt', 'resting between fights'
    end

    return inParty and 'party hunt' or 'hunt', inParty and 'out in the field with a bot party' or 'out in the field'
end

-- one online bot's row (the fields bots_status.lua writes, less its plans)
function xi.botsStatusBasic.row(bot)
    local zone   = bot:getZone()
    local pos    = bot:getPos()
    local leader = bot:getPartyLeader()
    if leader and leader:getID() == bot:getID() then
        leader = nil
    end

    local okMask, mask = pcall(function()
        return zone:getTypeMask()
    end)

    local town       = okMask and type(mask) == 'number' and bit.band(mask, cityBit) ~= 0
    local kind, text = xi.botsStatusBasic.activity(bot, leader, town)
    local row        =
    {
        id    = bot:getID(),
        name  = bot:getName(),
        lvl   = bot:getMainLvl(),
        job   = jobNames[bot:getMainJob()] or '?',
        sub   = jobNames[bot:getSubJob()] or '',
        slvl  = bot:getSubLvl(),
        zone  = bot:getZoneID(),
        area  = zone and zoneName(zone) or '?',
        x     = math.floor(pos.x + 0.5),
        y     = math.floor(pos.y + 0.5),
        z     = math.floor(pos.z + 0.5),
        hpp   = bot:getHPP(),
        mpp   = bot:getMPP(),
        kind  = kind,
        doing = text,
        fight = bot:isEngaged(),
    }

    pcall(function()
        row.gil    = bot:getGil()
        row.race   = raceNames[bot:getRace()]
        row.nation = nationNames[bot:getNation()]
        row.rank   = bot:getRank(bot:getNation())
    end)

    if xi.bots and xi.bots.lsName then
        pcall(function()
            row.ls = xi.bots.lsName(bot)
        end)
    end

    if leader then
        row.leader = leader:getName()
    end

    return row
end

-- The status now: { time, every, basic, bots, players, crowds }. now: unix seconds
function xi.botsStatusBasic.status(now)
    local bots = {}
    for id, info in pairs(BotList()) do
        local bot = info.online and GetPlayerByID(id) or nil
        if bot then
            local ok, row = pcall(xi.botsStatusBasic.row, bot)
            if ok and row then
                table.insert(bots, row)
            end
        end
    end

    table.sort(bots, function(a, b)
        return a.id < b.id
    end)

    local people = {}
    for zoneId = 0, xi.botsStatusBasic.lastZone do
        local okZone, zone = pcall(GetZone, zoneId)
        local okPlayers, players = false, nil
        if okZone and zone ~= nil then
            okPlayers, players = pcall(function()
                return zone:getPlayers()
            end)
        end

        for _, p in pairs(okPlayers and players or {}) do
            if p:getID() < botIdBase then
                local pos = p:getPos()
                table.insert(people,
                {
                    name = p:getName(),
                    lvl  = p:getMainLvl(),
                    job  = jobNames[p:getMainJob()] or '?',
                    zone = zoneId,
                    area = zoneName(zone),
                    x    = math.floor(pos.x + 0.5),
                    z    = math.floor(pos.z + 0.5),
                })
            end
        end
    end

    return { time = now, every = writeEvery, basic = true, bots = bots, players = people, crowds = {} }
end

-- Writes the file every few seconds. Returns true when it wrote it.
function xi.botsStatusBasic.tick(now)
    if now < nextAt or package.loaded[fullModule] or type(BotList) ~= 'function' then
        return false
    end

    nextAt = now + writeEvery

    local tmp = string.format('%s.tmp', xi.botsStatusBasic.file)
    local out = io.open(tmp, 'w')
    if not out then
        return false
    end

    out:write(encode(xi.botsStatusBasic.status(now)))
    out:close()
    os.remove(xi.botsStatusBasic.file)
    os.rename(tmp, xi.botsStatusBasic.file)
    return true
end

-- (for the tests) forget the last write and the area names
function xi.botsStatusBasic.reset()
    nextAt    = 0
    zoneNames = {}
end

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    local ok, err = pcall(xi.botsStatusBasic.tick, GetSystemTime())
    if not ok then
        print(string.format('[bots_status_basic] could not write the world status: %s', tostring(err)))
        nextAt = GetSystemTime() + 60
    end

    return result
end)

return m
