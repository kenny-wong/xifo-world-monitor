"""The magical maps (the key items that show an area's map in the game): which ones a character holds, and where to get
the others on this server, by region (the Maps page of the My stats tab).

Where each map comes from is read from the game server's own scripts, so it fits the server you play on:
  * the map shops (scripts/globals/maps.lua and the NPCs that call it), with the era module's shorter lists and prices
    while it is loaded and its expansion is off (modules/era/lua/globals/maps.lua);
  * the quests and missions that give a map, the treasure chests and coffers (scripts/globals/treasure.lua), the
    Imperial Standing traders (besieged.lua), the goblin traders of Dynamis (dynamis.lua) and other NPCs.
Only the regions, the expansion each map came with and the words for a few odd ones (NOTES) are written here. Names and
what a map covers come from the game client.
"""
import os
import re

import world_monitor_guide as guide_info
import world_monitor_stats as stats_info

# The regions in the order the page lists them, under the lands they belong to, with their maps (the server's key item
# names without MAP_OF_). The region names are the client's (Maps.region_names), so that each has its Japanese one.
LANDS = (
    ("San d'Oria", (
        ("San d'Oria", "THE_SAN_DORIA_AREA"),
        ("Ronfaure", "KING_RANPERRES_TOMB GHELSBA BOSTAUNIEUX_OUBLIETTE"),
        ("Zulkheim", "ORDELLES_CAVES THE_GUSGEN_MINES"),
        ("Norvallen", "DAVOI CARPENTERS_LANDING THE_ELDIEME_NECROPOLIS"))),
    ("Bastok", (
        ("Bastok", "THE_BASTOK_AREA"),
        ("Gustaberg", "THE_ZERUHN_MINES THE_DANGRUF_WADI THE_PALBOROUGH_MINES THE_KORROLOKA_TUNNEL"),
        ("Movalpolos", "OLDTON_MOVALPOLOS NEWTON_MOVALPOLOS"),
        ("Kuzotz", "THE_KUZOTZ_REGION THE_QUICKSAND_CAVES"),
        ("Vollbow", "THE_VOLLBOW_REGION THE_KUFTAL_TUNNEL"))),
    ("Windurst", (
        ("Windurst", "THE_WINDURST_AREA"),
        ("Sarutabaruta", "THE_HORUTOTO_RUINS GIDDEUS THE_TORAIMARAI_CANAL"),
        ("Kolshushu", "THE_MAZE_OF_SHAKHRAMI BIBIKI_BAY LABYRINTH_OF_ONZOZO"),
        ("Aragoneu", "CASTLE_OZTROJA THE_GARLAIGE_CITADEL THE_ATTOHWA_CHASM"),
        ("Li'Telor", "THE_LITELOR_REGION THE_BOYAHDA_TREE"),
        ("Elshimo Lowlands", "THE_ELSHIMO_REGIONS NORG SEA_SERPENT_GROTTO"),
        ("Elshimo Uplands", "TEMPLE_OF_UGGALEPIH THE_DEN_OF_RANCOR IFRITS_CAULDRON"))),
    ("Jeuno", (
        ("Jeuno", "THE_JEUNO_AREA"),
        ("Derfland", "BEADEAUX THE_CRAWLERS_NEST"),
        ("Qufim Island", "QUFIM_ISLAND DELKFUTTS_TOWER"),
        ("Fauregandi", "THE_NORTHLANDS_AREA THE_RANGUEMONT_PASS FEIYIN PSOXJA"),
        ("Valdeaunia", "CASTLE_ZVAHL THE_ULEGUERAND_RANGE"),
        ("Tu'Lia", "THE_RUAUN_GARDENS VELUGANNON_PALACE"))),
    ("Tavnazia and beyond", (
        ("Tavnazian Archipelago", "TAVNAZIA THE_AQUEDUCTS THE_SACRARIUM CAPE_RIVERNE"),
        ("Promyvion", "PROMYVION_HOLLA PROMYVION_DEM PROMYVION_MEA PROMYVION_VAHZL"),
        ("Lumoria", "ALTAIEU HUXZOI RUHMET"))),
    ("Aht Urhgan", (
        ("West Aht Urhgan", "AL_ZAHBI BHAFLAU_THICKETS"),
        ("Mamool Ja Savagelands", "WAJAOM_WOODLANDS AYDEEWA_SUBTERRANE MAMOOK"),
        ("Halvung", "MOUNT_ZHAYOLM HALVUNG"),
        ("Arrapago", "NASHMAU CAEDARVA_MIRE ARRAPAGO_REEF"),
        ("Alzadaal", "ALZADAAL_RUINS"))),
    ("The past", (
        ("The Gustaberg Front", "GRAUBERG"),
        ("The Derfland Front", "VUNKERL_INLET"),
        ("The Sarutabaruta Front", "FORT_KARUGO_NARUGO"))),
    ("Adoulin", (
        ("The Sacred City of Adoulin", "ADOULIN"),
        ("The Adoulin Islands", "RALA_WATERWAYS"),
        ("East Ulbuka Territory", "YAHSE_HUNTING_GROUNDS CEIZAK_BATTLEGROUNDS SIH_GATES MOH_GATES FORET_DE_HENNETIEL "
                                  "MORIMAR_BASALT_FIELDS CIRDAS_CAVERNS MARJAMI_RAVINE YORCIA_WEALD KAMIHR_DRIFTS DHO_GATES "
                                  "WOH_GATES"),
        ("Ra'Kaznar", "RAKAZNAR"))),
    ("Escha", (("Escha", "ESCHA_ZITAH ESCHA_RUAUN"), ("Far East", "REISENJIMA"))),
    ("Abyssea", (("Abyssea", "ABYSSEA_LA_THEINE ABYSSEA_KONSCHTAT ABYSSEA_TAHRONGI ABYSSEA_ATTOHWA ABYSSEA_MISAREAUX "
                             "ABYSSEA_VUNKERL ABYSSEA_ALTEPA ABYSSEA_ULEGUERAND ABYSSEA_GRAUBERG"),)),
    ("Dynamis", (("Dynamis", "DYNAMIS_SAN_DORIA DYNAMIS_BASTOK DYNAMIS_WINDURST DYNAMIS_JEUNO DYNAMIS_BEAUCEDINE "
                             "DYNAMIS_XARCABARD DYNAMIS_VALKURM DYNAMIS_BUBURIMU DYNAMIS_QUFIM DYNAMIS_TAVNAZIA"),)),
    ("Other places", (("Abdhaljs", "DIO_ABDHALJS_GHELSBA ABDH_ISLE_PURGONORGO"),
                      ("Chocobo Circuit", "THE_CHOCOBO_CIRCUIT"))),
)

# The expansion each map needs (the ENABLE_ switch, in small letters); a map in none is in every world
NEEDS = {
    "rotz": "THE_KORROLOKA_TUNNEL THE_KUZOTZ_REGION THE_QUICKSAND_CAVES THE_VOLLBOW_REGION THE_KUFTAL_TUNNEL "
            "LABYRINTH_OF_ONZOZO THE_LITELOR_REGION THE_BOYAHDA_TREE THE_ELSHIMO_REGIONS NORG SEA_SERPENT_GROTTO "
            "TEMPLE_OF_UGGALEPIH THE_DEN_OF_RANCOR IFRITS_CAULDRON THE_RUAUN_GARDENS VELUGANNON_PALACE DYNAMIS_SAN_DORIA "
            "DYNAMIS_BASTOK DYNAMIS_WINDURST DYNAMIS_JEUNO DYNAMIS_BEAUCEDINE DYNAMIS_XARCABARD",
    "cop": "CARPENTERS_LANDING OLDTON_MOVALPOLOS NEWTON_MOVALPOLOS BIBIKI_BAY THE_ATTOHWA_CHASM PSOXJA THE_ULEGUERAND_RANGE "
           "TAVNAZIA THE_AQUEDUCTS THE_SACRARIUM CAPE_RIVERNE PROMYVION_HOLLA PROMYVION_DEM PROMYVION_MEA PROMYVION_VAHZL "
           "ALTAIEU HUXZOI RUHMET DYNAMIS_VALKURM DYNAMIS_BUBURIMU DYNAMIS_QUFIM DYNAMIS_TAVNAZIA",
    "toau": "AL_ZAHBI BHAFLAU_THICKETS WAJAOM_WOODLANDS AYDEEWA_SUBTERRANE MAMOOK MOUNT_ZHAYOLM HALVUNG NASHMAU "
            "CAEDARVA_MIRE ARRAPAGO_REEF ALZADAAL_RUINS THE_CHOCOBO_CIRCUIT",
    "wotg": "GRAUBERG VUNKERL_INLET FORT_KARUGO_NARUGO",
    "abyssea": "ABYSSEA_LA_THEINE ABYSSEA_KONSCHTAT ABYSSEA_TAHRONGI ABYSSEA_ATTOHWA ABYSSEA_MISAREAUX ABYSSEA_VUNKERL "
               "ABYSSEA_ALTEPA ABYSSEA_ULEGUERAND ABYSSEA_GRAUBERG",
    "soa": "ADOULIN RALA_WATERWAYS YAHSE_HUNTING_GROUNDS CEIZAK_BATTLEGROUNDS SIH_GATES MOH_GATES FORET_DE_HENNETIEL "
           "MORIMAR_BASALT_FIELDS CIRDAS_CAVERNS MARJAMI_RAVINE YORCIA_WEALD KAMIHR_DRIFTS DHO_GATES WOH_GATES RAKAZNAR",
    "rov": "ESCHA_ZITAH ESCHA_RUAUN REISENJIMA",
}
NEED_OF = {name: tag for tag, names in NEEDS.items() for name in names.split()}

# Maps the game lends you inside a battle and takes back after it (or never gave at all): nothing to collect
NOT_KEPT = ("LEUJAOAM_SANCTUM THE_TRAINING_GROUNDS LEBROS_CAVERN ILRUSI_ATOLL PERIQIA NYZUL_ISLE THE_COLOSSEUM "
            "ZHAYOLM_REMNANTS ARRAPAGO_REMNANTS BHAFLAU_REMNANTS SILVER_SEA_REMNANTS EVERBLOOM_HOLLOW RUHOTZ_SILVERMINES "
            "GHOYUS_REVERIE RALA_WATERWAYS_U YORCIA_WEALD_U CIRDAS_CAVERNS_U RAKAZNAR_U").split()

# What an NPC script that gives a map asks for: shown only where the server's scripts do give it
_SPHERE = "trade %s memosphere (its monsters drop it) to the ??? there"
NOTES = {
    "PROMYVION_HOLLA": _SPHERE % "a teal", "PROMYVION_DEM": _SPHERE % "a beryl",
    "PROMYVION_MEA": _SPHERE % "an indigo", "PROMYVION_VAHZL": _SPHERE % "a white",
    "THE_AQUEDUCTS": "look at the ??? in Phomiuna Aqueducts",
    "HUXZOI": "talk to all ten Quasilumin in the Grand Palace of Hu'Xzoi, then to one of them again",
    "ALZADAAL_RUINS": "trade 3 Imperial Mythril Pieces to Kamih Mapokhalam in Bhaflau Thickets",
    "THE_CHOCOBO_CIRCUIT": "free, from the ??? on the counter in the Chocobo Circuit",
    "ABDH_ISLE_PURGONORGO": "given to you when you arrive on the island",
}
ISLAND = ("ABDH_ISLE_PURGONORGO", "Abdhaljs_Isle-Purgonorgo")   # the one map an area's own Zone.lua gives

TOWNS = {z: town for town, zones in (("San d'Oria", (230, 231, 232, 233)), ("Bastok", (234, 235, 236, 237)),
                                     ("Windurst", (238, 239, 240, 241, 242)), ("Jeuno", (243, 244, 245, 246)))
         for z in zones}

MAP_REF = r"xi\.(?:keyItem|ki)\.MAP_OF_([A-Z0-9_]+)"
MAP_LIST = r"local\s+(\w+)\s*=\s*\{((?:\s*xi\.(?:keyItem|ki)\.MAP_OF_[A-Z0-9_]+\s*,?)+)\s*\}"
SHOP_HOOKS = {"town": "xi.maps.onTrigger", "standing": "xi.besieged.onTrigger",
              "dynamis": "xi.dynamis.hourglassAndCurrencyExchangeNPCOnTrigger"}
SHOP_OVERRIDE = re.compile(r"addOverride\s*\(\s*['\"]xi\.maps\.onTrigger['\"]")
GIVES = re.compile(r"\b(?:giveKeyItem|addKeyItem)\s*\(|\bkeyItem\s*=\s*")
COVERS_EN = re.compile(r"^A map of (?:the )?(.+?)\.(?:\s|$)", re.S)
COVERS_JA = re.compile("^(.+?)の地図。", re.S)


# ---------------------------------------------------------------- names
def short_name(name, lang="en"):
    """"map of the San d'Oria area" -> "San d'Oria area"; the Japanese name without its last word, "map"."""
    if lang == "ja":
        return re.sub("地図$", "", name or "")
    text = re.sub(r"^map of (the )?", "", name or "", flags=re.I)
    return text[:1].upper() + text[1:]


def covers(desc, lang="en"):
    """The areas a map shows, from the client's text of the key item; "" when it names none."""
    m = (COVERS_JA if lang == "ja" else COVERS_EN).match(desc or "")
    return re.sub(r"\s+", "" if lang == "ja" else " ", m.group(1)).strip() if m else ""


def plain_name(name):
    """A name for a map when there is no client to read: THE_JEUNO_AREA -> "map of the Jeuno area"."""
    return " ".join(["map of"] + [w if w in ("of", "the", "area", "region", "regions") else w.capitalize()
                                  for w in name.lower().split("_")])


# ---------------------------------------------------------------- the server's files (tested)
def _code(text):
    return re.sub(r"--[^\n]*", "", text or "")


def map_prices(text):
    """{map: gil} of a map shop table's "[ 4] = { xi.keyItem.MAP_OF_ORDELLES_CAVES, 600 }," rows."""
    return {name: int(price) for name, price in
            re.findall(r"\[\s*\d+\s*\]\s*=\s*\{\s*" + MAP_REF + r"\s*,\s*(\d+)\s*,?\s*\}", _code(text))}


def era_shops(text):
    """{"pre": the expansion that must be off for the module to count (None: always), "stock": {NPC: {map: gil}}} of a
    module that gives each map vendor a list of its own; None when it is not written like that."""
    code = _code(text)
    prices = map_prices(code)
    lists = {name: re.findall(MAP_REF, body) for name, body in re.findall(MAP_LIST, code)}
    stock = {npc: {m: prices[m] for m in lists[which] if m in prices} for npc, which in
             re.findall(r"\[\s*['\"](\w+)['\"]\s*\]\s*=\s*\{[^{}]*\bstock\s*=\s*(\w+)", code) if which in lists}
    pre = re.search(r"Module:new\s*\([^,()]+,\s*xi\.pre\s*\(\s*xi\.expansion\.(\w+)", code)
    return {"pre": pre.group(1).lower() if pre else None, "stock": stock} if stock else None


def chest_maps(text):
    """{map: [(zone name, "chest" | "coffer")]} of treasure.lua's "[xi.zone.X] = { chest's map or 0, coffer's }"."""
    out = {}
    cell = r"\s*(?:0|" + MAP_REF + r")\s*"
    for zone, chest, coffer in re.findall(r"\[xi\.zone\.([A-Z0-9_]+)\s*\]\s*=\s*\{" + cell + "," + cell + r",?\s*\}", _code(text)):
        for name, kind in ((chest, "chest"), (coffer, "coffer")):
            if name:
                out.setdefault(name, []).append((zone, kind))
    return out


def given(text):
    """The maps a script hands out: on a line that gives a key item, or a reward's keyItem."""
    out = []
    for line in _code(text).splitlines():
        if GIVES.search(line):
            out += [name for name in re.findall(MAP_REF, line) if name not in out]
    return out


def npc_quest(text, quest_names):
    """(log, id) of the quest an NPC's script completes (npcUtil.completeQuest), or None."""
    m = re.search(r"completeQuest\s*\(\s*player\s*,\s*xi\.questLog\.\w+\s*,\s*xi\.quest\.id\.(\w+)\.([A-Z0-9_]+)", _code(text))
    area_log, names = quest_names
    log = area_log.get(m.group(1)) if m else None
    qid = (names.get(log) or {}).get(m.group(2)) if m else None
    return None if qid is None else (log, qid)


class Sources:
    """Where each map comes from on a server. index: the ScriptIndex (its kept_texts hold the scripts that name a map or
    are a map shop's NPC); modules: the paths of the module files the server loads."""

    def __init__(self, server, index, modules=()):
        self.server = server or ""
        self.vendors = {kind: [] for kind in SHOP_HOOKS}    # kind -> [(zone folder, NPC)]
        self.story = {}         # map -> [("q" | "m", log, id)]
        self.npcs = {}          # map -> [(zone folder, NPC)] that give it
        self.sold = {}          # map -> [(zone folder, NPC, price, currency)] on another trader's list
        quest_names, mission_names = guide_info.log_ids(self.server)
        for path, text in sorted(index.kept_texts.items()):
            part = path.split("/")
            if part[1] != "zones":
                owner = guide_info.script_owner(text, quest_names, mission_names)
                for name in given(text) if owner else ():
                    self._add(self.story, name, owner)
                continue
            who = (part[2], part[-1][:-4])
            for kind, hook in SHOP_HOOKS.items():
                if hook in text:
                    self.vendors[kind].append(who)
            for name in given(text):
                quest = npc_quest(text, quest_names)
                if quest:
                    self._add(self.story, name, ("q",) + quest)
                else:
                    self._add(self.npcs, name, who)
            cur = "bayld" if "bayld" in text.lower() else "cruor" if "cruor" in text.lower() else "gil"
            for name, price in re.findall(r"\{\s*" + MAP_REF + r"\s*,\s*(\d+)\s*,?\s*\}", _code(text)):
                self._add(self.sold, name, who + (int(price), cur))
        self.prices = map_prices(self._read("maps.lua"))
        self.chests = chest_maps(self._read("treasure.lua"))
        besieged, dynamis = _code(self._read("besieged.lua")), _code(self._read("dynamis.lua"))
        cost = re.search(r"delCurrency\s*\(\s*['\"]imperial_standing['\"]\s*,\s*(\d+)\s*\)", besieged)
        self.standing = {name: int(cost.group(1)) for name in re.findall(r"\[\d+\]\s*=\s*" + MAP_REF, besieged)} if cost else {}
        self.dynamis = {name: int(gil) for name, gil in re.findall(r"\[" + MAP_REF + r"\]\s*=\s*(\d+)", dynamis)}
        self.era = [e for e in (era_shops(t) for t in map(stats_info._read, modules) if SHOP_OVERRIDE.search(t)) if e]
        zone_lua = _code(stats_info._read(os.path.join(self.server, "scripts", "zones", ISLAND[1], "Zone.lua")))
        self.island = ISLAND[0] in given(zone_lua)

    def _read(self, name):
        return stats_info._read(os.path.join(self.server, "scripts", "globals", name))

    @staticmethod
    def _add(table, name, value):
        if value not in table.setdefault(name, []):
            table[name].append(value)

    def shop_stock(self, npc, enabled):
        """{map: gil} a map vendor sells: the era module's list while it counts, else the server's whole one."""
        for era in self.era:
            if npc in era["stock"] and (era["pre"] is None or not enabled(era["pre"])):
                return era["stock"][npc]
        return self.prices


# ---------------------------------------------------------------- the page's data
class MagicMaps:
    """sources: Sources; names: {key item: {"en", "ja", "desc_en", "desc_ja"}} of the client; ki_ids, zone_ids: the
    server's enums; region_ja: {region: Japanese}; zone_names: {zone: English}; npc_at: {(zone, NPC): {"name", "pos"}};
    place(zone, pos): its map square; story(kind, log, id): (English, Japanese); enabled(tag): its expansion is on."""

    def __init__(self, sources, names, ki_ids, zone_ids, region_ja, zone_names, npc_at, place, story, enabled):
        self.src, self.names, self.ki_ids, self.zone_ids = sources, names, ki_ids, zone_ids
        self.zone_names, self.npc_at, self.place, self.story, self.enabled = zone_names, npc_at, place, story, enabled
        self.shops = []         # {"kind", "town", "town_ja", "zone", "npcs": [spot], "sells": {map name: gil}}
        for kind in SHOP_HOOKS:
            self._shops(kind, region_ja)
        self.lands = [{"name": land, "regions": [
            {"name": region, "ja": region_ja.get(region, ""),
             "maps": [self.row(n) for n in maps.split() if "MAP_OF_" + n in ki_ids]} for region, maps in regions]}
            for land, regions in LANDS]
        ids = {n: ki_ids["MAP_OF_" + n] for shop in self.shops for n in shop["sells"] if "MAP_OF_" + n in ki_ids}
        for shop in self.shops:
            shop["sells"] = {str(ids[n]): price for n, price in shop["sells"].items() if n in ids and self.on(n)}

    def on(self, name):
        return self.enabled(NEED_OF.get(name))

    def _zone(self, folder):
        return guide_info.zone_of(folder.replace("-", "_"), self.zone_ids)

    def _shops(self, kind, region_ja):
        """One shop for the vendors of a town that sell the same maps."""
        stocks = {"standing": self.src.standing, "dynamis": self.src.dynamis}
        found = {}
        for folder, npc in self.src.vendors[kind]:
            zone = self._zone(folder)
            sells = stocks[kind] if kind in stocks else self.src.shop_stock(npc, self.enabled)
            if zone is None or not sells:
                continue
            town = TOWNS.get(zone) if kind == "town" else None
            key = (town or zone, tuple(sorted(sells.items())))
            shop = found.setdefault(key, {"kind": kind, "town": town or self.zone_names.get(zone, ""), "zone": zone,
                                          "town_ja": region_ja.get(town, "") if town else None, "npcs": [], "sells": dict(sells)})
            shop["npcs"].append(self.spot(zone, npc))
            shop["zone"] = min(shop["zone"], zone)
        order = list(dict.fromkeys(TOWNS.values()))
        self.shops += sorted(found.values(), key=lambda s: (order.index(s["town"]) if s["town"] in order else 9, -s["zone"]))

    def spot(self, zone, npc):
        at = self.npc_at.get((zone, npc)) or {}
        out = {"npc": at.get("name") or guide_info.npc_label(npc), "zone": zone, "area": self.zone_names.get(zone, "")}
        if at.get("pos"):
            out.update(self.place(zone, at["pos"]))
        return out

    def ways(self, name):
        """Every way to get a map on this server; [] when its scripts have none."""
        out = []
        for kind in SHOP_HOOKS:
            by_price = {}
            for i, shop in enumerate(self.shops):
                if shop["kind"] == kind and name in shop["sells"]:
                    by_price.setdefault(shop["sells"][name], []).append(i)
            cur = "Imperial Standing" if kind == "standing" else "gil"
            out += [{"kind": "shop", "group": kind, "price": p, "cur": cur, "shops": at} for p, at in sorted(by_price.items())]
        for folder, npc, price, cur in self.src.sold.get(name, ()):
            zone = self._zone(folder)
            if zone is not None:
                out.append(dict(self.spot(zone, npc), kind="npc", price=price, cur=cur))
        for kind, log, qid in self.src.story.get(name, ()):
            en, ja = self.story(kind, log, qid)
            out.append({"kind": "quest" if kind == "q" else "mission", "log": log, "id": qid, "story": en, "story_ja": ja})
        chests = {}
        for zone, kind in self.src.chests.get(name, ()):
            chests.setdefault(zone, []).append(kind)
        for zone, kinds in chests.items():
            zid = self.zone_ids.get(zone)
            out.append({"kind": "box", "box": " or ".join(kinds), "zone": zid, "area": self.zone_names.get(zid, "")})
        for folder, npc in self.src.npcs.get(name, ()):
            zone = self._zone(folder)
            if zone is None:
                continue
            spot = self.spot(zone, npc)
            # (ten Quasilumin share one script name, so their one spot would mislead)
            out.append({"kind": "note", "text": NOTES[name], **({} if name == "HUXZOI" else spot)} if name in NOTES
                       else dict(spot, kind="npc"))
        if name == ISLAND[0] and self.src.island:
            out.append({"kind": "note", "text": NOTES[name]})
        return out

    def row(self, name):
        ki = self.ki_ids["MAP_OF_" + name]
        text = self.names.get(ki) or {}
        out = {"id": ki, "en": short_name(text.get("en") or plain_name(name)), "ja": short_name(text.get("ja"), "ja"),
               "on": self.on(name), "how": self.ways(name)}
        for lang in ("en", "ja"):
            area = covers(text.get("desc_" + lang), lang)
            out["covers_" + lang] = "" if area == out[lang] else area
        return out

    def of(self, held):
        """What the page draws for a character (held(key item): it has it): the lands with "have" on each map, the shops,
        the maps this server has no way to give ("none"), and the expansions left out because they are off ("off"). A map
        of either kind that you hold anyway is in its land."""
        none, lands = [], []
        for land in self.lands:
            regions = []
            for region in land["regions"]:
                rows = []
                for m in region["maps"]:
                    have = bool(held(m["id"]))
                    if have or (m["on"] and m["how"]):
                        rows.append({**{k: v for k, v in m.items() if k != "on"}, "have": have})
                    elif m["on"]:
                        none.append({"id": m["id"], "en": m["en"], "ja": m["ja"]})
                if rows:
                    regions.append(dict(region, maps=rows))
            if regions:
                lands.append(dict(land, regions=regions))
        return {"lands": lands, "shops": self.shops, "none": none,
                "off": [name for tag, name in stats_info.EXPANSION_NAMES if tag in NEEDS and not self.enabled(tag)]}
