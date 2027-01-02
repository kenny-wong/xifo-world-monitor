# XIFO World monitor

Some files are kept the same in more than one program (`core_files.json`): change the shared copy, not these.

The XI: Forever Offline World monitor: a local web page (Python `http.server` + plain JS modules) of the bots, NMs,
server and local AI of an XIFO world. Its own repo since 2026-12-03 (version 2.0.0), split out of the kit with
its history (paths renamed `dev/world-monitor/` -> `tools/`, `dev/launcher-tests/test_world_monitor*` -> `tests/`).

- Repo: `kenny-wong/xifo-world-monitor`, **public**, branch `main`, HTTPS remote.
- Port 8870 (the launcher's), 8875 / 8876 for test runs by hand.

## Commands

```sh
python world_monitor.py [--port 8870] [--no-browser] [--kit <kit folder>]
python tools/run_tests.py [<XIFO server folder>]        # every tests/test_*.py; all must pass
python tests/test_world_monitor_nms.py                  # one file
python tools/install_server_addon.py <server> [--status|--remove]   # the monitor also does it at every start
python tools/make_desktop_shortcut.py [--remove]        # the desktop icon (runs start_world_monitor.pyw with pythonw)
python tools/make_icon.py                               # world_monitor/icon.ico (a test checks the file matches)
```

## Decisions (user, 2026-12-03)

- **Moved out of the kit, one copy only.** The kit's launcher finds the monitor through
  `launcher_core.world_monitor_dir()`: `config.json world_monitor_dir`, then `<kit>/world-monitor/` (the release),
  then `../xifo-world-monitor`. `package_kit.py` puts this repo's tracked files into the kit download as
  `world-monitor/`. The Linux workflow (`linux-release.yml`) checks this repo out into `world-monitor/`.
- **Works with a plain XIFO server.** `world_monitor_features.py` reads which feeds the
  server's `modules/init.txt` loads; the page says what is missing (`featureMissing` in `monitor-state.js`).
- **No changes to the server (user, 2026-12-03, 2.3.0).** Everything that writes a monitor file lives
  in `server-addon/` (canonical here): `world_status.lua`, `party_feed.lua`, `nm_status.lua`, `nm_events.lua`, `bot_watch.lua`, with
  their tests (`tests/test_world_monitor_addon_feeds.py`, `tests/lua/` via `test_world_monitor_addon_lua.py`).
  New monitor features go in the add-on. When a server shares `xi.bots.plans`, `xi.crowds.status` or calls
  `squadChatLog`, the add-on uses them; without them it finds the same by itself (2.138.0, user, 2027-01-02: what works on
  one server must work on every XIFO server): `xi.bots.state`, the `!crowd` command's own table, listeners on what the
  squad speaks through, an NM's cooldown counted from its death. **A new feature may not need a hook that only some
  servers have**: test it with `tests/lua/test_any_server.lua` and against a plain server's real files. Still missing on a
  server without `squadChatLog`: the squad's lines about juices and medicines and its answers to requests (they are
  printed straight to the player).
- `world_monitor_addon.py` installs the add-on into `<server>/modules/custom/late/world_monitor/` (no init.txt change;
  `.git/info/exclude` in a checkout) at every monitor start (`--no-addon`, or `XIFO_WM_NO_ADDON=1`, which the tests'
  real starts set). The map server loads it at its next start.
- Kit data stays in the kit folder (`config.json`, `logs/`, `nm_checklist.json`): `world_monitor_paths.kit_file()`.
  This repo's own files: `paths.HERE`.

## World map and the atlas (user, 2026-12-08, 2.31.0-2.33.0)

- **The Vana'diel Atlas is in this repo** (`atlas/`, merged from vanadiel-map with its history; "put them into single
  repo"). Its own notes: `atlas/CLAUDE.md`. **vanadiel-map.pages.dev is frozen at atlas 1.30.0 (user, 2026-12-08): never
  deploy it; the atlas has no version of its own since 2.41.1, only the monitor's.** The monitor serves `atlas/public` at `/atlas/` (2.34.0, user: "I want the Map inside the tab": the World map tab, `data-tab="map"` after NMs,
  is a frame `#atlas-frame` loaded the first time the tab opens; atlas responses send `frame-ancestors 'self'`,
  everything else `'none'`; inside the frame the atlas hides its back link and stops asking while the tab is hidden). `atlas/public/game/maps/` and `game/items/` are
  untracked: `/atlas/game/maps/<zone>-<map>.webp` and `/atlas/game/items/<id>.png` come from the client
  (`world_monitor_atlas.area_map_png`, `items.icon_png`). Keep the repo zip well under the updater's 60 MB
  (`MAX_ZIP_BYTES`, old monitors can't change it): ~20 MB at 2.33.0.
- **Travel history**: `server-addon/player_trail.lua` -> `log/player_trail.jsonl` (looked at every server tick, 2.4 s, since 2.97.3; move when moved 4 yalms /
  changed area / level, a line a minute standing still, `out` after 30 s in no area, `ko` from `xi.player.onPlayerDeath`;
  16 MB then `.1`). `world_monitor_atlas.Store` reads it and the NM log incrementally (`read_new`, offsets + first-line
  fingerprint survive the rename) into the kit's `logs/atlas/`: `days/<date>.json.gz` (points placed on area maps via
  `place_players`), `thin/<date>.json.gz` (2.43.1, `thin_day`: a point every 30 s, edges kept, NM events within 300 s of play; `trail()` reads these when they hold `most` points or more, and thins each segment as it ends past 4 x most), `index.json` (play per day, sessions split at 300 s gaps or `out`; per day `n` {name: [points, thinned]} and `last`), `heat.json.gz` (`heat.json` before 2.43.1; v2 since 2.38.0, per name: seconds +
  visits per area, game cell 8 units, map cell 4 px, the time between two points of one area spread over the cells of the line between them; stays capped at 90 s per gap; kept for ever; an older layout is rebuilt from `days/` at start, `_rebuild_heat`), `state.json`.
  **Only one process writes the store** (2.39.2, `logs/atlas/owner.lock`; others follow its files) and `state.json`
  keeps `hw` (newest second taken per log) so a log read again from its start adds nothing. **Files written once a minute** (2.43.1, `FLUSH_EVERY_S`; `save()` / `release()` at exit and before a restart hands over, `Monitor.save_atlas`): state.json goes with the rest, so after a kill the logs are read again; `trail()` reads days still in memory (`_doc_of`). Tests pass `flush_every=0` to write at once. **Tests must give every
  `wm.Monitor` its own `atlas_dir=`**: before 2.39.2 the NM test's monitor wrote stand-in events and read places into the
  real kit's `logs/atlas/`, and each restart then re-read the real logs (sessions listed twice, 8-11 copies of points).
  Days dropped oldest first past **3,000 hours of play** (the user's choice, `KEEP_PLAY_S`). `nm_events.lua` death
  lines carry the NM's x, z since 2.31.0.
- Routes: `/api/atlas/live?since=` (players placed, NM states with up ones placed, NM events, features, `recent`
  names), `/sessions`, `/trail?name&from&to&events=1` (thinned to 20,000 points), `/heat?name[&zone][&rev]` (all areas' game cells, map cells only for `zone`; `{"same": true}` when `rev` is current), `/kills`, `/nm?zone&name`,
  POST `/clear` (`X-World-Monitor: atlas`), POST `/forget` {name, from, to} (2.68.0, a session's Forget: `Store.forget`
  takes its points, knockouts, outs, sessions and what they added to the heatmap and day play off; refuses the open session). Tests: `tests/test_world_monitor_atlas.py`, `tests/lua/test_player_trail.lua`;
  `tools/run_tests.py` also runs `atlas/tests` with Node.
- Testing the live layers without the game: a harness that runs this code on port 8875 with a stand-in server and kit
  folder and writes the add-on's files (not kept in the repo; rebuild it when needed).

## Last seen while logged out (user, 2026-12-21, 2.83.0: "If I am logged out, show me the last on location")

- `Store.last_seen()` = state `seen` {name: {t, zone, x, y, z, lvl, job}}, set at each trail point (`_saw`) and,
  unlike `last`, kept at the `out`; a name missing from it (history before 2.83.0) is read from the newest day that
  has it (`_seen_from_days`, by the index's `names` or `n`). A Forget over that time drops it.
- `Monitor.last_seen()` places them (cached by name/t/spot) and goes out as `last` (newest first) on `/api/world`,
  `/api/atlas/live` and (newest only, if in that area) `/api/area`, **only while `players` is empty**.
- Pages: `youOrLast(players, last)` (areas.js) turns the newest into a player with `seen`, handed to `setNmPlayers`
  and the Bots tab's `myZone`, so every "you" spot draws it: `youMarkAway` (gold dot in a still dashed ring, "Last
  seen N ago"), hollow "you" tags, the You button "Last seen: area G-8, N ago", the NMs world sheet's tag "LAST".
  Atlas: `lastSeen()` (live.js, pickMe's pick) -> `live.away`: world mark `.live-mark.me.away`, area maps
  `.lp.me.away`, Find me, the status line `liveLast`, and the card opens on it once at the first look.
- The NMs world sheet draws region names over the YOU / LAST tag (Fauregandi covers Norvallen's): not fixed yet.

## Your jobs at NM kills and deaths (user, 2026-12-22, 2.84.0)

- `nm_events.lua` adds `me` (your character: `xi.nmEvents.yours`, also behind a party bot's kill), `j`, `l`, `sj`,
  `sl` to your `death` lines and `j`, `l`, `sj`, `sl` to `slain` lines (jobs read under pcall: a line is never lost).
- nm_history.json keeps them **beside** the rows, `rec["jobs"]` {"k|t|by" / "d|t|player": [me, j, l, sj, sl]}
  (`job_key`, `jobs_of`), so the rows keep their old shape and an older monitor (the kit's bundled copy) still reads
  the file. `history_of` puts `you` {name, job, lvl, sub, slvl, from} on your kills and deaths; rows without jobs
  (before 2.84.0) ask `Store.levels_at` (set as `Nms.levels_at` by the Monitor): the newest `lv` line before the
  time, the knockout's own level for a death, only with a travel point from 15 min before to 60 s after; no support job.
- Pages: `jobsHtml` in nms.js ("WAR75/NIN37", dimmer `.guess` from the travel history), the atlas card's own copy in
  live-ui.js (since 2.106.3 `live-nms.js`; `jobsTrail` words in words.js).

## Live Players: who else is playing (user, 2026-12-21 design, 2026-12-23 "still build it", 2.91.0; own tab 2.92.0)

- Plan and decisions: `PLAN.md` (demo beside it). Off by default; **only who shares
  sees others** (the list is only ever the answer to your own status).
- `world_monitor_online.py` (`Online`): settings in the kit's `logs/online/settings.json` (random `install` id made when
  sharing is first turned on), `loop()` every 5 s while on: `look` -> `observe` (what you are doing, from the live
  file's `fight` / `anim`) -> `sync`. Logged out for 2 min or turned off: one `/api/leave`. The list shows before the
  rows are put on the area maps (`_place`, in tens, spots remembered: the first look at map pictures is slow).
  `SERVICE_URL` = https://xifo-world-monitor.pages.dev (D1 `xifo-online-db`; "" = the page says there is no service); `XIFO_ONLINE_URL` or config.json `online_service_url` for a trial.
- **Quick after a restart since 2.114.2** (user, 2026-12-25: "Why live players first connection load so long?"): the
  service refuses a second sync within `MIN_GAP_S` (15 s), so a restart showed "wait" for 20 s. The last answer is kept
  in `logs/online/last.json`, used only when younger than `SOON_S`, and deleted on logout or when sharing goes off
  (`_forget`). Nobody logged in: looked at every 2 s (`WATCH_OUT_S`, `OUT_MS`).
- `online-service/` = Cloudflare Pages + D1, own README (deploy, traffic, moving, hiding a player). It runs on Cloudflare's
  free plan (100,000 requests a day): `DAILY_SYNCS` and `paceFor`
  slow everyone down to stay within its share. `MOVED_TO` sends every monitor to another address without an update.
- **Most online at the same time, 2.101.0** (user, 2026-12-24): the service keeps the highest count of each hour
  (`peaks` table, migration 0003; two days and the record row) and sends `peak` {day: [n, age], ever: [n, age]} with
  the list; a player not yet in the kept list gets a fresh read, so they are counted. Monitor `read_peak`, page
  `peakHtml` in players.js. Only those who share are counted.
- (2.96.1, user 2026-12-23: "show me on the online list of top") You are the first row of Online now (`myRow`, the name
  others see, gold YOU tag, a click flies to you; not in the service's rows). "Offline now" sits right under that list
  and shows when empty too: pinned to the bottom of the column, the user did not find it.
- **Warp light, 2.97.0** (user picked D of `bot-popin.html`, then option 3 of
  `warp.html`; "walking and use chocobo does not"): `atlas/public/js/warp.js` (DOM-free: `nextAreas`, `warpEvents`),
  drawn by `.fx` elements (players.js / players.css). Never for a move inside an area or to a next area (zone lines,
  ships, parents; maws are warps), after 20 s without a read (tab closed), or without a good list ("ok"). The first
  read brings all bots in as a wave; players are just there. A sender-side "teleported" flag was offered, not built.
  2.97.2 (user picked C of `warp-circles.html`): players get the magic circle (`CIRCLE` in players.js, `.floor` /
  `.pillar`) instead of the tall light; bots keep the warp light and their 2.97.1 dark edge + pale rim.
- **Rows read (2026-12-26, service only, after 2.121.1):** the free plan allows 5 million rows read a day;
  before this, every sync made the list and the graph again, because what a Worker keeps in memory is rarely
  there at the next request. Both are now one row each in `cache` (`lib/kept.js`, migration 0005): list 60 s, graph and
  records 15 min. Keep a sync at a few rows read (`tests/kept.test.js` lists its statements). No monitor change.
- **Rows written (2026-12-27, service only, user: "how about 3 mins?"):** the free plan allows
  100,000 rows written a day. Nobody syncs more often than every 3 minutes (`PACES[0]` = 180,
  whatever the player chose; monitors obey the service, no release needed) and records are booked hourly. The page
  still says "Many players are online" for the slower pace: reword in the next monitor release. A test that mocks
  the clock must use a date in the future (the migration stamps "since" from the real one).
- JOBS / DOING / EVERY live in three places (service, `online.js`, Python): `atlas/tests/online.test.js` compares them.
- **A tab of its own before Bots since 2.92.0** (user: "put this new feature on separate tab in front of Bots. Name it Live
  Players ... simply show players like the demo with better contrast. No need add the map function like clicking on the
  area"): a frame `#players-frame` with `atlas/public/players.html` + `players.css` + `js/players.js` (`online.js` is the
  DOM-free part). The base map is dimmed by `.shade`; no area shapes, cards or routes. The World map tab has nothing of
  it any more. Bots stays the tab a new browser opens on.
- The popup about it after the update: see Introducing new features. `/api/online` `chosen` or no service: left out.
- **The choice and the tab are remembered since 2.93.0** (user: "remember their last choice and not asking again, and
  remember which last tab they are on"): `chosen` in the settings file and `/api/online` (set by any on / off; an old
  file with an install id counts) keeps the popup away in every browser. A plain address opens the last tab
  (`last-tab.js`, `xifo:wm:tab:v1`), Bots for a new browser; every tab, Bots too, now writes `#tab=` in the address.
- **Offline for a day, and the top bar's switch, since 2.94.0** (user: "If someone left and off. show the last on
  location and grey out ... show last active time ... Offline now ... removed after 1 day", "Show a status on the top bar
  ... can be turn on / off there as well"): a sync sends `keep: true`; logout = `/api/leave` with `off: true` (row kept,
  `off = 1`), a PC switched off just goes quiet; both come in the answer's own `offline` list (`KEEP_S` 3 h for older
  monitors' rows, `OFFLINE_S` a day). **Turning sharing off deletes the row at once**: `leave` in the settings is
  retried until heard, also after a restart. A visit is added to `days` once (`syncs` back to 0). Page: `offlineNow`
  (online.js), `.mark.off`, `#offBox`. Switch: `world_monitor/share-switch.js` (`shareLook`), fed by `online` in
  `/api/world` (`Online.brief`); the first time ever a click opens the tab instead. Deploy order: migrate, then deploy.
- **The graph and Records, 2.120.0** (user, 2026-12-26: "a little graph below online now ... grey line showing of total ever
  player", records at the bottom of the left panel): service `lib/records.js`, migration 0004 (`people`, `tallies`,
  `counters`; `peaks` now kept 90 days). A visit's seconds sit in the player's own row and are booked every hour (15 min before 2026-12-27) and at
  its end (D1 counts rows written). Named records only for monitors that send `stats: true` (setting `board`, "Show me
  in the records", on by default); off or sharing off wipes name and times, the hashed id stays to count. Page:
  `js/trend.js` (DOM-free) + `js/players-records.js`; 30 days by default (setting `span`), 24 hours show the usual number
  per hour as bars with "Busiest around" (user dropped a separate "Best time to play" block: "not useful for offline
  world"). Offered, not built: leaving idle time out of the two time lists (it counts there, not for areas or jobs).
- (2.120.1, user: "should show all online now then no scroll bar, then offline now (if online now has full bar, collapse
  the offline bar)") "Online now" is shown whole; `#offBox` gets the rest (`--room`), and folds to its heading when that
  is less than the heading and two rows (`offFold` in online.js, `foldOff` in players.js). A click on the heading opens
  it (it takes up to 42%, both lists scroll). Not remembered over a reload.
- (2.121.0, user: "Add group of what they are doing. e.g. fighting") Order "Activity" (`sort: "doing"`, `byDoing` in
  online.js): a heading per activity in `DOING`'s order with its count, rows by level and without their tag; you stay
  on top, outside the groups.
  2.121.1: it is the default (`startOrder`; the setting is `order`, the old `sort: "lv"` is ignored) and rows indented.
- **Level in front of each name, 2.132.2** (user, 2027-01-01, picked 1 of `level-badge-2.html`): a light box (`.lvb`) inside
  the name and YOU tags, shown by `.levels` on #map (setting `showLevels`, on by default, "Level badges"). 2.132.0 had a
  dark "Lv45" plate under the icon: "the name and LV badge mixed together", so never a second dark label next to the
  name. A name's width for `placeNames` counts the box. Bots and the tags at the map's edge have no level.
- **Your bots on this map, 2.95.0** (user, picked option F of `bot-options.html`: "the colour one
  that grows as you zoom in", "can default on"): `botLook(s)` in online.js (12 px / .6 to 20 px / .75) sets `--bot` / `--bot-o`
  on #map; saved as `showBots` (the old `bots` is ignored: any choice saved it as off); `drawBots()` runs per read, not per
  drag step, and bots take no part in the name declutter.
- (2.97.1, user: "clearer edge? not filled into the background") Bots are full colour, no `--bot-o`; `js/bot-icons.js`
  draws a dark edge + thin pale rim into one picture per job (data: URL; no per-icon CSS shadow), used by `.mark.bot`
  and the warp-in `.fx.bot`.
- **Check for updates button** (2.94.0, user: "add button to Check update from github"): `#upd-check` under the version;
  `checkUpdate()` in header.js posts `/api/update` `{action: 'check'}`, forgets a Later, and says `checkResult` (monitor-state.js).
  By itself the program asks GitHub at most once an hour since 2.94.1 (a day before), and only while a page is open.
- The top bar shrinks in steps since 2.92.0 (end of style.css): eight tabs must not push the page sideways. Icons from the player's XIUI folder via `/api/online/job`; none in the repo (`img/jobs.svg` is ours).
- Trial without the game: `npm run dev` in online-service (8871), rows put into its local D1 with SQL, a stand-in live
  file, and this monitor on 8875 with `XIFO_ONLINE_URL`.
- **One monitor on a port since 2.93.1** (user: "only one copy can run"): `allow_reuse_address` is off on Windows and
  `take_port()` ends a copy that finds a monitor there. Before, a restart left the port free for a moment, the launcher's
  `tick` started its own copy, and both listened on 8870 (seen 2026-12-23: two syncs a minute).
- `PageServer.request_queue_size` = 128: the usual 5 refused some of the World map's files while the program was busy.

## Introducing new features (user, 2026-12-26, 2.119.0: "standard new feature introduction, it will check user from which version to the latest")

**"Add introduction to this new feature" means exactly this:**

1. One entry at the end of `FEATURES` in `world_monitor/features.js` (its head explains each field): a new `id`, `since` =
   the version that brings the feature, name, title, lead, steps, note, `example`, `go` (a tab, or `press`: what to click).
2. Its moving example: `atlas/public/example-<name>.html` + `js/example-<name>.js` on `js/example.js` (`play`, `goTo`,
   `click`, `say`) and `example.css`. Made-up data, the page's real look, nothing asked of the monitor. Under `/atlas/`
   because only those pages may be framed. What it shows must be true: record the real thing where it can be (the route's
   lines, times and steps are what the planner drew).
3. `python tests/test_world_monitor_intro.py` (fails on a missing example, text, tab or order); look at it on
   `/whats-new.html`, which shows the popup for three older versions on one page (`CASES`; add an older version when the
   last case would get everything). A minor version, as `since` says.

How it works: `world_monitor_intro.py` keeps `from` (everything up to it is known) and `seen` in the kit's
`logs/world_monitor_intro.json`. First start without it: `from` = the newest older version in `logs/world_monitor.log` or
the updater's backups, saved at once; null = nothing found = every feature. `GET / POST /api/intro`; `whats-new.js`
`pending()` = since > from, since <= the running version, not seen. Close, Done or Esc: all done. Open <feature>: only the
steps looked at are done, the rest come at the next page load. Never on other devices (`viewOnly`). The Live Players tab's "See an
example" opens that one part. Not in the retail monitor: it has no releases, so nobody updates from an old version there.
Only for big features a player would not find alone, not for every version.

## Bots tab, Watch view, and Your team (user, 2027-01-01, 2.135.0: "make it more interesting to watch", 11 ideas, "build all")

- Page: `bots-core.js` (DOM-free: groups, what just happened, monsters, which scene next, the words), `bots-watch.js` (camera
  and stage), `bots-side.js` (parties, favourites, stories, boards, fishing and crafting), `bots-map.js` (world map),
  `favs.js` (the stars), `nm-team.js` (Your team), `bots.css` (names start with `bw-` or `nt-`). Watch or List is kept in
  `xifo:wm:bots-view:v1` and as `view=` in the address.
- Program: `world_monitor_bots.py`. GET `/api/bots/stage?zone=` (everyone in one area, no database, every 5 s),
  `/api/bots/side?favs=`, `/api/bots/team`. Map log joins are kept in the kit's `logs/bots/team.json`, since the map log starts
  again at each server start (the one before is `map-server.old.log`).
- Server add-on: `bot_watch.lua` (`log/bot_work.jsonl`, `xi.botWatch`), `world_status.lua` (`mob`, `work`, `says`, `kills`),
  `nm_events.lua` (`with`: the bots at your kill). What a catch was is worked out from the bot's bag.
- `arrange()` keeps who the camera looks at inside the stage and out from behind the signs over it.
- (2.136.0) Right click: `bots-menu.js` asks `/api/bots/stage` for the spot and sends `wm-map-spot`; `route: true` in it makes the
  World map plan a route there (`goTo` in `travel-ui.js`) instead of only showing the pin. The route does not follow them.
- (2.136.0) Crafting list: `craftRows` puts who crafts now first, also with nothing made yet (`crafting=` to `Bots.side`).
- (2.136.1, 2.137.0) Crafting rows look like the fishing rows; the craft pictures (`world_monitor/crafts/`) are the guild symbols of BG
  Wiki's "<Craft> Icon.png" in a colour each, picked by the user from `craft-icons.html` (A). The place of finished work is where it was made.
- (2.137.0) Parties: `byArea` groups them (default), steady on purpose; "Busiest" is the old order by `heat`. Kept in
  `xifo:wm:bots-parties:v1`.
- (2.138.1, user, 2027-01-02: "should always place on same place to easily switch") The Watch / List switch is in `#bw-topline`, above
  both views; in the List that line has no height, the tiles leave its corner free and it lies above them (z-index), or they take its clicks. The List has a star before each name.
- (2.138.1) Under 640 px of its own width `.bw-two` is one list under the other in one scroll box: it needs `grid-auto-rows:
  max-content`, or the lists run over each other (seen on a phone and at 1300 px).
- No speech bubbles: look at the server's `QUIET_CHATTER` first; with it on the bots say nothing.
- The bots play only while you do: the view must also look right with nobody online ("The bots are asleep").
- Tests: `tests/test_world_monitor_bots.py`, `tests/test_world_monitor_bots_page.py`, `tests/lua/test_bot_watch.lua`.

## NMs tab, only here

- Up now drops its region headings while sorted; the NM log stays newest first. The sort is kept in `xifo:wm:nms:v1`.
- The number buttons are the states of `NOW` in `nms-own.js` (up, within an hour, can pop, cooling). Era default and
  Yours are on an NM's card only (2.124.0). The layout is `nms.css` and `boardSizes()` in `nms.js`.

## My stats tab (user, 2026-12-14, 2.70.0)

- `data-tab="me"` (after World map), `world_monitor/me.js`, GET `/api/me?char=` (`Monitor.me`), logic in
  `world_monitor_stats.py` (tests: `tests/test_world_monitor_stats.py`, `tests/lua/test_kill_log.lua`).
- Sources: the database (`chars.quests` 11 x 64 bytes current/complete bits, `chars.missions` 15 x 70-byte
  `missionlog_t` or NULL until first saved, `chars.zones` bits, `playtime`, `char_history`, `char_jobs.genkai`,
  `char_profile` rank); names from the server's `scripts/globals/quests.lua` / `missions.lua` enum names as titles.
  Mission done = the game's `hasCompletedMission` rule (CoP and ids >= 64 by `current`, 0xFFFF = not started).
- `server-addon/kill_log.lua` overrides `xi.mob.onMobDeathEx` (called for each alliance member in the area when a
  claimed mob dies) and logs one line per real player -> `log/kill_log.jsonl` (4 MB then `.1`). `Kills` counts it
  into the kit's `logs/stats/kills.json` (hw dedupe only when the log is read again from its start).
- Dates: the DB keeps none. `Progress` (`logs/stats/progress.json`) records when each quest / mission / area bit
  first shows (once a minute from `stats_loop`, and on each `/api/me`); what was there at the first look is 0
  ("before <since>"). Limit break "by" dates come from the travel history (first level above the old cap).
- Time on the move: travel points 12 s or less apart, 3 yalms or more, same area (`day_summary`); per-day summaries
  cached in `logs/stats/trail_days.json` keyed by the atlas index's point counts.
- Tests give `wm.Monitor` its own `stats_dir=` as well as `atlas_dir=`.
- (2.72.0) Pages Overview | Missions | Quests (`#me-pages`, kept in `xifo:wm:me-page:v1`), find boxes. Quest / mission
  names in both languages from the client's d_msg logs (`CLIENT_QUESTS` / `CLIENT_MISSIONS` file ids = ROM/176/46-59
  JP, 60-73 EN; `read_dmsg`). **Match by each entry's own id field, never by its place**: the files skip ids, and
  differently per language (San d'Oria JP 121 entries, EN 112). Placeholders ("SDクエスト32") are no name; Promathia
  chapter titles are entries too (第N章＜...＞).

- (2.73.0) Quest guide: click a row (`data-guide="q|log|id"`) -> `guide.js` panel; `/api/guide?char&kind&log&id`,
  `/api/guide/wiki?...&lang=en|ja[&refresh=1]`, `/api/guide/img?u=` (only https pictures of bg-wiki.com / wiki.ffo.jp,
  kept in logs/stats/wiki/img). `world_monitor_guide.py`: `ScriptIndex` reads every quest / mission script once
  (`read_script`: block heads only when the line opens a block; a key item named in an NPC block = handed out
  there; an item + key items on one data line = made of them), key item sources and shop stock from
  scripts/zones/*/npcs|mobs, NPC positions from `data/zones/*/npcs.yaml` (npc_list has only a few rows on this
  server). Key item names EN / JP: client ROM/175/34-35 (file ids 55594 / 55714), owned bit in chars.keyitems
  (512 per table, 128 bytes a table). Japanese item names: `Items(files=JA_FILES)`. Wikis: BG Wiki parse API (else
  its search), FF11用語辞典 title search (UTF-8, redirects to the page; article from the first `div.col` after the
  ad box to `hr.comment`); HTML cut to plain tags by `_Cleaner` (the page CSP stays img-src 'self'). Drops only in
  areas that are open with their expansion on, instanced areas last; no desynth recipes.
- (2.75.0) Guide panel width = `--g-width` (a share of the window, default 2/3, `#g-resize` drag / arrows /
  double-click; `xifo:wm:guide-width:v1`), text size = CSS `zoom` on `.g-scroll` and `.g-title` (`--g-zoom`, steps
  70-170%, `xifo:wm:guide-zoom:v1`); Google links `"<English>" FFXI quest|mission` and `<Japanese> FF11`
  (`googleLinks`). Helpers `widthAt` / `nextZoom` / `googleLinks` are DOM-free and checked in Node by the guide test.
- (2.77.0, user 2026-12-15) Guide log text + walkthrough in the top bar's language only (`guideLangs`); the
  "+ 日本語" / "+ English" button (`data-g-both`, `xifo:wm:guide-both:v1`) puts the other beside it, chosen one first;
  a wiki is fetched only once its language shows; the open guide redraws on `wm-lang`. Names (title, needs, areas)
  stay `dual()`.

- (2.76.0, user 2026-12-15: "Make it one page and no need scroll down to view") The tab never scrolls as a whole on
  windows 1151 px+ wide and 640 px+ tall: Overview panels in a grid of the window's height (`.me-p-*` grid areas: 3
  columns, 4 from 1600 px, 6 from 2300 px), table scroll boxes `contain: size` so a long table never grows its row;
  last row at least 200 px, so only a very short window scrolls. Missions / Quests scroll inside their panel.

- (2.96.0, user 2026-12-23: "can this also included in XIFO", after the retail monitor's "show which map I have and where
  can I buy them or get them? group those map with region") **Maps page**: `world_monitor_magic_maps.py`, GET
  `/api/me/maps?char=` (apart from `/api/me`: its first look reads the scripts, ~5 s), `world_monitor/magic-maps.js`.
  Only the regions, each map's expansion (`NEEDS`) and a few words (`NOTES`) are by hand; where a map comes from is read
  from the server: `globals/maps.lua` + the era module's lists per vendor while SOA is off (`era_shops`), quests /
  missions, `treasure.lua`, `besieged.lua`, `dynamis.lua`, NPC scripts (`ScriptIndex.kept_texts`, chosen by `KEPT_SCRIPTS` in `world_monitor_site.py`). Maps with no way to
  get them (Al'Taieu, Ru'Hmet, Dio. Abdhaljs-Ghelsba on XIFO) are listed apart, not counted; maps of expansions that are off are left
  out unless held. Retail's shops differ (one list everywhere, prices cut in April 2026): never copy its table here.
  After an upstream merge into the server run `python tests/test_world_monitor_magic_maps.py <server>`.

- (2.100.0, user 2026-12-24: "missing Character and teleports in My stats where retail world monitor have") **Character
  and Teleports pages**, from the retail monitor 1.8.0: GET `/api/me/character?char=` (`Monitor.character`),
  `world_monitor/character.js`, `teleports.js`, `world_monitor_teleports.py`; marks on the atlas `atlas/public/js/unlocks.js`
  from `"teleports"` in `/api/atlas/live`. Points come from the server's scripts, never from the retail monitor's
  `data/teleports.json`. Unlocks: `char_unlocks` (the first 16 bytes of `homepoints` / `survivals` are the bits, the rest
  menu favourites; outpost bit = region id + 5, one column per nation; a maw has two ends and one bit), crags = gate
  crystals. Points of expansions that are off are left out unless held. Tests: `tests/test_world_monitor_character.py`.
  Only here, not on retail: outposts, Runic Portals and maws (the game does not send them to the add-on).
  (2.127.0) Where a click shows an unmarked point (`Teleports.spot`): an outpost where it puts you; a Runic Portal at the
  atlas's NPC of that name, since the pictures alone put Caedarva Mire's two on each other's map.
- (2.102.0, user 2026-12-24: "hover on the item in bags should show the detail like XI Forever Character Editor bags does")
  **Item box on the Character page**: gear values, recipes and guild points come live from the database, races and
  texts from the client; uses and recipes of expansions that are off are left out. After `make_nm_data.py` run `python tools/make_item_book.py <server>`.

## Magic page (user, 2026-12-27, 2.122.0: "add magic and all spell learnt for each job in My stat tab for both")

- Shared with the retail monitor: `world_monitor_spells.py` (reads the client's spell table, builds what
  the page is sent), `world_monitor/magic.js` + `magic.css`, `tools/make_spell_book.py`, its test. GET
  `/api/me/magic?char=` (`Monitor.magic`); `char_spells`, the learnt roll bits of `chars.abilities`,
  `char_pet.unlocked_attachments`.
- `world_monitor/spell_book.json.gz` = where each spell, roll and automaton part comes from. **Rebuild it after an
  upstream merge into the server and after the atlas data is rebuilt** (it reads `atlas/public/game` shops, drops and
  monsters): `python tools/make_spell_book.py <server>`.
- Each row is the icon of the item that teaches it (`"i"` in the book and in what the page is sent; a plain drawn
  scroll without one: blue magic, avatars) and its name; how to get it is only in the box on hover, tap or keyboard
  focus (user, 2026-12-27: "Only show how to get it by hover").
- What you can learn at your level must be obvious (user, 2026-12-27): a gold row tagged "Learn now", faded when your
  level is too low (`learnState`), your level said at the top (`levelNote`). Trusts ask for no level and are not marked.
- "Important" (user, 2026-12-27: "mark which spell is important to learn") is a list picked by hand, per job with why:
  `world_monitor_key_spells.py` (shared; the game ranks nothing). Edit it there when the user adds or drops one.
- The level cap and "Trusts off" come from the server's settings (`spells.server_setting`). Trusts that are off show
  only when held.

## Trade summaries on drops (user, 2026-12-20, 2.79.0)

- A trade / quest / mission use in nm_data.json may end with a summary dict (`nm_item_uses.trade_details`): the if /
  elseif branch whose condition checks the item gives `w` (other items it checks), the event it starts
  (`handler_bodies`: `csid == N` branches, a quest's `[N] = function`) gives `r` / `g` / `ki`; `q` = [log, id, title]
  from `quest_table` (globals/quests.lua). The card shows the client's quest name (`Nms.quest_name` ->
  `Monitor.story_name`) and Japanese item names (`Nms.items_ja`); `tradeSummary()` in nms.js writes the line.
- (2.80.0) The summary's items are links (`tradeSummaryHtml`, class `iuse-item`, reward `iuse-get` in the accent
  colour) with the normal item hover box: `Nms._item_brief` gives item_info + client text + wiki link, never uses
  (items naming each other would recurse). make_nm_data.py keeps summary items in `items` (`item_row`).
- (2.80.1) 2.79.0 / 2.80.0 added summaries to an old nm_data.json without a full rebuild, so 246 mob ids in six
  Adoulin areas kept the numbers from before an upstream renumbering (merged into the server 2026-12-20) and the
  page followed the wrong monster. Fixed by a full rebuild. **Always rebuild nm_data.json in full**
  (`python tools/make_nm_data.py <server>`), never patch it by hand, and **after every upstream merge into the
  server run `python tests/test_world_monitor_nm_ids.py <server>`** (or `tools/nm_data_check.py <server>`): it fails
  while any NM's ids, map spot ids or placeholder ids differ from the server's zone data (module patches merged,
  C YAML loader, ~10 s).
- (2.80.1) Quest-file pops: `tools/nm_quest_pops.py` reads the NPC handlers of interaction-style quest and mission
  files (`[xi.zone.X] = { ['Npc'] = {...}, onEventFinish = { [N] = function ... popFromQM / SpawnMob } }`): a call
  counts when an NPC's handler makes it, or starts the event N whose handler does; items / key items from the branch
  that starts it. An NM it finds that reaches the maker's quest step is kind `quest` with `time.quests` [[kind,
  title]] and `time.pops`; the card says "during the quest X, at NPC" (`describe`) and shows the Pop item line.
- (2.80.1) item_basic has rows sharing a name (attuner 2322 / 8453, bastore_sardine 4360 / 5792): the maker keeps
  the **first** row of a name (the one `xi.item` and the drops mean); every id keeps its own name in `SLUG_OF`.

## Suggest route (user, 2026-12-24, 2.98.0)

- What a character can use comes from `world_monitor_travel.py` (database + server scripts, 10 s cache) as `travel`
  in `/api/atlas/live`: home points, guides, crags, outposts, Runic Portals, Warp to the **set** home point only
  (`chars.home_zone`), spells from `char_spells` + job level. No server change.
- (2.100.2) Never suggest the kit's `/teleport` or `!warp`.
- (2.103.0, user, 2026-12-24) Adoulin's waypoints, "only suggested when enabled the expansion on the map": left
  out unless the map's `soa` button is on (`shown` in `planRoutes`; `trip.shownChanged()` from `applyFilters`)
  and the server has `ENABLE_SOA`. Points: `waypoint` with `wp` city | field | jeuno and `rune` (warp rune towns,
  arrival only), parsed from the server's `waypoint.lua`. City -> everything; field -> city, Jeuno, runes (not
  another field waypoint); Jeuno -> city. Kinetic units are not checked.

## Language (user, 2026-12-08, 2.43.0)

- **One EN | JP switch** in the top bar (`lang.js setupLangButton`, `#lang-btn` group of `data-wm-lang` buttons). The
  World map follows it: same storage key `xifo:wm:lang:v1` (atlas `i18n.js LANG_KEY`), plus `postMessage({ wmLang })` to
  `#atlas-frame` on load and on each change; the atlas hides its own switch when framed (it still shows on its own).
- **JP changes only game names and terms** ("only the terms and map area name, item name etc."): areas, regions, lands,
  expansions, items, item kinds / slots / jobs, Rare / Ex, ecosystems, quest logs, check messages (`TERM_KEYS`). The
  atlas's page words, times and NM kinds stay English (`WORDS`); its Japanese page strings are kept but unused.
- **Both names where there is room, the chosen one first** ("西アルテパ砂漠 Western Altepa Desert"): monitor `dual()`,
  atlas `namePair` / `dualHtml` (info card heading, region, land, expansion badge, list headings). Narrow places
  (map labels unless "Both", camp list, drop rows) show the chosen name only; hover boxes show both.

## Floors of a walk (2.97.3, user, 2026-12-24: "The travel is not smooth and connected? why")

- Single spots (last seen, NM marks, bots, Live Players) are still placed one by one. The repair of the days kept
  works a `MEND_S` slice per `ingest`, so requests are not held.
- A changed module file in `modules/custom/late/world_monitor/` is run again by the running map server (file
  watcher). Overrides are not applied again, so put a change in a function the override looks up.

## Travel lines around walls (2.99.0, user 2026-12-24: "draw the travel lines along walkable paths, around walls")

- `world_monitor_walk.py`: the server's `navmeshes/<Area>.nav` (Detour set, tiles read lazily; mesh = game (x, -y, -z);
  area names from `scripts/enum/zone.lua` or `zone.codegen.lua`), straight-line walk test, A* over polygons, funnel.
  Only `/api/atlas/trail` uses it (`Monitor.atlas_trail`, `Store.trail(heights=True)`): corners are added as points of
  their own (float t along the way, the walk's floor and map spot). The stored points and the heatmap are unchanged.
- Straight stays: no mesh or no way (doors, lifts), further than 20 yalms/s (warp), over 90 s apart, a mid zone change
  point. `BUDGET_S` 1.5 per request, newest walks first; the page's 30 s reload finds the rest (3,000-hour histories
  take several). Measured on the real history: line off walkable ground 9.7% -> 1.2%.
- Much of what looks like a wall on the parchment maps is walkable in the mesh (Metalworks): check against the mesh
  before calling a line wrong. The retail monitor has no navmeshes wired in (not asked).

## Speed of the program (user, 2026-12-08, 2.39.1 / 2.40.1)

- The page asks `/api/world` one request at a time and gives up after 15 s (`monitor-state.js worldAsker`); with no
  limit, a slow program piled up requests until Chrome's 6 connections all waited and the pill said "Connecting..." for good.
- **Never decode whole map pictures for placement.** Decoding is plain Python (~0.3 s a picture) and holds the GIL, so
  every other request waits. `Maps.scores` (floors of NM spawns and players) reads single pixels through
  `MapPixels` / `Maps.pixels` (one DXT3 block per pixel; same colours as `decode_map`, tested). Whole decodes are only
  for making PNGs, which are kept on disk. The NMs tab's `places.json` key is the NMs' order, areas and spawns only
  (`places_signature`), so a change to the cards' text keeps it.

## The page in a real browser (user, 2027-01-02, 2.138.1: "why u make the bug? no test covering it?")

- `tests/test_world_monitor_clicks.py` + `browser_clicks.mjs` open every tab in a hidden Chrome or Edge at five window sizes (made-up
  world, temporary folder, no internet, ~25 s): nothing may lie on what can be clicked, no page wider than the screen, no
  script error, and the switch, a star, the tabs, the NM filters and the My stats pages work with a real mouse. Left out without
  Node 22 or a browser.
- **Pressing a button from a script (`element.click()`) proves nothing**: it works on a covered button too. Use a real mouse
  (`press` there). A new main button or page gets a `check` line.
- `KNOWN` in `browser_clicks.mjs` lists what is covered for now: the World map's zoom buttons under an open info card, its
  hint on a phone, and the NMs tab's size bar over the list in an area without a map picture.
- It was tried against its own bugs: each one put back in a copy of the program must make it fail.

## Runs inside the launcher's Python (user, 2026-12-21, 2.80.2)

- In the kit the monitor runs inside the launcher exe's own Python (`XI Forever Offline.exe --run world_monitor.py`),
  not the player's: Python 3.12 (the Linux release; Windows built the same way) with the standard library minus the
  build's skip list (idlelib test lib2to3 ensurepip turtledemo turtle pydoc_data venv distutils msilib, private `_`
  submodules), plus mariadb, certifi and the kit's launcher modules. Before the kit's v0.4.29 it carried only each
  package's top level, so 2.73.0's `import html.parser` (quest guide) stopped self-updated monitors (seen at 2.76.0;
  fixed only on the kit side by Hurami89's `build_stdlist.py`).
- **Runtime code (the top folder's .py / .pyw) imports only the standard library, its own modules and `KNOWN` in
  `tests/test_world_monitor_runtime.py`** (each with its reason), and uses nothing newer than Python 3.12. That test
  fails otherwise; it also runs `world_monitor.py --self-check` on the oldest Python 3.10-3.12 here (py -3.10 on this
  PC). Dev tools in `tools/` may use PyYAML etc.
- **Update now tries before it installs** (`world_monitor_update.try_new`): the download's .py / .pyw go to a temp
  folder and its `world_monitor.py --kit <kit> --self-check` runs with the running monitor's own interpreter (the
  exe's --run mode when frozen, `self_check_cmd`); a failure returns 409 with "World monitor X was not installed: it
  does not start with the launcher's Python 3.x (reason). Update XI: Forever Offline...", shown in the update banner
  (`updateError` in header.js). Releases before 2.80.2 have no --self-check and are not tried. Keep `--self-check`
  working and free of side effects: no config, no server, no add-on install.

## Rules

- The top bar (version badge, server chips, Restart monitor / add-on / update banners, Update now) is shared by every
  page in `world_monitor/header.js` (since 2.8.2): edit it there, not in app.js or commands.js.
- Version: `VERSION` in `world_monitor.py` = `PAGE_VERSION` in `world_monitor/app.js` (a test checks), with a line in
  the version list above `VERSION`. 2.x.0 a feature, 2.0.x a fix.
- Commit every change. **A minor or major version (2.x.0, x.0.0) is pushed and released without asking; a patch (2.x.y) is
  only committed: ask the user before pushing and releasing it** (user, 2026-12-23: "only release when major or minor
  update is pushed, patch need me to confirm"; replaces the 2026-12-06 "every patch too" rule). To release: after the version commit, `python tools/run_tests.py` passes, `git push`, then
  `python tools/make_release.py` (it needs main pushed). Running monitors offer the release as an update.
- Plain ASCII in comments and commit messages.
- `xi_test` must never be run (it wipes the bots).

## Counting users (user, 2026-12-21, 2.81.0)

- No telemetry: the monitor sends nothing about the player (the user chose update counts + traffic history, not an
  opt-in check-in). `make_release.py` attaches `xifo-world-monitor-X.Y.Z.zip` (`git archive` of the tag) to each
  release; `--attach vX.Y.Z` adds it to a release whose upload failed. The updater takes that file
  (`release_info`, `asset_name` in both files must agree) and falls back to the source zip; GitHub counts asset
  downloads, not zipball ones. So the first counted version is the one after 2.81.0 (2.80.x and older still fetch
  the source zip). The redirect host `release-assets.githubusercontent.com` is in `ALLOWED_HOSTS`.
- `tools/traffic_history.py` keeps clones / views / referrers / paths / asset downloads / stars in
  `<workspace>/monitor-stats/traffic.json` (outside the repo, with `traffic.log`); `--show` prints the summary.
  Windows task "XIFO World monitor traffic" runs it daily at noon (or at the next start), set with `--schedule`.
  GitHub keeps traffic only 14 days, so a gap longer than that loses days. Clone counts include bots and our own.

## The map's look and routes (user, 2026-12-24, 2.106.0: the route was lost on the sand-coloured map; "easier to find out what they should concentrate on")

- NMs with nothing to do now are `.live-quiet`. The rest is in the shared notes.
