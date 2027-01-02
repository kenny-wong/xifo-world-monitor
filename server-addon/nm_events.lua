-----------------------------------
-- XI: Forever Offline (2026-12-03, kenny-wong: "show the log in world monitor what the NM spawn, killed, placeholder
-- killed, etc"): a log of what happens to NMs, for the World monitor's NMs tab (xifo-world-monitor server add-on).
--
-- Each event is one JSON line appended to log/nm_events.jsonl, written at once, whether the World monitor is open or
-- not:
--   {"t":time,"e":"spawn","id":mob id,"zone":zone id,"name":"Leaping_Lizzy","lvl":12,"x":-300,"z":150}
--   {"t":time,"e":"death","id":...,"zone":...,"name":...,"by":"Kenny","who":"you","mine":1,"x":-300,"z":150}
--      x, z (2026-12-08): where the NM fell, for the World map's kill marks
--      who: you, bot, squad, pet, mob; mine (2026-12-05): 1 when the killer is you, or your squad member or pet (its
--      master is a player who is not a bot), or (2.65.2) a bot in your party or alliance, or its squad member or pet;
--      else 0. The World monitor marks your checklist from it.
--      me, j, l, sj, sl (2.84.0, kenny-wong: "For each NM, your deaths and kills should also log the job/subjob and my
--      lv at that time"): on a kill that is yours, your character (the killer, its master, or the player who is not a
--      bot in the killing bot's party) with its main job and level and its support job and level ("" and 0 without one)
--      with (2.135.0): "Ally,Bob": the bots in your party or alliance at a kill that is yours, for your NM team
--   {"t":time,"e":"drop","id":...,"zone":...,"name":...,"item":item id,"to":"Kenny","mine":1}
--      (2026-12-05, kenny-wong: "on each NM can show history of kill and history of drop") one item the NM's kill put
--      in a treasure pool (the TREASUREPOOL listener), to the player whose pool it is; mine as above
--   {"t":time,"e":"despawn","id":...,"zone":...,"name":...}                            gone without being killed
--      plus "up": seconds it was up, and "why" when the reason can be told (2026-12-03, kenny-wong: "Geyser Lizard ...
--      gone without a kill. Still showing reason that not understood"):
--        "dawn": a night-only NM (nightOnly below) gone between 04:00 and 19:59 Vana'diel time, sent away by its script
--        "idle" (with "idle": seconds): nobody fought it for its idle despawn time (xi.mobMod.IDLE_DESPAWN), which the
--           engine counts from its spawn and from the end of each fight
--        "weather": an NM that leaves with its weather (weatherBound below) gone in other weather than it spawned in
--   {"t":time,"e":"slain","id":NM id,"zone":...,"name":NM name,"player":"Kenny","mine":1}
--      (2026-12-06, kenny-wong: "also show I die from this NM history") your character (a player who is not a bot)
--      died while an NM held hate toward it (getNotorietyList) or had it as its target; the one targeting it first;
--      plus j, l, sj, sl (2.84.0): its jobs and levels when it died
--   {"t":time,"e":"ph","id":placeholder id,"zone":...,"name":placeholder name,"nm":NM id,"nmname":...,"roll":...}
--      roll: pop (the NM comes in its place), miss (no luck), cooldown (the NM's cooldown still runs), up (the NM is
--      up already). Only placeholders xi.mob.phOnDespawn handles; a spawn slot's own lottery shows as the NM's spawn.
-- Spawn, death, drop and despawn come from listeners put once on every NM nm_status.lua finds (the open world's NMs, not the
-- ones a battlefield or instance makes later). When the file passes 1 MB it is renamed nm_events.jsonl.1 (the one
-- before that is dropped), so the log never grows without end.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('nm_events')

local maxBytes   = 1024 * 1024
local deathQuiet = 120 -- seconds: the despawn that follows a death is not logged again

-- (2026-12-03, kenny-wong: "show left at dawn for those") NMs whose scripts despawn them when the night ends: the
-- Gusgen Mines ghosts at 06:00, Haty and Bendigeit Vran at 05:00, Elel and the Xolotl adds at 04:00. Some also leave
-- at night (a weather or moon change), so a despawn says dawn only by day.
local nightOnly =
{
    ['Asphyxiated_Amsel']     = true,
    ['Bendigeit_Vran']        = true,
    ['Burned_Bergmann']       = true,
    ['Crushed_Krause']        = true,
    ['Elel']                  = true,
    ['Haty']                  = true,
    ['Pulverized_Pfeffer']    = true,
    ['Smothered_Schmidt']     = true,
    ['Wounded_Wurfel']        = true,
    ['Xolotls_Hound_Warrior'] = true,
    ['Xolotls_Sacrifice']     = true,
}

-- (2026-12-03) NMs whose scripts despawn them when the weather turns away from theirs (outside a fight): a despawn
-- in other weather than they spawned in says so. Elel (night-only) also leaves when its dark weather ends.
local weatherBound =
{
    ['Bayawak']          = true,
    ['Dahu']             = true,
    ['Dosetsu_Tree']     = true,
    ['Elel']             = true,
    ['Habrok']           = true,
    ['King_Vinegarroon'] = true,
    ['Kreutzet']         = true,
    ['Odqan']            = true,
    ['Toxic_Tamlyn']     = true,
}

xi = xi or {}
xi.nmEvents = xi.nmEvents or {}
xi.nmEvents.file = 'log/nm_events.jsonl' -- (relative to the server folder; the tests point it elsewhere)

local attached  = false
local diedAt    = {} -- mob id -> when it died
local goneAt    = {} -- mob id -> when its last despawn was logged
local upAt      = {} -- mob id -> when it spawned
local quietAt   = {} -- mob id -> when it last spawned or left a fight (the idle despawn timer starts then)
local fighting  = {} -- mob id -> true while it is engaged
local weatherAt = {} -- mob id -> the weather when it spawned

local jobNames = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG',
    'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN' }

-- Appends one event: fields is a list of { key, value } (numbers as integers, the rest as text)
function xi.nmEvents.write(fields)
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

    local out = io.open(xi.nmEvents.file, 'a')
    if out == nil then
        return false
    end

    if out:seek('end') > maxBytes then
        out:close()
        local old = string.format('%s.1', xi.nmEvents.file)
        os.remove(old)
        os.rename(xi.nmEvents.file, old)
        out = io.open(xi.nmEvents.file, 'a')
        if out == nil then
            return false
        end
    end

    out:write(string.format('{%s}\n', table.concat(parts, ',')))
    out:close()
    return true
end

-- The player behind an entity: itself, or the master of a squad member (trust) or pet. Nil for anything else.
function xi.nmEvents.owner(entity)
    if entity == nil then
        return nil
    end

    local objType = entity:getObjType()
    if objType == xi.objType.TRUST or objType == xi.objType.PET then
        entity = entity:getMaster()
        if entity == nil then
            return nil
        end

        objType = entity:getObjType()
    end

    if objType ~= xi.objType.PC then
        return nil
    end

    return entity
end

-- True when the player is a bot (a simulated player of the living world; never on a server without bots)
function xi.nmEvents.isBot(player)
    local okBot, isBot = pcall(BotIsBot, player:getID())
    return okBot and isBot == true
end

-- 1 when the entity is you: a player who is not a bot, or a squad member (trust) or pet whose master is one; else 0
function xi.nmEvents.you(entity)
    local player = xi.nmEvents.owner(entity)
    if player == nil or xi.nmEvents.isBot(player) then
        return 0
    end

    return 1
end

-- Your character behind a kill or drop: the entity's player when that is not a bot, or (2.65.2, user 2026-12-13: "I
-- just killed Demonic Tiphia why it is not showing killed", the last blow was a party bot's) the first player who
-- is not a bot in the party or alliance of a bot (or of its squad member or pet). Nil when there is none.
function xi.nmEvents.yours(entity)
    local player = xi.nmEvents.owner(entity)
    if player == nil then
        return nil
    end

    if not xi.nmEvents.isBot(player) then
        return player
    end

    for _, member in ipairs(player:getAlliance() or {}) do
        if member:getObjType() == xi.objType.PC and not xi.nmEvents.isBot(member) then
            return member
        end
    end

    return nil
end

-- 1 when a kill or drop is yours (xi.nmEvents.yours finds your character); else 0
function xi.nmEvents.mine(entity)
    return xi.nmEvents.yours(entity) ~= nil and 1 or 0
end

-- (2.135.0) The names of the bots in a player's party or alliance
function xi.nmEvents.team(player)
    local names = {}
    for _, member in ipairs(player:getAlliance() or {}) do
        if member:getObjType() == xi.objType.PC and xi.nmEvents.isBot(member) then
            table.insert(names, member:getName())
        end
    end

    return names
end

-- (2.84.0) Adds a player's main job and level and support job and level to an event's fields: j, l, sj, sl ("" and
-- 0 without a support job)
function xi.nmEvents.addJobs(fields, player)
    local sub = jobNames[player:getSubJob()]
    table.insert(fields, { 'j', jobNames[player:getMainJob()] or '?' })
    table.insert(fields, { 'l', player:getMainLvl() })
    table.insert(fields, { 'sj', sub or '' })
    table.insert(fields, { 'sl', sub ~= nil and player:getSubLvl() or 0 })
    return fields
end

-- Puts the spawn, death, drop and despawn listeners on every NM, once
function xi.nmEvents.attach()
    if attached then
        return false
    end

    attached = true
    for _, id in ipairs(xi.nmStatus.ids()) do
        local mob = GetMobByID(id)
        if mob ~= nil then
            mob:addListener('SPAWN', 'NM_EVENTS_SPAWN', function(nm)
                local pos   = nm:getPos()
                local now   = GetSystemTime()
                local nmId  = nm:getID()
                diedAt[nmId]    = nil
                upAt[nmId]      = now
                quietAt[nmId]   = now
                fighting[nmId]  = nil
                weatherAt[nmId] = nm:getWeather()
                xi.nmEvents.write({ { 't', now }, { 'e', 'spawn' }, { 'id', nmId },
                    { 'zone', nm:getZoneID() }, { 'name', nm:getName() }, { 'lvl', nm:getMainLvl() },
                    { 'x', pos.x }, { 'z', pos.z } })
            end)

            mob:addListener('ENGAGE', 'NM_EVENTS_ENGAGE', function(nm)
                fighting[nm:getID()] = true
            end)

            mob:addListener('DISENGAGE', 'NM_EVENTS_DISENGAGE', function(nm)
                fighting[nm:getID()] = nil
                quietAt[nm:getID()]  = GetSystemTime()
            end)

            mob:addListener('DEATH', 'NM_EVENTS_DEATH', function(nm, killer)
                local now = GetSystemTime()
                local by, who = '', ''
                if killer ~= nil then
                    local objType = killer:getObjType()
                    local master  = killer:getMaster()
                    by = killer:getName()
                    if objType == xi.objType.PC then
                        local okBot, isBot = pcall(BotIsBot, killer:getID())
                        who = (okBot and isBot) and 'bot' or 'you'
                    elseif objType == xi.objType.TRUST then
                        who = 'squad'
                    elseif objType == xi.objType.PET then
                        who = 'pet'
                        by  = master ~= nil and string.format('%s (%s)', master:getName(), killer:getName()) or by
                    else
                        who = 'mob'
                    end
                end

                diedAt[nm:getID()] = now
                if xi.nmStatus.died then
                    pcall(xi.nmStatus.died, nm:getID(), now)
                end

                local pos    = nm:getPos()
                local yours  = xi.nmEvents.yours(killer)
                local fields = { { 't', now }, { 'e', 'death' }, { 'id', nm:getID() }, { 'zone', nm:getZoneID() },
                    { 'name', nm:getName() }, { 'by', by }, { 'who', who }, { 'mine', yours ~= nil and 1 or 0 },
                    { 'x', pos.x }, { 'z', pos.z } }
                if yours ~= nil then
                    -- (the jobs are a help: the kill is logged without them when they cannot be read)
                    table.insert(fields, { 'me', yours:getName() })
                    local more = {}
                    if pcall(xi.nmEvents.addJobs, more, yours) then
                        for _, field in ipairs(more) do
                            table.insert(fields, field)
                        end
                    end

                    local okTeam, team = pcall(xi.nmEvents.team, yours)
                    if okTeam and #team > 0 then
                        table.insert(fields, { 'with', table.concat(team, ',') })
                    end
                end

                xi.nmEvents.write(fields)
            end)

            mob:addListener('TREASUREPOOL', 'NM_EVENTS_DROP', function(nm, player, itemId)
                xi.nmEvents.write({ { 't', GetSystemTime() }, { 'e', 'drop' }, { 'id', nm:getID() },
                    { 'zone', nm:getZoneID() }, { 'name', nm:getName() }, { 'item', itemId },
                    { 'to', player ~= nil and player:getName() or '' }, { 'mine', xi.nmEvents.mine(player) } })
            end)

            mob:addListener('DESPAWN', 'NM_EVENTS_DESPAWN', function(nm)
                local now  = GetSystemTime()
                local nmId = nm:getID()
                -- (a death is followed by a despawn, and the engine may say despawn twice)
                if
                    now - (diedAt[nmId] or 0) < deathQuiet or
                    now - (goneAt[nmId] or 0) < 5
                then
                    return
                end

                goneAt[nmId] = now
                local fields = { { 't', now }, { 'e', 'despawn' }, { 'id', nmId }, { 'zone', nm:getZoneID() },
                    { 'name', nm:getName() } }
                if upAt[nmId] then
                    table.insert(fields, { 'up', now - upAt[nmId] })
                end

                -- why it left, when that can be told: the night ended (a night-only NM by day), nobody fought it for
                -- its idle despawn time (the engine's timer from its spawn or its last fight), or the weather changed
                local hour = VanadielHour()
                local idle = nm:getMobMod(xi.mobMod.IDLE_DESPAWN)
                if nightOnly[nm:getName()] and hour >= 4 and hour < 20 then
                    table.insert(fields, { 'why', 'dawn' })
                elseif
                    idle > 0 and
                    not fighting[nmId] and
                    quietAt[nmId] and
                    now - quietAt[nmId] >= idle - 3
                then
                    table.insert(fields, { 'why', 'idle' })
                    table.insert(fields, { 'idle', idle })
                elseif
                    weatherBound[nm:getName()] and
                    weatherAt[nmId] and
                    nm:getWeather() ~= weatherAt[nmId]
                then
                    table.insert(fields, { 'why', 'weather' })
                end

                xi.nmEvents.write(fields)
            end)
        end
    end

    return true
end

-- (2026-12-06) Your character's death to an NM: logs a "slain" event for the NM that held hate toward it (or, when
-- none is on its list, the NM of its area that had it as its target). Bots are not logged. True when logged.
function xi.nmEvents.slain(player)
    if xi.nmEvents.you(player) == 0 then
        return false
    end

    local isNm = {}
    for _, id in ipairs(xi.nmStatus.ids()) do
        isNm[id] = true
    end

    local playerId = player:getID()
    local found    = nil
    local okList, list = pcall(function()
        return player:getNotorietyList()
    end)

    for _, mob in ipairs(okList and list or {}) do
        if isNm[mob:getID()] then
            local target = mob:getTarget()
            if target ~= nil and target:getID() == playerId then
                found = mob
                break
            end

            found = found or mob
        end
    end

    if found == nil then
        local zoneId = player:getZoneID()
        for _, id in ipairs(xi.nmStatus.ids()) do
            local mob = GetMobByID(id)
            if mob ~= nil and mob:isSpawned() and mob:getZoneID() == zoneId then
                local target = mob:getTarget()
                if target ~= nil and target:getID() == playerId then
                    found = mob
                    break
                end
            end
        end
    end

    if found == nil then
        return false
    end

    local fields = { { 't', GetSystemTime() }, { 'e', 'slain' }, { 'id', found:getID() },
        { 'zone', found:getZoneID() }, { 'name', found:getName() }, { 'player', player:getName() }, { 'mine', 1 } }
    pcall(xi.nmEvents.addJobs, fields, player)
    return xi.nmEvents.write(fields)
end

-- (for the tests) forget the listeners and the deaths seen
function xi.nmEvents.reset()
    attached  = false
    diedAt    = {}
    goneAt    = {}
    upAt      = {}
    quietAt   = {}
    fighting  = {}
    weatherAt = {}
end

m:addOverride('xi.mob.phOnDespawn', function(ph, phNmId, chance, cooldown, params)
    -- (only a real placeholder of the NM is logged: the one phOnDespawn finds in the NM script's phList, which maps a
    -- placeholder's id to its NM's id or to a list of them; phNmId may be one NM's id or a list)
    local first   = GetMobByID(type(phNmId) == 'table' and phNmId[1] or phNmId)
    local zoneObj = first ~= nil and xi.zones ~= nil and xi.zones[first:getZoneName()] or nil
    local nmObj   = zoneObj ~= nil and zoneObj.mobs ~= nil and zoneObj.mobs[first:getName()] or nil
    local target  = nmObj ~= nil and nmObj.phList ~= nil and nmObj.phList[ph:getID()] or nil
    if target == nil then
        return super(ph, phNmId, chance, cooldown, params)
    end

    local now    = GetSystemTime()
    local nm     = GetMobByID(type(target) == 'table' and target[1] or target)
    local wasUp  = nm ~= nil and nm:isSpawned()
    local cooled = nm ~= nil and nm:getLocalVar('pop') > now
    local result = super(ph, phNmId, chance, cooldown, params)
    if nm == nil then
        return result
    end

    local roll = 'miss'
    if result then
        roll = 'pop'
    elseif wasUp then
        roll = 'up'
    elseif cooled then
        roll = 'cooldown'
    end

    local ok, err = pcall(xi.nmEvents.write, { { 't', now }, { 'e', 'ph' }, { 'id', ph:getID() },
        { 'zone', ph:getZoneID() }, { 'name', ph:getName() }, { 'nm', nm:getID() }, { 'nmname', nm:getName() },
        { 'roll', roll } })
    if not ok then
        print(string.format('[nm_events] could not log a placeholder: %s', tostring(err)))
    end

    return result
end)

m:addOverride('xi.player.onPlayerDeath', function(player)
    super(player)
    local ok, err = pcall(xi.nmEvents.slain, player)
    if not ok then
        print(string.format('[nm_events] could not log a death: %s', tostring(err)))
    end
end)

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    local ok, err = pcall(xi.nmEvents.attach)
    if not ok then
        print(string.format('[nm_events] could not watch the NMs: %s', tostring(err)))
    end

    return result
end)

return m
