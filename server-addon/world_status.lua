-----------------------------------
-- World monitor server add-on (xifo-world-monitor): the live world status for the World monitor's Bots tab.
--
-- Every 5 s it writes log/world_status.json:
--   * each online bot player: its area and position, level, jobs, HP/MP, gil, linkshell, party leader, what it is doing;
--     mob: the monster it fights (id, name, level, HP); work: what it catches or makes (bot_watch.lua)
--   * says, kills: what bots said and the monsters they beat in the last seconds (bot_watch.lua)
--   * the real players who are logged in, with their position (the height too: the World monitor's NM maps pick
--     the player's floor with it), support job, whether they fight and their animation (resting, crafting, fishing)
--   * the town crowds and field parties of each area, when the server publishes them (xi.crowds.status)
--
-- What a bot is doing is what the game shows (knocked out, in your party, fighting, resting, in town or out in the
-- field), and the file says "basic": true. When the server shares each bot's plans as xi.bots.plans (state,
-- describe(st), realLeader(bot), linkshellOf(bot)), it is the plan in the bot's own words instead: a quest, a
-- battlefield, crafting, fishing, a bot party hunt.
--
-- The bots come from BotList() (bots.cpp). A server without bot players writes nothing. A server that loads its own
-- bots_status.lua keeps that one, and this file writes nothing.
-- The file is written to a .tmp file first and then renamed, so the page never reads half a file.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('world_monitor_world_status')

xi = xi or {}
xi.worldStatus = xi.worldStatus or {}
xi.worldStatus.file = 'log/world_status.json' -- (relative to the server folder; the tests point it elsewhere)
xi.worldStatus.lastZone = 300

local writeEvery = 5        -- seconds between two writes
local botIdBase  = 16000000 -- bot characters have ids from here (bots.cpp), real players below
local cityBit    = 1        -- zone_settings type CITY: the first bit of zone:getTypeMask()
local oldModule  = 'modules/custom/lua/bots_status'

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

xi.worldStatus.encode = encode -- (for the tests)

-- an area's name, read once per area
local function zoneName(zone)
    local id = zone:getID()
    if not zoneNames[id] then
        zoneNames[id] = (zone:getName():gsub('_', ' '))
    end

    return zoneNames[id]
end

-- What a bot is doing by its plans (xi.bots.plans: state, describe(st), realLeader(bot)): a kind for the page's
-- filters and the sentence the bot would use itself; nil when it has no plan right now.
function xi.worldStatus.planned(plans, bot)
    if plans.realLeader then
        local leader = plans.realLeader(bot)
        if leader then
            return 'your party', string.format('in a party with %s', leader:getName())
        end
    end

    local st   = plans.state and plans.state[bot:getID()] or {}
    local text = plans.describe and plans.describe(st) or nil
    if st.bf then
        return 'battlefield', text or 'in a battlefield'
    elseif st.quest then
        return 'quest', text or 'on a quest'
    elseif st.task then
        return st.task.kind or 'task', text or st.task.kind
    elseif st.hunt then
        if st.hunt.leaderOf or st.hunt.phase == 'member' then
            return 'party hunt', 'hunting in a bot party'
        end

        return 'hunt', 'hunting monsters'
    elseif st.life then
        return 'town', 'hanging around town'
    end

    return nil, nil
end

-- What a bot is doing as far as the game shows it. leader: its party leader (nil when alone or leading);
-- town: it stands in a town.
function xi.worldStatus.seen(bot, leader, town)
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

-- one online bot's row. plans: xi.bots.plans, or nil
function xi.worldStatus.row(bot, plans)
    local zone   = bot:getZone()
    local pos    = bot:getPos()
    local leader = bot:getPartyLeader()
    if leader and leader:getID() == bot:getID() then
        leader = nil
    end

    local kind, doing
    if plans then
        kind, doing = xi.worldStatus.planned(plans, bot)
    end

    if not kind then
        local okMask, mask = pcall(function()
            return zone:getTypeMask()
        end)

        kind, doing = xi.worldStatus.seen(bot, leader, okMask and type(mask) == 'number' and bit.band(mask, cityBit) ~= 0)
    end

    local row =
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
        doing = doing,
        fight = bot:isEngaged(),
    }

    pcall(function()
        row.gil    = bot:getGil()
        row.race   = raceNames[bot:getRace()]
        row.nation = nationNames[bot:getNation()]
        row.rank   = bot:getRank(bot:getNation())
    end)

    pcall(function()
        if plans and plans.linkshellOf then
            row.ls = plans.linkshellOf(bot)
        elseif xi.bots and xi.bots.lsName then
            row.ls = xi.bots.lsName(bot)
        end
    end)

    if leader then
        row.leader = leader:getName()
    end

    -- (2.135.0) the monster it fights, and what it catches or makes
    if row.fight then
        pcall(function()
            local mob = bot:getTarget()
            if mob and mob:getObjType() == xi.objType.MOB then
                row.mob = { id = mob:getID(), name = mob:getName(), lvl = mob:getMainLvl(), hpp = mob:getHPP() }
            end
        end)
    end

    if xi.botWatch and xi.botWatch.work then
        row.work = xi.botWatch.work(row.id)
    end

    return row
end

-- The status now: { time, every, basic, bots, players, crowds }. now: unix seconds
function xi.worldStatus.status(now)
    local plans = xi.bots and type(xi.bots.plans) == 'table' and xi.bots.plans or nil
    local bots  = {}
    for id, info in pairs(BotList()) do
        local bot = info.online and GetPlayerByID(id) or nil
        if bot then
            local ok, row = pcall(xi.worldStatus.row, bot, plans)
            if ok and row then
                table.insert(bots, row)
            end
        end
    end

    table.sort(bots, function(a, b)
        return a.id < b.id
    end)

    local people = {}
    for zoneId = 0, xi.worldStatus.lastZone do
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
                local row =
                {
                    name = p:getName(),
                    lvl  = p:getMainLvl(),
                    job  = jobNames[p:getMainJob()] or '?',
                    zone = zoneId,
                    area = zoneName(zone),
                    x    = math.floor(pos.x + 0.5),
                    y    = math.floor(pos.y + 0.5),
                    z    = math.floor(pos.z + 0.5),
                }

                pcall(function()
                    row.sub   = jobNames[p:getSubJob()] or ''
                    row.slvl  = p:getSubLvl()
                    row.fight = p:isEngaged()
                    row.anim  = p:getAnimation()
                end)

                -- m: the map (floor) of the area, from its collision mesh (0: the server cannot say). Asked from a
                -- yalm above the feet, so a player standing on the ground is never under it.
                pcall(function()
                    row.m = zone:getFloorId({ x = pos.x, y = pos.y - 1, z = pos.z })
                end)

                table.insert(people, row)
            end
        end
    end

    local crowds = {}
    if xi.crowds and xi.crowds.status then
        pcall(function()
            crowds = xi.crowds.status()
        end)
    end

    local status = { time = now, every = writeEvery, basic = plans == nil, bots = bots, players = people, crowds = crowds }
    if xi.botWatch and xi.botWatch.says then
        status.says  = xi.botWatch.says(now)
        status.kills = xi.botWatch.kills(now)
    end

    return status
end

-- Writes the file every few seconds. Returns true when it wrote it.
function xi.worldStatus.tick(now)
    if now < nextAt or package.loaded[oldModule] or type(BotList) ~= 'function' then
        return false
    end

    nextAt = now + writeEvery

    local tmp = string.format('%s.tmp', xi.worldStatus.file)
    local out = io.open(tmp, 'w')
    if not out then
        return false
    end

    out:write(encode(xi.worldStatus.status(now)))
    out:close()
    os.remove(xi.worldStatus.file)
    os.rename(tmp, xi.worldStatus.file)
    return true
end

-- (for the tests) forget the last write and the area names
function xi.worldStatus.reset()
    nextAt    = 0
    zoneNames = {}
end

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    local ok, err = pcall(xi.worldStatus.tick, GetSystemTime())
    if not ok then
        print(string.format('[world_monitor] could not write the world status: %s', tostring(err)))
        nextAt = GetSystemTime() + 60
    end

    return result
end)

return m
