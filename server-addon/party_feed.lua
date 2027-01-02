-----------------------------------
-- World monitor server add-on (xifo-world-monitor): the Party chat feed (bottom of the World monitor's Local AI tab).
--
-- Each line a squad mate says in party chat or on the linkshell, and what you say to them, goes to
-- log/squad_chat_feed.log:
--   time<TAB>kind<TAB>channel<TAB>name<TAB>text
-- kind: ai (written by the chat helper's AI), line (a built-in line), call (a pull or skillchain call), you (your own
-- line to them). Kept to about 1 MB plus one older file (.1).
--
-- Where the lines come from:
--   * a server whose squad code calls the global squadChatLog(kind, name, text, channel) for every line: this file
--     defines it, and that is all.
--   * any other server (2.138.0): this listens to the functions the squad speaks through (xi.partyFeed.listen). Each
--     one still does its own work, with what it was given and what it gives back unchanged. Left out there: the lines
--     about juices and medicines, and the answers to a request ("sneak me"), which go straight to the game.
-----------------------------------
require('modules/module_utils')
-----------------------------------
local m = Module:new('world_monitor_party_feed')

local lookEvery = 30 -- seconds between two looks for a file the server loaded again
local nextLook  = 0

xi = xi or {}
xi.partyFeed = xi.partyFeed or {}
xi.partyFeed.file    = 'log/squad_chat_feed.log' -- (relative to the server folder; the tests point it elsewhere)
xi.partyFeed.maxSize = 1000000
xi.partyFeed.squad   = 'modules/custom/lua/squad.lua'
xi.partyFeed.ears    = xi.partyFeed.ears or {} -- [what is listened to] = the listener put there

function squadChatLog(kind, name, text, channel)
    if rawget(_G, '__SQUAD_TEST') ~= nil or text == nil or text == '' then
        return
    end

    pcall(function()
        local path  = xi.partyFeed.file
        local older = string.format('%s.1', path)
        local f     = io.open(path, 'a')
        if f == nil then
            return
        end

        if f:seek('end') > xi.partyFeed.maxSize then
            f:close()
            os.remove(older)
            os.rename(path, older)
            f = io.open(path, 'a')
            if f == nil then
                return
            end
        end

        f:write(string.format('%d\t%s\t%d\t%s\t%s\n', GetSystemTime(), kind, channel or xi.msg.channel.PARTY, name or '',
            (string.gsub(tostring(text), '[\t\r\n]', ' '))))
        f:close()
    end)
end

-- Does the squad code report its lines itself? Read once.
function xi.partyFeed.reported()
    if xi.partyFeed.reports == nil then
        local file = io.open(xi.partyFeed.squad, 'r')
        local text = file ~= nil and file:read('*a') or ''
        if file ~= nil then
            file:close()
        end

        xi.partyFeed.reports = string.find(text, 'squadChatLog(', 1, true) ~= nil
    end

    return xi.partyFeed.reports
end

-- where a function keeps the local called name: its number and value, nil when it does not use it
local function innerOf(fn, name)
    for i = 1, 255 do
        local found, value = debug.getupvalue(fn, i)
        if found == nil then
            return nil
        elseif found == name then
            return i, value
        end
    end

    return nil
end

-- Listens to holder[key]: ear(original, ...) is called in its place and returns what the original returns. Put on
-- again when the server loaded its file again. name: what the listener is kept as.
local function listenTo(holder, key, name, ear)
    local original = type(holder) == 'table' and rawget(holder, key) or nil
    if type(original) ~= 'function' or original == xi.partyFeed.ears[name] then
        return
    end

    xi.partyFeed.ears[name] = function(...)
        return ear(original, ...)
    end

    holder[key] = xi.partyFeed.ears[name]
end

-- The same for a function a file keeps to itself: found through one of its functions in holder that uses it
local function listenInside(holder, name, ear)
    for _, fn in pairs(type(holder) == 'table' and holder or {}) do
        local i, original = nil, nil
        if type(fn) == 'function' then
            i, original = innerOf(fn, name)
        end

        if type(original) == 'function' then
            if original ~= xi.partyFeed.ears[name] then
                xi.partyFeed.ears[name] = function(...)
                    return ear(original, ...)
                end

                debug.setupvalue(fn, i, xi.partyFeed.ears[name])
            end

            return
        end
    end
end

-- does the squad hear what you say in party chat (its chat is on and a mate is out)? fn: the squad's onPartyChat
local function squadHears(fn, player)
    for _, name in ipairs({ 'chatEnabled', 'chatHasActive' }) do
        local _, asks = innerOf(fn, name)
        if type(asks) == 'function' and not asks(player) then
            return false
        end
    end

    return not (xi.squad.visitor and xi.squad.visitor(player))
end

local function quiet()
    return type(xi.squad.quiet) == 'function' and xi.squad.quiet() and true or false
end

-- a mate's line in party chat or on the linkshell, said by the built-in lines or by the chat helper's AI
function xi.partyFeed.echoed(original, player, text, channel, name)
    pcall(function()
        squadChatLog(xi.squad.aiSaidAt == GetSystemTime() and 'ai' or 'line', name, text, channel)
    end)

    return original(player, text, channel, name)
end

-- a pull or skillchain call
function xi.partyFeed.called(original, player, mate, text)
    pcall(function()
        local name = mate ~= nil and SQUAD_CAMPX.nameOf(mate) or nil
        if name and not quiet() then
            squadChatLog('call', name, text, xi.msg.channel.PARTY)
        end
    end)

    return original(player, mate, text)
end

-- the small talk of squad_pack.lua
function xi.partyFeed.chatted(original, player, name, text)
    pcall(function()
        if not quiet() then
            squadChatLog('line', name, text, xi.msg.channel.PARTY)
        end
    end)

    return original(player, name, text)
end

-- what you say in party chat
function xi.partyFeed.youSaid(original, player, text)
    pcall(function()
        if squadHears(original, player) then
            squadChatLog('you', player:getName(), text, xi.msg.channel.PARTY)
        end
    end)

    return original(player, text)
end

-- what you say on the linkshell: true when it went to the mates
function xi.partyFeed.youSaidOnShell(original, player, text)
    local went = original(player, text)
    if went then
        pcall(function()
            squadChatLog('you', player:getName(), text, xi.msg.channel.LINKSHELL)
        end)
    end

    return went
end

-- a built-in line on the linkshell: true when it was said
function xi.partyFeed.shellSaid(original, player, mate, text)
    local said = original(player, mate, text)
    if said then
        pcall(function()
            squadChatLog('line', mate.name, text, xi.squad.shell.channel(player) or xi.msg.channel.LINKSHELL)
        end)
    end

    return said
end

-- an AI answer on the linkshell, said by the mate's own character: true when it was said
function xi.partyFeed.bodySaid(original, player, name, text)
    local said = original(player, name, text)
    if said then
        pcall(function()
            squadChatLog('ai', name, text, xi.squad.shell.channel(player) or xi.msg.channel.LINKSHELL)
        end)
    end

    return said
end

-- Puts the listeners on (the server's tick: the squad's files are all loaded by then). Nothing on a server that reports
-- its lines itself, or without a squad.
function xi.partyFeed.listen(now)
    if now < nextLook or type(xi.squad) ~= 'table' or xi.partyFeed.reported() then
        return false
    end

    nextLook = now + lookEvery

    listenTo(_G, 'squadPartyEcho', 'echo', function(...)
        return xi.partyFeed.echoed(...)
    end)

    listenTo(xi.squad, 'onPartyChat', 'you', function(...)
        return xi.partyFeed.youSaid(...)
    end)

    listenTo(xi.squad, 'shellToAI', 'youOnShell', function(...)
        return xi.partyFeed.youSaidOnShell(...)
    end)

    listenTo(xi.squad.shell, 'say', 'shell', function(...)
        return xi.partyFeed.shellSaid(...)
    end)

    listenTo(xi.squad.shell, 'sayReal', 'body', function(...)
        return xi.partyFeed.bodySaid(...)
    end)

    listenTo(rawget(_G, 'SQUAD_CAMPX'), 'say', 'call', function(...)
        return xi.partyFeed.called(...)
    end)

    listenInside(xi.squad, 'campSay', function(...)
        return xi.partyFeed.called(...)
    end)

    listenInside(xi.squad.pack, 'sayNow', function(...)
        return xi.partyFeed.chatted(...)
    end)

    return true
end

m:addOverride('xi.server.onTimeServerTick', function(...)
    local result = super(...)
    pcall(xi.partyFeed.listen, GetSystemTime())
    return result
end)

return m
