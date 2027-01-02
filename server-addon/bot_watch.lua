-----------------------------------
-- World monitor server add-on (xifo-world-monitor): what the Bots tab's Watch view shows besides world_status.lua.
-- Nothing in the game changes: it only reads, and listens to what the bots say.
--
-- log/bot_work.jsonl, one JSON line for each thing a bot catches or makes, written at once:
--   {"t":time,"e":"fish","id":bot id,"n":bot name,"zone":zone id,"item":item id,"c":caught so far,"skill":fishing skill}
--      item: what came into its bag with the catch (65535: gil, 0: the server cannot say)
--   {"t":time,"e":"craft","id":...,"n":...,"zone":...,"craft":1 to 8,"skill":its level,"need":the recipe's level,
--    "item":what it makes,"q":how many a synthesis makes,"crystal":item id,"parts":"id,id,...","left":syntheses planned}
--   {"t":time,"e":"made","id":...,"s":the craft line's time,"item":item id,"k":how many came into its bag}
--   craft: 1 wood 2 smith 3 gold 4 cloth 5 leather 6 bone 7 alchemy 8 cook
-- They need the bots' plans (xi.worldStatus.plans); without them no such line is written. When the file passes 1 MB it is
-- renamed bot_work.jsonl.1 (the one before that is dropped).
--
-- world_status.lua asks it for:
--   xi.botWatch.work(id)    what a bot catches or makes now
--   xi.botWatch.says(now)   what bots said, shouted or told their party in the last seconds
--   xi.botWatch.kills(now)  the monsters that bots beat in the last seconds
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('world_monitor_bot_watch')

xi = xi or {}
xi.botWatch = xi.botWatch or {}
xi.botWatch.file = 'log/bot_work.jsonl' -- (relative to the server folder; the tests point it elsewhere)

local maxBytes    = 1024 * 1024
local botIdBase   = 16000000 -- bot characters have ids from here (bots.cpp), real players below
local keepSeconds = 30       -- a line said and a monster beaten go out with the status for this long
local mostSaid    = 60
local fishSkill   = 48       -- the fishing skill's id, in tenths of a level
local gilCatch    = 65535    -- a catch of gil in the fishing table
local fishTable   = 'modules/custom/lua/bots_craft_data'
local heardKinds  = { [0] = true, [1] = true, [4] = true } -- say, shout, party

local said   = {} -- { { n, t, id, ch, text }, ... } oldest first
local beaten = {} -- mob id -> when
local busy   = {} -- bot id -> what was seen of its task
local number = 0

-- Appends one line: fields is a list of { key, value } (numbers are written rounded). True when written.
function xi.botWatch.write(fields)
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

    local out = io.open(xi.botWatch.file, 'a')
    if out == nil then
        return false
    end

    if out:seek('end') > maxBytes then
        out:close()
        local old = string.format('%s.1', xi.botWatch.file)
        os.remove(old)
        os.rename(xi.botWatch.file, old)
        out = io.open(xi.botWatch.file, 'a')
        if out == nil then
            return false
        end
    end

    out:write(string.format('{%s}\n', table.concat(parts, ',')))
    out:close()
    return true
end

-- A bot said something (kind: 0 say, 1 shout, 4 party; the linkshell is left out)
function xi.botWatch.heard(id, kind, text)
    if not heardKinds[kind] or type(text) ~= 'string' or text == '' then
        return false
    end

    number = number + 1
    table.insert(said, { n = number, t = GetSystemTime(), id = id, ch = kind, text = text })
    if #said > mostSaid then
        table.remove(said, 1)
    end

    return true
end

function xi.botWatch.says(now)
    while said[1] and now - said[1].t > keepSeconds do
        table.remove(said, 1)
    end

    return said
end

-- A monster that a party with a bot in it beat
function xi.botWatch.killed(mob, player)
    if mob == nil or player == nil or player:getID() < botIdBase then
        return false
    end

    beaten[mob:getID()] = GetSystemTime()
    return true
end

function xi.botWatch.kills(now)
    local out = {}
    for id, at in pairs(beaten) do
        if now - at > keepSeconds then
            beaten[id] = nil
        else
            table.insert(out, { id = id, t = at })
        end
    end

    return out
end

-- Every line goes through the server's BotChat. It is there only after the modules are loaded, so the first tick puts
-- the listener on it, once: a second look at this file keeps the first listener.
function xi.botWatch.listen()
    if xi.botWatch.listening or type(BotChat) ~= 'function' then
        return false
    end

    xi.botWatch.listening = true
    local chat = BotChat
    BotChat = function(id, kind, text, ...)
        local sent = chat(id, kind, text, ...)
        if sent then
            pcall(xi.botWatch.heard, id, kind, text)
        end

        return sent
    end

    return true
end

-- How many a bot holds of each thing that can be caught in an area: { [item id] = count }
function xi.botWatch.bag(bot, zoneId)
    local okData, data = pcall(require, fishTable)
    local bag = {}
    for _, row in ipairs(okData and type(data) == 'table' and data.fishing and data.fishing[zoneId] or {}) do
        bag[row[1]] = row[1] == gilCatch and 0 or bot:getItemCount(row[1])
    end

    return bag
end

-- A look at a fishing bot: a line when it caught something since the last look
function xi.botWatch.fishing(bot, task, seen, now)
    local caught = task.caught or 0
    seen.skill = math.floor((bot:getCharSkillLevel(fishSkill) or 0) / 10)
    if seen.caught == nil then
        seen.caught, seen.bag = caught, xi.botWatch.bag(bot, task.zone)
        return
    end

    if caught <= seen.caught then
        return
    end

    local bag  = xi.botWatch.bag(bot, task.zone)
    local item = bag[gilCatch] and gilCatch or 0
    for id, count in pairs(bag) do
        if count > (seen.bag[id] or 0) then
            item = id
        end
    end

    seen.caught, seen.bag, seen.item = caught, bag, item
    xi.botWatch.write({ { 't', now }, { 'e', 'fish' }, { 'id', bot:getID() }, { 'n', bot:getName() },
        { 'zone', task.zone }, { 'item', item }, { 'c', caught }, { 'skill', seen.skill } })
end

-- A look at a crafting bot: a line for the recipe it starts, and one when what it makes came into its bag
function xi.botWatch.crafting(bot, task, seen, now)
    local recipe = task.recipe
    local count  = bot:getItemCount(recipe[5])
    seen.left = task.left or 0
    if seen.held == nil then
        seen.held, seen.start, seen.item, seen.made, seen.plan = count, now, recipe[5], 0, seen.left
        xi.botWatch.write({ { 't', now }, { 'e', 'craft' }, { 'id', bot:getID() }, { 'n', bot:getName() },
            { 'zone', bot:getZoneID() }, { 'craft', recipe[1] }, { 'skill', task.startLvl or 0 }, { 'need', recipe[2] },
            { 'item', recipe[5] }, { 'q', recipe[6] }, { 'crystal', recipe[3] },
            { 'parts', table.concat(recipe[4], ',') }, { 'left', seen.left } })
        return
    end

    if count > seen.held then
        seen.made = seen.made + count - seen.held
        xi.botWatch.write({ { 't', now }, { 'e', 'made' }, { 'id', bot:getID() }, { 's', seen.start },
            { 'item', recipe[5] }, { 'k', count - seen.held } })
    end

    seen.held = count
end

-- Looks at every bot that fishes or crafts (the server's tick, 2.4 s)
function xi.botWatch.look(now)
    local plans = nil
    if xi.worldStatus and xi.worldStatus.plans then
        plans = xi.worldStatus.plans()
    elseif xi.bots and type(xi.bots.plans) == 'table' then
        plans = xi.bots.plans
    end

    for id, st in pairs(plans and plans.state or {}) do
        local task = type(st) == 'table' and st.task or nil
        if task and (task.kind == 'fish' or task.kind == 'craft') then
            local bot = GetPlayerByID(id)
            if bot then
                if busy[id] == nil or busy[id].task ~= task then
                    busy[id] = { task = task }
                end

                busy[id].at = now
                pcall(task.kind == 'fish' and xi.botWatch.fishing or xi.botWatch.crafting, bot, task, busy[id], now)
            end
        end
    end

    for id, seen in pairs(busy) do
        if seen.at ~= now then
            busy[id] = nil
        end
    end
end

-- What a bot catches or makes now, for its row of the status: { caught, skill, item } or { made, left, plan, item };
-- nil when it does neither
function xi.botWatch.work(id)
    local seen = busy[id]
    if seen == nil then
        return nil
    end

    if seen.task.kind == 'fish' then
        return { caught = seen.caught or 0, skill = seen.skill, item = seen.item }
    end

    return { made = seen.made or 0, left = seen.left, plan = seen.plan, item = seen.item }
end

-- (for the tests) forget everything seen
function xi.botWatch.reset()
    said   = {}
    beaten = {}
    busy   = {}
end

m:addOverride('xi.mob.onMobDeathEx', function(mob, player, isKiller, isWeaponSkillKill)
    local result = super(mob, player, isKiller, isWeaponSkillKill)
    pcall(xi.botWatch.killed, mob, player)
    return result
end)

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    pcall(xi.botWatch.listen)
    local ok, err = pcall(xi.botWatch.look, GetSystemTime())
    if not ok then
        print(string.format('[world_monitor] could not watch the bots at work: %s', tostring(err)))
    end

    return result
end)

return m
