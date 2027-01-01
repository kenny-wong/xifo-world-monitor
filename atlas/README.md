# Vana'diel Atlas

A zoomable world map of Vana'diel, the world of Final Fantasy XI, that colours every
area by the expansion that added it.

- Drag, scroll, pinch or use the arrow keys and `+` / `-` to move around a 14400 x 6000 px map.
- Each zone drawn on the map is a coloured area: blue for the original release, amber for
  Rise of the Zilart, violet for Chains of Promathia, red for Treasures of Aht Urhgan, pink for
  Wings of the Goddess, green for Seekers of Adoulin, and so on.
- Turn expansions on and off with their buttons (the map opens on the world up to Treasures of Aht Urhgan).
- Cities, dungeons, battlefields and areas that aren't drawn on the map (Abyssea, Dynamis,
  the sky, Escha, Reisenjima...) are markers at their entrance or beside the zone they belong to.
- **Colour and group by** expansion, land (Quon, Mindartia, Elshimo, Aht Urhgan, Ulbuka...), region or type.
  The map, the minimap and the list all follow it; the legend's groups fly you to them.
- **Connections between areas**: a curve for every zone line, through where the two areas meet on the map (where you can walk from one area into the next),
  taken from the LandSandBoat server's zone data. With **Each zone line where it really is** (on by default) every
  zone line, ship door and maw is drawn at its own spot, joined to where it lands you in the next area; off, one
  curve per pair of areas. Either way, the selected or pointed-at area shows its own zone lines, lit up.
  Where the base map itself draws a grey line between two areas (a thin road, or a dotted line to a dungeon), the
  connection follows that line and ends where it does; the rest keep a plain curve.
  Past ([S]) areas shown as markers put their zone lines on their present-day area's drawing, as the base map does.
  Point at a line to see the two areas it joins, how you cross (walk, warp, boat) and whose exit it is; "What the
  lines mean" under the switch explains the colours and dashes.
  Zoomed out, the map keeps the areas you pass through to reach others (tunnels, the Hall of the Gods...) and the
  fields the base map doesn't draw, so every area's way in can be seen without clicking.
- **Names on the map** in the page's language, or both languages; region names when zoomed out, more area
  names as you zoom in, never overlapping.
- Search any of the ~290 areas (`/`), open the full list (grouped like the map, each area in both languages),
  click an area for its details. Pointing at an area in the list rings it on the map, or shows an arrow to it.
  Fold the list's groups one by one, or all at once (Expand all / Collapse all); the folds are remembered.
- **Way to another area**: in an area's card, type where to go (or pick it on the map) for the route: each step
  with how you get there (walk, boat, airship, Cavernous Maw, Swirling Vortex, waypoint...) and the grid square of
  the exit or boarding door on the area's map. The route is drawn on the world map as one smooth line that crosses
  each border where the two areas meet, and is kept in the address.
- **Exits** on each area's map (green squares): point at one to see where it leads, click it to go there (in the
  large map you carry on in the next area's large map). The next area marks where you arrive (the exit back, ringed)
  and says where you came from, with a Go back link. The card's
  "Connects to" list gives each neighbour's exit squares too. Region names on the world map zoom to their region.
- **NMs, quest NPCs and mission NPCs** on each area's in-game map (the info card's map and the large view): point
  at a mark, or a name in the lists under the map, for the details (level, family, how it spawns, drops; the quests
  and missions an NPC is part of). Switch each kind on or off. The world map's tooltip counts them per area.
- **Monster library**: every monster of every area from the server's zone data (about 7,300 groups, 3,800 names):
  search by name or family, filter by level, type (ecosystem), aggressive only, with or without NMs. Each entry
  shows its picture (its type), level range, how many spawn and in how many areas, and what it detects you by.
  Click one to see where it lives on the world map: its areas light up with the number that spawn in each.
- **Items** (in the World monitor): every item those monsters drop, sorted by what it is for and then by kind, with
  job and level filters for gear. Pick one and the map shows the monsters that drop it, area by area, with the best
  chance in each; its card ranks the places (Treasure Hunter 0 to 4). An area's card lists what drops there.
- **Monsters on the area maps**: each area's card lists its monsters (merged by name, level ranges, aggressive /
  links badges). Point at one and its spawn spots and spawn areas light up on the area's map; the map also shows
  every spawn as a dot (switch it off with the other marks), and teleports (home points, survival guides, crags,
  maws, waypoints).
- **Where to hunt**: give your level range and solo or party; the best areas are ranked by the experience their
  monsters give at that level (the classic table XIFO uses), weighted for solo or party play and by how many there
  are, with the best prey, how each checks (easy prey ... incredibly tough, coloured), the experience a kill,
  and aggressive monsters well above you to watch out for. "Colour the map by it" colours every area by how good
  it is. While it is open, monster dots on the area maps take the check colours too.
- **Key places on the world map**, each switched on or off: HNMs and big NMs (Land Kings, 25,000+ HP or a long
  window), the lesser NMs that only come back every 18-24 hours (a smaller picture), big pop NMs (18,000+ HP, and the server's "legendary" ones such as the gods of Ru'Aun Gardens) and, on their
  own switch, the pop NMs of Abyssea, each shown as the monster itself (its picture from BG Wiki or FFXIclopedia,
  cut out of its backdrop, else its family's or its model's) with a small name under it (red HNM tag); "Monster
  picture size" sets how big (50 px to start); zoomed in every one shows its name, at middle zoom the one that
  matters more keeps its name where they overlap, and zoomed far out each is a small picture without a name; the strongest of an area with several has a gold
  star; a click pins a card with its level, HP, jobs, how it appears, behaviour and every drop with its item icon
  (pointing at a drop shows the item's type, description, gear line, uses and chance, with Treasure Hunter), and links to BG Wiki and
  FFXIclopedia; a picture of your own for an NM goes in `source/nm-pics/<NM name>.png` (committed) and is
  used before the wiki's; each NM follows the expansion filter by the expansion it came with, counted as the
  World monitor does (the content its monster is tagged with, or the newest expansion out when a later version
  update added it: Vrtra lives in an Original area but came in 2004, so it counts under Promathia);
  Voidwalker NMs (off to start): each of the 25 Voidwalker areas shows its boss (VW tag), whose card gives the
  area's whole ladder, tier by tier, with the abyssite that calls each one and where that abyssite comes from;
  "Voidwalker spots" on an area's map shows the spots where they hide;
  home points, survival guides, the Teleport crags, Cavernous Maws and waypoints (when zoomed in). In the areas whose
  drawing is fitted to the game's coordinates (most outdoor areas, plus Behemoth's Dominion and Valley of Sorrows)
  each stands at its exact spawn spot, a pin's tip on it; elsewhere it is placed inside its area or around its
  marker. Point at one for its details, click it to open its area with the place marked on the area's map.
- Drag the side panel's right edge, or the info card's left edge, to change its width (arrow keys on the edge too;
  double-click for the default). The info card starts wide enough for a readable area map.
- The address bar keeps the view, the selected area and the filter, so a link opens the same map.
- English or Japanese (EN / 日本語 beside the search): area and region names, expansion names and the page's words.
  Search finds an area by either language's name.
- With your own FFXI client: the expansions' logos, and each area's in-game map (every floor) in its info card;
  click it for a large view (wheel or pinch to zoom, arrow keys for floors). HD maps from Remapster when you use them.

Final Fantasy XI is © Square Enix. This is an unofficial fan page. The base map is a
fan-made world map; see `source/` for where it came from.

The atlas is part of the World monitor and changes only there. The public copy at https://vanadiel-map.pages.dev
stays as it was on 2026-12-08 (atlas 1.30.0) and is no longer updated.

## In the World monitor

The atlas lives in the [XI: Forever Offline World monitor](../README.md)'s `atlas/` folder. The monitor serves it as
its **World map** tab at `/atlas/`, and only there the page turns on its live layers (`public/js/live.js`,
`public/js/live-ui.js`): it finds the monitor's `/api/atlas/` routes and shows you and the other real players, with
Find me and Follow me, and opens the area you are in on your floor; the NMs that are up (moving where they stand, with
their HP), their timers, the ones killed and by whom, each big NM's history on its card, where to camp for your
level with the way there, your travel lines and knockouts, the heatmap of where you go and stay, and the replay of a
session (`public/js/live-history.js`). On the public site nothing of that is asked for.
Served by the monitor, the area maps and item icons come from your game client, so `public/game/maps/` and
`public/game/items/` are not in git (the tools below make them on your PC when you want them on disk).

The side panel is in pages (a tab bar at its top): **Map**, **Monsters** and **Areas**, plus **Live** and **Travels**
when the World monitor serves the page. The page shown is remembered.

## Run it

Plain HTML, CSS and JavaScript modules in `public/`, no build step and no runtime dependencies.

```sh
npm install        # Wrangler, for the local server
npm run dev        # http://localhost:8880 (without the live layers; the World monitor's World map tab has them)
npm test           # node --test (the World monitor's tools/run_tests.py runs these too)
```

## The game's names, logos and maps (from your client)

These are Square Enix's. `tools/extract_game.py` reads them from the FFXI client named in the XIFO kit's
`config.json` (and the HD map packs Ashita's XIPivot uses) into `public/game/` (about 70 MB with the files below).
Everything there is committed except the area maps (`maps/`) and item icons (`items/`), which the World monitor
reads from the client itself; to have them on disk, run `extract_game.py` and `extract_points.py` once. It uses the XIFO World monitor's client reader (`../world_monitor_maps.py`: the atlas lives in the World monitor's `atlas/` folder). Without it the
page still works, in English names only, with text in place of logos and no area maps.

```sh
python tools/extract_game.py            # about 4 minutes; --size 512 for smaller maps
node tools/build-quest-npcs.js          # quest / mission NPCs from the server (writes tools/quest-npcs.json)
python tools/extract_points.py          # about a minute and a half: NMs and those NPCs placed on the maps (public/game/points/),
                                        # the drops' item details and icons (public/game/items/)
python tools/extract_people.py          # seconds: shops with their goods, guilds, services, townspeople (public/game/people*)
python tools/extract_ways.py            # about two minutes: the ways between an area's own maps (public/game/ways.json)
python tools/extract_warps.py           # seconds, after the two above: teleporters, portals, ladders and doors (public/game/warps.json, and rides.json for the routes)
python tools/extract_walk.py            # a few minutes: every area's walkable ground, for route times (public/game/walk.bin.gz)
python tools/extract_mobs.py            # about 5 minutes: the monster library, key places (public/game/mobs*)
python tools/extract_drops.py           # about a minute, after extract_mobs: every monster drop (public/game/drops.json)
python tools/fetch_pics.py [--out dir]  # about 10 minutes the first time: the big NMs' pictures (public/game/pics*)
```

`fetch_pics.py` asks BG Wiki's MediaWiki API for each big NM's page and keeps the picture named after the NM; for an
NM without one it asks FFXIclopedia's (the picture named after the NM, else the page's main picture), and only then
falls back to BG Wiki's picture of its family or of the model it uses. Each is saved as a small WebP, cut out of its
backdrop: its own transparency or a plain backdrop, else the screenshot is cut with OpenCV's GrabCut
(`tools/cutout.py`; hints for pictures it gets wrong go in `tools/pic-cuts.json`). They are kept in `public/game/` with
the rest; the page credits both wikis under the base map's credit.
`--out .cache/pics-stage` writes them elsewhere to look them over first; `.cache/pics-report.json` lists how each
was cut and which NMs still have only a family picture.

`extract_mobs.py` reads the server's `data/zones/*/mobs.yaml`, `regions.yaml` and `npcs.yaml` (with the modules'
patches, as the server merges them), `data/ecosystems.yaml`, the era experience table and the Teleport spells'
destinations; monster names come from the client, as you see them in game. It needs PyYAML and the XIFO kit's
`build_mobdb_data.py` (its monster reader).

`extract_drops.py` reads the same zone files for each monster's `loot` (a "one of" group's items share its chance
by their weights) and keeps the monsters the library keeps, under the same names (a test checks them against
`mobs.json`); item names, descriptions and icons come from the client, kinds and gear from the server's item tables.

The NMs come from the World monitor's `world_monitor/nm_data.json`; the quest and mission NPCs from the server's
quest, mission and NPC scripts and `data/zones/*/npcs.yaml`. Each is put on the right floor of the area's map as the
World monitor does it (the picture, then the heights).

## How the data is made

| File | Made by | What it holds |
|---|---|---|
| `source/world-map.jpg` | (input) | The base map, 14400 x 6000 px |
| `public/tiles/` | `python tools/make_tiles.py` | 512 px WebP tiles, 6 zoom levels, plus `overview.webp` |
| `tools/places.json` | by hand | Seed points inside each drawn zone; marker spots for cities and dungeons |
| `public/data/zone-shapes.json` | `python tools/make_zones.py` | One outline per drawn zone |
| `tools/areas.json` | by hand | Every area: name, expansion, type, region, parent |
| `tools/quest-npcs.json` | `node tools/build-quest-npcs.js [server folder]` | The NPCs quests and missions use, with their positions |
| `public/data/roads.json` | `node tools/dump-gates.js && python tools/make_roads.py [--review]` | The connections that follow a grey line drawn on the base map: the line traced from the picture (after a change to the zone lines or the map fits, run it again) |
| `tools/links.json` | `node tools/build-links.js [server folder]` | Zone lines (with where each exit is), boat / airship runs with their boarding doors, Cavernous Maws, from the server's zone data and `maws.lua` |
| `tools/entrances.json` | by hand | Other ways in (Adoulin waypoint, Swirling Vortices, a few doors), each from its script |
| `tools/map-fits.json` | `python tools/fit_maps.py` (then reviewed by hand) | For each area drawn on the base map, how game x / z become world-map pixels |
| `public/data/zones.json` | `npm run build:catalog` | What the page loads: areas + shapes + marker spots + links + fits |

`make_zones.py` finds the zone maps drawn on the base map (inland pixels with many fine
lines or a fill unlike the plain parchment), keeps the drawn areas that hold a seed and
gives every pixel to the nearest seed. To fix a border, add or move seeds in
`tools/places.json` and run it again. The Python tools need `pillow`, and `make_zones.py`
also `numpy`, `opencv-python-headless` and `scipy` (development only).

Areas without a seed or a point are placed in a ring around their parent zone and marked
"not drawn on the map".

`fit_maps.py` finds where each in-game map sits on the base map. The base map's areas are the in-game maps traced at a
few fixed scales (most at 0.2915 world pixels per game unit, the San d'Oria side nearer 0.25), north up, so for each
area it takes the outline of the in-game map (its ink along the edge of the walkable ground, read from the server's
navmesh), tries those scales and every offset nearby, and keeps the one where the outline lies on the world map's
lines. It saves a picture of each fit (the in-game map laid over the base map) in `.cache/fits/`; fits that are wrong
go in the file's `reject` list, and areas drawn without an outline (found from their marker) in `marker`. It needs the
client, the server's `navmeshes/`, and `numpy`, `opencv-python-headless`, `scipy` and `pillow`.
