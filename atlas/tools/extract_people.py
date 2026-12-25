"""The people of every area on its in-game maps: shops with what they sell, guilds, services (auction house, delivery,
chocobos, conquest guards...) and the other townspeople.

Reads the server's NPC data (data/zones/<zone>/npcs.yaml, with the patches of the modules modules/init.txt loads) and
what each NPC's script does (scripts/zones/<Zone>/npcs/<script>.lua). The goods are read by running the shop scripts
in LuaJIT (lupa) with stand-ins for the game, so shared tables (regional vendors, guild stock) and the modules' own
shop lists come out as the server would sell them, with the expansions the launcher turns on by default (up to
Treasures of Aht Urhgan) for a server with era modules.

Writes into public/game/ (git-ignored, like the maps it goes with):
    people/<zone>.json   {"p": [person, ...], "items": {id: [en, ja]}}
        person: n name, k kind ("shop" / "guild" / "serv" / "folk"), r role (see ROLES), c craft skill,
                x expansion that added them, at [[map, px, py, grid], ...], s goods [[item id, price (0 = it varies), rank (9 = not always)], ...],
                h [opens, closes, weekday closed], g [region id, nation id] of a regional vendor, w names of the guards,
                v 1 = not always there
    people.json          {zone: [shops, guilds, services, townspeople]}

    python tools/extract_people.py [--server <server folder>] [--kit <kit folder>] [--zone <id> ...] [--out <folder>]

Needs PyYAML, lupa and the FFXI client (the kit's config.json ffxi_client_dir). Run it again when the NPC data changes.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(ROOT.parent))  # the World monitor
import extract_points as xp  # noqa: E402  (place(), and the World monitor's map reader as xp.wm)
import item_details  # noqa: E402
import world_monitor_items as wi  # noqa: E402

wm = xp.wm
OUT = ROOT / "public" / "game"
KINDS = ("shop", "guild", "serv", "folk")
NAMED = 32          # render.name_prefix of a person with a name (doors, props and ??? marks have none)
ENABLED = {"ROTZ", "COP", "TOAU"}  # the expansions on by default, for the era modules' shop lists
NOT_PEOPLE = {"???", "Chocobo", "Bountibox", "TABULA-MAKER", "Eggsperiment", "Synergy Furnace", "Synergy Engineer's Furnace",
              "Maze Mongers Shopfront", "mgtest", "NPC", "Celebratory Chest", "Ambuscade Tome", "Hunt Registry",
              "Linkshell Concierge", "Dealer Moogle", "VCS Debug"}
# NPCs without a person's name that are worth a mark
FUNCTIONAL = {"Auction Counter", "Nomad Moogle", "Porter Moogle", "Ephemeral Moogle", "Explorer Moogle",
              "Curio Vendor Moogle", "Linkshell Concierge", "Dealer Moogle"}
# what an NPC does, by what its script calls; the first that fits counts
ROLES = [
    ("guild", "master", r"xi\.crafting\.guildMaster"),
    ("guild", "points", r"xi\.crafting\.guildPoint"),
    ("guild", "support", r"xi\.crafting\.(old|ahtUhrgan)\w*ImageSupport|Image Support"),
    ("guild", "crystals", r"xi\.crafting\.ephemeralMoogle"),
    ("guild", "gshop", r"xi\.guildShops\.onTrigger|xi\.shop\.generalGuild\("),
    ("shop", "region", r"xi\.shop\.handleRegionalShop"),
    ("shop", "troupe", r"xi\.shop\.handleValerianoShop"),
    ("shop", "curio", r"xi\.shop\.curioVendorMoogle"),
    ("shop", "outpost", r"xi\.conquest\.vendor"),
    ("shop", "shop", r"xi\.shop\.(general|nation)\(|xi\.besieged\.shop"),
    ("serv", "ah", r"menuType\.AUCTION"),
    ("serv", "post", r"openSendBox"),
    ("serv", "moogle", r"menuType\.MOOGLE"),
    ("serv", "guard", r"xi\.conquest\.overseer"),
    ("serv", "warp", r"xi\.conquest\.teleporter|teleport\.explorerMoogle"),
    ("serv", "sigil", r"xi\.campaign\.sigil"),
    ("serv", "chocobo", r"xi\.rentalChocobo\.renterOnTrigger"),
    ("serv", "maps", r"xi\.maps\.onTrigger"),
    ("serv", "store", r"xi\.armorStorage|xi\.eventStorage|xi\.porter_moogle"),
    ("serv", "titles", r"xi\.titleChanger"),
    ("serv", "assault", r"xi\.assault\.onMissionGiver|xi\.assault\.onRytaal"),
    ("serv", "gobbie", r"xi\.gobbieMysteryBox"),
    ("serv", "boat", r"xi\.(transport|barge|manaclipper)\.\w*(?:[tT]imekeeper|TicketShop)"),
    ("serv", "raising", r"xi\.chocoboRaising\.onTriggerVCSTrainer"),
    ("serv", "sparks", r"xi\.sparkshop\.onTrigger"),
    ("serv", "linkshell", r"xi\.linkshellConcierge"),
]
ROLES = [(k, r, re.compile(p)) for k, r, p in ROLES]
CRAFTS = {"Fishing": 48, "Woodworking": 49, "Carpent": 49, "Smithing": 50, "Blacksmith": 50, "Goldsmithing": 51, "Clothcraft": 52,
          "Weaver": 52, "Leathercraft": 53, "Tanner": 53, "Bonecraft": 54, "Alchemy": 55, "Alchemist": 55, "Cooking": 56,
          "Culinar": 56}
CRAFT_RE = re.compile("|".join(sorted(CRAFTS, key=len, reverse=True)), re.I)
SOMETIMES = 9       # in place of a nation's rank: goods a shop has only at times
# guild shops whose script names no guild: the Tenshodo and the plain merchants with opening hours
TAGS = {"wotg": "wotg", "toau": "toau", "cop": "cop", "soa": "soa", "abyssea": "abyssea", "rotz": "zilart", "asa": "wotg",
        "acp": "wotg", "amk": "wotg", "voidwatch": "abyssea", "rov": "rov", "tvr": "tvr"}

STANDINS = r"""
local caught, asked, nation = nil, nil, 0
local answer = 1e9
local stub
local mt = {}
mt.__index = function() return stub end
mt.__call  = function() return answer end
mt.__concat = function() return '' end
stub = setmetatable({}, mt)
local function soft(t) return setmetatable(t, { __index = function() return stub end }) end

xi = {}
zones = soft({})
require = function() return {} end
printf = function() end
fmt = string.format
GetNationRank = function() return 1 end
GetRegionOwner = function(region) asked = region; return nation end
VanadielHour = function() return 12 end
IsMoonFull = function() return false end
GetServerVariable = function() return 0 end

local function goods(stock)
    local out = {}
    for _, e in ipairs(stock) do
        local id = e.id or e[1]
        if type(id) == 'number' then
            out[#out + 1] = { id, e.buyMax or e[2] or 0, type(e[3]) == 'number' and e[3] or 0 }
        end
    end
    return out
end

local H = {}
function H.ready()                       -- after the enums and the shared shop files
    xi.shop.general = function(_, stock) caught = goods(stock) end
    xi.shop.nation = function(_, stock) caught = goods(stock) end
    xi.shop.generalGuild = function(_, stock) caught = goods(stock) end
    xi.shop.curioVendorMoogle = function(_, stock) caught = goods(stock) end
    xi.besieged = soft({ shop = function(_, stock) caught = goods(stock) end })
    xi.guildShops = soft({ onTrigger = function(_, npc) return true end })
    xi.pre = function(e) return H.off[e] == true end
    xi.mission = soft({ id = soft({}) })
    local ones = setmetatable({}, { __index = function() return 1 end })
    setmetatable(xi.mission.id, { __index = function() return ones end })
    -- anything else a script calls answers with a stand-in
    setmetatable(xi, { __index = function() return stub end })
    setmetatable(_G, { __index = function(_, k) return stub end })
end
function H.run(fn, name, zone)           -- goods and the region asked for; nation = the owner that opens the shop
    for _, a in ipairs({ 1e9, 0 }) do
        for owner = 0, 2 do
            answer, nation, caught, asked = a, owner, nil, nil
            local player = setmetatable({ getZoneID = function() return zone end }, { __index = function() return function() return answer end end })
            local npc = setmetatable({ getName = function() return name end, getZoneID = function() return zone end },
                                     { __index = function() return function() return answer end end })
            pcall(fn, player, npc)
            if caught and #caught > 0 then
                return caught, asked, asked and owner or nil
            end
        end
    end
end
function H.curio(zone)                   -- everything the Curio Vendor Moogles sell in this town
    local all = {}
    for _, stock in pairs(xi.shop.curioVendorMoogleStock) do
        for _, e in ipairs(stock) do
            if e[4] == nil or e[4] == zone then all[#all + 1] = { e[1], e[2] } end
        end
    end
    return goods(all)
end
function H.outpost()                     -- what an outpost's vendor sells
    caught, answer, nation = nil, 1e9, 0
    pcall(xi.shop.outpost, setmetatable({}, { __index = function() return function() return answer end end }))
    return caught
end
function H.guild(name)                   -- goods, opens, closes, weekday closed of a guild shop
    local shop = xi.data.guildShops[name]
    if shop and shop.sharedStock then shop = xi.data.guildShops[shop.sharedStock] end
    if not shop then return end
    return goods(shop.stock or {}), shop.hours and shop.hours[1], shop.hours and shop.hours[2], shop.holiday
end
H.over = {}                              -- "Zone.Npc" -> the module's own onTrigger
H.start = {}
function H.module()
    local m = {}
    function m:addOverride(target, fn)
        local z, n = target:match('^xi%.zones%.([^%.]+)%.npcs%.([^%.]+)%.onTrigger$')
        if z then H.over[z .. '.' .. n] = fn end
        if target == 'xi.server.onServerStart' then H.start[#H.start + 1] = fn end
    end
    function m:addOverrideByEra(target, cases)
        local best
        for e in pairs(cases) do
            if H.off[e] and (not best or e < best) then best = e end
        end
        if best then m:addOverride(target, cases[best]) end
    end
    return setmetatable(m, { __index = function() return function() end end })
end
super = function() end
Module = { new = function() return H.module() end }
return H
"""
EXPANSIONS = ["ROTZ", "COP", "TOAU", "WOTG", "ACP", "AMK", "ASA", "ABYSSEA", "VOIDWATCH", "SOA", "ROV", "TVR"]


class Shops:
    """What each shop sells, from the server's scripts run with stand-ins for the game."""

    def __init__(self, server):
        from lupa.luajit21 import LuaRuntime
        self.server = Path(server)
        self.lua = LuaRuntime(unpack_returned_tuples=True, encoding="utf-8")
        self.h = self.lua.execute(STANDINS)
        g = self.lua.globals()
        g.xi.expansion = self.lua.table_from({n: i for i, n in enumerate(EXPANSIONS, 1)})
        self.h.off = self.lua.table_from({i: True for i, n in enumerate(EXPANSIONS, 1) if n not in ENABLED})
        for f in sorted((self.server / "scripts" / "enum").glob("*.lua")):
            self.load(f)
        self.enums()
        self.load(self.server / "scripts" / "globals" / "shop.lua")
        self.load(self.server / "scripts" / "data" / "guild_shops.lua")
        self.h.ready()
        for f in self.module_files():
            self.load(f)
        for i in range(1, len(self.h.start) + 1):
            self.h.start[i]()

    def enums(self):
        """The enums a checkout that was never built lacks (scripts/enum/*.codegen.lua): made from data/enums as the
        build does, and the skills from data/skills.yaml."""
        import yaml
        xi = self.lua.globals().xi
        for f in sorted((self.server / "data" / "enums").glob("*.yaml")):
            doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            name = str(((doc.get("meta") or {}).get("lua") or {}).get("table") or "")
            if re.fullmatch(r"xi\.\w+", name) and xi[name[3:]] is None:
                xi[name[3:]] = self.lua.table_from({str(k).upper(): v for k, v in (doc.get("values") or {}).items()
                                                    if isinstance(v, int)})
        if xi.skill is None:
            xi.skill = self.lua.table_from({k.upper(): v for k, v in CRAFTS.items()})

    def load(self, path):
        return self.lua.execute(Path(path).read_text(encoding="utf-8", errors="replace"))

    def module_files(self):
        """The era modules' files that change a shop: those modules/init.txt loads (a folder loads all of its files)."""
        init = self.server / "modules" / "init.txt"
        if not init.exists():
            return []
        lines = [ln.split("#")[0].strip().rstrip("/") for ln in init.read_text(encoding="utf-8", errors="replace").splitlines()]
        out = []
        for line in lines:
            if not line.startswith(("era/lua", "phoenix/lua")):
                continue
            path = self.server / "modules" / line
            for f in (sorted(path.rglob("*.lua")) if path.is_dir() else [path] if path.suffix == ".lua" else []):
                text = f.read_text(encoding="utf-8", errors="replace")
                if re.search(r"npcs\.[^']+\.onTrigger'", text) and re.search(r"xi\.(shop|besieged\.shop|guildShops)", text) \
                        or "xi.data.guildShops[" in text:
                    out.append(f)
        return out

    @staticmethod
    def rows(goods):
        return [[int(e[1]), int(e[2]), int(e[3])] for e in goods.values()] if goods else []

    def written(self, text):
        """The goods written in a script, for a shop behind a menu or a quest: every list of it."""
        enum, out = self.lua.globals().xi.item, {}
        for m in re.finditer(r"\{\s*xi\.item\.(\w+)\s*,\s*(\d+)\s*(?:,\s*(\d+)\s*)?,?\s*\}", re.sub(r"--.*", "", text)):
            iid = enum[m.group(1)]
            if isinstance(iid, (int, float)) and int(m.group(2)) > 1:   # (a count of 1 is an item traded or given)
                out.setdefault(int(iid), [int(iid), int(m.group(2)), int(m.group(3) or 0)])
        return list(out.values())

    def of(self, folder, script, zone, text, role):
        """{"s", "g"} or {"s", "h"} of a shop's NPC."""
        if role in ("curio", "outpost"):
            return {"s": self.rows(self.h.curio(zone) if role == "curio" else self.h.outpost())}
        own = self.h.over[f"{folder}.{script}"]
        if own is None and "xi.guildShops.onTrigger" in text or own is not None and self.uses_guild(folder, script):
            got = self.h.guild(script)
            if got:
                goods, start, end, closed = got
                return {"s": self.rows(goods), "h": [start, end, closed] if start is not None else None}
        fn = own
        if fn is None:
            entity = self.lua.execute(text)
            fn = entity and entity.onTrigger
        if fn is None:
            return {}
        got = self.h.run(fn, script, zone)
        if not got:
            return {"s": self.written(text)}
        goods, region, owner = got if isinstance(got, tuple) else (got, None, None)
        rows = self.rows(goods)
        if role == "shop" and own is None:
            # goods its script adds only at times (the shops in Ru'Lude Gardens that grow): marked as such
            have = {g[0] for g in rows}
            rows += [[g[0], g[1], SOMETIMES] for g in self.written(text) if g[0] not in have]
        return {"s": rows, "g": [int(region), int(owner)] if region is not None else None}

    def uses_guild(self, folder, script):
        """Whether a module's own version of this NPC opens a guild shop."""
        if not hasattr(self, "_guilds"):
            self._guilds = set()
            for f in self.module_files():
                for m in re.finditer(r"addOverride\('xi\.zones\.([^.]+)\.npcs\.([^.]+)\.onTrigger', function(.*?)\nend\)",
                                     f.read_text(encoding="utf-8", errors="replace"), re.S):
                    if "xi.guildShops.onTrigger" in m.group(3):
                        self._guilds.add((m.group(1), m.group(2)))
        return (folder, script) in self._guilds


def role_of(text):
    for kind, role, rx in ROLES:
        if rx.search(text):
            return kind, role
    return "folk", None


def craft_of(text):
    """The craft skill id of a guild's NPC: the skill it names, else the guild its comments name."""
    m = re.search(r"xi\.skill\.(\w+)", text) or CRAFT_RE.search(text)
    if not m:
        return None
    word = m.group(m.lastindex or 0).lower()
    return next((v for k, v in CRAFTS.items() if word.startswith(k.lower())), None)


def is_person(npc, role):
    """Whether an NPC is one to show: a person who is always there, or a counter / moogle that does something."""
    look = ((npc.get("render") or {}).get("look") or {}).get("type")
    name = npc.get("display_name")
    if not npc.get("at") or not name or look not in ("equipped", "standard"):
        return False
    prefix, status = (npc.get("render") or {}).get("name_prefix"), npc.get("status")
    if name in FUNCTIONAL:
        return status == "normal" and role is not None
    if prefix != NAMED or name in NOT_PEOPLE or "#" in name or name.startswith(("Moogle", "Chocobo")):
        return False
    # an outpost's guards and vendor stand there only while their nation holds the region
    return status == "normal" or (status is None and role in ("guard", "outpost", "troupe"))


def people_of(npcs, folder, zone, scripts, shops):
    """The rows of one area, before they are put on its maps: "spots" = [(x, y, z), ...]."""
    rows, guards = [], {}
    for npc in npcs.values():
        if not isinstance(npc, dict) or not npc.get("at"):
            continue
        script = str(npc.get("script") or "")
        text = scripts.get(script, "")
        code = "\n".join(re.sub(r"--.*", "", ln) if "Image Support" not in ln else ln for ln in text.splitlines())
        kind, role = role_of(code)
        if not is_person(npc, role):
            continue
        x, y, z = npc["at"][:3]
        away = npc.get("status") is None
        row = {"n": npc["display_name"].strip(), "k": kind, "r": role, "x": TAGS.get(npc.get("content")), "v": 1 if away else None,
               "spots": [(x, y, z)]}
        if kind == "guild":
            row["c"] = craft_of(text)
            if role == "gshop" and not row["c"]:
                row["k"], row["r"] = "shop", "hours"
        if kind == "shop" or role == "gshop":
            row.update(shops.of(folder, script, zone, text, role))
        if role == "guard" and away:
            guards.setdefault("w", {**row, "n": None, "w": [], "spots": []})
            guards["w"]["w"].append(row["n"])
            guards["w"]["spots"].append((x, y, z))
            continue
        # several counters of one auction house, or the same person standing twice: one row with every place
        twin = next((r for r in rows if r["n"] == row["n"] and r["k"] == row["k"] and r["r"] == row["r"]), None)
        if twin:
            twin["spots"].append((x, y, z))
        else:
            rows.append(row)
    return rows + list(guards.values())


def tidy(places, gap=14):
    """The places of one row with those right beside another left out (the counters of one auction house)."""
    out = []
    for p in places:
        if p and not any(q[0] == p[0] and abs(q[1] - p[1]) < gap and abs(q[2] - p[2]) < gap for q in out):
            out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=xp.SERVER_DEFAULT)
    ap.add_argument("--kit", default=xp.KIT_DEFAULT)
    ap.add_argument("--zone", type=int, nargs="*")
    ap.add_argument("--out", default=str(OUT), help="folder for people.json and people/ (another server's data)")
    args = ap.parse_args()
    out_dir = Path(args.out)
    server = Path(args.server)
    sys.path.insert(1, args.kit)
    import build_mobdb_data as mobdb  # noqa: E402  (the kit's data reader: the modules' patches merged in)
    import yaml
    if hasattr(yaml, "CSafeLoader"):
        yaml.safe_load = lambda s: yaml.load(s, yaml.CSafeLoader)   # the same reader in C: seconds in place of minutes

    cfg = json.loads((Path(args.kit) / "config.json").read_text(encoding="utf-8"))
    client = cfg.get("ffxi_client_dir") or ""
    maps = wm.Maps(client, cache_dir=str(xp.CACHE), overlays=wm.pivot_overlays(cfg.get("ashita_dir") or ""))
    if not maps.available():
        sys.exit("no FFXI client (set ffxi_client_dir in the kit's config.json)")
    xp.SERVER_DEFAULT = str(server)
    en = wi.Items(client, cache_dir=str(ROOT / ".cache" / "items" / "en"))
    ja = item_details.JaItems(client, cache_dir=str(ROOT / ".cache" / "items" / "ja"))
    shops = Shops(server)
    areas = json.loads((ROOT / "tools" / "areas.json").read_text(encoding="utf-8"))
    wanted = {a["id"] for a in areas if not a.get("skip")}
    folders = {int(i): k.lower() for k, i in shops.lua.globals().xi.zone.items()
               if (server / "data" / "zones" / k.lower()).is_dir()}
    script_dirs = {d.name.lower(): d for d in (server / "scripts" / "zones").iterdir() if d.is_dir()}

    (out_dir / "people").mkdir(parents=True, exist_ok=True)
    if not args.zone:
        for old in (out_dir / "people").glob("*.json"):
            old.unlink()
    index, bare = {}, []
    for zone in sorted(wanted):
        folder = folders.get(zone)
        if not folder or (args.zone and zone not in args.zone):
            continue
        npcs = (mobdb.load_merged(str(server), ["zones", folder, "npcs.yaml"]) or {}).get("npcs") or {}
        sdir = script_dirs.get(folder.lower())
        names = {str(n.get("script")) for n in npcs.values() if isinstance(n, dict)}
        scripts = {}
        for name in names:
            f = sdir / "npcs" / f"{name}.lua" if sdir else None
            if f and f.exists():
                scripts[name] = f.read_text(encoding="utf-8", errors="replace")
        rows = people_of(npcs, sdir.name if sdir else "", zone, scripts, shops)
        spots = [{"pts": [(x, z)], "y": y} for r in rows for x, y, z in r["spots"]]
        placed = iter(xp.place(maps, zone, spots) if spots else [])
        used, out = set(), []
        for r in rows:
            r["at"] = tidy([next(placed) for _ in r.pop("spots")])
            if not r["at"]:
                continue
            used.update(g[0] for g in r.get("s") or [])
            if (r["k"] == "shop" or r["r"] == "gshop") and not r.get("s"):
                bare.append(f"{folder}: {r['n']}")
            if r.get("s"):
                # a nation's shop: 1 / 2 = only while the nation is 1st / 2nd or better (3 = always); a guild's: craft rank
                r["s"] = [g if g[2] and (r["k"] == "guild" or g[2] != 3) else g[:2] for g in r["s"]]
            out.append({k: v for k, v in r.items() if v})
        if not out:
            continue
        out.sort(key=lambda r: (KINDS.index(r["k"]), r.get("n") or ""))
        items = {}
        for i in sorted(used):
            e, j = en.text(i) or {}, ja.text(i) or {}
            items[i] = [e.get("name") or f"#{i}", j.get("name")]
        doc = {"p": out, "items": items}
        (out_dir / "people" / f"{zone}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        index[zone] = [sum(1 for r in out if r["k"] == k) for k in KINDS]
    if not args.zone:
        (out_dir / "people.json").write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    total = [sum(v[i] for v in index.values()) for i in range(4)]
    print(f"{len(index)} areas: {total[0]} shops, {total[1]} guild NPCs, {total[2]} services, {total[3]} townspeople")
    if bare:
        print("shops without a list of goods:", "; ".join(bare))


if __name__ == "__main__":
    main()
