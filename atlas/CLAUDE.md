# Vana'diel Atlas

Vana'diel Atlas: a zoomable FFXI world map that colours every area by the expansion that added it.
Plain HTML/CSS/JS modules in `public/`, no build step, no runtime dependencies.

## Where it lives (user, 2026-12-08: "put them into single repo")
- Since 2026-12-08 the atlas is the `atlas/` folder of the **xifo-world-monitor** repo (merged from its own repo).
- The monitor serves it as its **World map** tab at `/atlas/` (`world_monitor_atlas.py`): the live layers turn on only
  there (`public/js/live.js` DOM-free + tests/live.test.js, `live-ui.js`, `live-history.js`; since monitor 2.106.3 NM states, timers and camps are in `live-nms.js` + `nm-state.js`, where to hunt in `hunt.js` + `hunt-ui.js`, their words in `words.js`, their styles in `own.css`; most other code is shared, see `core_files.json`). On vanadiel-map.pages.dev
  nothing of it is asked for.
- **`public/game/maps/` and `public/game/items/` are not in git** (root .gitignore): the monitor answers those URLs from
  the game client (`area_map_png`, `icon_png`), and the monitor's updater downloads the repo zip (60 MB limit in
  installed monitors), so the repo must stay small (release zip ~20 MB). `extract_game.py` / `extract_points.py`
  still make them on disk when wanted.
- **vanadiel-map is frozen (user, 2026-12-08: "keep vanadiel-map there and freeze, no more change needed for that
  project. Further update will be done in world monitor only").** vanadiel-map.pages.dev stays live as last deployed
  (atlas 1.30.0, 2026-12-08); never deploy it again (the `deploy` script is gone). The atlas has **no version of its
  own** since monitor 2.41.1 ("no need to show monitor version in atlas heading"): no heading badge, no
  `package.json` version (a test checks); a change bumps only the monitor's `VERSION` / `PAGE_VERSION`.
- Shipping follows the monitor's rules: every version committed, pushed and released (`python tools/make_release.py`
  from the repo root, after `python tools/run_tests.py`, which runs `atlas/tests` too).
- Public repo: nothing tied to one server (tools take the server from `XIFO_SERVER` / the kit's config via
  `world_monitor_paths`, JS via `tools/server-folder.js`).
- Live layers (1.21.0-1.23.0, monitor 2.31.0-2.33.0): you / other players (`pickMe`: saved, else the travel history's
  latest, else by name), Find me, Follow me, card on your area and floor; NM chips (`nmChip`; since 1.31.0 none while up: the user chose option G of `.cache/design/nm-up-options.html`, red `.kp-sonar` rings at the spot or feet + a green dot before the name tag, no HP bar or glow; HP only in the tooltip), cards moved to
  the live spot in fitted areas, killed greyed (`killOf`: kill newer than spawn, under 24 h), other up NMs, NM log,
  NM card History (`/api/atlas/nm?zone&name`); camps (`campsFrom` on library `huntTop()`, `setHuntLevel`); travel
  lines, knockouts, heatmap (a switch since 1.29.0, user: "red colour", "detailed to where the player stays", "all other things not shown": `#heatSwitch` bar at the bottom centre + the Travels checkbox; `body.heat-mode` darkens the tiles and hides every other layer, zones stay clickable but invisible; `heatOnWorld` gives per-area spots (fit exact, drawn areas via `placeOnShape`, marker areas as `.heat-dot`), `paintHeat` in live-history.js draws soft discs on a canvas and maps the grey through `heatPalette()` (deep red to white, `HEAT_STOPS`) into a `data:` PNG `<image>` per area (CSP has no `blob:`), cached by heat `rev` + mode; area maps fetch `/heat?zone=` on demand and get a 1024 px picture; log scale, `heatStrength` floor 0.22 so a spot run once still shows), replay
  (`replayAt`, `#replayBar`). Hooks into app.js: `live?.drawArea` in `drawPoints`, ctx `areaTargets`, `centreAt`;
  library.js: `kpList`, `isBig`, `kpLiveTip`, `nmOpened`, `onHuntRanked`, `huntTop`, `setHuntLevel`.
- NMs you beat (monitor 2.61.0, user chose "since the kill before" + "trophy marks + list"): `nmJourneys` (live.js)
  cuts the trail into one journey per kill of yours (start = latest of the kill before, the segment's start, entering
  the NM's area); live-history.js draws `.live-beat` trophies (world) / `.bm` (area maps), `#liveBeat` list, picked
  journey `.jy` / `.tmj` gold over `.faint`; setting `show.beat`; the trail is fetched with `events=1` (drops named by
  `Monitor.atlas_trail`). Icon `public/img/trophy.svg`.
  2.62.0 (user): one trophy per NM at its last kill (`beatGroups`), badge `.beat-tag` (HNM / NM by `nmFacts`: key place
  kind hnm and not lesser, level from the key place or `game/points/<zone>.json`), decluttered (`declutterBeats`, also
  from app.js `scheduleOverlay` via `live.declutterSoon`), instant hover box through app.js's `#tip` (`live.beatTipAt`;
  area maps: own pointermove on `.pts .bm`).
- Replay bar (monitor 2.68.0, user): own timeline under a see-through `#rpSlider` (`.rp-bands` still runs from
  `stillSpans`, played part through `--done` clip, `.rp-ticks` day starts), `#rpDay` "Jump to day" (`replayDays`),
  speed stepper `RP_SPEEDS` / `stepSpeed`, keys on a window capture listener (before viewer.js's arrow panning):
  left / right `skipStep`, [ ], Space. Date badges where each day starts on the trail (`dayStarts`; `.live-day` world,
  `.dm` area maps). Sessions have Forget (two clicks, POST `/api/atlas/forget`). Heatmap by time only (Visits removed).
- Panel pages (1.25.0): `#ptabs` + `[data-ptab-panel]` (live, travel, map, mon, items, areas), `setPanelTab`, setting `ptab`.
- Items page (monitor 2.82.0, user 2026-12-21: "picking an item and it'll highlight which enemies + areas has it",
  "the items could be more organized"):
  - Data: `tools/extract_drops.py` (after extract_mobs; ~1 min) -> `public/game/drops.json` (~1.2 MB, fetched the first
    time the page or an area card needs it): `items {key: [en, ja, details]}` in items.js's shape (ja name from the
    client's Japanese files, else item_basic.sql's name_jp; this PC's client has none) and `drops {key: [[zone,
    monster, rate 1/1000]]}`. It copies extract_mobs's spawn checks in the same order (keep them in step!);
    `tests/drops.test.js` fails when a (zone, monster) is not in mobs.json. Roaming monsters only (2,875 items, 4,404
    monsters at 2.82.0): battlefields, events, scripted spawns are left out like the library.
  - `public/js/drops.js` (DOM-free): `SHELVES` (9 shelves by use, sections inside; names are item kinds so they follow
    EN / JP), `shelfOf` (AH category, else slot / weapon skill, else `BY_NAME` regexes, else NM data uses pop / quest,
    else other/misc: 273 left there at 2.82.0, mostly Abyssea / Dynamis trade items), `filterItems` (query EN / JA,
    job + level only for gear), `whereItDrops` (best chance, then most monsters; TH via items.js `dropChance`),
    `areaDrops`.
  - `public/js/items-page.js`: markup in index.html (`#itQuery`, `#itShelves`, `#itSubs`, `#itGearRow`, `#itOrder`,
    `#itFocus`, `#itCard`, `#itList`); own localStorage `atlas:items:v1` (shelf, sub, job, lv, order, th, item); hover
    box = items.js `itemTipHtml` in `#itemTip`. Page words via `tr()` (English per 2.43.0), item names / kinds by lang.
  - Hooks: app.js (`setupItems` after the library, `mon-view` also on items, `items.unfocus` on leaving, `opened`,
    `onFilters`, `applyLanguage`, `areaSection` / `renderArea` = the area card's "Drops here"); library.js
    `api.setFocusItem({byName, chanceOf})` = a third focus beside monster / family / hunt, drawn by `drawFocus` with
    `.mob-badges.item-mode` and `.mb-ch` (chance pill), `api.entryOf(name)`. Styles at the end of style.css.
- Monsters page (monitor 2.44.0, user): `#map.mon-view` while `state.ptab === "mon"` hides `.kp-layer`, `.live-nms`,
  `.live-camps`, `.live-hist`, `.links`, `.gates` (temporary: the other pages bring them back). The library and hunt
  lists have no height cap (the panel scrolls, `.mob-tools` sticky). The picked monster's `.mob-badge` per area: picture
  (`picOf`, big NMs) or eco icon, `Lv lo-hi`, `×n`; overlaps moved by `spreadBoxes` (labels.js) from `api.declutter`.
  Since 2.47.0 (user chose option 1 of `.cache/design/badge-options-2.html`, "combine E and C"): the bare cut-out
  `.mb-pic` (family picture, a big NM's own, else the drawn icon) with a thin white outline, `.mb-lv` tag under its
  feet, `.mb-n` red count bubble top right; size `--mb` = 1.6 x `--kp-s` (the Monster picture size slider).
  2.49.0: the tag is `.mb-tag` = `.mb-names` (NOT `.mb-nm`: that is the list's red NM badge) + bold Lv. Family order:
  a heading's name button (`data-fam`) shows the whole family (`api.focusFam`, `setFocusFam`; from the filtered
  `found`), one badge per area with its monsters' names (two, else "first +n"), level range and spawns; the chevron
  (`data-fold`) folds. `.mob-badges.fam-mode`: smaller and no names until the near band, `spreadBoxes` tries 2.
  Far band: every badge 0.8 x `--kp-s`, picture and count only. `setFocus(null)` clears both.
  2.50.0 (user: "click on where to hunt camp, should show like Mon lib"): a click on a hunt row (`data-hunt-zone`; the
  name still selects the area, elsewhere on the row selects it too) sets `api.focusHunt` (`setFocusHunt`): the row's
  `prey` as a ring of badges round the area (`drawHuntFocus`: `ringOffsets(n, ringRadius(n, 80))` stretched x1.15 /
  y0.72, `--rx/--ry`, `.ring` no pointer, `.hunt-mode` skips spreadBoxes), each with its check-colour dot.
- Family icons (monitor 2.46.0, user: "use its real image with size fitted into an icon", one per type):
  `.cache/venv/Scripts/python.exe tools/fetch_family_pics.py` lists BG Wiki's `Category-<Family>` pictures (one
  request), matches them to mobs.json families (`FAMILY_FILES` for bird / botuli / cactaur / lizard), cuts them out
  (`cut_out`, else the rembg model; raws + masks in `.cache/pics-raw/fam-*`) into 72 px squares
  `public/game/fam/<family>.webp` + `game/fam.json` (in git, ~750 KB). 173 of 184; no BG Wiki picture (drawn icon
  kept): unclassified, statue, shadow, frog, spheroid, hume, elvaan, tarutaru, shinryu, shadow_lord,
  cloud_of_darkness. library.js `mobIcon(fam, eco, cls)` everywhere a monster icon was drawn (rows, focus bar,
  badges, area card list, NM tooltips / card without a picture); CSS `img.fam-pic` with a light rim for dark ones.
  Separate folder because fetch_pics.py deletes any `pics/*.webp` it did not make.
  Since 2.48.1 (user pointed at FFXIclopedia's Mikilulu page): `FFX_FAMILY` gives the families BG Wiki lacks the main
  picture of one monster's FFXIclopedia page (frog Mikilulu, shadow Dark Stalker, statue Goblin Statue, spheroid
  Mother Globe, hume Cherukiki, tarutaru Uran-Mafran, elvaan Alsha, shinryu, cloud_of_darkness, shadow_lord Dynamis
  Lord; fam.json row gets a 4th item "ffx"). 183 of 184: only "unclassified" (unrelated monsters) keeps the drawn icon.
- 1.26.0 (user, 2026-12-08: "remove this part"): the "World as of" timeline and "Highlight only what that step added"
  are gone; the expansion buttons alone choose (`START_STEP` still sets the opening set and the hash's default).

## Commands
- `npm run dev`: Wrangler Pages dev server on **port 8880** (unique to this project).
- `npm test`: `node --test "tests/*.test.js"` (115 tests: view maths, catalogue, builder, links, groups, labels, monsters, items, site checks).
- `npm run build:catalog`: rebuild `public/data/zones.json` from `tools/areas.json`, `tools/places.json`,
  `public/data/zone-shapes.json` and `tools/links.json`.
- `node tools/build-links.js [server]` (default `XIFO_SERVER`, else the kit's config `server_dir`): `tools/links.json`, the zone-line
  pairs from `data/zones/*/zone.yaml` (folder name = `scripts/enum/zone.codegen.lua` key). 230 links in 1.2.0.
- Python tools (dev only; a venv with pillow, numpy, opencv-python-headless, scipy, scikit-image):
  - `python tools/make_tiles.py`: 512 px WebP pyramid (levels 0-5) + `overview.webp` from `source/world-map.jpg`.
  - `python tools/make_zones.py [--preview out.jpg]`: zone outlines from seeds. Then run `build:catalog`.
- `python tools/extract_game.py`: names (EN/JA), logos and every area's in-game map from the user's FFXI client into
  `public/game/` (committed except maps/ and items/, see above). Imports
  `../world_monitor_maps.py` (the monitor is the parent folder); HD maps via XIPivot overlays, shrunk to 1024 px WebP.
- NMs and quest / mission NPCs (1.4.0): `node tools/build-quest-npcs.js` (server -> `tools/quest-npcs.json`, committed;
  parsing in `tools/quests-build.js`, tested), then `python tools/extract_points.py` (needs the client: places the
  monitor's `nm_data.json` NMs and those NPCs on the maps with `wm.Maps.scores` + `wm.by_height` + `wm.to_pixel`)
  -> `public/game/points.json` (counts) + `points/<zone>.json` (in git with game/). A place is
  `[map, px, py, grid]` on the 512 picture; the page overlays an SVG `viewBox="0 0 512 512"` on the map picture.
  Shops, guilds, services and townspeople: `python tools/extract_people.py` -> `game/people*` (needs lupa; `--out <folder>`
  with `XIFO_SERVER` = plain LandSandBoat makes the retail monitor's).
  Ways between an area's own maps: `python tools/extract_ways.py` -> `game/ways.json` (collision mesh floor numbers along the
  navmesh's links, lifts and gates from the server's YAML; `--zone <id>` redoes one area). After a change of its rules look at the
  marks on the pictures: they belong on the stairs drawn there.
  Teleporters, portals, ladders and doors that are events, not zone lines (2.128.0): `python tools/extract_warps.py` ->
  `game/warps.json` (seconds; `--server` plain LandSandBoat gives the same file). It runs the server's area scripts in lupa with a stand-in
  player; landings inside an area come from the client's event files (file 5820 + zone, 84735 + zone from 256; opcode 0x47
  moves the player: x, z, height, heading in 1/1000). Run it after `extract_points.py` / `extract_ways.py` (it leaves out what
  they have). `joinWarps` (points.js) adds it to both lists in the page; exits.json stays zone lines only, since the NMs
  tab reads which areas lie inside which from it.
  The same run writes `game/rides.json` for Suggest route (2.129.0): every one in game coordinates, those that stay on one map
  too, read by `rides.js`. `need` = a key item or story progress (`NEEDS`), `note` = what anyone can do there (`NOTES`). The
  stand-in who has nothing finds which ones ask for something; **one that is in neither list stops the run**: read its script
  and say what it asks for. It cannot see doors a click or a fight opens (`getAnimation`): grep the scripts for `OPEN_DOOR`.
  Walking distances for routes: `python tools/extract_walk.py` -> `game/walk.bin.gz` (the navmeshes as points about 12
  yalms apart, with the ways between them; it reuses extract_ways' navmesh reader, lifts, gates and doors). `walk.js`
  reads it; its `SMOOTH` (0.88) takes off the zigzag through the points, set against 270 exact paths in eight areas
  (all joined). `--zone <id>` writes only those areas, so give it `--out <scratch folder>`.
  Quest titles, NPC and NM names are English only (no Japanese source); items and kinds are in both languages.
- Routes (1.5.0): `public/js/routes.js` (`buildGraph`, Dijkstra `findRoute` with `WAY_COST`: walk 1, door 1, maw /
  vortex / device 2, boat / airship / waypoint / portal 3, parent "entry" 4). Graph = zone-line `links` + `ships`
  (pairs of transport runs named `<a>_<b>_<boat|airship>` in each port's zone.yaml) + `entrances` (maws from
  `scripts/globals/maws.lua` + hand-written `tools/entrances.json`) + catalogue parents. Unreachable on purpose
  (only mission warps or unknown): Lumoria (Al'Taieu...), Limbus, Chocobo Circuit, Gwora, Mog Garden, Silver Knife,
  Feretory. Exits: `links.json` `exits` (zone line `from`, ship doors, maw / vortex / waypoint NPCs) placed by
  `extract_points.py` into `public/game/exits.json` `[to, map, px, py, grid, kind]`. Route kept in the hash `&r=<id>`.
  `flyToBox()` fits a box between the panel and the info card.
- Curves (1.6.0): `buildCatalog` adds each link's border point (`borderPoint()`: middle of the shared outline of two
  drawn areas, else the midpoint of their nearest vertices under 80 px) as `links[i][2]`. `public/js/curves.js`
  draws links (`linkPath`: through the border point, else `bendPoint` arc) and the route (`routeChain`: one
  Catmull-Rom chain, tension 0.55, one path per step for styling). `state.cameFrom` = the area selected before; its
  exits in the new area get `.came-from` (white ring) and the card opens on that floor with an arrival note.
- Actual zone lines (1.9.0): `build-links.js` adds where a zone line lands you (`at` x, z) to `links.json` exits
  `[to, x, y, z, kind, ax?, az?]`; `buildCatalog` puts them on each zone as `gates` `[[to, x, z, kind, ax?, az?]]`.
  `public/js/gates.js` (DOM-free): `gateSpot` (exact by `zone.fit`, else `placeOnShape` with mobs.json `ext`),
  `gateLinks(za, zb, kinds, extOf)` pairs each line with the line back that starts within 40 game units of where it
  lands (else its landing spot, else the nearest way back; a marker area without a fit is its marker), one pair per
  way. app.js draws one `<g class="gate">` per link in `gateG`; setting `gates` (`#showGates`, default on, under
  "Connections") shows them for all instead of the single curves; the selected / hovered / pointed-at area always
  shows its own (even with connections off). Routes pass through both ends of the zone line nearest their way
  (`routeVia`, `bestPair`; `routeChain` takes a list of via points). Areas on the base map are often drawn apart, so
  a pair can span a gap (Adoulin, Yuhtunga - Yhoator); San d'Oria's city markers sit west of their real gates.
- Drawn lines (1.10.0): `node tools/dump-gates.js` (-> `.cache/gate-pairs.json`: every way as the page places it,
  with sure 2 / 1 / 0 = trusted fit (manual or scale 0.2915 +- 0.009) / unchecked fit / rough) then
  `python tools/make_roads.py [--review] [--mask x0,y0,x1,y1 out.png]` (dev venv; scipy Dijkstra, no scikit-image) ->
  `public/data/roads.json` {"a-b": [[ax, ay, bx, by, [x, y, ...]]]} (committed). The base map's grey lines are
  parchment darkened to ~0.7 with the same hue (`classes()`: line / weak (beside ink) / dark); a cheapest path from
  end to end rides them (off 14, weak 7, ink 40); kept when both ends are within 110 px (200 for rough ends), >= 80%
  of the line part is on line and it is not shorter than 0.9 x the longer off-line end. Ends: a trusted spot is kept
  (labels hide the last stretch of many lines), unless the line runs on >= 8 px (then its end); an unchecked or rough
  spot moves to the line's end. 27 ways in 1.10.0; refused on purpose: Jugner - Batallia (detour), lines under big
  labels (N - S Gustaberg), the darker roads between touching areas (Sarutabaruta), Aht Urhgan / Adoulin (none
  drawn). `applyRoads()` in gates.js matches rows to pairs by their ends (0.6 px), so **after changing zone lines or
  fits run both again** (a test fails on stale rows between fitted areas). app.js draws `smoothPath(road)`; routes go
  through the road's points. Review pictures in `.cache/roads/`.
- One line per exit (1.10.1): `gateLinks` gives every way out of an area exactly one pair end (a test checks all
  fitted areas; `landing` ends = where a one-way line lands, no dot; rough spots that coincide are set 8 px apart; any
  area can stand in as its own point `anchor`). The selected area's neighbours get `.nb` (`markNeighbours`, `selNb`
  in `isShown`): their markers and lines show whatever the Cities / Dungeons / Other switches and the zoom say (not
  the expansion filter), so the lines match the green exit boxes on its map.
- Past areas on the present drawing (1.10.2): a `[S]` area placed beside its present-day area (`near`, name = that
  name + " [S]") gets `twin` (that area's id) and `twinFit` (its fit) in `buildCatalog`: the base map draws both eras
  on one drawing (purple labels, dotted lines such as "Grauberg" inside North Gustaberg and Pashhow), and the game
  uses the same coordinates. `gateSpot` places a past area's ways with `twinFit` (so Grauberg [S] - North Gustaberg
  [S] ends on North Gustaberg's drawing and follows the dotted line); between an area and its own twin (the maws)
  the twin stays its marker. dump-gates counts twin spots as unchecked (sure 1: the land differs a little in the
  past), so a line runs on to the drawn line's end. Selecting an area lights its other era's ways too (`eraOf`,
  `near-hot`, white): they are not its own exits. make_roads: darker dots of some dotted lines (0.5 - 0.6) are
  `mid` (cheap to step over); lowering the line threshold itself lets label pointers in (tried, refused). 37 ways.
- Maws (1.10.3): an area can hold several NPCs called Cavernous Maw. `build-links.js` gives each its destination by
  where it stands: the past area for the one nearest `maws.lua`'s dest (both eras share coordinates), the Abyssea area
  (`abyssea.lua` entrance table) for the one nearest where its exit table brings you back; the rest get none. Before,
  every maw NPC went to the past area (wrong in North Gustaberg and Jugner). 9 Abyssea maws are entrances now. After
  `build-links.js`: `build:catalog`, `extract_points.py` (mini map exits), `dump-gates.js`, `make_roads.py`.
- Line legend and tooltips (1.11.0): each drawn way has an unseen wide `.gate-hit` path (`pointer-events: stroke`,
  `data-gate` = index in `gateInfo`) inside its `.gate` group; `gateTip()` in app.js says the two areas, how you cross
  (`gateWalk` / `gateWarp` with the entrance's own name from `wayNote` / `gateShip`), whose exit it is (`gateOwn`,
  `gateEra`) and `gateRoad` / `gateApprox`. A click on a line goes to the area under it (`elementsFromPoint`), or
  does nothing on open map. Legend `#lineLegend` (a `<details>` under the Connections switches, CSS swatches `.ll-*`).
- Through areas (1.12.0): `throughAreas(zones, graph)` in routes.js = the 17 fields the base map does not draw
  (Ru'Aun Gardens, Al'Taieu, the past [S] fields...) + the 24 marker areas joined to two or more main areas (drawn /
  city / field; parent "entry" ways don't count): Hall of the Gods, the tunnels, the Gates... They get `.through`,
  stay on the far zoom band with their lines (`isShown`, CSS far rule) and may show a name there (priority 1).
  `markerGroup` "field" (class `k-field`, same diamond) follows no layer switch: undrawn fields used to hide with
  "Battlefields, instances, other", taking their connections with them.
- Big NMs (1.13.0): `is_big_nm` also takes the server's "legendary_*" species and popped NMs from 18,000 HP (`POP_HP`;
  the four gods of Ru'Aun Gardens run 19,000 - 25,000 and only Suzaku passed the old 25,000) -> 150 big NMs. After
  `extract_mobs.py` run `fetch_pics.py` (raw pictures are kept RGBA now: wiki pictures that are already cut out keep
  their transparency; before, their hidden colours showed as streaks). On the map: `layoutRings()` spreads the key
  places that are switched on evenly round an area's marker (`ringRadius(n, size)`); `strongestByZone` marks the
  strongest of an area with several (`.kp-top`: star, 1.3x, name kept); a click on a big NM pins `#nmCard`
  (`openNm` / `nmHtml` in library.js: picture, level, HP, jobs, how it appears, behaviour, all drops from
  `points/<zone>.json`, "Show on the area map", "Open in the monster library", `studyLinks` to BG Wiki and
  FFXIclopedia; Esc or x closes; other key places still open their area).
- Strongest by region, pop chain (1.14.0): `strongestByGroup(places, groupOf)`; library.js groups by the area's
  `region` (Tu'Lia -> Kirin, Lumoria -> Absolute Virtue), by area when there is no region or it is "Abyssea".
  `extract_mobs.py` `pop_chain()` -> mobs.json `chain` {"zone:name": [needs, gives]} ([item, NM, zone]; items
  dropped by more than four NMs are skipped); the NM card shows "Pop items come from" / "Its drops pop", each NM a
  button (its own card when it is a big one on the map, else its area's map).
- Key places and the layer switches (1.14.1): key places follow only their own switches and the expansion filter,
  not Cities / Dungeons / other (21 of the 47 HNMs are in dungeons: Serket in Garlaige Citadel). `avoidRings()`
  (with the names' declutter) turns a ring of cards to its clearest side when it lands on a card fixed on the map
  (`ringTurn`, `turned`, `RING_TURNS` in mobs.js; `ringNow` keeps each ring's layout and turn).
- More big NMs, own pictures (1.15.0):
  - `tools/nm-fixes.json` + `extract_points.load_nms()` (used by extract_mobs too): corrections to the monitor's NM
    list for the atlas only. Za'Dha Adamantking (Qulun Dome, the Quadav king) was "unused" there: set to timed, 3 days.
  - `is_big_nm`: kind "other" (scripted spawns the monitor can't time) counts from 25,000 HP: Dark Ixion (7 past
    areas), Lumber Jack, Cemetery Cherry, Huu Xalmo the Savage. Left out on purpose: the Voidwalker NMs (Yilbegan...
    in ~25 areas), Sandworm (no HP in the data), the 21-24 h NMs under 10,000 HP (Diamond Quadav, Old Two-Wings...).
  - `source/nm-pics/<NM name>.png|jpg|webp` (in git since 2026-12-08): a picture given by hand is used before the wiki's
    (`own_pictures`, `trim_frame` drops a dark strip along an edge, `cut_out` now also clears sizeable pure-white
    patches shut in by the monster); pics.json row gets a 5th item "given" (no BG Wiki credit in the tooltip).
    Fafnir's is the user's (2026-12-07).
  - `STRONGER_KINGS` (Nidhogg, King Behemoth, Aspidochelone) win the star on equal HP and level; `ringRadius` sets
    rings of two or three wider (2.3 sizes) so both names fit (Nidhogg's was hidden beside Fafnir's).
- Lesser NMs (1.16.0): `is_long_window_nm` (out in the world, window or timer from 18 h, any HP, not big) ->
  mobs.json keys rows get an 11th item 1 -> `keyPlaces` `lesser: true`: class `.kp-lesser` (0.62x picture, "NM"
  tag, hidden on the far zoom band, lowest name priority, never the star; tooltip / card kind `k_lesser`). They
  share the HNM switch. 26 of them (Diamond Quadav, Old Two-Wings, Skewer Sam, the Castle Zvahl dukes...).
  Za'Dha Adamantking's picture is the user's screenshot cut out with OpenCV GrabCut (rect + a few foreground
  ellipses; the axe blades left out) and saved RGBA in `source/nm-pics/` (the original in `originals/`).
- Wiki pages (1.16.1): the server drops apostrophes and dots from some names ("NoMho Crimsonarmor"). `fetch_pics.py`
  `search()` tries the whole name, then its longest word, and keeps the page even without a picture; pics.json
  `pages` {server name: BG Wiki title} feeds `studyLinks(name, page)` (FFXIclopedia gets the page too when it is the
  same name written another way). Pandemonium Warden's picture is the user's (already cut out, 2026-12-07).
- Voidwalker NMs (1.17.0, own switch `void`, default off): `tools/voidwalker.py` reads the server's
  `scripts/globals/voidwalkerpos.lua` (each area's ~20 hidden spots) and every `scripts/zones/*/IDs.lua`
  `mob.VOIDWALKER[keyItem]` (abyssite -> mob ids): tier 1 clear (1,000 gil, Assai Nybaem, Ru'Lude Gardens), 2 colorful,
  3 the path's colour (the area's boss: Krabkatoa, Blobdingnag, Orcus, Verthandi, Dawon, Lord Ruthven), 4 black
  (Yilbegan, in all 25 areas); each kill upgrades the abyssite 1 in 10. A name's tier is the one most areas give it,
  because `Beaucedine_Glacier_[S]/IDs.lua` lists wrong ids (a server bug, not fixed here). `load_nms(server)` adds
  `vw` [tier, colour, spots] and one `spawn` per spot; points/<zone>.json nm rows carry `vw` and every spot in `at`;
  mobs.json keys rows of kind "void" get item 12 = `vw` (item 11 is 0). The world map draws only tier 3
  (`VOID_MAP_TIER`, `.kp-void` card at 0.8x, hidden on the far band, never exact: it stands at the spot nearest the
  middle of the spots, `key_spawn()`), never the star; its card lists the area's ladder (`voidLadder`, `voidSource`)
  with buttons for each rung. The area map draws the shared spots once as point kind `vw` ("Voidwalker spots",
  default off, `voidSpots()`), not per NM; hovering a Voidwalker NM row lights them all.
- NM expansions (1.18.0): key places used to follow their area's expansion, so Vrtra (King Ranperre's Tomb) showed
  under Original. `extract_points.nm_era()` now works it out as the World monitor's `catalogue()` does, with its
  own `world_monitor_nms` functions: the monster's content tag, else the area's expansion (nm_data.json `zones`);
  an NM in `NM_ADDED` / an area in `AREA_ADDED` counts under the newest full expansion out on that update's date
  (`era_of`: wyrms -> cop, the kings and Kirin -> zilart, ZNMs / Dark Ixion -> wotg). ACP / AMK / ASA map to wotg.
  mobs.json keys rows are now always `[..., window, lesser 0/1, vw or 0, exp]`; `placeExp(p, zone)` (mobs.js) falls
  back to the area's. library.js filters key places by it and picks the star (`topOf`) again in `api.update`
  among the NMs of the expansions shown. The NM card has an "Expansion" row ("added later; its area is from ...").
  (user, 2026-12-07) The area's expansion comes from the atlas's own `tools/areas.json` (BG Wiki), not the
  monitor's zones, which date whole groups Original: the Elshimo islands (Yuhtunga, Yhoator, Sea Serpent Grotto:
  Charybdis), Korroloka Tunnel, Full Moon Fountain, Walk of Echoes; Escha / Reisenjima rov, Gwora tvr. The monitor's
  content tags and update dates still apply on top. Every NM is now as new as its area or newer.
- Abyssea switch, zoom, real NM pictures (1.19.0, the user asked 2026-12-07):
  - `keyPlaces(raw, isAbyssea)` turns a pop NM in a region "Abyssea" area into kind `aby` (59; own switch, off to
    start, but a saved `kp.pop` carries over when `kp.aby` was never saved). `BIG_KINDS` in mobs.js = the card kinds.
    Defaults now hnm + pop on.
  - Zoom (the user chose "same NMs, all named"): near band = every card keeps its name (`api.declutter` returns
    before the declutter); mid = declutter as before; far = every card a small picture without a name, pop / aby /
    void / lesser included (lesser .42, void .5 of `--kp-s`; phones .32 / .38).
  - Pictures: `fetch_pics.py` asks FFXIclopedia (MediaWiki API: `pageimages|images`, the file named after the NM
    else the page's main picture, `FFX_SKIP` drops area-NM collages and maps) for every NM without its own BG Wiki
    picture or a given one, then a file search on both wikis ("Lumber Jack - Batallia Downs.jpg"), and only then the
    family picture. Fandom's picture server 403s Python's HTTPS client and Windows' curl: downloads go through Git's
    curl (`CURL`). Cutting (`tools/cutout.py`): own transparency / plain backdrop (`cut_out`), else the rembg model
    BiRefNet lite (`model_cut`: model mask minus `text_mask` (the names over monsters, copyright line), large pieces,
    haze cut) when rembg is installed in the dev venv (model in
    `~/.rembg`), else GrabCut (`grab_cut`, about half come out clean). Hints per NM in `tools/pic-cuts.json`
    (rect / fg / bg ellipses / keep centre / box / family / file). pics.json rows get a 5th item "ffx" (credit
    FFXIclopedia, `srcs`); `--out .cache/pics-stage` to look first; `.cache/pics-report.json` lists the cuts and
    the NMs left on a family picture. ~8 s a picture with the model; its mask is kept beside the raw picture
    (`.cache/pics-raw/*.mask.png`), so after the first run a re-cut takes seconds (outputs are only redone when
    `cutout.py` or `pic-cuts.json` is newer). Dark cut-outs (night / cave shots) are brightened (`lift_dark`).
    Files without a picture extension (videos on FFXIclopedia pages) are never picked. No picture anywhere (family kept): Eorthe, Lacus, Siranpa-kamuy
    (plain elemental models), Ashtaerh the Gallvexed.
- Abyssea at its spots (1.19.1, the user asked 2026-12-08): the Abyssea areas are marker areas, so their NMs (19-21
  each in Konschtat, Tahrongi, La Theine; the Scars areas have none in the data) stood in rings round their markers,
  and rings of 20 cards crossed over one another across the whole map. `buildCatalog` gives a region "Abyssea" area
  `layoutFit` = its parent field's fit (same layout and coordinates; extents agree within ~80 units), and library.js
  places key places with `z.fit || z.layoutFit`. Not `twin`: that would light it as the field's other era.
- Better pictures for the last 15 (1.19.2, 2026-12-08): pic-cuts.json `file` + `wiki` ("bg" | "ffx" | "ffw" = the
  Final Fantasy Wiki, finalfantasy.fandom.com, credited) picks a picture by hand, ahead of everything else; `whose`
  "model" = a render of the NM's model (the wiki's "<Family> N (FFXI).png", the colour matched to its screenshot or
  species), "family" = its family's. The user's picks: Vrtra = BG Wiki Wyrm 2.png, Ash Dragon = FF Wiki Dragon 1
  (FFXI).png, Woodland Sage = BG Wiki Category-Treant.jpg. BG Wiki's own "<NM> - <zone>.jpg" files are maps there,
  but "Jailer of Faith.jpg" etc. are shots. Hints `crop` (part of the frame, enlarged for the model, its own mask)
  and `fill` (holes) exist but tiny shots stay blurry: a model render reads better. Downloads are keyed by (wiki,
  file); a refused Fandom download is retried after a pause. Now 203 own, 12 model, 2 family (Woodland Sage,
  Siranpa-kamuy: no shot of it anywhere).
- Woodland Sage's cut (1.19.3, the user asked 2026-12-08): hint `white` (a brightness floor, 160) cuts a render on a
  JPEG-noisy white backdrop with `white_cut()` in cutout.py: bright, nearly grey pixels (min channel > floor, spread
  < 32) are backdrop wherever they are, also shut in by the monster (the gaps between its trunks were white, ~205-237,
  above `cut_out`'s 228 only in places), the pixels beside them get alpha from their distance to white with the white
  taken back out of the colour (no pale rim). Per picture only: on every white-backdrop picture it would hole white or
  silver monsters. A file shared by two NMs is cut by whichever comes first, so both carry the hint (Siranpa-kamuy).
- Opening layout (1.19.4, from the user's screenshot 2026-12-08): panel 460 px (`PANEL_WIDTH`), info card 555 px
  (`INFO_WIDTH`), timeline at Aht Urhgan (`START_STEP` in catalog.js; the hash leaves out `e=` only for that set and
  writes every key for "All", so links without `e=` now open on Aht Urhgan), colour strength 0.4, crags off, the
  view `START_BOX` centred beside the panel at the screenshot's zoom `START_SCALE` 0.2418 whatever the window
  (1.19.5: fitting the box made a slightly smaller window open zoomed out; only phones fit, up to 1.25x the box fit;
  the screenshot was 2531 x 1242 CSS px at 1.5x). A `#@x,y,s` address (kept on reload) wins over it. "Whole world (0)" still fits the whole base map. Saved settings still win over these defaults.
- Drop icons and item details (1.20.0, the user asked 2026-12-08, "copied from the World monitor"):
  `extract_points.py` keeps every drop (no 10-drop cap) and gives each item of a drop or pop `items[key] = [en, ja,
  details]` from `tools/item_details.py`: the client's own names and descriptions (English through the monitor's
  `world_monitor_items.Items`; Japanese from the Japanese item files 4-9 / 0xD8xx with `JaItems` + `decode_ja`, which
  walks Shift JIS so 0xEF as a second byte is not taken for an element mark), the type from the server's
  `item_basic.sql` (`t` type, `c` auction category, `f` bits 1 Rare 2 Ex 4 no AH 8 no shop, `st` stack, `g` shop
  price) and `item_weapon.sql` (`w` skill: Rare / Ex gear has no AH category), nm_data.json's `lv` / `j` / `s` and
  `u` uses. Icons: `public/game/items/<id>.png` (32 x 32, ~1,900, not in git).
  `public/js/items.js` (DOM-free): `dropChance` (the server's TH table, TH1-4), `dropRows` (key drops = gear or Rare
  first, a group = head row + its items with their share), `typeText` / `gearText` / `jobsText` / `slotText` in EN /
  JA, `usesLines`, `dropsHtml`, `itemTipHtml`. The NM card's drops (library.js) show `#itemTip` on hover, keyboard
  focus or a tap (beside the card, or above / below the row on phones); the area map's NM box puts a 16 px icon
  before each drop line. Rare / Ex badges are only in the box (names ran into "..." in the 360 px card).
- Repeated drops (1.20.1, the user asked 2026-12-08): the server rolls every entry of a drop list, and some list the
  same entry twice (Kirin: two identical "one of" groups of Shining Cloth / Damascus / Orichalcum and two of
  Abjurations, so a kill can give two). `mergeDrops` folds identical entries (same items, shares and rate) into one
  with `n`; the row gets a "x2" tag, the box "Rolled 2 times a kill: 4.5% each, so at least one 8.8%"
  (`atLeastOnce`). The same group at another rate (King Behemoth's Abjurations at 100% and 10%) stays a row of its own.
- Monsters (1.7.0): `python tools/extract_mobs.py [--server] [--kit]` (~5 min, needs PyYAML, the client and the kit's
  `build_mobdb_data.py` for `load_merged` / `merge_attrs` / `entity_names`; imports `extract_points.place`) ->
  `public/game/mobs.json` (`sp` species -> [family, ecosystem], `exp` era base-exp table from
  `modules/custom/lua/era_exp.lua`, `zones` {ext, m: [name, lo, hi, species, flags, count, respawn]}, `keys` key
  places) + `game/mobs/<zone>.json` ({m: [{p: [[map, px, py, n, grid]], a: [[map, ring]]}], tp: [[kind, name, map,
  px, py, grid]]}, same order as the index rows). Groups = (client name, species, level range, flags); spawns in a
  region aggregate to one place with a count. Skipped: types unused/battlefield/event/fished/called, allegiance
  player, script-placed (1,1,1) spawns, `scripted` spawn type unless notorious. Flags in `mobs.js` `FLAG`.
  Big NMs (World monitor nm_data.json, `is_big_nm`): king, 25,000 HP, 18 h+ window with 10,000 HP, or 48 h+; level <= 99;
  "pop" when forcepop or in an instance/battlefield area (Abyssea), else "hnm". Teleports: display name Home Point /
  Survival Guide, Cavernous_Maw, Waypoint / Proto-Waypoint; crags from `scripts/globals/teleports.lua` (3 crag portals
  have no fixed spot in npcs.yaml).
  - `public/js/mobs.js` DOM-free: library, areaMonsters, baseExp (server's GetBaseExp), conOf (approximate by level
    difference), huntArea / rankHunting (WEIGHTS per diff, solo / party; danger = aggressive at +3 solo, +7 party above
    the range's top), placeOnShape (game x/z -> shape bbox via `ext`, pulled inside the outline), ringOffsets.
  - `public/js/library.js`: key places layer (`.kp` in the markers layer, `--dx/--dy` ring offsets for marker areas,
    teleports hidden in the far band), library panel + world focus (`.mob-in`, `#map.mob-focus`, count badges),
    hunting panel (zone.hunt = "hbN"; group mode "hunt" in groups.js, no seg button, the "Colour the map by it" box),
    card monster list (`#mobArea`). app.js passes a ctx; marks/polygons on the area map live in app.js (`hotMobs`,
    `paintMobHot`, `.mob-spawn` group). Icons: `public/img/icons.svg` (presentation attributes only, the CSP blocks
    `<style>`). Settings `kp`, `hunt` in `vanadiel-map:settings:v1`.
- Exact spots + NM pictures (1.8.0):
  - `python tools/fit_maps.py [--zones ..]` (dev venv `.cache/venv`: numpy, opencv-python-headless, scipy, pillow,
    pyyaml): fits each base-map area to game coordinates -> `tools/map-fits.json` (committed) `fits` {zone: [ax, bx,
    az, bz, err]}, world = (ax*x+bx, az*z+bz). The base map's areas are the in-game maps traced at fixed scales, north
    up: 0.2915 px/game unit for most (Ghelsba Outpost 0.358, some dungeons ~0.25). The tool's search locked onto
    ~0.25 wrongly for 16 areas (Valkurm, Ronfaure, La Theine, Western Altepa...): fixed by hand in 1.9.1 (`manual`,
    with `manual_note`), checked by laying the in-game map's ink over the base map and seeing the exits end on the
    drawn roads (West and East Ronfaure, which share game coordinates, then agree to 1 px; a test checks). The tool
    reads the server's navmeshes (`read_nav`: Detour 'MSET', 32-bit tile refs, game z = -detour z), takes the in-game
    map's ink along the walkable edge, tries SCALES x every offset within REACH, chamfer to world ink, refines.
    Review overlays in `.cache/fits/<zone>.jpg`; err alone does not tell a bad fit (busy art gives ~4 on good fits),
    so look. Wrong ones go in `reject`; `manual` hand fits win; `marker` = areas drawn without an outline (127
    Behemoth's Dominion, 128 Valley of Sorrows), searched around their places.json point. `build:catalog` puts
    `zone.fit` into zones.json; `fitPoint()` in mobs.js; library.js places key places exactly (`.kp.exact`: badge
    above the spot, tail tip on it) else the old placeOnShape / ring.
    (1.8.3, the user picked option B of `.cache/design/kp-options.html`) Big NMs are `.kp-card` buttons: picture
    (`.pic-cut` bare with an outline, `.pic-box` thin frame, `.pic-none` icon) `--sz` = `--kp-s` on #map (slider
    `#kpSize` 24-80, default 50, setting `kpSize`; marker rings radius 0.75 x size) + small `.kp-name` (HNM tag + name).
    Exact spots: the picture stands above a red dot on the spot. `api.declutter()` (labels.js declutter, 140 ms after a view change) hides
    the names of lower-priority overlapping cards (`.no-name`). Far zoom: 0.68 x size (0.5 on phones), no names.
  - `python tools/fetch_pics.py`: BG Wiki MediaWiki API (titles 50 at a time, redirects, a same-name search hit),
    picks the NM's own picture, else `Category-<family>`, else a model picture ("Wyrm 4"); skips icons, item
    descriptions, maps. `cut_out()` makes a plain white / black backdrop transparent and trims (raw downloads kept in
    `.cache/pics-raw/`). -> `public/game/pics/*.webp` (200 px) + `game/pics.json` {src, url, nm: {name: [file, page,
    own|family, cut|box]}}, in git, deployed. Credit `#picCredit` under the base map credit; tooltip "Picture: BG Wiki".
- `public/404.html` stops Pages' fallback to index.html for missing files.
- Frozen copy: https://vanadiel-map.pages.dev (atlas 1.30.0; Pages project `vanadiel-map`, created 2026-12-06 with `--force` because
  Wrangler 4.171 tried to send it to Workers; later commands need no `--force`).
- (Old, replaced on 2026-12-08 by the monitor's shipping rule above.) Shipping (user, 2026-12-06): deploy every change.

## Architecture
- `public/js/view.js`: DOM-free view maths (fit, clamp, zoomAt, pyramid level, visible tiles, `#@x,y,s&a=id&e=keys` hash).
- `public/js/catalog.js`: DOM-free expansions list (colours), search (`fold`, `matchScore`), filters, timeline (`upTo`), geometry.
- `public/js/viewer.js`: pan/zoom viewer. One `.world` div scaled by CSS transform; level-2 tiles as a permanent backdrop,
  the current level on top; SVG shapes in source-pixel coordinates; markers counter-scaled with `--inv`.
- `public/js/i18n.js`: DOM-free EN/JA strings, expansion and kind names, `areaName` (client JA name, else catalogue
  name), `pickLang`. Static labels in index.html carry `data-i18n` / `-ph` / `-title` / `-aria` keys (a test checks).
- `public/js/points.js`: DOM-free words for NM / NPC details (`spawnLines`, `dropText`, `span`, `logName`), `placesOn`.
  Marks are sized in screen pixels through `--u` (picture units per screen pixel, from the SVG's on-screen width).
- `public/js/groups.js`: DOM-free grouping (exp / land / region / kind), `REGION_LAND`, colours, region name anchors.
- `public/js/labels.js`: DOM-free `declutter` (greedy by priority), `labelPriority` per zoom band, `edgePointer`.
- `public/js/app.js`: UI wiring (chips, timeline, grouping + legend, layer toggles, connections, names on the map,
  list hover pointer, search, list, info card, minimap, hash, localStorage `vanadiel-map:settings:v1` incl. group,
  names, links, panelW, collapsed list groups per grouping).
- Panel width (1.3.0): `--panel-w` set on `#panel` from `panelWidth()` in view.js (280-720 px, 160 px of map kept);
  handle `#panelResize` (separator, arrow keys, double-click resets); hidden on phones and when folded.
- Info card width (1.4.1): `--info-w` from `infoWidth()` (300-900 px, default 460), handle `#infoResize` on its left
  edge; both handles share `resizeHandle()` in app.js. The card itself doesn't scroll (`.info-body` does), so the
  handle stays put.
- Zoom bands (`zoomBand` in view.js): far < 0.17 < mid < 0.3 < near. Far shows cities, drawn areas and the "through" areas (1.12.0).
- **Stroke widths in the world layer use `calc(Npx * var(--inv))`**, not `vector-effect: non-scaling-stroke`: the
  layer is scaled by a CSS transform, which non-scaling-stroke ignores (lines were ~0.2 px wide zoomed out; fixed 1.2.0).
  No CSS `filter` on SVG groups there either (the 14400 px SVG then doesn't paint).
- CSP forbids inline styles: generated HTML uses `data-exp="<key>"`; colours live in `style.css` and must match
  `EXPANSIONS` (a test checks).

## Data decisions
- Area list (`tools/areas.json`) keyed by LandSandBoat zone id; classification researched from BG Wiki on 2026-12-05.
  `skip: true` hides unused ids and Mordion Gaol / GM Home / Residential Areas.
  - `parent` = where it is entered from; `near` = only placed beside (e.g. `[S]` past zones beside their present-day zone,
    Reisenjima beside La Theine's Crag portal, Outer Ra'Kaznar beside Kamihr Drifts).
  - Dynamis (city, Beaucedine, Xarcabard) counted as Zilart era; Walk of Echoes and Provenance as WotG; Escha,
    Reisenjima, Dynamis [D] as "rov"; Odyssey, Throne Room [V], Gwora as "tvr".
- Lands (1.2.0): BG Wiki's continent pages (Quon, Mindartia, Elshimo) give the continent of most regions; no wiki
  assigns regions to nations, so "Land" names the nation(s) in brackets instead. Kuzotz put in Quon (not on the
  pages; beside Vollbow). Tavnazia shown separately though BG Wiki lists it under Quon. Past "Front" regions go
  with their present land and get no region name on the map. Instanced / other-world regions and ships = "elsewhere".
- Shapes: `make_zones.py` finds drawn zone maps (line density + non-parchment fill, inland only), keeps areas holding a
  seed, splits them with a masked watershed on colour edges (`COMPACT = 0.006`). Fix a border by adding or moving seeds
  in `tools/places.json`. City crests have seeds so neighbouring fields don't claim them.
- Base map author unknown (see `source/README.md`); credit them if found.
