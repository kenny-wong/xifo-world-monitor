-----------------------------------
-- World monitor server add-on (xifo-world-monitor): the Party chat feed (bottom of the World monitor's Local AI tab).
--
-- The XIFO custom server's squad code calls squadChatLog(kind, name, text, channel) for every line a squad mate says
-- in party chat or on the linkshell, and for what you say to them (squad.lua, squad_juice.lua, squad_meds.lua,
-- squad_pack.lua, squad_requests.lua, squad_shell.lua). squad.lua defines it as doing nothing; this file makes it
-- write each line to log/squad_chat_feed.log:
--   time<TAB>kind<TAB>channel<TAB>name<TAB>text
-- kind: ai (written by the chat helper's AI), line (a built-in line), call (a pull or skillchain call), you (your own
-- line to them). Kept to about 1 MB plus one older file (.1).
--
-- A server whose squad code never calls squadChatLog (plain XIFO) has no lines to give: the feed stays empty.
-- Not a module of overrides: it sets the global squadChatLog when the map server loads it (after squad.lua, as it is
-- in modules/custom/late).
-----------------------------------
xi = xi or {}
xi.partyFeed = xi.partyFeed or {}
xi.partyFeed.file    = 'log/squad_chat_feed.log' -- (relative to the server folder; the tests point it elsewhere)
xi.partyFeed.maxSize = 1000000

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
