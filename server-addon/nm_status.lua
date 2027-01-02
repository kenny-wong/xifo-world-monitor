-----------------------------------
-- XI: Forever Offline (2026-12-03, kenny-wong: "show their live data in server if it is started. Like are they
-- spawned, when to spawn, cooldown"): live NM state for the World monitor's NMs tab (xifo-world-monitor server add-on).
--
-- While the NMs tab is open the World monitor writes the time (unix seconds) into log/nm_status.want. While that is less
-- than a minute old, this writes log/nm_status.json every 10 s:
--   { "time": t, "every": 10, "nms": [ [id, up, hpp, x, z, respawn, cooldown, lvl, maxhp], ... ],
--     "ph": [ [id, up, x, z, name], ... ] }
--   * up: 1 when the NM is spawned, else 0. hpp, x, z (its position), lvl and maxhp only when it is up, else 0.
--   * respawn: seconds before the area spawns it (its own timer, after the Timed NM wait scale), 0 when none runs.
--   * cooldown: seconds before a placeholder may roll it again (the spawn slot's cooldown, or the 'pop' local
--     variable of xi.mob.phOnDespawn), 0 when none runs. (2.138.0) A map server that cannot say a spawn slot's
--     cooldown: it is counted here from the NM's death (xi.nmStatus.died, called by nm_events.lua), with the lengths
--     the World monitor writes into log/nm_cooldowns.txt ("id seconds" a line) and the Lottery cooldown setting.
--     As in the map server, it is forgotten at a restart.
-- (2026-12-06, kenny-wong: "add placeholder current position in the mini map of NMs tab") "ph": the live state of
-- the lottery NMs' placeholders, whose mob ids the World monitor writes on the second line of the request file
-- (comma separated, from its NM data). up: 1 when spawned; x, z and its name (Tremor_Ram) only then, else 0 and
-- no name. Empty without that line.
-- NMs are the mobs the map server calls NMs (mob:isNM(), or mob:isTimedNM() where it has it), found once on the first
-- write. Nothing is read or written while the tab is closed. The file is written to a .tmp file and then renamed.
-- Adds that the map data marks notorious but that are not NMs a player hunts are left out (notAnNm below), so they fill
-- neither this file nor the NM log.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('nm_status')

local writeEvery = 10  -- seconds between two writes
local askedFor   = 60  -- seconds: the World monitor asks again every few seconds while the tab is open
local lastZone   = 300

xi = xi or {}
xi.nmStatus = xi.nmStatus or {}
xi.nmStatus.file = 'log/nm_status.json' -- (relative to the server folder; the tests point these elsewhere)
xi.nmStatus.want = 'log/nm_status.want'
xi.nmStatus.lengths = 'log/nm_cooldowns.txt'
xi.nmStatus.readyAt = xi.nmStatus.readyAt or {} -- [mob id] = when its slot's cooldown ends, for the NMs that died

local nmIds  = nil -- { mob id, ... }
local nextAt = 0
local phLine = nil -- the request file's placeholder line last read, and its ids
local phIds  = {}

-- (2026-12-03, kenny-wong: "why so much and it filled up the NM history") mobs flagged notorious that are not NMs:
-- the Strays a Promyvion Memory Receptacle pops every 2-6 minutes, and every 10-20 s while it fights (about 60 ids a
-- floor zone), and the Slave Globes the Mother Globe NM calls in The Shrine of Ru'Avitau
local notAnNm =
{
    ['Slave_Globe']   = true,
    ['Stray']         = true,
    ['Stray_Seether'] = true,
    ['Stray_Weeper']  = true,
}

local function collect()
    local out = {}
    for zoneId = 0, lastZone do
        local okZone, zone = pcall(GetZone, zoneId)
        if okZone and zone ~= nil then
            local okMobs, mobs = pcall(function()
                return zone:getMobs()
            end)

            for _, mob in ipairs(okMobs and mobs or {}) do
                local okNm, isNm = pcall(function()
                    return mob:isNM()
                end)

                if not (okNm and isNm) then
                    okNm, isNm = pcall(function()
                        return mob:isTimedNM()
                    end)
                end

                if okNm and isNm and not notAnNm[mob:getName()] then
                    table.insert(out, mob:getID())
                end
            end
        end
    end

    table.sort(out)
    return out
end

-- (2.138.0) An NM died: notes when its spawn slot's cooldown ends. Returns that time, nil without a cooldown.
function xi.nmStatus.died(id, now)
    xi.nmStatus.readyAt[id] = nil
    local file = io.open(xi.nmStatus.lengths, 'r')
    if file == nil then
        return nil
    end

    local length = nil
    for line in file:lines() do
        local mobId, seconds = line:match('^(%d+) (%d+)')
        if tonumber(mobId) == id then
            length = tonumber(seconds)
        end
    end

    file:close()
    local rate = xi.settings and xi.settings.main and tonumber(xi.settings.main.NM_LOTTERY_COOLDOWN) or 1
    if length ~= nil then
        xi.nmStatus.readyAt[id] = now + math.floor(length * (rate < 0 and 1 or rate))
    end

    return xi.nmStatus.readyAt[id]
end

-- one NM's row: [id, up, hpp, x, z, respawn, cooldown, lvl, maxhp]
local function row(mob, now)
    if mob:isSpawned() then
        local pos = mob:getPos()
        return string.format('[%d,1,%d,%d,%d,0,0,%d,%d]', mob:getID(), mob:getHPP(), math.floor(pos.x + 0.5),
            math.floor(pos.z + 0.5), mob:getMainLvl(), mob:getMaxHP())
    end

    local respawn = 0
    local okRespawn, left = pcall(function()
        return mob:getRespawnTime()
    end)

    if okRespawn and type(left) == 'number' and left > 0 then
        respawn = left
    end

    local cooldown = math.max(mob:getLocalVar('pop') - now, 0)
    local okSlot, slotLeft = pcall(function()
        return mob:getLotteryCooldown()
    end)

    if not okSlot then
        slotLeft = (xi.nmStatus.readyAt[mob:getID()] or 0) - now
    end

    if type(slotLeft) == 'number' and slotLeft > cooldown then
        cooldown = slotLeft
    end

    return string.format('[%d,0,0,0,0,%d,%d,0,0]', mob:getID(), respawn, cooldown)
end

function xi.nmStatus.tick(now)
    if now < nextAt then
        return false
    end

    nextAt = now + writeEvery

    local wantFile = io.open(xi.nmStatus.want, 'r')
    if wantFile == nil then
        return false
    end

    local asked = tonumber(wantFile:read('*l') or '') or 0
    local idLine = wantFile:read('*l') or ''
    wantFile:close()
    if now - asked > askedFor then
        return false
    end

    if idLine ~= phLine then
        phLine = idLine
        phIds  = {}
        for id in idLine:gmatch('%d+') do
            table.insert(phIds, tonumber(id))
        end
    end

    local rows = {}
    for _, id in ipairs(xi.nmStatus.ids()) do
        local mob = GetMobByID(id)
        if mob ~= nil then
            local ok, text = pcall(row, mob, now)
            if ok then
                table.insert(rows, text)
            end
        end
    end

    local phRows = {}
    for _, id in ipairs(phIds) do
        local mob = GetMobByID(id)
        if mob ~= nil then
            local ok, text = pcall(function()
                if not mob:isSpawned() then
                    return string.format('[%d,0,0,0]', id)
                end

                local pos = mob:getPos()
                return string.format('[%d,1,%d,%d,"%s"]', id, math.floor(pos.x + 0.5), math.floor(pos.z + 0.5),
                    mob:getName())
            end)

            if ok then
                table.insert(phRows, text)
            end
        end
    end

    local tmp = string.format('%s.tmp', xi.nmStatus.file)
    local out = io.open(tmp, 'w')
    if out == nil then
        return false
    end

    out:write(string.format('{"time":%d,"every":%d,"nms":[%s],\n"ph":[%s]}', now, writeEvery, table.concat(rows, ',\n'),
        table.concat(phRows, ',')))
    out:close()
    os.remove(xi.nmStatus.file)
    os.rename(tmp, xi.nmStatus.file)
    return true
end

-- The NMs' mob ids, found once (nm_events.lua puts its listeners on these)
function xi.nmStatus.ids()
    nmIds = nmIds or collect()
    return nmIds
end

-- (for the tests) forget the NM list and the last write
function xi.nmStatus.reset()
    nmIds  = nil
    nextAt = 0
    phLine = nil
    phIds  = {}
end

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    local ok, err = pcall(xi.nmStatus.tick, GetSystemTime())
    if not ok then
        print(string.format('[nm_status] could not write the NM status: %s', tostring(err)))
        nextAt = GetSystemTime() + 60
    end

    return result
end)

return m
