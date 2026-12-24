"""Makes world_monitor/regions.js: which region (and nation) each area belongs to, for the World monitor page.

Read from the server's own code, so it matches the game: zoneutils::GetCurrentRegion (src/map/utils/zoneutils.cpp)
with the zone and region numbers from the generated enums (build/generated/data/enums/zone.h, region.h; made by
the server build). Run again only if the server's zone list changes:

    python tools/make_regions.py <server folder>
"""
import json
import os
import re
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
OUT = os.path.join(ROOT_DIR, "world_monitor", "regions.js")

# Region display names (the enum names run together: "QufimIsland", "Litelor").
NAMES = {
    "Sandoria": "San d'Oria", "Bastok": "Bastok", "Windurst": "Windurst", "Jeuno": "Jeuno",
    "Ronfaure": "Ronfaure", "Zulkheim": "Zulkheim", "Norvallen": "Norvallen", "Gustaberg": "Gustaberg",
    "Derfland": "Derfland", "Sarutabaruta": "Sarutabaruta", "Kolshushu": "Kolshushu", "Aragoneu": "Aragoneu",
    "Fauregandi": "Fauregandi", "Valdeaunia": "Valdeaunia", "QufimIsland": "Qufim Island", "Litelor": "Li'Telor",
    "Kuzotz": "Kuzotz", "Vollbow": "Vollbow", "ElshimoLowlands": "Elshimo Lowlands", "ElshimoUplands": "Elshimo Uplands",
    "Tulia": "Tu'Lia", "Movalpolos": "Movalpolos", "TavnazianArchipelago": "Tavnazian Archipelago",
    "TavnazianMarquisate": "Tavnazia", "WestAhtUrhgan": "West Aht Urhgan", "MamoolJaSavage": "Mamool Ja Savagelands",
    "Halvung": "Halvung", "Arrapago": "Arrapago", "Alzadaal": "Alzadaal",
}
# The three nations and the regions that are "theirs" on the page: the city and its starting region.
NATION_OF = {"Sandoria": "San d'Oria", "Ronfaure": "San d'Oria", "Bastok": "Bastok", "Gustaberg": "Bastok",
             "Windurst": "Windurst", "Sarutabaruta": "Windurst"}


def enum_values(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for name, value in re.findall(r"^\s*(\w+)\s*=\s*(\d+)\s*,", f.read(), re.M):
            out[name] = int(value)
    return out


def region_cases(path):
    """{zone enum name: region enum name} from the switch in GetCurrentRegion."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    start = text.index("auto GetCurrentRegion(")
    body = text[start:text.index("\n}\n", start)]
    out, pending = {}, []
    for line in body.splitlines():
        m = re.search(r"case xi::ZoneId::(\w+):", line)
        if m:
            pending.append(m.group(1))
            continue
        m = re.search(r"return xi::Region::(\w+);", line)
        if m:
            for z in pending:
                out[z] = m.group(1)
            pending = []
    return out


def main(server):
    zones = enum_values(os.path.join(server, "build", "generated", "data", "enums", "zone.h"))
    cases = region_cases(os.path.join(server, "src", "map", "utils", "zoneutils.cpp"))
    table = {}
    for zone_name, region in sorted(cases.items()):
        if zone_name in zones and region in NAMES:
            table[zones[zone_name]] = NAMES[region]
    nations = {NAMES[r]: n for r, n in NATION_OF.items()}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("// Made from the server project's zoneutils::GetCurrentRegion by a tool (make_regions.py). Do not edit.\n")
        f.write("// Area (zone id) -> region, and the regions that belong to each nation on the page.\n")
        f.write("export const REGION_OF = %s;\n" % json.dumps({str(k): v for k, v in sorted(table.items())}, ensure_ascii=False))
        f.write("export const NATION_OF_REGION = %s;\n" % json.dumps(nations, ensure_ascii=False))
    print("%d areas in %d regions -> %s" % (len(table), len(set(table.values())), OUT))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("XIFO_SERVER", r"C:\ffxi-local\server"))
