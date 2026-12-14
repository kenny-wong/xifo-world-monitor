-----------------------------------
-- World monitor server add-on (xifo-world-monitor): the monsters you defeat, for the World monitor's My stats tab
-- (how many, which ones, their level and area, the NMs among them).
--
-- Each kill is one JSON line appended to log/kill_log.jsonl, written whether the World monitor is open or not:
--   {"t":time,"e":"kill","n":"Kenny","mob":"Forest_Hare","id":17187000,"zone":100,"l":5,"nm":0,"me":1,"pl":7,"j":"WAR"}
--      n: the real player (not a bot) whose party defeated it; one line for each real player in the party in that
--         area (the game counts the kill for each of them)
--      mob, id, zone, l: the monster's name, id, area and level; nm: 1 for a notorious monster
--      me: 1 when this player held the claim (the game's own "enemies defeated" counts only those), 0 when it was
--         someone else in the party (a bot, a squad member's claim goes to its master)
--      pl, j: the player's level and main job at the time
-- The game calls xi.mob.onMobDeathEx for every party and alliance member in the area when a claimed monster dies; a
-- monster with no claim (killed by someone outside your party) is not logged. When the file passes 4 MB it is
-- renamed kill_log.jsonl.1 (the one before that is dropped). The World monitor keeps its own counts in the kit folder.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('world_monitor_kill_log')

xi = xi or {}
xi.killLog = xi.killLog or {}
xi.killLog.file = 'log/kill_log.jsonl' -- (relative to the server folder; the tests point it elsewhere)

local maxBytes  = 4 * 1024 * 1024 -- the file is renamed .1 past this size
local botIdBase = 16000000        -- bot characters have ids from here (when the server has no BotIsBot)

local jobNames = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG',
    'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN' }

-- A real player, not a bot player
local function isReal(player)
    local okBot, isBot = pcall(BotIsBot, player:getID())
    if okBot then
        return not isBot
    end

    return player:getID() < botIdBase
end

-- Appends one line: fields is a list of { key, value } (numbers are written rounded). True when written.
function xi.killLog.write(fields)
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

    local out = io.open(xi.killLog.file, 'a')
    if out == nil then
        return false
    end

    if out:seek('end') > maxBytes then
        out:close()
        local old = string.format('%s.1', xi.killLog.file)
        os.remove(old)
        os.rename(xi.killLog.file, old)
        out = io.open(xi.killLog.file, 'a')
        if out == nil then
            return false
        end
    end

    out:write(string.format('{%s}\n', table.concat(parts, ',')))
    out:close()
    return true
end

-- One party member's share of a kill: logged when the member is a real player. True when written.
function xi.killLog.kill(mob, player, isKiller)
    if mob == nil or player == nil then
        return false
    end

    if player:getObjType() ~= xi.objType.PC or not isReal(player) then
        return false
    end

    local okNm, isNm = pcall(function()
        return mob:isNM()
    end)

    return xi.killLog.write({ { 't', GetSystemTime() }, { 'e', 'kill' }, { 'n', player:getName() },
        { 'mob', mob:getName() }, { 'id', mob:getID() }, { 'zone', mob:getZoneID() }, { 'l', mob:getMainLvl() },
        { 'nm', (okNm and isNm) and 1 or 0 }, { 'me', isKiller and 1 or 0 }, { 'pl', player:getMainLvl() },
        { 'j', jobNames[player:getMainJob()] or '?' } })
end

m:addOverride('xi.mob.onMobDeathEx', function(mob, player, isKiller, isWeaponSkillKill)
    local result = super(mob, player, isKiller, isWeaponSkillKill)
    local ok, err = pcall(xi.killLog.kill, mob, player, isKiller)
    if not ok then
        print(string.format('[world_monitor kill_log] %s', tostring(err)))
    end

    return result
end)

return m
