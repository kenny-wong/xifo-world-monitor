-----------------------------------
-- World monitor server add-on (xifo-world-monitor): where you go, for the World monitor's World map (your travel
-- lines, the heatmap of where you stay, the replay of a session, where you were knocked out).
--
-- Each event is one JSON line appended to log/player_trail.jsonl, written whether the World monitor is open or not:
--   {"t":time,"e":"m","n":"Kenny","zone":100,"x":-300,"y":2,"z":150,"m":1,"l":37,"j":"WAR"}
--      m (move): checked every server tick (2.4 s) for each real player (not a bot). Written when the player moved 4 yalms or more
--      since its last line, changed area, changed level or job, or stood still for a minute (so the monitor knows the
--      player was there).
--      m: the map (floor) of the area the player is on, as the game counts them; left out when the server cannot say.
--      l, j (level, main job) only on the first line in an area and when they change.
--      Nothing while the player is mid zone change (status DISAPPEAR): their position is already the next area's.
--   {"t":time,"e":"out","n":"Kenny"}
--      the player has been in no area for 30 s (logged out; zoning takes a few seconds and is not an "out")
--   {"t":time,"e":"ko","n":"Kenny","zone":100,"x":-300,"y":2,"z":150,"l":37,"j":"WAR","by":"Leaping_Lizzy"}
--      the player was knocked out; by: the first monster on its hate list, "" when there is none
-- When the file passes 16 MB it is renamed player_trail.jsonl.1 (the one before that is dropped). The World monitor
-- copies the new lines into its own store in the kit folder, which keeps 3,000 hours of play.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('world_monitor_player_trail')

xi = xi or {}
xi.playerTrail = xi.playerTrail or {}
xi.playerTrail.file = 'log/player_trail.jsonl' -- (relative to the server folder; the tests point it elsewhere)
xi.playerTrail.lastZone = 300

local checkEvery = 1                 -- seconds between two looks: so every server tick (2.4 s)
local stillEvery = 60                -- seconds: a line even when the player has not moved
local moveFar    = 4                 -- yalms: a move this long gets a line
local goneAfter  = 30                -- seconds in no area before "out"
local maxBytes   = 16 * 1024 * 1024  -- the file is renamed .1 past this size
local botIdBase  = 16000000          -- bot characters have ids from here (when the server has no BotIsBot)

local jobNames = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG',
    'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN' }

local nextAt = 0
local seen   = {} -- name -> { t (last line), at (last seen), zone, x, y, z, l, j }

-- A real player, not a bot player
local function isReal(player)
    local okBot, isBot = pcall(BotIsBot, player:getID())
    if okBot then
        return not isBot
    end

    return player:getID() < botIdBase
end

-- Appends one line: fields is a list of { key, value } (numbers are written rounded). True when written.
function xi.playerTrail.write(fields)
    local parts = {}
    for _, field in ipairs(fields) do
        local key, value = field[1], field[2]
        if type(value) == 'number' then
            table.insert(parts, string.format('"%s":%d', key, math.floor(value + 0.5)))
        else
            local text = string.gsub(tostring(value or ''), '[%c"\\]', function(c)
                return string.format('\\u%04x', string.byte(c))
            end)

            table.insert(parts, string.format('"%s":"%s"', key, text))
        end
    end

    local out = io.open(xi.playerTrail.file, 'a')
    if out == nil then
        return false
    end

    if out:seek('end') > maxBytes then
        out:close()
        local old = string.format('%s.1', xi.playerTrail.file)
        os.remove(old)
        os.rename(xi.playerTrail.file, old)
        out = io.open(xi.playerTrail.file, 'a')
        if out == nil then
            return false
        end
    end

    out:write(string.format('{%s}\n', table.concat(parts, ',')))
    out:close()
    return true
end

-- The map (floor) of an area a position is on, from the area's collision mesh; nil when the server cannot say. Asked from
-- a yalm above the feet, so a player standing on the ground is never under it.
local function floorOf(zoneId, pos)
    local okFloor, floor = pcall(function()
        return GetZone(zoneId):getFloorId({ x = pos.x, y = pos.y - 1, z = pos.z })
    end)

    if okFloor and type(floor) == 'number' and floor > 0 then
        return floor
    end

    return nil
end

-- Looks at one real player in an area; writes a move line when it is due. True when it wrote one.
function xi.playerTrail.check(player, zoneId, now)
    -- Mid zone change (a zone line, a warp): the server has already moved the player to where they land in the next
    -- area, but they are still listed in this one. A line now would put the next area's spot in this area.
    if xi.status and player:getStatus() == xi.status.DISAPPEAR then
        return false
    end

    local name = player:getName()
    local pos  = player:getPos()
    local lvl  = player:getMainLvl()
    local job  = jobNames[player:getMainJob()] or '?'
    local last = seen[name]
    local newArea = last == nil or last.zone ~= zoneId
    local moved   = false
    local still   = false
    local grown   = false
    if not newArea then
        local dx, dy, dz = pos.x - last.x, pos.y - last.y, pos.z - last.z
        moved = dx * dx + dz * dz >= moveFar * moveFar or math.abs(dy) >= moveFar
        still = now - last.t >= stillEvery
        grown = lvl ~= last.l or job ~= last.j
    end

    if not (newArea or moved or still or grown) then
        last.at = now
        return false
    end

    local fields = { { 't', now }, { 'e', 'm' }, { 'n', name }, { 'zone', zoneId }, { 'x', pos.x }, { 'y', pos.y },
        { 'z', pos.z } }
    local floor = floorOf(zoneId, pos)
    if floor then
        table.insert(fields, { 'm', floor })
    end

    if newArea or grown then
        table.insert(fields, { 'l', lvl })
        table.insert(fields, { 'j', job })
    end

    seen[name] = { t = now, at = now, zone = zoneId, x = pos.x, y = pos.y, z = pos.z, l = lvl, j = job }
    return xi.playerTrail.write(fields)
end

-- Looks at every area every few seconds. Returns how many lines it wrote, or false when it was not time yet.
function xi.playerTrail.tick(now)
    if now < nextAt then
        return false
    end

    nextAt = now + checkEvery
    local here    = {}
    local written = 0
    for zoneId = 0, xi.playerTrail.lastZone do
        local okZone, zone = pcall(GetZone, zoneId)
        local okPlayers, players = false, nil
        if okZone and zone ~= nil then
            okPlayers, players = pcall(function()
                return zone:getPlayers()
            end)
        end

        for _, player in pairs(okPlayers and players or {}) do
            if isReal(player) then
                here[player:getName()] = true
                if xi.playerTrail.check(player, zoneId, now) then
                    written = written + 1
                end
            end
        end
    end

    for name, last in pairs(seen) do
        if not here[name] and now - last.at >= goneAfter then
            seen[name] = nil
            if xi.playerTrail.write({ { 't', now }, { 'e', 'out' }, { 'n', name } }) then
                written = written + 1
            end
        end
    end

    return written
end

-- A real player was knocked out: where, at what level, and by which monster. True when logged.
function xi.playerTrail.ko(player)
    if player == nil or not isReal(player) then
        return false
    end

    local by = ''
    local okList, list = pcall(function()
        return player:getNotorietyList()
    end)

    for _, enemy in ipairs(okList and list or {}) do
        if enemy ~= nil and enemy:getObjType() == xi.objType.MOB then
            by = enemy:getName()
            break
        end
    end

    local pos    = player:getPos()
    local fields = { { 't', GetSystemTime() }, { 'e', 'ko' }, { 'n', player:getName() },
        { 'zone', player:getZoneID() }, { 'x', pos.x }, { 'y', pos.y }, { 'z', pos.z } }
    local floor = floorOf(player:getZoneID(), pos)
    if floor then
        table.insert(fields, { 'm', floor })
    end

    table.insert(fields, { 'l', player:getMainLvl() })
    table.insert(fields, { 'j', jobNames[player:getMainJob()] or '?' })
    table.insert(fields, { 'by', by })
    return xi.playerTrail.write(fields)
end

-- (for the tests) forget the last look and everyone seen
function xi.playerTrail.reset()
    nextAt = 0
    seen   = {}
end

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    local ok, err = pcall(xi.playerTrail.tick, GetSystemTime())
    if not ok then
        print(string.format('[world_monitor] could not write the travel log: %s', tostring(err)))
        nextAt = GetSystemTime() + 60
    end

    return result
end)

m:addOverride('xi.player.onPlayerDeath', function(player)
    super(player)
    local ok, err = pcall(xi.playerTrail.ko, player)
    if not ok then
        print(string.format('[world_monitor] could not log a knockout: %s', tostring(err)))
    end
end)

return m
