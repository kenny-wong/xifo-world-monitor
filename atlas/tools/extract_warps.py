"""The teleporters, portals, ladders and doors of the game that are no plain zone line.

The porters of Delkfutt's Tower, the portals of Ru'Hmet, the doors of Ru'Avitau and many more are events: you step on a
spot (or click it), and the event moves you. So they are in no list of zone lines. This runs each area's own script with a
stand-in player who steps on every such spot and clicks every such door, and notes where it is sent:
  * to another area: the script itself says where (player:setPos with an area);
  * inside the area: only the game's event file says where (opcode 0x47 moves the player: x, z, height, heading).

Writes public/game/warps.json:
    {zone: {"exits": [[to, map, px, py, grid, kind, there], ...], "ways": [[kind, [map, px, py, grid], there], ...]}}
        exits: to another area, as in exits.json; there: the place you come out at, or null when that area has no map
        ways: to another map of the same area, as in ways.json, but each only from the first place to the second
        kind: "warp", "walk1" (a door, a ladder) or "lift1"
        there: [map, px, py, grid], or [map] alone where it is not always the same spot
and public/game/rides.json, for the routes (public/js/rides.js), with those that stay on one map too:
    {zone: [{"at": [x, y, z, map, grid], "to": area, "land": [x, y, z, map, grid], "kind", "need", "note"}, ...]}
        x, y, z: in the game (y null: not known); map and grid null where the area has no map
        kind: "warp", "door", "ladder", "lift" or "boat"
        need: what you must have (NEEDS below), note: what you do there, or "random" (NOTES below); left out when neither

    python tools/extract_warps.py [--server <server folder>] [--out <folder>] [--jobs 6]      (some seconds)

Needs lupa, and the FFXI client (the kit's config.json ffxi_client_dir). What exits.json and ways.json have already is left
out, so run it after extract_points.py and extract_ways.py, and when the server's area scripts change.
"""
import argparse
import gzip
import json
import math
import os
import re
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'public', 'game')

EVENTS = (5820, 84735)          # file number of an area's events: + its id, below 256 and from 256 on
MOVE = 0x47                     # the opcode that moves the player
SELF = 0x7FFFFFF0               # the events the area itself starts
KNOWN = (20, 14)               # picture units: nearer than this to an exit or a way that is marked already, it is the same one
NEAR = 6                        # yalms: two spots to the same place this near are one
# people who send you somewhere for a fee, an errand or an event, and areas that only exist while a fight or a game is on
PEOPLE = {'Domenic', 'Mapitoto', 'Afdeen', 'Tonasav', 'Pacomart', 'Kaduru-Haiduru', 'Shihu-Danhu', 'Pursuivant',
          'Rakano-Marukano', 'Mythily', 'Beriphaule', 'Gate_Chocobo_Circuit', 'Mog_Dinghy', 'Pagnelle', 'Machu-Kuchu',
          'Komulili', 'Tonana', 'Pattsu-Yabittsu', 'Faurie', 'Rune_of_Transfer', 'Runic_Lamp'}
TELEPORTERS = re.compile('Spatial_Displacement|Dimensional_Portal|Auroral_Updraft|Transcendental|Vertical_Transit|Entwined_Roots|Radiant_Aureole')
FLOORS = re.compile('Vertical_Transit_Device|Entwined_Roots')   # (a menu of floors: a plain event, but it moves you)
LADDERS = {27: 11}              # Phomiuna Aqueducts: the climb is event n, the event that puts you at its end n - 11
# what the scripts do not tell the stand-in
WRONG = {(50, 52, 237.4, 316.8),        # Whitegate's gate to Wajaom Woodlands: its script tells the two gates by where you stand
         (158, 158, 256.0, 256.0)}      # the lift of Upper Delkfutt's Tower: its first event ends half way down the shaft
BY_HAND = {158: [[158, [1, 256.0, 256.0, 'H-8'], 'lift1', [6, 302.2, 255.9, 'I-8']]]}     # (its last event: -300, 20 to 317.7, 20.1)

# ---- for the routes ----
RIDES_BY_HAND = {158: [{'at': [-300.0, -143.7, 20.0, 1, 'H-8'], 'to': 158, 'land': [317.7, 16.0, 20.1, 6, 'I-8'], 'kind': 'lift',
                        'need': 'delkfutt'}],
                 # (the second line of the menu there, after the mission Sheltering Doubt)
                 25: [{'at': [-544.3, -33.3, 358.0, 0, 'D-6'], 'to': 29, 'land': [729.7, -20.3, 407.2, 2, 'M-9'], 'kind': 'warp', 'note': 'cop'}]}
# what the stand-in who has nothing is refused, by area and where it leads: a key item (the monitor knows whether you hold
# it: delkfutt, brands, pioneer) or the story's progress (it does not know)
NEEDS = {(158, 158): 'delkfutt', (184, 158): 'delkfutt', (257, 260): 'pioneer', (260, 257): 'pioneer',
         **{pair: 'cop' for pair in ((102, 33), (108, 33), (117, 33), (14, 16), (14, 18), (14, 20), (35, 36), (35, 34))}}
BRANDS = (35, 420.0, 380.0)     # Ru'Hmet: with both brands that spot leads here
# what anyone can do there: trade a Giant Scale, click the Pincerstone first, carry the plate you are given in the area,
# beat the Memory Receptacle
NOTES = {29: 'scale', 30: 'scale', 274: 'plate', 16: 'stream', 18: 'stream', 20: 'stream', 22: 'stream'}
# (Ru'Aun's portals between the big islands: shut until someone clicks the Pincerstone)
PINCER = ((165.88, -350.782), (267.662, -274.356), (377.808, 64.638), (343.641, 169.781), (55.273, 379.291), (-55.28, 379.287),
          (-343.647, 169.776), (-377.806, 64.631), (-267.659, -274.364), (-165.88, -350.782))
BOATS = {(257, 260), (260, 257)}
# not for a route: where a fight or a game decides (Temenos, Apollyon, La'Loff), a trade or a stone you may not have, a door
# that is the way back to where you came from, a turn at the gate of the chateau, Leafallia (the planner has that way already)
NO_RIDE = {(37, 37), (38, 38), (38, 33), (36, 36), (180, 130), (126, 255), (11, 13), (12, 106), (31, 29), (31, 30), (231, 231), (267, 281)}
SAME_WAY = (100, 30)            # yalms: a zone line this near that lands you this near is the same way
UNSTABLE = re.compile(r'unstableDisplacementTrigger\(player, npc, (\d+)\)')

SANDBOX = r'''
local server, read, first, all_ids = ...
xi = {}
local unknown = {}
local U = setmetatable({}, unknown)
unknown.__index = function() return U end
unknown.__call = function() return U end
unknown.__newindex = function() end
for _, op in ipairs({ '__add', '__sub', '__mul', '__div', '__mod', '__unm', '__pow' }) do unknown[op] = function() return 0 end end
unknown.__concat = function() return '' end
unknown.__lt = function() return false end
unknown.__le = function() return false end
unknown.__len = function() return 0 end

local default = true
local out = nil
local vars = {}
local where = { 0, 0, 0 }

local function number_of(v) return type(v) == 'number' and v or nil end
local methods = {
    startOptionalCutscene = function(_, id) out.events[#out.events + 1] = { number_of(id), true } end,
    startEvent = function(_, id) out.events[#out.events + 1] = { number_of(id), false } end,
    startCutscene = function(_, id) out.events[#out.events + 1] = { number_of(id), false } end,
    setPos = function(_, x, y, z, _, zone)
        if type(x) == 'table' and x ~= U then x, y, z, _, zone = unpack(x) end
        if number_of(x) and number_of(zone) then out.moves[#out.moves + 1] = { zone, x, y, z } end
    end,
    setCharVar = function(_, k, v) vars[k] = v end,
    setLocalVar = function(_, k, v) vars[k] = v end,
    getCharVar = function(_, k) return vars[k] or 0 end,
    getLocalVar = function(_, k) return vars[k] or 0 end,
    getXPos = function() return where[1] end,
    getYPos = function() return where[2] end,
    getZPos = function() return where[3] end,
    getPos = function() return { x = where[1], y = where[2], z = where[3], rot = 0 } end,
    getAnimation = function() return 0 end,
    checkDistance = function() return 1 end,
    getMainLvl = function() return 99 end,
    getNation = function() return 0 end,
    isPC = function() return true end,
}
local player = setmetatable({}, { __index = function(_, k)
    return methods[k] or function() return default end
end })

local function npc_at(id, x, y, z)
    return setmetatable({}, { __index = function(_, k)
        if k == 'getID' then return function() return id end end
        if k == 'getXPos' then return function() return x end end
        if k == 'getYPos' then return function() return y end end
        if k == 'getZPos' then return function() return z end end
        if k == 'getAnimation' then return function() return xi.animation and xi.animation.OPEN_DOOR or 8 end end
        return function() return default end
    end })
end
GetNPCByID = function(id) return npc_at(id, 0, 0, 0) end
GetMobByID = GetNPCByID
GetPlayerByID = function() return player end
switch = function(value)
    return { caseof = function(_, cases)
        local f = cases[value] or cases.default
        if f then return f(value) end
    end }
end
utils = U
npcUtil = U
local high = false
math.randomInt = function(a, b) return high and (b or a) or (b and a or 1) end
math.randomFloat = function(a) return a or 0 end
require = function() return U end

local now = nil
GetFirstID = function(name) return first(now, name) end
GetTableOfIDs = function(name, n, off)
    local list = {}
    for i = 1, 60 do list[i] = (first(now, name) or 0) + i - 1 end
    return list
end
zones = setmetatable({}, { __index = function(t, id)
    local source = read(id)
    if not source then return U end
    local before = now
    now = id
    rawset(t, id, setmetatable({}, unknown))
    local f = loadstring(source, 'IDs')
    if f then pcall(f) end
    now = before
    return rawget(t, id)
end })
setmetatable(_G, { __index = function(_, k) return U end })

local api = {}
function api.luck(up) high = up end
function api.enum(source) local f = loadstring(source); if f then pcall(f) end end
function api.ready()
    setmetatable(xi, { __index = function() return U end })
    -- (a memory stream: open once its receptacle is beaten, so not for the one who has nothing)
    xi.promyvion = setmetatable({ handlePortal = function(player, _, id)
        if default then player:startOptionalCutscene(id) end
    end }, { __index = function() return U end })
end

-- every spot of the area's script: calls found(id, x, y, z, high)
function api.load(source)
    local f = loadstring(source)
    if not f then return nil end
    local ok, object = pcall(f)
    return ok and type(object) == 'table' and object or nil
end
function api.areas(object, found)
    local zone = setmetatable({}, { __index = function(_, k)
        if k == 'registerCuboidTriggerArea' then
            return function(_, id, x1, y1, z1, x2, y2, z2)
                if number_of(id) and number_of(z2) then found(id, (x1 + x2) / 2, math.max(y1, y2), (z1 + z2) / 2, true) end
            end
        elseif k == 'registerCylindricalTriggerArea' then
            return function(_, id, x, z) if number_of(id) and number_of(z) then found(id, x, 0, z, false) end end
        elseif k == 'registerSphericalTriggerArea' then
            return function(_, id, x, y, z) if number_of(id) and number_of(z) then found(id, x, y, z, true) end end
        end
        return function() return U end
    end })
    if object.onInitialize then pcall(object.onInitialize, zone) end
end

-- what happens: { events = { { id, teleporter? } }, moves = { { zone, x, y, z } } }
function api.step(object, id, x, y, z, as)
    default, vars, where, out = as, {}, { x, y, z }, { events = {}, moves = {} }
    local area = setmetatable({}, { __index = function(_, k)
        return function() return k == 'getTriggerAreaID' and id or U end
    end })
    if object.onTriggerAreaEnter then pcall(object.onTriggerAreaEnter, player, area) end
    return out
end
function api.click(object, id, x, y, z, px, py, pz, as)
    default, vars, where, out = as, {}, { px, py, pz }, { events = {}, moves = {} }
    if object.onTrigger then pcall(object.onTrigger, player, npc_at(id, x, y, z)) end
    return out
end
-- the event ends (right after the step or click: what that noted is still there)
function api.finish(object, event, option, id, x, y, z)
    out = { events = {}, moves = {} }
    if object.onEventFinish then pcall(object.onEventFinish, player, event, option, npc_at(id or 0, x or 0, y or 0, z or 0)) end
    return out
end
return api
'''


def event_moves(data):
    """{event id: [(x, y, z), ...]} of an event file: where the area's own events and its people's move the player.
    A file is a count, the sizes of its blocks, then the blocks: who it belongs to, a table of events (where each one
    starts, and its id), the numbers it uses, its code."""
    out = {}
    count, = struct.unpack_from('<I', data, 0)
    at = 4 + 4 * count
    for size in struct.unpack_from('<%dI' % count, data, 4):
        block = data[at:at + size]
        at += size
        if len(block) < 8:
            continue
        owner, events = struct.unpack_from('<II', block, 0)
        starts = struct.unpack_from('<%dH' % events, block, 8)
        ids = struct.unpack_from('<%dH' % events, block, 8 + 2 * events)
        p = 8 + 4 * events
        n, = struct.unpack_from('<I', block, p)
        numbers = struct.unpack_from('<%di' % n, block, p + 4)
        p += 4 + 4 * n
        code = block[p + 4:p + 4 + struct.unpack_from('<I', block, p)[0]]
        ends = sorted(set(starts)) + [len(code)]
        for event, start in zip(ids, starts):
            if event >= 65534:
                continue
            part = code[start:ends[ends.index(start) + 1]]
            for k in range(len(part) - 9):
                # 47 00, then four numbers as 0x8000 + their place in the table
                if part[k] == MOVE and part[k + 1] == 0:
                    refs = struct.unpack_from('<4H', part, k + 2)
                    if all(0x8000 <= r < 0x8000 + n for r in refs):
                        x, z, y = (numbers[r - 0x8000] / 1000 for r in refs[:3])
                        out.setdefault((owner, event), []).append((x, y, z))
    return out


def npcs_of(path):
    """[(id, script, (x, y, z))] of an area's npcs.yaml."""
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    out = []
    for part in re.split(r'\n(?=  \d+:)', text):
        key = re.match(r'  (\d+):', part)
        script = re.search(r"^    script: +'?([^'\n]+?)'?\s*$", part, re.M)
        spot = re.search(r'^    at: +\[ *([-\d.]+), *([-\d.]+), *([-\d.]+)', part, re.M)
        if key and script:
            out.append((int(key[1]), script[1], tuple(float(v) for v in spot.groups()) if spot else None))
    return out


def text_of(*path):
    path = os.path.join(*path)
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8', errors='ignore') as handle:
        return handle.read()


def one_each(rows):
    """One row for each spot and the map it leads to; where it does not always put you at the same place, without the
    place. rows: [to area, here, kind, there or None], here and there as [map, px, py, grid]."""
    out = {}
    for row in rows:
        key = (row[0], *row[1][:3], row[3] and row[3][0])
        out[key] = [*row[:3], row[3] and row[3][:1]] if key in out else row
    return list(out.values())


def is_known(zone, row, exits, ways):
    """Is it marked on the map already? exits and ways: the area's rows of exits.json and ways.json."""
    to, here, _, there = row
    if to != zone:
        return any(e[:2] == [to, here[0]] and math.dist(e[2:4], here[1:3]) < KNOWN[0] for e in exits)
    return any(a[0] == here[0] and b[0] == there[0] and math.dist(a[1:3], here[1:3]) < KNOWN[1]
               for _, p, q in ways for a, b in ((p, q), (q, p)))


class Scripts:
    """The server's area scripts, run with the stand-in."""

    def __init__(self, server, folders):
        """folders: {area: (its folder in scripts/zones, its folder in data/zones)}"""
        from lupa import luajit21 as lupa
        self.server, self.folders, self.npcs = server, folders, {}
        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        make = lua.eval('function(source, ...) return loadstring(source)(...) end')
        self.api = make(SANDBOX, server, self.ids, self.first, None)
        enums = os.path.join(server, 'scripts', 'enum')
        for name in sorted(os.listdir(enums)):
            self.api.enum(text_of(enums, name))
        self.api.ready()

    def ids(self, zone):
        return text_of(self.server, 'scripts', 'zones', self.folders[zone][0], 'IDs.lua') if zone in self.folders else None

    def people(self, zone):
        if zone not in self.npcs:
            self.npcs[zone] = npcs_of(os.path.join(self.server, 'data', 'zones', self.folders[zone][1] or '-', 'npcs.yaml'))
        return self.npcs[zone]

    def first(self, zone, name):
        return next((n[0] for n in self.people(zone) if n[1] == name), 1)

    def warps(self, zone, moves):
        """[[from, to area, there, kind, free, menu]] of an area: from and there are (x, y, z), y None when not known; free:
        it works for a player who has nothing; menu: you choose where it leads. moves: event_moves of its event file."""
        folder = os.path.join(self.server, 'scripts', 'zones', self.folders[zone][0])
        found = []

        def note(spot, to, there, kind, free, menu):
            if there == (0, 0, 0):
                return
            # (a step beside you is no way, a ladder straight up is)
            if to == zone and math.dist(spot[::2], there[::2]) < NEAR and abs((spot[1] or there[1]) - there[1]) < NEAR:
                return
            same = [r for r in found if r[0][::2] == spot[::2] and r[1] == to and math.dist(r[2][::2], there[::2]) < NEAR]
            if same:
                same[0][4] |= free
            else:
                found.append([spot, to, there, kind, free, menu])

        def ended(script, spot, events, kind, who=None, free=False, menu=False):
            for event, teleporter in events:
                if event is None:
                    continue
                for option in (1, 0, 2, 3, 4, 5, 6, 7):
                    away = self.api.finish(script, event, option, *(who or ())).moves
                    for to, x, y, z in (tuple(m.values()) for m in away.values()):
                        note(spot, to, (x, y, z), kind, free, menu)
                    if len(away):
                        break
                if teleporter:
                    last = event - LADDERS.get(zone, 0)
                    for there in moves.get((SELF, last)) or (moves.get((who[0], last)) if who else None) or ():
                        note(spot, zone, there, kind, free, menu)

        source = text_of(folder, 'Zone.lua')
        script = source and self.api.load(source)
        if script:
            areas = []
            self.api.areas(script, lambda *a: areas.append(a))
            for id_, x, y, z, high in areas:
                for given in (True, 1, 0, False):
                    for luck in (False, True):
                        self.api.luck(luck)
                        step = self.api.step(script, id_, x, y, z, given)
                        ended(script, (x, y if high else None, z), [(e[1], True) for e in step.events.values()], 'warp',
                              free=given is False)
            self.api.luck(False)
        people = self.people(zone)
        for name in sorted({n[1] for n in people} - PEOPLE):
            source = text_of(folder, 'npcs', name + '.lua')
            unstable = source and UNSTABLE.search(source)
            if unstable:
                for id_, _, spot in (n for n in people if n[1] == name and n[2]):
                    for there in moves.get((SELF, int(unstable[1]))) or ():
                        note(spot, zone, there, 'warp', False, False)
            if not source or not (FLOORS.match(name) or re.search(r'startOptionalCutscene|player:setPos\(', source)):
                continue
            script = self.api.load(source)
            same = [n for n in people if n[1] == name and n[2] and n[2] != (0, 0, 0)]
            kind = 'warp' if TELEPORTERS.match(name) else 'walk1'
            menu = bool(FLOORS.match(name))
            for id_, _, (x, y, z) in same if script else []:
                for given in (True, 1, 0, False):
                    for dx, dy, dz in ((0, 0, 0), (3, 0, 0), (-3, 0, 0), (0, 0, 3), (0, 0, -3), (0, 1.5, 0)):
                        click = self.api.click(script, id_, x, y, z, x + dx, y + dy, z + dz, given)
                        ended(script, (x, y, z), [(e[1], e[2] or menu) for e in click.events.values()],
                              kind, (id_, x, y, z), given is False, menu)
                if len(same) == 1:
                    # (a click the stand-in does not get past: the events the script names)
                    ended(script, (x, y, z), [(int(e), False) for e in re.findall(r'csid == (\d+)', source)], kind, (id_, x, y, z))
        return found


class Ground:
    """Which places of an area one can walk between, both ways (walk.bin.gz)."""

    def __init__(self, path):
        self.path, self.areas = path, None

    def joined(self, zone, a, b):
        if math.dist(a[::2], b[::2]) < 50 and abs(a[1] - b[1]) < 8:
            return True
        if self.areas is None:          # (a second to read: most areas never ask)
            import extract_walk
            self.areas = extract_walk.unpack(gzip.decompress(Path(self.path).read_bytes()))
        if zone not in self.areas:
            return False
        points, edges, _ = self.areas[zone]
        ways = ({}, {})
        for (p, q), (_, one_way) in edges.items():
            for side, (i, j) in enumerate(((p, q), (q, p))):
                ways[side].setdefault(i, []).append(j)
                if not one_way:
                    ways[side].setdefault(j, []).append(i)
        start, goal = (min(range(len(points)), key=lambda i: math.dist(points[i][:3], p)) for p in (a, b))

        def reach(way):
            seen, todo = {start}, [start]
            while todo:
                for j in way.get(todo.pop(), ()):
                    if j not in seen:
                        seen.add(j)
                        todo.append(j)
            return goal in seen
        return reach(ways[0]) and reach(ways[1])


def rides_of(zone, found, ground, gates, place):
    """An area's rows of rides.json. found: Scripts.warps; gates: its ways out in zones.json [[to, x, z, kind, x there, z
    there]]; place(zone, (x, y, z)) -> [map, px, py, grid] or None."""
    out, spots = [], {}
    for spot, to, there, kind, free, menu in found:
        known = any(g[0] == to and len(g) > 5 and math.dist(g[1:3], spot[::2]) < SAME_WAY[0]
                    and math.dist(g[4:6], there[::2]) < SAME_WAY[1] for g in gates)
        here = place(zone, spot)
        if (zone, to) not in NO_RIDE and not known and not (here and (zone, to, *here[1:3]) in WRONG):
            spots.setdefault((spot, to), []).append((there, kind, free, menu))
    for (spot, to), ends in spots.items():
        # the places it may put you, one for each piece of ground (they are often a few steps apart)
        rooms = []
        for end in ends:
            room = None if end[3] else next((r for r in rooms if r[0][2] == end[2] and ground.joined(to, r[0][0], end[0])), None)
            room.append(end) if room else rooms.append([end])
        for room in rooms:
            middle = [sum(e[0][i] for e in room) / len(room) for i in range(3)]
            there, kind, free, menu = min(room, key=lambda e: math.dist(e[0], middle))
            brands = (zone, there[0], there[2]) == BRANDS
            row = {'at': spot_of(spot, place(zone, spot)), 'to': to, 'land': spot_of(there, place(to, there)),
                   'kind': ('boat' if (zone, to) in BOATS else 'ladder' if zone in LADDERS else
                            {'warp': 'warp', 'walk1': 'door', 'lift1': 'lift'}[kind])}
            need = 'brands' if brands else NEEDS.get((zone, to))
            if need:
                row['need'] = need
            elif not free:
                if zone not in NOTES:
                    raise SystemExit('%s: %s to %s asks for something: say what in NEEDS or NOTES' % (zone, spot, to))
                row['note'] = NOTES[zone]
            elif len(rooms) > 1 and not menu and not any(r[0][2] != room[0][2] for r in rooms):
                row['note'] = 'random'
            if zone == 130 and any(math.dist(spot[::2], p) < 1 for p in PINCER):
                row['note'] = 'pincer'
            out.append(row)
    return out


def spot_of(at, place):
    return [None if v is None else round(v, 1) for v in at] + ([place[0], place[3]] if place else [None, None])


def folders_of(server):
    """{area: (its folder in scripts/zones, its folder in data/zones)}"""
    import extract_ways as xw

    def plain(name):
        return re.sub(r'[^a-z0-9]', '', name.lower())
    names = text_of(server, 'scripts', 'enum', 'zone.codegen.lua') or text_of(server, 'scripts', 'enum', 'zone.lua')
    scripts = {plain(d): d for d in os.listdir(os.path.join(server, 'scripts', 'zones'))}
    data = xw.zone_folders(Path(server))
    return {int(n): (scripts[plain(name)], data.get(int(n)))
            for name, n in re.findall(r'^\s*([A-Z0-9_]+)\s*=\s*(\d+)', names, re.M) if plain(name) in scripts}


def make_zones(args):
    """[(zone, its rows as one_each's, its rows of rides.json)] of some areas (one process)."""
    zones, server, game = args
    import extract_points as xp         # (finds the map a spot is on; puts the monitor's own folder on the path too)
    import extract_ways as xw
    maps, folders = xw.client_maps(), folders_of(server)
    run, out, ground = Scripts(server, folders), [], Ground(os.path.join(OUT, 'walk.bin.gz'))
    areas = json.loads((Path(OUT).parent / 'data' / 'zones.json').read_text(encoding='utf-8'))['zones']
    gates = {z['id']: z.get('gates') or [] for z in areas}
    for zone in zones:
        path = xp.wm.dat_path(game, EVENTS[zone >= 256] + zone)
        moves = event_moves(Path(path).read_bytes()) if path and os.path.exists(path) else {}
        rows, found = [], run.warps(zone, moves)
        for spot, to, there, kind, _, _ in found:
            here = xp.place(maps, zone, [{'pts': [spot[::2]], 'y': spot[1]}])[0]
            end = xp.place(maps, to, [{'pts': [there[::2]], 'y': there[1]}])[0]
            if here is None or (to == zone and (end is None or end[0] == here[0])):
                continue            # (on no map, or onto the same map)
            if (zone, to, here[1], here[2]) not in WRONG:
                rows.append([to, here, kind, end])
        rows = one_each(rows) + BY_HAND.get(zone, [])
        rides = rides_of(zone, found, ground, gates.get(zone, []),
                         lambda z, p: xp.place(maps, z, [{'pts': [p[::2]], 'y': p[1]}])[0]) + RIDES_BY_HAND.get(zone, [])
        if rows or rides:
            out.append((zone, rows, rides))
    return out


def main():
    sys.path.insert(0, HERE)
    import extract_points as xp
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--server', default=xp.SERVER_DEFAULT)
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--jobs', type=int, default=6)
    args = ap.parse_args()
    started = time.time()
    server = str(args.server)
    game = json.loads((Path(xp.KIT_DEFAULT) / 'config.json').read_text(encoding='utf-8-sig'))['ffxi_client_dir']
    zones = sorted(folders_of(server))
    exits_all, ways_all = (json.loads((Path(OUT) / name).read_text(encoding='utf-8')) for name in ('exits.json', 'ways.json'))
    out, rides = {}, {}
    with ProcessPoolExecutor(args.jobs) as pool:
        parts = [(zones[i::args.jobs * 4], server, game) for i in range(args.jobs * 4)]
        for zone, rows, found in sorted((row for part in pool.map(make_zones, parts) for row in part), key=lambda r: r[0]):
            if found:
                rides[zone] = found
            rows = [r for r in rows if not is_known(zone, r, exits_all.get(str(zone), []), ways_all.get(str(zone), []))]
            if not rows:
                continue
            exits = [[to, *here, kind, there] for to, here, kind, there in rows if to != zone]
            ways = [[kind, here, there] for to, here, kind, there in rows if to == zone]
            out[zone] = {k: v for k, v in (('exits', exits), ('ways', ways)) if v}
            print('%s: %d to other areas, %d to its other maps' % (zone, len(exits), len(ways)))
    for name, data in (('warps.json', out), ('rides.json', rides)):
        lines = ['"%s":%s' % (z, json.dumps(v, ensure_ascii=False, separators=(',', ':'))) for z, v in data.items()]
        with open(os.path.join(args.out, name), 'w', encoding='utf-8', newline='\n') as handle:
            handle.write('{\n' + ',\n'.join(lines) + '\n}\n')
    print('for the routes: %d in %d areas' % (sum(map(len, rides.values())), len(rides)))
    print('%d areas, %d exits, %d ways, %d s' % (len(out), sum(len(v.get('exits', ())) for v in out.values()),
                                                sum(len(v.get('ways', ())) for v in out.values()), time.time() - started))


if __name__ == '__main__':
    main()
