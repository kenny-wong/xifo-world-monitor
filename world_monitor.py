"""World monitor: a local web page that shows what the bot players of your world are doing.

    python world_monitor.py [--port 8870] [--no-browser] [--kit <the XI: Forever Offline kit folder>]

The kit (config.json, logs) is found by itself when --kit is left out: see world_monitor_paths.py. Which live feeds
your server writes, and what a plain XIFO server lacks: world_monitor_features.py and server-addon/README.md.

Opens http://127.0.0.1:8870/ in your browser. The page refreshes itself every 5 seconds.

Where the data comes from:
  * <server>/log/world_status.json, written every 5 s by the server while you play (bots_status.lua):
    each online bot's area, position, HP/MP and what it is doing, the real players, crowds and field parties.
  * the game database: every bot character (online or not) with its level, jobs, gil, nation and last area.
  * <server>/modules/custom/lua/bots_story.txt: the bots' life stories (levels, jobs, ranks, linkshells, deaths).
  * <server>/modules/custom/lua/bots_retired.lua: bots that stopped playing for good.
  * the map server process itself (world_monitor_perf.py): its CPU and memory every 5 s, with the bots online and
    the overload warnings in its log, kept in <kit>/logs/world_monitor_perf.csv for the Server performance charts.
  * the Commands tab (#tab=commands, /api/commands; commands.html sends old links there): every in-game "!" command of the server by GM level, read from
    <server>/scripts/commands and the modules init.txt loads (world_monitor_commands.py), with the hand-written notes
    in world_monitor/commands_notes.json, and your own characters' GM levels from the database.
  * this PC's process list (world_monitor_ai.py): which of the five server programs run, so a stopped server says so
    instead of showing the last live file; and the local AI (/api/ai): Ollama running or not, the models it holds and
    the RAM and VRAM they use.
  * Ollama's own log and the AI helpers' logs (world_monitor_ollama.py, /api/ai/activity): every AI answer while you
    played, who asked, how long it took, prompt size, reading / writing speed, model loads and full re-reads.
  * <server>/log/squad_chat_feed.log, written by squad.lua (squadChatLog): every line your squad mates say in party
    chat or on the linkshell, marked AI (the chat helper's model wrote it) or built-in, and what you said to them
    (/api/party, the Party chat feed).
  * the NMs tab (world_monitor_nms.py, /api/nms, /api/nms/live, /api/nms/area): every notorious monster from
    world_monitor/nm_data.json, its state now from <server>/log/nm_status.json (nm_status.lua, written only while the
    tab asks) and the NM timers saved in the database; the area maps are the game's own pictures, read from the FFXI
    client folder (config.json ffxi_client_dir) by world_monitor_maps.py (/api/map), and so are Vana'diel's world map
    and the expansions' Japanese logos (/api/logo). An NM's card (/api/nms/detail) has its HP, behaviour, drops (with what each is used for) and
    steal from nm_data.json, and its photo (/api/nms/photo) is FFXIclopedia's page picture: the wiki's API is asked
    which picture it is (only the NM's name is sent) when its card is first opened, the answer is kept in
    <kit>/logs/world_monitor_photos.json, and the browser loads the picture from the wiki's picture server.
  * the NM log (/api/nms/events): what happened to NMs, from <server>/log/nm_events.jsonl, which the map server
    appends whether or not the page is open (nm_events.lua): spawns, kills with who killed them, despawns and
    placeholder rolls. The world map's bubbles pulse with +1 / -1 when NMs come up or go down, and its header counts
    down to the map server's next NM file.
  * your NM checklist (/api/nms/checklist): the NMs you marked beaten and the drops you ticked, kept in
    <kit>/nm_checklist.json (the only file the page writes; only this page may change it).

It only reads the game. Nothing in the game or the database is changed. Only this PC can open the page (127.0.0.1), and
other PCs of the home network, view only, while the top bar's Other devices is on (world_monitor_lan.py).
Needs the `mariadb` package (pip install mariadb), like the kit's other database tools.
"""
import argparse
import importlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
import http.client
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import world_monitor_paths as paths  # (first: it finds the kit and its launcher modules)
import world_monitor_addon as addon_info
import world_monitor_ai as ai_info
import world_monitor_atlas as atlas_info
import world_monitor_bags as bags_info
import world_monitor_bots as bots_info
import world_monitor_commands as commands_info
import world_monitor_control as control_info
import world_monitor_fame as fame_info
import world_monitor_features as features_info
import world_monitor_guide as guide_info
import world_monitor_item_book as book_info
import world_monitor_items as items_info
import world_monitor_intro as intro_info
import world_monitor_lan as lan_info
import world_monitor_level_history as level_history
import world_monitor_skill_caps as skill_caps
import world_monitor_skills as skills_info
import world_monitor_magic_maps as magic_info
import world_monitor_spells as spells_info
import world_monitor_maps as maps_info
import world_monitor_nms as nms_info
import world_monitor_ollama as ollama_log
import world_monitor_online as online_info
import world_monitor_perf as perf
import world_monitor_stats as stats_info
import world_monitor_teleports as teleports_info
import world_monitor_travel as travel_info
import world_monitor_update as update_info
import world_monitor_walk as walk_info

# The World monitor's own version, shown on the page (1.x.0 = a new feature, 1.0.x = a small fix):
#   1.0.0 the page: totals, areas, bot list, what they do, levels, world news, a bot's details
#   1.1.0 server performance: CPU and memory of xi_map, CPU by bots online, an estimated limit
#   1.2.0 areas grouped by nation and region, and a mini map of where the bots are
#   1.3.0 Commands page: every in-game command of the server by GM level, how to use it and what it does
#   1.4.0 Commands page: where each command comes from (LSB, Phoenix, XIFO, self-made) as a badge and a filter
#   1.5.0 server status from the running programs (a stopped server says so) and the local AI: Ollama, models, RAM, VRAM
#   1.6.0 AI activity: every answer Ollama gave (who asked, wait, tokens, speed, model loads), from its log
#   1.7.0 Party chat feed: every squad line in party chat or on the linkshell, AI-written or built-in, and yours
#   1.8.0 tabs: World (totals, areas, bots, news), Party chat, Local AI (Ollama and its activity), Server (programs
#         and performance); only the open tab's data is read
#   1.9.0 NMs tab: every NM on a map of Vana'diel and on each area's own map (the game client's pictures), with its
#         level, family, how it spawns and its times under your RULES, and live: up (HP, where), respawn countdown,
#         lottery cooldown; the saved NM timers while the server is off
#   1.10.0 NMs tab: filter by expansion (the original game and Rise of the Zilart apart), each with its Japanese logo
#          from the game client; Vana'diel is the game's own world map (the Region Info map)
#   1.10.1 NMs tab: Voidwalker NMs are a kind of their own (hidden at first, as they need an Abyssite and /heal);
#          map names that would cover each other move aside with a line to their NM
#   1.11.0 NMs tab: the NMs up now on the world map, a diamond each round its region with its name pointing to it;
#          click one for its area map
#   1.12.0 NMs tab: when each NM was added (the release it came with and its date in Japan, from its area or from its
#          own content tag in the zone data), the add-on scenarios as releases too, Shift+click for the world as of a
#          release; monsters whose content is off (RESTRICT_CONTENT) are marked as not on your server
#   1.12.1 clearer status: the header chip says the server is running and how old the bot status is (in s, min or
#          h), the NMs chip says it is about NM timers, the database notice names MariaDB, its host and port;
#          status chips no longer squeeze or wrap
#   1.13.0 the page compares the running program with its files (version, and program files changed since it
#          started) and offers Restart monitor, which starts a fresh copy on the same port from the page; a page
#          older than the program offers Reload page
#   1.14.0 NMs tab: an NM card with its photo (FFXIclopedia's page picture), HP (live when up, else the zone data),
#          MP, behaviour, drops with their chances and key drops starred (equipment, weapons, Rare items), steal, and
#          links to BG-Wiki and FFXIclopedia
#   1.14.1 NMs tab: the world map no longer marks each NM up with a diamond; a region's bubble says how many of its
#          NMs are up ("4/45"); on an area map an up NM standing on its spawn dot rings that dot instead of
#          covering it with a diamond
#   1.15.0 NMs tab: an NM checklist: mark an NM beaten (with how many times) and tick the drops you got, on its card
#          or in the list; a To do / Beaten filter, totals per region and area; kept in <kit>/nm_checklist.json
#   1.15.1 NMs tab: an area's NMs go on the right floor of its maps: the pictures' frame no longer counts as drawn,
#          and a spawn far above or below the usual height of the floor the pictures picked goes on one that matches
#          (Gusgen Mines' NMs sat on Map 1's edge and title); the world map's green ring is a whole circle when all
#          shown are up (it was drawn off centre with "up now only")
#   1.15.2 NMs tab: an NM a version update added after its area came out shows that update and date (Vrtra, Tiamat and
#          Jormungand: First Promathia Update, 7 Oct 2004; Vrtra said 16 May 2002 from its Original area)
#   1.16.0 NM card: item icons and the game's own item names and descriptions from the client (world_monitor_items.py,
#          /api/item/icon), an item's details while the mouse is on it, the NM's jobs and base stats (STR to CHR) as
#          the map server works them out, times NM_STAT_MULTIPLIER
#   1.16.1 NMs tab: Added dates from the version updates that brought NMs and areas after their expansion (BG-Wiki's
#          history checked): Dynamis, Limbus, Al'Taieu, Salvage, Nyzul Isle, Einherjar, Zeni NMs, the sky gods,
#          Behemoth, King Behemoth, Serket and more; the card names what the update added
#   1.16.2 NMs tab: Nidhogg, King Behemoth and Aspidochelone dated 16 Dec 2003 (the Japanese history and their
#          Abjuration drops; King Behemoth said 17 Jul 2003)
#   1.17.0 NMs tab: an area's NMs show Retail and Yours in two columns (Yours says "same" when your RULES change
#          nothing); a page left open asks for the NM list again when the RULES behind its times change, so a new Timed
#          NM wait shows without reloading
#   1.18.0 NMs tab: the expansion filters group NMs by when they came out: one a version update added counts under
#          the newest full expansion out by then (Vrtra: Chains of Promathia; the 2004 Dynamis areas and King
#          Behemoth: Rise of the Zilart; Zeni NMs: Wings of the Goddess); the card still says what you need to own
#   1.19.0 NMs tab: an NM log (spawned, killed and by whom, despawned, placeholder killed and how its roll went) from
#          the server's log/nm_events.jsonl (nm_events.lua); the world map's bubbles pulse with +1 / -1 and roll their
#          count when NMs come up or go down; a countdown to the next map update
#   1.19.1 the World tab is called Bots; a running server with an old bot status (nobody logged in yet: bots only
#          play while you do) no longer counts the last session's bots as online, and says they wait for you
#   1.20.0 the server programs and the database as chips in the top bar on every tab; the Server tab shows every
#          program's CPU, memory, running time and 10-minute CPU, not only xi_map's; the Online tile shows
#          "current / setting" (bots_config.lua) and a green / red arrow for the last minute; the Bots tab's
#          Areas map is the game's own world map (as on the NMs tab) when the FFXI client has it
#   1.20.1 the Server tab reads the game's own database (the process on config.json db_port: another MariaDB on 3306
#          was read before, and refused); the top bar's pill says only what the server does (running, partly
#          running, stopped); the bots' notice shows on the Bots tab only
#   1.21.0 Server tab: Start and Stop buttons (world_monitor_control.py). Start runs launcher_world.py run (the
#          launcher's own start without its window), on its own; Stop asks that world to stop (its new stop request
#          file) or stops the game servers the launcher window or nobody holds; confirmed on the page, and again
#          while a player is logged in
#   1.22.0 Server tab: a Start / Stop button for each game server; Map comes with the database (a Map start starts
#          the kit's MariaDB first when it does not answer); each started on its own, its output in the kit's logs
#   1.23.0 Server tab: a Restart button for each running game server (stopped, its end waited for, started again;
#          Map leaves a database that answers as it is)
#   1.24.0 Server tab: Restart server (the whole server): a world is stopped and started again; programs the launcher
#          window holds are stopped and the five started again (the database first); programs nobody holds are
#          stopped and a world started
#   2.0.0 its own project (xifo-world-monitor), apart from the kit: finds the kit by itself (world_monitor_paths.py,
#         --kit, XIFO_KIT); works with a plain XIFO server: the World, NMs and Party chat views say which live feed
#         this server does not write and where it comes from
#         (world_monitor_features.py), and server-addon/ adds the live NM state and NM log to any server
#   2.1.0 a desktop icon (tools/make_desktop_shortcut.py, world_monitor/icon.ico): start_world_monitor.pyw opens the
#         page when the monitor runs, else starts it without a console window and opens the page once it answers
#   2.2.0 the server add-on's basic live bot status (server-addon/bots_status_basic.lua) for a plain XIFO server:
#         positions, HP/MP, party and an activity seen from the game; the page marks it "basic: seen from the game";
#         the add-on installer adds only the files whose feed the server does not write itself
#   2.3.0 the live feeds all come from the server add-on, installed into the game server's
#         modules/custom/late/world_monitor/ at every start (world_monitor_addon.py, --no-addon): world_status.lua
#         (full where bots.lua publishes xi.bots.plans, else basic), party_feed.lua (squadChatLog), nm_status.lua and
#         nm_events.lua
#   2.4.0 the NM log says why an NM left without a kill when the server can tell (nobody fought it for its idle despawn
#         time, its weather ended, the night ended) and how long it was up (server-addon/nm_events.lua "why", "up");
#         the Server tab's Restart and Stop say so when the old map server survives (one the launcher window started
#         with administrator rights) instead of claiming it restarted
#   2.4.1 docs and messages describe a plain XIFO server and the server add-on; tests and tools take the game server
#         folder from XIFO_SERVER or the kit's config.json (world_monitor_paths.server_dir)
#   2.5.0 the NM log says how each NM spawned (the placeholder roll that brought it, its timer, its spawn lottery, or
#         the words of How for an NM a script calls), and Despawns have their own button apart from Kills
#   2.6.0 updates: the page says when a newer World monitor is on GitHub (asked at most once a day), with its notes,
#         and Update now downloads it, keeps the replaced files in the kit's logs/world_monitor_updates and restarts
#         (world_monitor_update.py; a git checkout is only told); the page says when the server add-on could not be
#         installed (server_dir not a game server folder) or changed after the map server started (restart it to
#         load it); tools/make_release.py publishes a version; the NM log's spawn lines use an NM's hand-written How
#         words first (King Vinegarroon has them), and tools/make_nm_data.py finds build_mobdb_data in the kit again;
#         the page is titled XIFO World Monitor
#   2.6.1 a new icon (art/icon-source.png): the browser tab, a logo beside the title, the desktop shortcut and the
#         README (tools/make_icon.py makes every size); the page serves .png and .ico files
#   2.7.0 the Server tab asks the launcher window to start, stop or restart the map server it holds, when the launcher
#         takes requests (logs/launcher-alive.json): it runs the servers with administrator rights, which the page may
#         not stop; the add-on notice says since when the map server runs; the desktop shortcut's icon is a copy named
#         after its contents, so Explorer shows a new icon at once
#   2.7.1 the Bots tab says again that the bots wait for you when no bot and no player is online (the add-on keeps
#         its file fresh, so it no longer goes stale then)
#   2.8.0 the NMs tab in three columns as tall as the window, each scrolling inside itself: the world map with the
#         region's mini maps under it | the area map with its NM list | the picked NM with the NM log; both maps are
#         sized from the room the window leaves, the filters and tiles take two short rows; the Commands page's tabs
#         are named as on the main page (Bots, NMs, Local AI, Server, Commands)
#   2.8.1 the NMs tab's expansion chips say "off" for a release your server does not have (the rest on hover)
#   2.8.2 the Commands page has the same top bar as the other tabs: the version (running against on disk), the server
#         chips and pill, the Server tab's dot, and the Restart monitor, update and add-on banners (header.js, shared)
#   2.8.3 the Commands page's "Show for" character picker sits by the GM levels heading, out of the top bar
#   2.9.0 Commands is a tab of the page like the others, so switching to it or back no longer reloads the page (no
#         flash, no jumping); its filters stay in the address (#tab=commands&q=...) and when you switch tabs;
#         commands.html sends an old link or bookmark to the tab
#   2.10.0 EN / JA: a Lang button in the top bar puts game names in English or Japanese first, with the other one
#         beside it (items, areas from the client's area-name files, /api/areas); the expansion logos are English by
#         default and Japanese in JA (the client's ex*us / ex*jp textures, /api/logo?lang=); the page's own words
#         stay English, and so do NM names (the client keeps those in its own language only)
#   2.10.1 the maps' region names in Japanese in JA (the client's conquest region names, short forms on the maps;
#         /api/regions), and region headings in both languages
#   2.10.2 the kit is found in any folder beside this one that holds the launcher (no folder name needed); the README
#         links XI: Forever Offline to its original project
#   2.10.3 the tests pass with the kit as it is: the checks of the launcher's World monitor button and of a world's
#         stop request run only when the kit has them
#   2.10.4 the page no longer waits about 12 s on "Connecting..." while the database is stopped: before connecting the
#         monitor checks that something answers on the database port (0.3 s at most), and after a failure it does not
#         try again for 5 s (three readers each waited 2 x 3 s for the driver's connect timeout, one after another)
#   2.10.5 the process list is read from a Windows Toolhelp snapshot in milliseconds (tasklist took 0.6 to 2 s; it stays
#         as the fallback), and the server's state needs only that list, not the whole AI reading (typeperf, over 1 s)
#   2.10.6 starting one game server from the Server tab no longer stays on "Starting..." for ever: the started server
#         held the pipe the monitor read PowerShell's answer from, so the start never ended and every button stayed
#         locked; PowerShell now gets no pipes and leaves the pid in a file
#   2.10.7 the Commands tab opens at once: the command list is read in the background when the monitor starts, and
#         the server's git history is read with its git commands side by side (0.6 s, was 2.3 s; 3.7 s for the tab)
#   2.10.8 the NMs tab opens faster: its list, checklist, states and log are asked side by side, the NM list and the
#         expansion logos are made in the background at start, the logos are kept on disk beside the map pictures,
#         and the list checks the world map's kept PNG instead of decoding the map
#   2.11.0 the Local AI tab loads and unloads models: an Unload button on each loaded model, and a Load picker of the
#         models installed in Ollama (kept 30 min after its last use, as after a chat in the game); POST /api/ai/model
#   2.11.1 clicking a region on the NMs tab's world map shows its areas' small maps at once: where each NM spawns on an
#         area's floors (0.3 to 3 s an area to work out) is kept on disk beside the map pictures, and worked out for
#         every area once in the background at start, with the map pictures, instead of again after every start
#   2.12.0 both world maps colour regions by nation (user, 2026-12-04): San d'Oria, Bastok, Windurst and Jeuno each tint
#         their lands and colour their regions' bubbles, with the city drawn as the nation's crest (shown even when
#         empty) and a legend; Tavnazia, Aht Urhgan and the rest stay neutral. The Bots tab's map is bigger (its column
#         grows with the window, up to 760 px)
#   2.13.0 the Local AI tab has a Start Ollama button while Ollama is not running: it starts `ollama serve` on its own
#         (its log in the kit's logs/ollama.log, where the AI activity reads it) and waits until it answers; it says
#         when Ollama is not installed, or is set to another PC; POST /api/ai/model {"action": "start"}
#   2.14.0 and a Stop Ollama button while it runs: it stops the Ollama answering at the page's address (with its model
#         runners, and its tray app when that started it, which would start it again), never another program or
#         another Ollama on this PC, and waits until it no longer answers; not while a model is loading
#   2.15.0 the NMs tab shows where you are when you are logged in (user, 2026-12-04): a dashed gold ring round your
#         region on the world map, "you" on your area's card with a mark on its small map, and a gold "You" mark on the
#         area map at your spot (on your floor; the floor button says "you"), with a "You: <area> G-8" button that
#         opens your area. Your floor and spot come from the live file's position and the game's maps (place_players)
#         The region the small maps belong to has a bold ring on the world map (its thin outline was hard to see)
#   2.16.0 HD area maps and zoom (user, 2026-12-04): the NMs tab's maps are the pictures the game shows, so with an
#         XIPivot map pack such as Remapster (Ashita config/pivot/pivot.ini) they are its 2048 x 2048 ones (cards get a
#         512 copy); the area map zooms with the mouse wheel (up to 8x), moves by dragging, and has - / + / Reset
#         buttons; the dots and names keep their size while zoomed
#   2.17.0 your floor on the NMs tab's maps uses your height too (user, 2026-12-04): the server add-on writes each real
#         player's height (y) in world_status.json, and a floor the picture got wrong is put right by the heights of
#         the area's NM spawns, as for the spawns themselves (maps.pick_floor). Needs the map server restarted once
#   2.17.1 the area map's zoom (user, 2026-12-04): dragging or scrolling on it no longer selects the NM names, and a
#         wheel notch zooms about 12% (it was 20-40% a step, too fast to control)
#   2.17.2 the area map zooms slower still (user, 2026-12-04): about 6% a wheel notch, 1.25x for the - / + buttons
#   2.17.3 dragging a zoomed area map moves it at half the mouse's speed (user, 2026-12-04: under the pointer was too fast)
#         and the wheel zooms about 9% a notch (6% was a bit slow)
#   2.17.4 the area map's drag is under control (user, 2026-12-04): it added each mouse move on top of the last, so the
#         map ran away faster the longer it was dragged; now the map stays under the pointer, the NM names slide with
#         it instead of being placed again at every move (they jumped about), and a drag ends when the button is let
#         go outside the page too; the wheel zooms about 17% a notch (9% was too slow). Also in this version
#         (6cc25da): the Server tab's Map Start works for a map server that stopped during a game
#   2.17.5 no more flashing windows and fewer Restart offers (user, 2026-12-04): the Commands page's git calls start
#         without a console window (the monitor runs under pythonw, so each one flashed a terminal), and Restart
#         monitor is offered only when the VERSION on disk differs from the running one, not whenever a program file
#         is saved (it showed again and again while a file was being edited)
#   2.17.6 the area map zooms 30% faster (user, 2026-12-04): about 23% a wheel notch (17% was still slow)
#   2.17.7 a small line icon before each page tab's name (Bots, NMs, Local AI, Server, Commands), in the tab's colour
#   2.17.8 an icon on each Bots tile (Roster, Online, Hunting, ...), tinted like the matching activity bar
#   2.17.9 the Bots map marks your region as the NMs tab does (a turning gold ring with a YOU tag), and a region
#          picked on the map scrolls the areas table to its rows, tinted, kept in view at each refresh
#   2.18.0 every bot on the Bots tab's map (user, 2026-12-04): a dot per online bot round its region's bubble on the
#          world map, in its activity's colour; an area picked in the table shows its own game map with every bot at
#          its real spot (/api/area, placed like the players) and you, a click on a dot opens the bot
#   2.19.0 the NMs tab (user, 2026-12-04): full-size summary tiles with icons, and an Up now list beside the NM log
#          (tabs): every NM up across all regions, grouped by region, the ones the filters hide dimmed, how long each
#          has been up (from the NM log); the Up now tile opens it and says how many the filters hide
#   2.19.1 (user, 2026-12-04) the Bots tab's area map is a panel of its own above the bot list (the world map stays,
#          without the bot dots), with the bots on the shown floor by activity; the small map pictures are averaged
#          down, so the HD maps' parchment grain no longer turns into dark specks (maps decode_dxt3_small, shrink)
#   2.19.2 the Bots tab's area map loads the full map picture (2048 from an HD pack) after the small one: the panel is
#          wider than 512 pixels, so the small one alone looked blurred (user, 2026-12-04)
#   2.19.3 the Bots tab's area map zooms with the wheel and moves by dragging, as on the NMs tab (map-zoom.js), the
#          dots keeping their size (user, 2026-12-04)
#   2.20.0 layouts picked from drawn options (user, 2026-12-04): the NMs tab like the Bots tab (the area's map with its
#          NMs beside it, the Up now list / NM log under them, the picked NM in a closable column at the right); the
#          Bots tab in four columns (a picked area's map and who is here in a column of their own, the bot list keeping
#          its full height)
#   2.20.1 the Online tile's arrow is the change per minute over the last 5 minutes (it was the change over the last
#          minute) (user, 2026-12-04)
#   2.20.2 the Bots tab's map pictures carry the HD packs' mark in their addresses, as the NMs tab's, so a pack
#          added or taken off shows at once instead of after the browser's day-long copy (user, 2026-12-04)
#   2.21.0 your own area by default (user, 2026-12-04): with no area picked, the Bots tab shows the map of the area
#          you are in (tagged "your area", not filtering the bot list); the NMs tab opens on your area when the page
#          loads, unless a link names an area
#   2.22.0 panel sizes the user dragged into place on a sample of the Bots and NMs tabs (2026-12-04, a 2844 x 1412
#          window), kept as shares of the window: Bots areas / area map / right column, NMs world map / area map /
#          picked NM
#   2.22.1 the NMs tab's region mini maps sized so at least 8 show without scrolling (user, 2026-12-04)
#   2.23.0 an NM's card: drops with the retail chance and yours (Monster item drops, Treasure Hunter on hover), when a
#          lottery NM's roll comes (the placeholder's respawn after a kill) and what happens after its own kill; the
#          NM data read with the modules' zone data patches, as the server (Valkurm Emperor's 1 h cooldown) (user, 2026-12-05)
#   2.24.0 a lottery NM's placeholder in its own field: the card's Placeholder line (with its level) and a Placeholder
#          column in the NMs here list (user, 2026-12-05)
#   2.25.0 Aht Urhgan lies east, not west: the Bots and NMs world maps show its regions on a map of their own (the
#          game's Near East map, "menumap m_ex3_rg"), behind a button at the main map's east edge, with a button
#          back (user, 2026-12-05)
#   2.26.0 NM kills and drops: the add-on logs each item a kill puts in a treasure pool and whether a kill was yours
#          (you, your squad, your pet); the monitor keeps every kill and drop in <kit>/nm_history.json, marks your
#          checklist by itself, and each NM's card shows its history; drops in the NM log (user, 2026-12-05)
#   2.26.1 Stop Ollama says at once why it cannot stop an Ollama running as administrator (started by the launcher,
#          which runs as administrator) instead of "still answers" after 15 s (user, 2026-12-05)
#   2.26.2 Commands page: a note for !xifedit (the Character Editor add-on's line to the server; you type /xifedit)
#          in "Used by add-ons" (user, 2026-12-05)
#   2.26.3 Commands notes: "choices" for a field (value, label, item icon); !gearup's weapon types, which the My
#          commands add-on shows as icon buttons (user, 2026-12-05)
#   2.26.4 the "choices" of 2.26.3 taken out again: the My commands add-on asks the game server now, not the monitor
#          (user, 2026-12-05: "it is unrelated")
#   2.26.5 NMs: the era module's timers from before the November 2013 update (Roc 21 to 24 h, Rampaging Ram's and
#          Lumbering Lambert's one-hour lottery cooldown...) in How (yours), scaled as the server scales them; the
#          card said 12 s for Rampaging Ram while the server waited an hour (user, 2026-12-05)
#   2.27.0 NMs: the area maps and the region's small maps mark where each up NM stands now (a green diamond) and where
#          each lottery NM's placeholders are (light squares; the picked NM's larger): the server add-on sends the
#          placeholders' positions, whose ids come from the NM data (user, 2026-12-06)
#   2.27.1 NM maps: placeholders in pink, labelled "Tremor Ram > Rampaging Ram" (the add-on sends each one's name)
#          (user, 2026-12-06)
#   2.27.2 NM maps: an up NM whose place the server sends has its dot and name moved there (ringed) instead of a
#          diamond beside its spawn dot; NMs not up keep their spawn dots (user, 2026-12-06)
#   2.28.0 NMs: your deaths to an NM: the server add-on logs them ("slain": the NM that held hate toward you or had
#          you as its target), the NM's card counts them (Your deaths) and lists them in History, and the NM log has a
#          Your deaths button (user, 2026-12-06)
#   2.28.1 NMs: a red cross after the name of an NM that killed you and that you never beat (lists and area map)
#          (user, 2026-12-06)
#   2.29.0 NMs: after each NM's name in the lists, how many times you beat it (green tick and count) and how many
#          times it killed you (red cross and count), on every row (user, 2026-12-06)
#   2.30.0 NMs: under each drop on an NM's card, what it is used for (the NM it calls at a ???, a link to that NM's
#          card; quests, missions, battlefields it opens, NPCs that take it), read from the server's onTrade scripts by
#          tools/nm_item_uses.py; every piece of equipment shows its level (item_equipment matched by item id: 42 had
#          none) (user, 2026-12-07)
#   2.31.0 World map (user, 2026-12-08): the Vana'diel Atlas joins this repo (atlas/) and opens as the World map tab
#          (/atlas/), its area maps and item icons read from your game client. Live from your world: you and the other
#          real players on the world map and the area maps (heading, Find me, Follow me), the area you are in opened on
#          your floor. The server add-on's new player_trail.lua records where you go (moves, logouts, knockouts) and the
#          monitor keeps it in the kit's logs/atlas/ (3,000 hours of play, the heatmap for good); the NM log's kills
#          now say where the NM fell
#   2.32.0 World map: NMs live (user, 2026-12-08): a big NM's card lights up when it pops, stands where it is and shows
#          its HP; countdown chips (respawn, cooldown, ready) on the others; NMs killed in the last day greyed with who
#          and when; other NMs that are up as red marks, and on the area maps; the NM log in the Live box; a big NM's
#          card shows its state and History (kills, drops with icons, your knockouts; today / 7 days / all). Where to
#          camp: the hunting ranking at your level, the best five numbered on the map with how far each is and Route
#          there from where you stand. New routes /api/atlas/kills and /api/atlas/nm
#   2.33.0 World map: your travels (user, 2026-12-08): travel lines (session, today, 7 days, everything kept) on the
#          world map and the area maps, a mark where you were knocked out, the heatmap of where you go and stay (by time
#          or visits; area tints, spots and area map squares, with a legend), the replay of a session (1x to 300x, the map
#          following your dot, the NM events and knockouts of that time flashing where they happened), what is kept and
#          Clear my history
#   2.34.0 World map inside the monitor (user, 2026-12-08): the World map is a tab of the page after NMs (the atlas in a
#          frame under the header and tabs) instead of a page of its own; it waits while another tab is shown
#   2.35.0 World map: the atlas's side panel in pages (user, 2026-12-08: "scrollbar too long"): Live and Travels (in the
#          monitor), Map (timeline, colours, expansions, layers, key places), Monsters (where to hunt, the library),
#          Areas (the list); a tab bar that stays at the top, the page remembered
#   2.35.1 World map: the "World as of" timeline and its highlight switch removed from the Map page (user, 2026-12-08)
#   2.36.0 World map: "Hide NMs that are not up" (off) replaces the timers switch; Route there on the area card; Solo / Party (6) on Where to camp; tooltips on every checkbox (user, 2026-12-08)
#   2.37.0 World map NM card: how it comes up with your rules beside "Not up" (from /api/atlas/nm), the countdown beside its picture (user, 2026-12-08)
#   2.38.0 World map heatmap as a switch (user, 2026-12-08: "red colour ... detailed to where the player stays inside
#          the map ... all other things not shown"): Heatmap switch on the map; while on, the map is darkened and shows
#          only a red glow (deep red to white) at every spot you went, inside each area (fitted areas exactly, drawn
#          areas over their outline, marker areas as a glow dot) and on the area maps; finer spots (8 game units, 4 px)
#          with the time between two points spread along the line between them; heat.json made again from the days kept
#   2.38.1 Land Kings: the NM card names the item to trade to its ??? (Savory Shank for King Behemoth...), each item
#          paired with the NM it calls (user, 2026-12-08)
#   2.38.2 World map: the Live and Travels pages show at once ("Connecting to the World monitor..." until the first
#          answer) and the live data is asked for beside the map's own data, so the panel no longer opens on Map and
#          jumps to Live a few seconds later (atlas 1.29.1)
#   2.38.3 Drops (user, 2026-12-08: "combine item set for drop like World map"): an item or "one of" set the NM's list
#          has more than once is one block in the NMs tab and on the World map's NM card, with each roll's chance
#          ("100% + 10%" for King Behemoth's Abjurations, "x2" tag, at least one in the hover box); groups holding a key
#          drop listed first in the NMs tab (atlas 1.29.2)
#   2.39.0 NM card: a Pop item line for the Land Kings and every force pop NM (user, 2026-12-08: "hover on the item will
#          show what it is and where to get it, click on it link to online"): the hover box adds Where to get it (monster
#          drops, battlefields, Sanraku's Zeni, recipes, shops, fishing, item boxes from the server's data), a click opens
#          its BG-Wiki page; force pops say "trade Glowstone to its ???"; a shared ??? item pops only its own NM
#   2.39.1 the page no longer stays on "Connecting..." for good after the monitor was slow (user, 2026-12-08: "It show
#          this screen for so long now"): /api/world is asked one request at a time and given up after 15 s
#          (monitor-state.js worldAsker); before, a request every 5 s piled up until all the browser's connections
#          waited on a stuck program; the pill then says "World monitor not answering"
#   2.39.2 Travels listed one session twice (user, 2026-12-08: "Why Travels show 2 duplicated session?"): a test monitor
#          kept its stand-in history in the kit's logs/atlas/ and wrote its own read places there, so the next start
#          read both logs again from the start (every point and NM event kept 8 to 11 times). Monitor(atlas_dir=) gives
#          tests their own folder; one process at a time writes the store (logs/atlas/owner.lock, the others read
#          it); a log read again from its start takes nothing older than the newest second already taken
#   2.40.0 World map NM card: the Pop item line too (user, 2026-12-08: "do the same on the World map NM card"): under
#          "Comes up", each item pointing shows its box (where to get it, used for) in English and Japanese, a click opens
#          its BG-Wiki page; /api/atlas/nm adds "pops" (Nms.pops_of, shared with the NMs tab) (atlas 1.30.0)
#   2.40.1 the monitor answers at once after a start again (user, 2026-12-08: "why it suddenly happens"): finding an
#          area's floor reads only the pixels it looks at (world_monitor_maps.MapPixels) instead of decoding whole map
#          pictures in Python (all 230 areas in 2 s, was about 100 s; the World map's first live answer about 45 s),
#          and the NMs tab's kept placements depend only on the NMs' order, areas and spawns, not on the cards' text
#   2.41.0 World map: an NM that is up shows red sonar rings on the ground at its spot (at its feet when it has no exact
#          spot) and a beating green dot in its name, in place of the "100%" chip, the HP bar and the red glow (user,
#          2026-12-08: "remove 100% and hp bar, use another method", chose option G of 7 drawn); its HP stays in the
#          tooltip (atlas 1.31.0)
#   2.41.1 the World map's heading no longer shows a version of its own (user, 2026-12-08: "no need to show monitor
#          version in atlas heading, as every change will now inside world monitor"): the atlas has no version or
#          deploy of its own; vanadiel-map.pages.dev stays as it was (atlas 1.30.0) and is no longer updated
#   2.42.0 World map Travels: "Replay everything" plays all your kept travels from the first to now (user, 2026-12-08:
#          "add replay everything"), each break between sessions cut to 5 s of replay (live.js playAxis / toPlay /
#          toTime); the replay's slider, time and speed run on that clock, for one session too; /api/atlas/trail?events=1
#          sends only the NM events of the time you played
#   2.43.0 one language switch (user, 2026-12-08: "integrate with World monitor one"): the top bar's EN | JP (two
#          buttons like the World map's, was one EN / JA toggle) also sets the World map; the atlas's own switch is
#          hidden in the tab and it follows the same storage key and the monitor's message. JP changes only game names
#          and terms (areas, regions, lands, expansions, items, item kinds, jobs, ecosystems, check messages): the
#          atlas's page words stay English, and where there is room both names show, the chosen one first
#          (the Japanese name, then "Western Altepa Desert": the info card, list headings, region and land)
#   2.43.1 the travel history stays quick at 3,000 hours (user, 2026-12-08: "do both"): the heatmap is kept compressed
#          (heat.json.gz) and the store's files are written once a minute and when the program ends or restarts, not at
#          every read (the logs are read again after a kill, so nothing is lost); each day also gets a thinned copy
#          (logs/atlas/thin/, a point every 30 s, the NM events near play time), which long trails and Replay
#          everything read: on 3,000 hours of moving, 2.5 s and ~100 MB in place of 6 s and ~600 MB, with twice the
#          points shown
#   2.43.2 World map: Dangruf Wadi's dots line up with the drawn area (user, 2026-12-08: "why the dots is shifting in
#          the world map?"; players and NMs stood west of it): its fit to the game moved 30 px east and 5 px up
#          (atlas/tools/map-fits.json), its two roads traced again and the catalogue rebuilt
#   2.44.0 World map Monsters page (user, 2026-12-08): the lists use the panel's full height like the Areas page, the
#          library's search and filters staying on top as it scrolls; while the page is open the map hides the key
#          places (HNMs, NMs, teleports), live NMs, camps, travel lines and connections, so the monster's areas stand
#          out; the picked monster shows on each of its areas as a badge with its picture (big NMs) or icon, its level
#          range there and its spawn count, badges of close areas moved apart (labels.js spreadBoxes)
#   2.44.1 World map: Colour strength goes down to Off (user, 2026-12-08: "option to totally remove coloured zone on
#          map"): no fill and no outline, the areas still light up when pointed at or picked and still take clicks; the
#          slider shows its value (Off, or a percentage)
#   2.44.2 World map: the monster picked on the Monsters page stops showing on the map when you switch to another
#          page (user, 2026-12-08: "auto stop showing monster selected in monsters tab when switch to other tab")
#   2.45.0 World map Areas page: a Group by choice above the list (user, 2026-12-08: "add grouping choice in Areas
#          tab"): Expansion, Land, Region or Type, the same choice as the Map page's Colour and group by (the map's
#          colours follow it)
#   2.46.0 World map monsters show their family's real picture as their icon (user, 2026-12-08: "use its real image
#          with size fitted into an icon", "the single monster icon to represent the whole type"): one picture per
#          family from BG Wiki's family pictures, cut out and fitted into a 72 px square (atlas/public/game/fam/,
#          tools/fetch_family_pics.py), in the library's rows, the map badges, the area card's monster list and NM
#          tooltips without a picture of their own; 173 of 184 families, the rest keep the drawn icon
#   2.46.1 the top bar credits the monitor like the Character Editor (user, 2026-12-08: "add credit on World monitor
#          like this, and the version is linked to github repo"): "v2.46.1 · by kenny-wong" beside the title, the version
#          a link to github.com/kenny-wong/xifo-world-monitor (still warning-coloured when the program and files differ)
#   2.46.2 World map: a monster's picture on its map badges (and the "On the map" bar) sits on a light parchment disc
#          (user, 2026-12-08: "the background is black and the monster icon is also black, it is not clear")
#   2.47.0 World map: the picked monster's badges are the bare monster (user, 2026-12-08: "too small to show the
#          monster", chose option 1 of the combined E + C samples): its cut-out picture at 80 px with a thin white
#          outline, the level range on a tag under its feet, the spawn count in a red bubble at its top right; the
#          size follows the "Monster picture size" slider (1.6 x)
#   2.48.0 World map Monster library: an Order switch, Level or Family (user, 2026-12-08: "add a group by its sub
#          type"): by family, one heading per family (its picture, name, how many monsters), the families by their
#          lowest level, each family's monsters by level; headings fold, with Expand all / Collapse all; kept as a setting
#   2.48.1 World map: the 10 monster families BG Wiki has no picture for get one from FFXIclopedia (user, 2026-12-08:
#          "for some missed real pic icon find it here", the Mikilulu page): frogs (Mikilulu), shadows, statues,
#          spheroids, the Hume / Elvaan / Tarutaru foes, Shinryu, Cloud of Darkness, Dynamis Lord; 183 of 184 families
#          now have a real picture (only "unclassified", a mix, keeps the drawn icon)
#   2.48.2 World map: the 56 "unclassified" monsters (a mixed family, mostly Adoulin's) show pictures of their own
#          (user, 2026-12-08: "use the unclassified monsters' own pictures"): BG Wiki's or FFXIclopedia's picture of
#          each, cut out like the family icons (fam.json "mob"); three stand in with a near picture (Shrouded Obdella:
#          Leech, Twitherym Infestation: Twitherym, Erupting Geyser: Steam Spout)
#   2.49.0 World map monsters (user, 2026-12-08): each map badge carries the monster's name before its level ("show
#          the name tab on the monster too"); in the library's Family order, clicking a family's name shows the whole
#          family on the map ("when I click on family it show all monster belong to it"): one badge per area with the
#          family's monsters there, their levels and spawns, compact until zoomed right in; the chevron folds the family;
#          zoomed out, every badge is a smaller picture with its count
#   2.49.1 World map area maps: the big map (opened from the card) shows the plain arrow, the closed hand only while
#          dragging (user, 2026-12-08: "it has big hand for scrolling, it is difficult to find the point to hover on");
#          every mark on an area map has an unseen target about twice its size
#   2.50.0 World map Where to hunt: clicking a hunting area shows its monsters on the world map like the library
#          (user, 2026-12-08: "click on where to hunt camp, should show like Mon lib, all the mons will be shown on that
#          area"): every monster worth hunting there at your level as a badge (picture, check colour, name, level,
#          spawns) in an oval round the area; the area opens as before; again to stop
#   2.50.1 World map Monster library: the Level / Family switch stays beside "Order" in both modes (user, 2026-12-08:
#          "should keep on same side and not moving after switch"); a Clear filters button on the Level row while any
#          filter is set ("add clear filter button")
#   2.50.2 Server tab: after Restart server (or Start) the line "The server is starting again..." stayed once the world
#          was ready (user, 2026-12-08: "not auto freshed after done"); it now says the world is ready, or that it
#          stopped while starting
#   2.50.3 World map Where to hunt: the ring of an area's monsters is smaller and sits in the middle of the map (user,
#          2026-12-08: "smaller circle, make it more compact and show on the middle of map"): round the middle of the
#          area, which the view now frames small in the middle of the free map; smaller badges, a tighter oval, touching
#          tags nudged one step
#   2.50.4 Area maps (World map and NMs tab): marks drawn outside the map's drawing (user, 2026-12-08: "Why some red
#          points are outside the map?"). A spot's floor came from the ink under it, and the parchment's burnt edges,
#          title ribbon and compass are ink on every floor (Bhaflau Remnants' floor 4 NMs sat on floor 3's ribbon). Ink
#          every floor draws there no longer counts, and the walls round a spot inside a room do; 498 of ~10,800 NM
#          and NPC marks changed floor (Salvage remnants, Aydeewa, Arrapago Reef, Crawlers' Nest, Whitegate...)
#   2.50.5 Top bar: a gap under the last banner shown (Restart monitor, update, add-on), so the World map no longer
#          starts right against it (user, 2026-12-08: "Leave some space on bottom of the warning box")
#   2.51.0 World map: a click on a monster's badge opens its own area's map on the floor where it spawns, its spawns
#          marked (user, 2026-12-08: "click on the monster will open the mini map where it is, not the region behind
#          it"); pointing at a badge shows that area's details. A monster clicked in the area card's list is pinned on
#          the area map: its floor, its spawns marked, and pointing at other monsters no longer changes the map, so the
#          big map can be opened on it ("When I click on a monster, fix it on mini map, no hover will change the map");
#          lists and marks show a hand instead of the help cursor's question mark ("seem no use")
#   2.51.1 A page that never starts loads again (user, 2026-12-08: after a restart the page stayed on "Connecting...").
#          app.js and its 15 modules load as one graph: one file that does not arrive and none of it runs, and only
#          app.js replaced the top bar's "Connecting...". boot.js (no imports) loads on its own: when app.js fails to
#          load or has not started in 15 s, the pill says so and the page loads again (4 tries in a row, then "press
#          F5"). Restart monitor reloads the page only once the fresh copy answers /api/world too, not just /api/program
#   2.51.2 World map: the big area map (a click on the card's map) opens full screen, the picture as big as the screen
#          allows (user, 2026-12-08: "Click on mini map go to full screen to fit on the screen"); closing it or Esc
#          leaves full screen; the World map tab's frame may go full screen (allow="fullscreen")
#   2.52.0 World map: a monster clicked in the area card's list stands, as its picture, on each of its spawn points on the
#          card's area map and the big map (user, 2026-12-08: "when clicked on monster, show its icon and spawn points on
#          the map", "the mini map on the right side", "also the map in full screen mode")
#   2.53.0 World map, big area map: every monster of the floor shown gets a label with its picture, name, levels there and
#          spawns (user, 2026-12-08: "When opened full screen, show all monster name and icons, level range, spawn on
#          the map"), on its middle spawn spot, the same size whatever the zoom, moved to the nearest free place with a
#          line back (labels.js spreadNear); a "Monster names" switch in the bar hides them (kept in the settings)
#   2.54.0 World map, big area map: a numbered monster list beside the map instead of a name on the map for every monster
#          (user, 2026-12-08: "It is so difficult to see each monster spawn points with the name. Try to enhance it
#          with better layout and method"). Each monster of the floor is a row (number, picture, name, levels, spawns)
#          and its spawn points are pins with that number in the row's colour; pins that share a spot (up to ten did,
#          one on top of the other) stand in a small block in number order. Pointing at a row or a pin shows that
#          monster alone with its spawn areas; a click keeps it, with its name on the map; "Show all" lets go
#   2.55.0 World map, area maps: the legend has a chip of its own for each kind of teleport (Home points, Survival
#          guides, Teleport crags, Cavernous Maws, Waypoints), each in the colour of its marks and switched on its own,
#          instead of one "Teleports" chip in the home point colour; survival guides are pink, not a green close to the
#          exits' (user, 2026-12-09: "Why on the mini map survival guide missing the legend? ... use another color"). The
#          Areas list marks your area while the map server runs (user, 2026-12-09: "Showing where am I in the Areas tab
#          also (if map server is connected)"): a green row with "You are here", a green dot on its group's heading
#          (folded too) and a "You are here: <area>" link above the list that unfolds the group and scrolls to the row.
#          A group heading's name lights its areas on the map when pointed at (the others fade) and shows them all on a
#          click (user, 2026-12-09); its chevron folds it. The Map page's legend lights its groups the same way
#   2.56.0 World map: an area picked on the map (or anywhere else) is marked in the Areas list, and while the Areas page
#          shows, its group unfolds and the row is scrolled into view (user, 2026-12-09: "click on area will jump to
#          area in the list"); opening the Areas page later jumps to it then. No more underlines on the World map: links and
#          clickable names brighten or get a light background when pointed at (user: "it is quite ugly")
#   2.57.0 World map, Areas list: inside a group the areas go by type (City, Field, Dungeon, Battlefield, Instanced area,
#          Ship or airship, Other), then by name, and fields show their type again (user, 2026-12-09: "Add back the type
#          field", "inside group sort by type: City, Field, Dungeon .... other"; groups.js byKindThenName)
#   2.58.0 Server tab: the Map card says which version of the map server runs (user, 2026-12-10), read from the commit
#          stamped in the program itself and not from the files: the release ("v0.4.19"), and a server with a version line
#          of its own on top of it (OWN_VERSION.txt) gets both ("v0.4.19 by ... + v0.1.0 by ..."). When the files moved on
#          since the build, their version follows (world_monitor_version.py)
#   2.58.1 an NM's card: your drop chances follow "Notorious monster drops" in RULES on a server that has that setting;
#          they always took "Monster item drops" (user, 2026-12-10). The card names the setting it used. With a rate below
#          x1 an "always" drop shows its lower chance, as the server rolls it
#   2.59.0 Server tab: what is in the version that runs, in two lists side by side (user, 2026-12-10): the release's patch
#          notes (the kit's PATCH-NOTES.md), and the changes of the server's own version line when it has one, from the
#          git history of the server and the kit, its earlier versions folded (/api/server/patch)
#   2.60.0 Levels charts (World tab, an area's "Levels here"): each bar shows how many bots it counts above it (user,
#          2026-12-12: "also show the bots actual count on each level range")
#   2.60.1 World map, travel lines: no long line across an area when you leave it (user, 2026-12-12). The trail add-on
#          wrote a point mid zone change, tagged with the old area at the next area's spot; it now skips players with
#          status DISAPPEAR, and the page drops such points from logs written before (dropZoningPoints).
#   2.60.2 NMs tab and World map: Beadeaux showed a "Dummy Map" with every NM on it (user, 2026-12-12). The client ships
#          two unfinished placeholder maps (Beadeaux map 16, area 171 map 0), one dark patch that won every floor
#          match; the map table leaves them out (maps.DUMMY_FILES) and the atlas's placements are made again
#   2.60.3 Floors of NM spawns and players (user, 2026-12-12: DeVyu Headhunter on the wrong Beadeaux map). Maps.scores
#          no longer counts a picture's grid lines as drawn (grid_lines: a floor covers the grid with its rooms, so
#          another floor's bare grid looked drawn), and a spot inside a patch only one floor drew goes to the floor
#          whose picture changes sharply at the patch's edge (Maps._patch_owner): a room filled near the parchment's
#          usual colour had lost to a bare floor's darker stain; only for a close call (PATCH_CLOSE). Checked on the
#          atlas's NMs and NPCs of every area with several floors: about 90 places moved, nearly all onto the floor
#          that draws them
#   2.60.4 NMs tab: DeVyu Headhunter still on Beadeaux's second map after 2.60.3 (user, 2026-12-13). The tab's kept
#          placements (places.json) were made by the old floor rules and their key did not change with them; the key now
#          holds the text of world_monitor_maps.py, so any change to the floor rules works them out again
#   2.60.5 World map: Beadeaux fitted to game coordinates by hand (user, 2026-12-13: travel line not on its drawing).
#          The fit tool had put its in-game map 60 px west and 100 px south of the drawn mazes, so it was rejected and
#          the trail was only stretched over the outline's box; refit by the edges of the two mazes (atlas
#          tools/map-fits.json "manual"), so the trail, your dot, knockouts and its NMs sit on the mazes. (The data went
#          in with commit 1c27029, wrongly titled 2.60.2.)
#   2.61.0 World map, Travels: "NMs you beat" (user, 2026-12-13: "the journey of how I beat each NM in the travel line"):
#          a trophy where you beat each NM (world map and area maps) and a list in the Travels page (area, when, time
#          taken, yalms walked, knockouts on the way, drops with icons); picking one lights its journey in gold over the
#          faded trail and flies to it, opening its area on the kill's floor; Replay plays that journey alone. A
#          journey runs from your kill before, the session's start or entering the NM's area, whichever is latest
#          (atlas live.js nmJourneys). /api/atlas/trail?events=1 names each drop's item (Monitor.atlas_trail)
#   2.62.0 World map, NMs you beat (user, 2026-12-13): one trophy per NM, at its last kill (beatGroups), with a badge
#          beside it: HNM (red, a big NM that is not a lesser one, as the map's own tags) or NM, its name, level and how
#          many kills; badges that would overlap give way (the picked NM, HNMs, the newest first) and hide when zoomed
#          far out. Pointing at a trophy shows at once every kill of it in the period, newest first, with time taken,
#          yalms and what it dropped (the same item counted once); the same on the area maps. A click shows the way to
#          the last kill
#   2.63.0 NMs tab (user, 2026-12-13): an inner part of a dungeon is listed right after it, not by name ("the Qulun
#          Dome map should go after Beadeaux"): Beadeaux, Qulun Dome, then Pashhow Marshlands; also Monastic Cavern after Davoi,
#          Altar Room after Castle Oztroja, battlefields after their dungeon (nms.inner_areas from the atlas's zone lines
#          and area kinds; nms.js areaOrder). Za'Dha Adamantking shows in Qulun Dome ("why Za'Dha Adamantking is
#          hidden"): make_nm_data.py looked only for a script named after the monster's template, not the one its spawn
#          names (ZaDha_Adamantking_QD runs ZaDha_Adamantking.lua), so it counted as unused. It and the other two
#          beastman kings (Overlord Bakgodek, Tzee Xicu the Manifest) say how they take their placeholder's place
#   2.63.1 World map: Beadeaux's outline fits its two drawn mazes (user, 2026-12-13). The trace had grown its seed over
#          the empty ground round them down to Campaign Fort; atlas tools/shape-fixes.json holds outlines drawn by hand,
#          which make_zones.py now puts in place of its trace
#   2.63.2 World map: travel lines easier to see (user, 2026-12-13: "show the blue line more clear"): each line has a
#          dark casing under it (all casings first, then the colours), a little wider and fully opaque, on the world map
#          and the area maps (whose line is the same cyan now); a picked journey's gold line has a brown casing
#   2.63.3 World map, NMs you beat (user, 2026-12-13): an area shown only as a marker (Gusgen Mines) put all its NMs'
#          trophies on one spot, so only the top one showed: now one trophy for them all, its badge a list of every NM
#          (HNM / NM, name, level, kills) and its hover box each NM's kills with their drops. No badge is hidden any more
#          ("why one trophy missing the name badge?"): each goes beside its trophy on the right, else the left, else a
#          row or a few up or down, never over another trophy
#   2.63.4 World map, NMs you beat (user, 2026-12-13: "the hover too long for multiple NM badge"): in a marker area's
#          list badge each NM's name has its own hover box (its kills and drops) and click (the way to its last kill);
#          the trophy itself shows one short line per NM (kills, last kill)
#   2.64.0 World map: in a ring of cards round an area's marker the stronger big NM takes the first (top) slot (user,
#          2026-12-13: "show the stronger one NM here"): Za'Dha Adamantking at Qulun Dome, with Diamond Quadav (the
#          placeholder it replaces) in the next slot; the same for Overlord Bakgodek and Tzee Xicu the Manifest
#          (atlas mobs.js ringSlots; library.js lays the ring out in slot order)
#   2.65.0 An area's map buttons carry the number the game's map shows (user, 2026-12-13: "Nest has no map 4", "match
#          the map 1 to map 3 to actual map label on the map"). In seven areas the client's map 14 is a small piece of
#          another floor that the HD pack draws as that whole floor (Crawlers' Nest 14 = Map #3); it is folded into
#          that floor (maps.SAME_FLOOR). Pso'Xja, Arrapago Reef and Delkfutt's Tower are numbered as their pictures
#          say (maps.MAP_LABELS; Pso'Xja's five Map #16 maps are 16a-16e) and listed by number. NMs tab, World tab
#          and World map. Also NMs: how a force-pop NM comes out (user: "Missed how to force pop it", Dreadbug):
#          key items were never found (the server writes xi.keyItem), Abyssea's ??? and item numbers in a trade
#          were not read, and NMs called by examining something on a quest got their own words (tools/nm_how.json)
#   2.65.1 NMs tab and World map list only monsters the server marks notorious (user, 2026-12-13: "Puroboros in
#          Nest is not a NM"): Puroboros, Anemone, Foul Meat, Goblin Gruel and the two Ghelsba Orcs, plain monsters
#          with a long respawn, are gone
#   2.65.2 An NM killed by a bot in your party counts as yours (user, 2026-12-13: "I just killed Demonic Tiphia
#          why it is not showing killed": the last blow was Chungy's, a bot in your party): the server add-on's
#          nm_events.lua says mine for a bot, or its squad member or pet, in a party or alliance with you, and for
#          its drops; your own deaths still count only you
#   2.66.0 Restart add-on (user, 2026-12-13: "Add restart add-on on monitor"): the banner that says the map server
#          still runs the old server add-on has a button that installs the add-on again and restarts the map
#          server (through the launcher when it holds it); with players in the game it asks first (Restart anyway /
#          Cancel), then follows the restart and says what came of it (POST /api/addon/restart)
#   2.66.1 an NM card's notes each once (user, 2026-12-13: "Why the notes of this NM is so duplicated"): an NM with two
#          spawn points in one shared slot (Black Triple Stars) listed the slot once per id, so every slot note twice
#   2.67.0 the game clock (user, 2026-12-13: "add the game clock"): a Vana'diel clock beside the NMs tab's live line;
#          an NM that comes out only in certain game hours (Black Triple Stars 18:00-06:00) says "Out of its hours:
#          from 18:00 Vana'diel, in 26 min" instead of "Can pop now", and "Can pop now, until 06:00 (24 min)" inside
#          them, on the World map too; its card says when its placeholders leave before its own hours end (one sent
#          away is not killed, so it opens no roll). make_nm_data writes each NM's hours and its placeholders'
#   2.67.1 NMs the map server never makes (user, 2026-12-14: Lanky Lenglen said "Timed" and "placed by a script"):
#          a spawn with no spot, area or route in the zone data only keeps its id free, so make_nm_data lists an NM
#          whose every spawn is like that as Never spawns, saying why, and drops such spawns from the others
#          (52: Lanky Lenglen, Goblin Picaroon in North Gustaberg [S] / West Sarutabaruta [S], Hadal Satiator, 39
#          battlefield copies...); not in instanced areas, which take their monsters from the database; a pop item's
#          NMs are listed in a fixed order
#   2.67.2 HD maps as clear as the game's (user, 2026-12-14: "why the big map is so clear but mini map is so blur";
#          Garlaige Citadel map 2): a map picture has a 4-byte kind after its header (10 for a palette picture, as
#          "3TXD" for DXT), and the palette was read from it on, so every colour came from the entry before its own.
#          Remapster's palettes are not in colour order, so its maps were grainy with walls in the parchment's colour;
#          the game's own maps only moved 4 px. Item icons (flag 0x91) have no kind and stay as they were. Pictures
#          made by the old reading are made again (new cache names, new picture addresses with a pack)
#   2.68.0 Replay and travel lines (user, 2026-12-14): the replay bar's timeline shows the time standing still in blue
#          (a minute or more within 4 units; played part solid) with a legend and a tick where each day starts; "Jump
#          to day" picks a day of the replay; left / right skip 10 s of watching at the speed (Shift: a minute), [ ]
#          and the - / + buttons step through 15 speeds from 1x to 3600x, Space plays. A date badge where each day
#          starts on the travel line (world map and area maps). Each finished session has Forget (POST
#          /api/atlas/forget, Store.forget: its points, knockouts, sessions and the heatmap time and visits they
#          added go; NM events stay). The heatmap is by time only (the Visits choice is gone)
#   2.68.1 Travel history taken in twice (user, 2026-12-14: 9 Dec missing from the sessions, a forgotten 8 Dec still in
#          the replay): the store lost its read position and read both logs again from their start, so every point,
#          knockout, out, NM event and session from 8 Dec on was kept twice (the list's 40 rows ended before 9 Dec,
#          play and heatmap doubled, the forgotten session back). A store with no read position now goes on from the
#          newest second it holds; a point, knockout, out or session already kept is not taken again; Forget keeps
#          its range so a log read again cannot bring it back; a file being replaced by another process is read again
#          instead of taken for missing. Once (index v2): copies dropped, sessions, day play and heatmap counted again
#          from the days. "Show older sessions" lists every session kept
#   2.69.0 Replay timeline dates (user, 2026-12-14): under each day's tick (and at the start) the day and the time its
#          play starts ("12 Dec 06:12"), a label that would touch the one before hidden; "Jump to day" shows the year.
#          The legend's swatches are the played colours, and "Not played yet" names the grey (and pale blue) ahead
#   2.70.0 My stats tab (user, 2026-12-14: "a page to show my personal stats"): monsters defeated (by monster with level
#          and area, and the latest ones), NMs beaten, knockouts (when, where, by what), time online and on the move,
#          areas visited with time and first visit, levels reached, the limit break quests with when they were done, and
#          the missions and quests finished. GET /api/me?char=; world_monitor_stats.py. The add-on's new kill_log.lua
#          logs each monster your party defeats (log/kill_log.jsonl, counted into the kit's logs/stats/kills.json); the
#          monitor keeps the time each quest, mission and area first shows done (logs/stats/progress.json, once a minute)
#   2.70.1 NM cards (user, 2026-12-14): notes give retail's values only (the era note's server-setting remark gone,
#          first spawn after a fresh start not scaled by Timed NM wait, an era window one note); a lottery spot's
#          respawn waits are their own Respawn line and the notes no longer repeat them
#   2.71.0 My stats: missions and quests grouped (user, 2026-12-14: "Can the quests and mission have grouping? Show all
#          missions within my expansion and with tick when it is done"): every mission of your nation's story (by rank,
#          numbered 1-1...) and of each expansion on your server (Promathia by chapter, the rest numbered), and every
#          quest of each quest log (a log opens when any of it is done), each with a tick when done and the current
#          one marked; the expansions that are off are named
#   2.72.0 My stats (user, 2026-12-14: "May be seperate tab for quests and missions on my stats page. also add Jap
#          version"): Overview | Missions | Quests pages, each with a find box; quest, mission and chapter names in
#          English and Japanese from the game client's own logs (ROM/176 d_msg tables), the chosen language first
#   2.72.1 NMs (user, 2026-12-14: "normally it is spawned by killing another nearby NM, pls also write it down"): Lumber
#          Jack (Batallia Downs) is Linked, spawned by Weeping Willow, no longer Scripted; its How says it appears where
#          Weeping Willow fell and when Weeping Willow comes back, and Weeping Willow's card names it. The NM data
#          maker now follows a monster that spawns the mob a few ids from its own (SpawnMob(mob:getID() + 6))
#   2.73.0 Quest guide (user, 2026-12-14: "When I click on the mission/quests, it directly show me how to do the
#          quest/mission with detail text (jp and english) and images. And if the key item and item I need. Show it as
#          checklist that I own or not, and show how to get it."): a mission, quest or limit break clicked on My stats
#          opens a panel: the game's own log text (EN / JP), a checklist of the items and key items it needs (yours or
#          not, in which bag, and how to get each: where the script hands it out with its position, the key items an
#          item is made of, monster drops, shops, recipes, the auction house now), where to go, the reward, and the
#          BG Wiki and FF11用語辞典 walkthroughs side by side (fetched when opened, kept in logs/stats/wiki, pictures
#          served through the monitor). world_monitor_guide.py; GET /api/guide, /api/guide/wiki, /api/guide/img
#   2.74.0 NMs (user, 2026-12-14: "check other Scripted NMs that are spawned by another NM"): 21 more NMs are Linked to
#          the monster that spawns them, each with words on how: after a kill (Olla Media / Grande, Macroplasm /
#          Microplasm, Chariotbuster Byakzak, Cemetery Cherry after its eight saplings), grown from a monster left
#          alone (Defoliate Leshy), or called in a fight (Slave Globes, Bomb Queen's children, Vrtra's wyrms, the
#          Jailers' helpers, Mariselle's Pupils, Shen's Filtrates, Gurfurlur's guards); the parents' cards name what
#          their death brings. The NM data maker follows pets and runs of ids named by number (ID.mob.KEY + N,
#          for i = A, B, a local set to mob:getID()), and nm_how.json can name the spawner by hand ("by")
#   2.75.0 Quest guide panel (user, 2026-12-14: "show 2/3 of page and let me adjust the width of page. Allow me to
#          adjust the font size of the page. Give a google link to search with the quest, missions"): two thirds of the
#          window, its left edge dragged for its width (arrow keys too, double-click back to two thirds); A- / 100% / A+
#          for its text size (70-170%); both kept per browser; Google searches by the English and the Japanese name
#   2.75.1 A page older than the running monitor reloads by itself (user, 2026-12-14: "if u can, refresh the
#          existing page in browser"): once the monitor runs a newer version (restarted from another page, the launcher
#          or a tool), every open page reloads instead of showing "Reload page"; once per version a tab (sessionStorage)
#   2.76.0 My stats Overview fits the window (user, 2026-12-15: "Make it one page and no need scroll down to view"):
#          smaller tiles, the panels in a grid of the window's height (6 columns from 2300 px, 4 from 1600, else 3),
#          each table scrolling inside its panel; Missions and Quests scroll inside their panel
#   2.77.0 Quest / mission guide in one language (user, 2026-12-15: "By default only show the lang is chosen, not side
#          by side. But user can add Lang on that page to see it side by side"): the log text and the walkthrough in
#          the top bar's language only (the other wiki is not read); a "+ Japanese" / "+ English" button in the panel puts the other
#          beside it (kept per browser); the open guide follows the EN | JP switch
#   2.79.0 NMs: each drop's "Trade to ..." line says what the trade is for (user, 2026-12-20: "add the short summary
#          in the World monitor NM item drop used for"): the quest, the other items traded with it and what you get
#          (items, gil, key items), read from the NPC's script and the event it starts; quest names from the game
#          client (English / Japanese), item names in the chosen language. Quest, mission lines get the same summary
#   2.80.0 NMs: the items in a trade's summary are links (user, 2026-12-20: "[Brown Belt] should be highlighted and link
#          to item equip data"): what you get in the accent colour, what goes with it in white, each with its icon;
#          pointing at one shows its hover box (kind, level, slot, jobs, the client's text), clicking opens its
#          BG-Wiki page. nm_data.json keeps those items too (73 more rows)
#   2.80.1 NMs follow the right monster again in six Adoulin areas (Cirdas Caverns, Moh / Dho / Sih / Woh Gates, Rala
#          Waterways): nm_data.json is rebuilt from the server's zone data after an upstream merge renumbered their
#          monsters by 1 or 2 (246 ids pointed at a neighbour or at nothing). A test now checks every NM's ids against
#          the server's (tests/test_world_monitor_nm_ids.py, tools/nm_data_check.py). An NM a quest's NPC calls is
#          a Quest NM that names the quest, where and what it needs (the Altar Room's Yagudo NMs, A Moral Manifest's
#          Stone Lid; 138 calls in quest and mission files). Drops that share a name with a second item (Attuner,
#          Bastore Sardine...) keep the item the drop gives; gil traded with an item is not listed as an item
#   2.80.2 Update now tries a new version before it puts it in place: it starts it once from a temporary folder with
#          the same Python this monitor runs on (the launcher's own Python in the kit) and installs it only when that
#          works, else it says why and you keep your version (2.73.0-2.76.0 needed html.parser, which launchers before
#          XI: Forever Offline v0.4.29 do not carry, and stopped starting after the update). world_monitor.py
#          --self-check imports every module and ends. A test checks every import is one the launcher carries and
#          runs the self-check on the oldest Python 3.10-3.12 here
#   2.80.3 The NM card's "Retail" row and the NM table's "Retail" column are now "Era default": they show the zone
#          data's own values for the era the server plays, before your RULES, which are not always retail today
#          (Leaping Lizzy's 1 h lottery cooldown is the one from before the November 2013 update, which removed it)
#   2.81.0 Update now downloads the zip attached to each release instead of GitHub's source zip (user, 2026-12-21)
#   2.82.0 World map: an Items page. Items sorted by what they are for (weapons, armour, crafting, pops, seals...),
#          then by kind; pick one and the map shows the monsters that drop it, the best chance in each area and the
#          best places first (with Treasure Hunter); an area's card lists what drops there (user, 2026-12-21)
#   2.83.0 Logged out, the maps show where you were last seen (user, 2026-12-21: "If I am logged out, show me the last
#          on location"): the NMs tab (area cards, the area map, the world map, the You button), the Bots tab's area
#          map and the World map, as a still, hollow mark with "last seen ... ago". From the travel history
#          (Store.last_seen, kept after the "out"; older histories read from their newest day)
#   2.83.1 World map: Find me makes your spot stand out: yellow rings close in on it, a ring pulses round it and your dot
#          bounces for a few seconds, on the world map and the area map (user, 2026-12-21: "very subtle")
#   2.83.2 Quest guide: an English walkthrough showed each BG Wiki map twice, a small one and a big one (user,
#          2026-12-22, Infiltrate Davoi). The big one is the wiki's hidden hover copy; what a wiki hides is now left
#          out, and wiki pages kept by the old cleaner are fetched again
#   2.83.3 Quest guide: a BG Wiki hover box now shows its full-size map in place of the small one (user, 2026-12-22:
#          "keep the large one"); wiki pages kept before are fetched again
#   2.84.0 NMs: your kills and deaths in an NM's history show your job, support job and levels then ("WAR75/NIN37"), on
#          the NMs tab's card and the World map's; the server add-on logs them from now on, and older ones get the
#          main job and level from the travel history (user, 2026-12-22: "For each NM, your deaths and kills should
#          also log the job/subjob and my lv at that time")
#   2.85.0 NMs: click a column heading to sort "NMs here", Up now and the NMs found by name; click it again for the
#          other way round and a third time for the usual order. Your choice is kept (user, 2026-12-22: "Add sorting
#          function on the NM tab")
#   2.85.1 NMs: "NMs here" keeps one line for each NM; a long rule under Era default or Yours is cut with "..." and
#          shows in full when you point at it (user, 2026-12-23: "not wrap and single line for each NMs")
#   2.86.0 NMs: drag the bar above Up now / NM log to make that list taller or shorter (the area map takes the
#          rest); double-click it for the usual size. Kept for next time (user, 2026-12-23, from a player on a
#          laptop: "the bottom list has a short height")
#   2.87.0 My stats > Missions: the other two nations' missions are listed after your own, closed until you click one,
#          with their guides. They count in your totals once you have done any of them (user, 2026-12-23: "Even I am
#          San, can I also check other Nation missions?")
#   2.88.0 Quest guide: places show as map squares ("H-8") in place of the game's own coordinates, and each opens the
#          World map on that area with the spot marked (user, 2026-12-23: "it is not readable for user")
#   2.89.0 Quest guide: a map square pops up the area's map over the guide, with the spot marked, in place of switching
#          to the World map; a button in the popup still goes there (user, 2026-12-23: "pop up the map on same page")
#   2.90.0 Quest guide: the map popup zooms (wheel, pinch, double-click, the - and + buttons) and drags; the spot's ring
#          and name keep their size (user, 2026-12-23: "able to zoom in out")
#   2.91.0 World map > Players: turn sharing on and see the other people who play XI: Forever Offline and share too, on
#          the map and in a list, with who is online now by area, job and level. Off until you turn it on: nothing is
#          sent or received (user, 2026-12-23: "see who is playing online"). The add-on tells your support job
#          and whether you rest, craft or fish. The shared service's own code is in online-service/
#   2.92.0 Live Players: the people who play and share have a tab of their own, before Bots, with a dimmed map on which
#          they stand out, their names, what they are doing and the list beside it (user, 2026-12-23: "put this new
#          feature on separate tab"); the World map is as it was before 2.91.0. After the update a popup shows what it
#          looks like, with made-up players, and how to turn it on
#   2.93.0 The page opens on the tab you had open last, not always on Bots; a link to a tab still opens that tab. The popup
#          about Live Players does not come up again once you turned sharing on or off, in any browser on this PC (user,
#          2026-12-23: "remember their last choice and not asking again")
#   2.93.1 Only one monitor runs on a port. While the monitor restarted, the launcher could start a second one and Windows
#          let both have the port: your status went to the Live Players service twice as often. The one that comes
#          second now ends by itself (user, 2026-12-23: "only one copy can run")
#   2.94.0 Live Players: who logged out stays for a day, greyed, at the last place on the map and in a list of their own,
#          "Offline now", with when they were last active; that goes for you too. Turning sharing off still takes you off
#          at once. The top bar shows whether you share, and turns it on or off. Check for updates, under the version,
#          asks GitHub right away; by itself the monitor asks once a day (user, 2026-12-23)
#   2.94.1 The monitor asks GitHub for a newer version once an hour while its page is open, not once a day, so an update
#          shows sooner (user, 2026-12-23)
#   2.95.0 Live Players: the bots of your own world show from the start, in colour, small and see-through, and grow as you
#          zoom in; a bot no longer hides a player's name. Untick "Bots in my world" to hide them (user, 2026-12-23)
#   2.95.1 Live Players: the list shows as soon as it is there after a start of the monitor; the page looked again only
#          after 5 seconds and said "Connecting..." until then (user, 2026-12-23)
#   2.96.0 My stats: a Maps page shows which magical maps you hold, by region, and where to get the others: which town's
#          map shop sells each and for how much, the quest, the treasure chest or coffer, or the trader. Read from your
#          server's own scripts, so it fits the server and the expansions you play with (user, 2026-12-23: "show which
#          map I have and where can I buy them or get them? group those map with region")
#   2.96.1 Live Players: you are at the top of the "Online now" list, marked YOU; "Offline now" comes right under that
#          list and shows when nobody is in it too (user, 2026-12-23: "show me on the online list of top")
#   2.97.0 Live Players: a warp light shows who arrives and who goes. Your bots get a small one; players a tall one with
#          rings, sparks and a tag ("is online", "logged out", "left", "moved here"), blue arriving and orange leaving.
#          Walking or riding into the next area, or a boat or airship, shows none (user, 2026-12-23: "can the bots pop in
#          to map with some effects?", picked D, "also make same effect for Players but more obvious")
#   2.97.1 Live Players: your bots stand out from the map: full colour, with a dark edge and a thin pale rim (user,
#          2026-12-23: "Can the icon of bot popping up in Live players has clearer edge? not filled into the
#          background of map")
#   2.97.2 Live Players: a player arriving or leaving is shown by a magic circle on the ground, which the icon rises out
#          of or sinks into; your bots keep the small warp light (user, 2026-12-24: "use magic circle for players, keep
#          warp light for bots")
#   2.97.3 World map: a walk's travel line stays on one floor in areas with several maps, where it broke into pieces
#          spread over the floors, and travels kept before are put right once. Your position is recorded every server
#          tick (2.4 s) instead of every 5 to 7 s, so the line cuts fewer corners; the map server takes it up as soon as
#          the monitor starts (user, 2026-12-24: "The travel is not smooth and connected? why")
#   2.97.4 World map: in an area shown only as a dot (Palborough Mines) your mark, the NM trophy and the other marks stand
#          beside the dot instead of on it, so a click on the dot opens the area (user, 2026-12-24: "the NM icon hide the
#          small dot. I cannot view the map inside now")
#   2.98.0 World map: right-click a spot and choose Suggest route for the ways there from where you are, quickest first:
#          your Home Points, Survival Guides, crags, outposts and Runic Portals, Warp to the home point you set, ships,
#          airships, /teleport and on foot (user, 2026-12-24)
#   2.99.0 World map: your travel lines and replay go round walls, along the walkable ground of the server's navmeshes,
#          where a straight line between two recorded spots would cross one; old travels too. Between two spots the way
#          is a good guess, not a record (user, 2026-12-24: "draw the travel lines along walkable paths, around walls")
#   2.99.1 World map: dragging is smooth with many HNMs shown: their outlines are drawn into the pictures once instead of
#          in every frame, and the map is moved as one layer (user, 2026-12-24: "a little bit lag when drag around")
#   2.99.2 My stats, Missions: under 2-3 only the two missions of the route you picked, marked 1st and 2nd; before you
#          pick, both routes with the nation each visits first; the count needs one route (user, 2026-12-24: "Why the
#          mission in 2-3 has 4 under it is duplicated?")
#   2.99.3 World map and Live Players: a drag starts without a jerk: pressing the mouse no longer styles every mark again
#          for the closed-hand cursor (user, 2026-12-24: "still little bit lag when start dragging")
#   2.100.0 My stats: a Character page (every job's level, gil, rank, key items and what is in each bag) and a Teleports
#          page: every Home Point, Survival Guide, outpost, crag, Runic Portal, maw and waypoint by region, and which
#          ones you have unlocked. The World map marks them too (user, 2026-12-24)
#   2.100.1 My stats, Character: the bag list has every bag you have open, empty ones too, in the game's order and with how
#          full each is (user, 2026-12-24: "Missing some wardrobe that is shown in game")
#   2.100.2 World map: Suggest route no longer offers the launcher's /teleport or !warp, only the game's own ways
#          (user, 2026-12-24: "we use route mean we want to play like normal to get there")
#   2.101.0 Live Players: Online now also says the most who played at the same time, in the last 24 hours and ever
#          (user, 2026-12-24: "show max online count at the same time")
#   2.102.0 My stats, Character: point at an item in your bags to see it as the game shows it, what it is used for (NMs,
#          quests, missions, trades, crafts, guild points) and where you have it or wear it; click it to keep that open and
#          use its links (user, 2026-12-24: "hover on the item in bags should show the detail")
#   2.103.0 World map: Suggest route uses your Adoulin waypoints and warp runes, by the game's rules for which waypoint
#          reaches which; only while the map shows Seekers of Adoulin (user, 2026-12-24)
#   2.104.0 Live Players: an "Online only" box beside "Bots in my world" leaves out who is offline, on the map and in
#          the list; off until you tick it (user, 2026-12-24)
#   2.104.1 Live Players: who syncs more often than you no longer turns grey while your own next sync is still to
#          come, and the faded look is gone (user, 2026-12-24: "no need add faded function")
#   2.104.2 Live Players: the name of a player online shows over the icon of one who is offline, where before it was
#          hidden and only the offline name showed (user, 2026-12-24: "Online name should show on top")
#   2.104.3 Live Players: the name of everyone online always shows; names that would cover each other move above the
#          icon or a line away (user, 2026-12-24: "should always show online players name")
#   2.105.0 Live Players: who is online outside the part of the map you look at has a tag with their job icon and name
#          at its edge, pointing their way; click it to go there (user, 2026-12-24)
#   2.106.0 World map: a route is a bright yellow line with a dark edge, and the rest of the map fades while it is
#          shown; a calmer map background (Map page: Original, Soft or Night); NMs that are not up and older travel
#          lines step back; a hint on the map that a right click gives a route (user, 2026-12-24)
#   2.106.1 No new functions: some of the program's files were tidied, and a few notes in the quest guide and the item
#          boxes are shorter
#   2.106.2 World map: dungeons are easy to find and click: a cave badge (before: a small dot) that stays above the NM
#          cards, and a click on the name opens the area too; a route's start is a ring round the dungeon, not a dot on it
#          (user, 2026-12-24: "difficult to click onto, and it is not obvious")
#   2.106.3 No new functions: the World map's files were tidied; the NM hover box changes language at once
#   2.106.4 No new functions: the files of My stats, the quest guide and the travel history were tidied
#   2.106.5 No new functions: the files of the NMs tab and the region map were tidied
#   2.106.6 NMs: the notes on a lottery NM's card are short, and no longer repeat what the rows above them say
#          (user, 2026-12-24)
#   2.106.7 NMs: a timed NM's note no longer repeats its wait when the first spawn after a fresh start takes as long
#          (user, 2026-12-24)
#   2.106.8 NMs, World map: you are shown on the floor the game says you are on (the server add-on asks the area's
#          collision mesh), and NMs on theirs (nm_floors.json); both were guessed from the map pictures, which was
#          wrong for one NM spot in eight in areas with several maps (user, 2026-12-24)
#   2.106.9 World map: the monsters, NMs, NPCs, teleports and exits on an area's map are on the floor they stand on,
#          from the collision meshes (about 2,600 marks were on another floor's picture) (user, 2026-12-24)
#   2.106.10 World map: on an area's map you are drawn on top, bigger, with your name and the way you walk; a party on
#          the same spot covered you (user, 2026-12-24)
#   2.107.0 Quest guide: the maps in a walkthrough are big (their full-size files, side by side where there is room), each
#          shown once, and a click on a picture opens it in the map popup to zoom and move (user, 2026-12-24: "check all
#          mission and quests, show bigger map"). guide-pics.js, showPicture in map-pop.js
#   2.108.0 World map: an area's map opens in a box in the middle of the page, no longer full screen: a button for each map with
#          yours tagged, where you are in words (click: shows you), and a list of the NPCs, teleports, exits, monsters
#          and NMs, each part with its own switch (user, 2026-12-24)
#   2.108.1 Quest guide: a wide route picture in a walkthrough opens with a click too
#   2.109.0 World map: an area's map shows and lists its shops (with all they sell and the prices), guilds, services
#          (auction house, delivery, chocobos, conquest guards...) and townspeople, and writes the name of the area each
#          exit leads to beside the exit; a click on it goes there (user, 2026-12-24)
#   2.110.0 World map: in an area with several maps, each map shows where you walk, ride a lift, jump or gate over to another
#          one ("To Map 2"); a click opens that map where you come out (user, 2026-12-24)
#   2.111.0 World map: a suggested route's walks are measured along the area's walkable ground, round walls and
#          between floors, not in a straight line: a mine or a tower counts as far as it is (user, 2026-12-24)
#   2.111.1 World map: a route's area names follow the EN / JP switch at once, not only when the route is next
#         worked out (user, 2026-12-24)
#   2.111.2 World map: Suggest route shows its ways in under a second again, not after 7 to 13; the page stood
#         still that long (user, 2026-12-24)
#   2.112.0 World map: a trophy that stands for several NMs shows their number, and its list opens only when it is pointed
#          at; the switch is called "Trophies: NMs you beat" (user, 2026-12-24: "how to turn the long NMs list off?").
#          Phones: the title and an NM's card fit the width
#   2.112.1 World map and Live Players: after a quick drag the marks passing under the pointer no longer flash and open their
#          boxes while the map glides on (user, 2026-12-24: "When I drag the world and hover the mobs, the mob and menu is flashing")
#   2.112.2 World map: monster pictures no longer jump and names no longer blink when the map is moved; they are laid out
#          again only when you zoom or switch something on or off (user, 2026-12-24: "still have flashing issue")
#   2.112.3 NM cards: the wiki links and the photo use the wikis' own names ("No'Mho Crimsonarmor", not "NoMho"), for every NM;
#          a wiki with no page for an NM gets its search (user, 2026-12-24: "the link ... sends you to non existing pages")
#   2.112.4 Commands tab checked against the server again: GM levels are the ones the game checks (the Phoenix module
#          raises many), wrong or old notes put right, commands with a menu of their own are described by it
#          (user, 2026-12-24: "recheck all command is still correct and exist")
#   2.112.5 World map and Live Players: in a big window the map, its monsters and the menu no longer go blank for a moment
#          when a drag starts or stops, and dragging is smoother (user, 2026-12-24: "still flashing at certain scale")
#   2.113.0 NMs tab: with no photo of an NM its card shows its monster family's picture, and an NM neither wiki knows
#          gets a Google search link (user, 2026-12-25)
#   2.114.0 World map: an area's big map writes each NM's name beside its mark (where there is room; more as you zoom
#          in), and NM marks lie above quest marks, which stand beside them (user, 2026-12-25: "Why Vaa Huja shown on the
#          scanmap but not in the XIFO world map")
#   2.114.1 World map: the towns' Porter Moogles are listed on the area maps ("Stores your gear", with the Abyssea
#          expansion's people)
#   2.114.2 Live Players: the list is there at once after a restart or an update of the monitor (it could stay empty for
#          20 s), and sooner after you log in to the game (user, 2026-12-25: "can it be faster for start up?")
#   2.115.0 My stats: "How fast you level" draws each job's level against the hours you played on it, and under it how
#          long each level took and the average; click a job for the list of its levels. Level caps (a battlefield) no
#          longer show as levels reached (user, 2026-12-25: "better graph to show your progress like how fast you
#          level up by hours for each job")
#   2.116.0 My stats: a Timeline page draws every job's level by date from the day you made your character, with the
#          hours played each day under it. Levels from before the travel log come from the backups the launcher and the
#          character editor made, dashed (user, 2026-12-25: "whole timeline to show how each job is leveling from the
#          beginning")
#   2.117.0 My stats: the Timeline page has a second view, "Skills, crafts and more": a small graph for fishing and each
#          craft, each weapon, defence and magic skill (with its cap for your jobs), gil, rank, conquest points, fame,
#          monsters defeated and knockouts, with the gain of the last 7 days. The time before this version comes from
#          backups, dashed; from now on every change is kept (user, 2026-12-25: "add other skill like crafting,
#          fishing, and anything worth")
#   2.118.0 Top bar: "Other PCs" lets the other PCs on your home network open this page, with the address to open there.
#          It is off until you turn it on, and those PCs can look but not change anything (user, 2026-12-26: "How can I
#          open world monitor in other PC which is not playing the game?")
#   2.118.1 World map: on the heatmap the towns and dungeons are small marks whose size and colour go by the time spent there
#          (pointing at one tells it), no longer big glowing dots that all looked the same. On a phone the map tabs fit
#          the window, so the heatmap switch and what is under the Live Players map can be reached (user, 2026-12-26: "drag will scroll the map but
#          cannot scroll down")
#   2.119.0 After an update a popup introduces the big features you do not have yet, each with a moving example: Live
#          Players, Suggest route, Other PCs. It goes by the version you came from, so what you had already is left out,
#          and each is introduced once (user, 2026-12-26: "it will check user from which version to the latest")
#   2.119.1 The top bar's "Other PCs" is now "Other devices": it works for phones and tablets too, and says so. NMs tab: an
#          area without NMs shows its name (Northern San d'Oria), not "Area 231"
#   2.119.2 World map: you stand out more: a gold ring round you with a second one spreading from it, and your
#          name in gold, on the area maps too (user, 2026-12-26: "Me is not quite clear in the map")
#   2.120.0 Live Players: a graph of the players online by the hour, with everyone who has ever shared in grey, and Records:
#          the most time online, the longest visits, favourite areas and jobs (user, 2026-12-26)
#   2.120.1 Live Players: "Online now" shows everybody, without a scroll bar of its own, and "Offline now" comes under it.
#          When the online list fills the column, "Offline now" folds to its heading; click it to open it (user,
#          2026-12-26)
#   2.120.2 Live Players: the dates stay English when the top bar is on JP, like the words around them (user,
#          2026-12-26)
#   2.121.0 Live Players: the list can be grouped by what people are doing: order "Activity" puts a heading over those
#          fighting, resting, travelling, in town and so on, each with its number (user, 2026-12-26: "Add group of what
#          they are doing. e.g. fighting")
#   2.121.1 Live Players: the list is grouped by activity unless you choose another order, and the players are indented
#          under their heading (user, 2026-12-26: "give some indent, and group by actiivy by default")
#   2.121.2 My stats: the first mission or quest clicked after a start opens at once. What its guide reads from the
#          server's scripts (about 4 s) is now read in the background soon after start (user, 2026-12-26: "No caching
#          on loading the missions?")
#   2.122.0 My stats: a Magic page. Every spell by job with what you have and where to get the rest, and each job's own
#          collection: avatars and spirits, blue magic, Phantom Rolls, automaton parts (user, 2026-12-27: "add magic
#          and all spell learnt for each job in My stat tab ... also how to get them")
#   2.122.1 Magic page: each spell with the icon of its scroll; how to get one now shows as you point at it, or tap it
#          (user, 2026-12-27: "Add scroll icon for each magic", "Only show how to get it by hover")
#   2.122.2 Magic page: the spells you can learn at your level are gold rows tagged "Learn now", the ones your level is
#          too low for are faded, and the top says your level (user, 2026-12-27: "it is not clear that what spell I can
#          learn at my leve[l]")
#   2.123.0 Magic page: the spells each job should learn first are starred "Important", with why in their box, and can be
#          shown alone (user, 2026-12-27: "mark which spell is important to learn")
#   2.123.1 No new functions: some of the Magic page's code was tidied
#   2.124.0 NMs tab: a new layout with more room (user, 2026-12-31, from a player's ideas). The filters are behind a button,
#          the totals are small buttons that show only those NMs, a list of areas stands in the world map's place (List /
#          Map), and Up now, or the picked NM's card, is on the right. World map: right-click an area, or use the button
#          on its card, for its NMs
#   2.125.0 NMs tab: drag the bar between two panels to change their sizes; kept in the browser (user, 2026-12-31: "can each
#          pane size can be adjusted dynamically by user and it will be saved")
#   2.126.0 NMs tab: a wide list shows more of each NM: drops, how it spawns, family, job, HP and behaviour (user,
#          2026-12-31: "Should show more info on the NM lists when it has more space"); an empty column is left out
#   2.127.0 Teleports page: click a point (a home point, survival guide, outpost and so on) to see where it is: its area's
#          map opens with the spot ringed, and a button there shows it on the World map (user, 2027-01-01)
#   2.128.0 World map: an area's big map marks its teleporters too, and the doors, ladders and lifts that are no plain
#          zone line: Delkfutt's Tower, Ru'Avitau, Ru'Hmet, Riverne, Alzadaal and more, 215 of them (user, 2027-01-01);
#          atlas/public/game/warps.json, made by atlas/tools/extract_warps.py
#   2.129.0 World map, Suggest route: it takes teleporters, portals, ladders, lifts and doors too, and says which one, where
#          it is and where it lands you (user, 2027-01-01); real ways in place of the guess "enter from the area beside it"
#          (Middle Delkfutt's Tower, the Throne Room), ways over Ru'Aun's isles and through Riverne, and what one asks for
#          (the Delkfutt key, a Giant Scale); atlas/public/game/rides.json. Two more teleporters marked in Riverne
#   2.129.1 Ordelle's Caves: its maps had the wrong numbers (Map 1 showed Map 2, Map 2 showed Map 3, Map 4 showed Map 1;
#          user, 2027-01-01); they are now numbered as players know them, on the NMs tab and the World map
#   2.129.2 Carpenters' Landing, Grand Palace of Hu'Xzoi, Halvung, Fei'Yin and Quicksand Caves: their maps have the
#          numbers players use too, those of BG Wiki's maps; Carpenters' Landing no
#          longer lists its first map twice
#   2.130.0 World map: one frame around each region, such as Ronfaure or Zulkheim (user, 2027-01-01); a region's name lights
#          its frame. Switch on the Map page: Region frames
#   2.131.0 Character page: your fame as a rank from 1 to 9 in San d'Oria, Bastok, Windurst, Jeuno, Selbina and Rabao, and
#          Norg (Adoulin where it is open), with the points and how many more the next rank takes (user, 2027-01-01)
#   2.132.0 Live Players: each player's level is on their icon (Lv45), gold for you and grey for who is offline; untick
#          "Level badges" under the map to hide it (user, 2027-01-01)
#   2.132.1 World map, Items: the job filter has Geomancer and Rune Fencer too
#   2.132.2 Live Players: the level stands in a light box in front of the name, in one tag, no longer on a dark plate that
#          ran into the name (user, 2027-01-01: "the name and LV badge mixed together")
#   2.133.0 My stats, Quests: each quest log is grouped by the area its quests start in, such as Bastok Mines and Bastok
#          Markets, with how many you did there (user, 2027-01-01: "sub-group like which area to accept the quest"). An
#          area folds with a click, and the find box takes area names. Crystal War, Abyssea and Adoulin quests have their
#          Japanese names and log texts too. The lists no longer jump back to the top while you scroll
#   2.134.0 My stats has a Bags page: the ten Gobbiebag quests that make your bag bigger (30 to 80) and the three Moogle
#          quests that make the Mog Safe bigger (50 to 80). It shows how big each is now, which quests are done and which
#          one is next, the fame it needs beside yours, its items with the ones you have ticked, and what to do step by
#          step. The quest guide also lists the items of 110 more quests and missions, and has guides for the Gobbiebag
#          and Borghertz quests, which were empty.
#   2.135.0 Bots tab: a Watch view (user, 2027-01-01: "suggest any change on the Bots tab to make it more interesting to
#          watch", then "build all"). A camera goes to the liveliest place by itself and shows the bots on the area's map,
#          the monster they fight with its level and health, and what they say; round it the world map with what happens
#          where, every party and its monster, your favourite bots, the stories, the boards of the day, who grew while you
#          were away, and what the bots catch and make. The list as before is one click away. NMs tab: Your team, the bots
#          that were in your party and the NMs you beat together. The server add-on has a new file, bot_watch.lua
#   2.136.0 Bots tab, Watch view: right-click a party or a bot (user, 2027-01-01: "Right click the party can suggest route to
#          them and show on world map") for the ways there from where you are, or to see its spot on the World map. The
#          crafting list shows everyone who crafts now first, with how many are still to make; a bot with nothing made yet
#          was missing (user, 2027-01-02)
#   2.136.1 Bots tab: the crafting list looks like the fishing list (user, 2027-01-02: "the icon of each crafting replace job"):
#          the craft's picture, the bot's name and where it is on the left, then what goes in, what comes out and its skill
#   2.137.0 Bots tab: the parties stand under their areas with their leader's name (user, 2027-01-02: "Can it group by area?
#          Show the leader name there"); your own area first, then A to Z, and "Busiest" puts the hardest fights on top as
#          before. The crafts have the game's guild symbols, from BG Wiki, in a colour each
#   2.137.1 Bots tab: fishing and crafting fit side by side on a screen 1920 wide (they had a scroll bar and cut off "Now")
#   2.138.0 Every XI: Forever Offline server (v0.5.8 or later) now shows what only some did: what each bot plans (fishing,
#          crafting, quests, battlefields, the auction house), its catches and crafts, the town crowds and field parties, the
#          squad's party chat feed, and how long a beaten lottery NM still stays away. The server add-on reads it all by
#          itself; restart the game server once to load it
#   2.138.1 Bots tab: the list has a star in front of every name (user, 2027-01-02: "star any player I like in the player
#          list, no need click on that player first"), and the Watch / List switch stays on the same spot in both views.
#          On a phone and in windows up to about 1450 wide the fishing list ran over the crafting list; on a phone the Server
#          tab was wider than the screen. tests/test_world_monitor_clicks.py now looks at the page in a real browser
VERSION = "2.138.1"
WARM_GUIDE_S = 10           # (2.121.2) the quest guide is read this long after start, after the page's first requests
STARTED = time.time()       # when this copy of the program started (files changed after it are not running yet)

HERE = paths.HERE           # this program and its page (the kit is paths.KIT: config.json, logs, the checklist)
PAGE_DIR = paths.PAGE_DIR
DEFAULT_PORT = 8870
BOT_ID_BASE = 16000000      # bot characters have ids from here (bots.cpp)
ROSTER_CACHE_S = 10         # the database is read at most this often
DB_RETRY_S = 5              # after the database did not answer, it is not tried again for this long
COMMANDS_CACHE_S = 30       # the server's command files are read again at most this often
LIVE_STALE_S = 20           # the live file is "stale" when older than this (the server writes every 5 s)
TAKE_PORT_WAIT_S = 10       # (2.93.1) a start tries this long for a port the copy before it is still letting go of
HAND_OVER_WAIT_S = 20       # a restart waits this long for the new copy to answer before taking the port back

JOBS = ["", "WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN",
        "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"]
JOB_COLUMNS = ["war", "mnk", "whm", "blm", "rdm", "thf", "pld", "drk", "bst", "brd", "rng", "sam", "nin", "drg", "smn",
               "blu", "cor", "pup"]
RACES = {1: "Hume", 2: "Hume", 3: "Elvaan", 4: "Elvaan", 5: "Tarutaru", 6: "Tarutaru", 7: "Mithra", 8: "Galka"}
NATIONS = {0: "San d'Oria", 1: "Bastok", 2: "Windurst"}
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8",
                ".png": "image/png", ".ico": "image/x-icon"}


# ---------------------------------------------------------------- settings
def load_config(path=None):
    path = path or paths.kit_file("config.json")
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def server_paths(cfg):
    server = cfg.get("server_dir") or r"C:\ffxi-local\server"
    lua = os.path.join(server, "modules", "custom", "lua")
    return {
        "server": server,
        "live": os.path.join(server, "log", "world_status.json"),
        "story": os.path.join(lua, "bots_story.txt"),
        "retired": os.path.join(lua, "bots_retired.lua"),
        "config": os.path.join(lua, "bots_config.lua"),
        "map_log": os.path.join(server, "log", "map-server.log"),
        "feed": os.path.join(server, "log", "squad_chat_feed.log"),
    }


# ---------------------------------------------------------------- files (DOM-free logic, tested)
def area_name(raw):
    # (the database spells some names without their apostrophe: "Port_San_dOria")
    name = (raw or "").replace("_", " ").strip().replace("San dOria", "San d'Oria").replace("RuLude", "Ru'Lude")
    return name or "?"


def read_live(path, now=None):
    """The server's live status file, with its age. {'ok': False, 'reason': ...} when there is none."""
    now = time.time() if now is None else now
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"ok": False, "reason": "no live file yet: start the server and log in (bots only run while you play)"}
    except (OSError, ValueError) as e:
        return {"ok": False, "reason": "live file could not be read: %s" % e}
    age = max(0, int(now - (data.get("time") or 0)))
    data["ok"] = True
    data["age"] = age
    data["stale"] = age > LIVE_STALE_S
    return data


ONLINE_SHARE = 0.9          # bots_life.lua: at most this share of the roster is online at a time


def read_bot_config(path):
    """The launcher's bot settings (bots_config.lua, written at every launch): {"online": the most bots online at a
    time, or None when the file is not there or does not say}."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return {"online": None}
    m = re.search(r"\bonline\s*=\s*(\d+)", text)
    return {"online": int(m.group(1)) if m else None}


def parse_story(text):
    """bots_story.txt lines: time<TAB>name<TAB>text. Returns [(t, name, text)] oldest first."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^(\d+)\t([^\t]+)\t(.+)$", line)
        if m:
            out.append((int(m.group(1)), m.group(2), m.group(3)))
    return out


def read_story(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return parse_story(f.read())
    except OSError:
        return []


def parse_retired(text):
    return {int(x) for x in re.findall(r"\[(\d+)\]", text)}


def read_retired(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return parse_retired(f.read())
    except OSError:
        return set()


FEED_KINDS = ("ai", "line", "call", "you")
FEED_READ_MOST = 400_000        # the end of the feed file is enough for the page


def parse_feed(text):
    """squad_chat_feed.log lines: time<TAB>kind<TAB>channel<TAB>name<TAB>text -> [dict] oldest first. kind: ai (the chat
    helper's model wrote it), line (built-in), call (a pull or skillchain call), you. Broken lines are skipped."""
    out = []
    for line in text.splitlines():
        parts = line.split("\t", 4)
        if len(parts) < 5 or parts[1] not in FEED_KINDS:
            continue
        try:
            t, channel = int(parts[0]), int(parts[2])
        except ValueError:
            continue
        out.append({"t": t, "kind": parts[1], "channel": channel, "name": parts[3], "text": parts[4]})
    return out


def read_feed(path, most=FEED_READ_MOST):
    """The end of the feed file (and of the older one when the file was just started again)."""
    text = ""
    for p in (path + ".1", path):
        try:
            size = os.path.getsize(p)
            with open(p, "rb") as f:
                f.seek(max(0, size - most))
                chunk = f.read().decode("utf-8", "replace")
        except OSError:
            continue
        if size > most:
            chunk = chunk.split("\n", 1)[-1]
        text += chunk if chunk.endswith("\n") or not chunk else chunk + "\n"
    return parse_feed(text)


def feed_report(rows, now, limit=300, since_s=3600):
    """The newest `limit` lines (newest first) and how many of each kind came in the last `since_s` seconds."""
    counts = {k: 0 for k in FEED_KINDS}
    for r in rows:
        if r["t"] >= now - since_s:
            counts[r["kind"]] += 1
    return {"lines": list(reversed(rows[-limit:])), "counts": counts, "total": len(rows)}


# ---------------------------------------------------------------- putting it together (tested)
def merge(roster, live, retired=(), server_up=None):
    """One row per bot: the database row, with the live row on top when the bot is online.
    Without a live file (a server from before bots_status.lua, or not written yet) the database's logged-in
    sessions say who is online, without what they are doing. server_up=False (xi_map is not running): nobody is
    online, whatever an old live file or a session row left behind says."""
    if server_up is False:
        live = {"ok": False}
    live_by_id = {b.get("id"): b for b in (live.get("bots") or [])} if live.get("ok") else {}
    rows = []
    seen = set()
    for r in roster:
        row = dict(r)
        row["retired"] = r["id"] in retired
        lv = live_by_id.get(r["id"])
        row["online"] = lv is not None or (server_up is not False and not live.get("ok") and bool(r.get("session")))
        if lv:
            for k in ("lvl", "job", "sub", "slvl", "zone", "area", "x", "y", "z", "hpp", "mpp", "kind", "doing",
                      "fight", "gil", "ls", "leader", "rank", "mob", "work"):
                if lv.get(k) is not None:
                    row[k] = lv[k]
        rows.append(row)
        seen.add(r["id"])
    for bid, lv in live_by_id.items():      # online but not in the database read yet (made a moment ago)
        if bid not in seen:
            row = dict(lv)
            row["online"] = True
            row["retired"] = False
            rows.append(row)
    return rows


def summarize(rows, live, zone_names=None):
    """Totals and one line per area with something in it."""
    zone_names = zone_names or {}
    online = [r for r in rows if r.get("online")]
    kinds = {}
    for r in online:
        kinds[r.get("kind") or "online"] = kinds.get(r.get("kind") or "online", 0) + 1
    levels = [r.get("lvl") or 0 for r in rows if not r.get("retired")]
    totals = {
        "roster": sum(1 for r in rows if not r.get("retired")),
        "retired": sum(1 for r in rows if r.get("retired")),
        "online": len(online),
        "players": len(live.get("players") or []) if live.get("ok") else 0,
        "fighting": sum(1 for r in online if r.get("fight")),
        "kinds": kinds,
        "avg_lvl": round(sum(r.get("lvl") or 0 for r in online) / len(online), 1) if online else 0,
        "max_lvl": max(levels) if levels else 0,
    }

    zones = {}

    def zone(zid, area=None):
        z = zones.get(zid)
        if not z:
            z = zones[zid] = {"zone": zid, "area": area or zone_names.get(zid) or "Area %s" % zid, "bots": 0,
                              "hunting": 0, "town": 0, "other": 0, "lvl_sum": 0, "players": 0, "crowd": 0,
                              "field": []}
        return z

    for r in online:
        z = zone(r.get("zone"), r.get("area"))
        z["bots"] += 1
        z["lvl_sum"] += r.get("lvl") or 0
        kind = r.get("kind") or "online"
        if kind in ("hunt", "party hunt"):
            z["hunting"] += 1
        elif kind in ("town", "idle", "online"):
            z["town"] += 1
        else:
            z["other"] += 1
    if live.get("ok"):
        for p in live.get("players") or []:
            zone(p.get("zone"), p.get("area"))["players"] += 1
        for zid, c in (live.get("crowds") or {}).items():
            try:
                zid = int(zid)
            except ValueError:
                continue
            z = zone(zid)
            z["crowd"] = c.get("crowd") or 0
            z["field"] = c.get("field") or []
    out = []
    for z in zones.values():
        z["avg_lvl"] = round(z.pop("lvl_sum") / z["bots"], 1) if z["bots"] else 0
        out.append(z)
    out.sort(key=lambda z: (-(z["bots"] + z["players"] * 1000), z["area"]))

    brackets = [0] * 15                      # levels 1-5, 6-10, ... 71-75
    for r in rows:
        if not r.get("retired") and r.get("lvl"):
            brackets[min(14, (int(r["lvl"]) - 1) // 5)] += 1
    totals["levels"] = brackets
    return totals, out


# ---------------------------------------------------------------- the program itself
def files_state(folder=None):
    """What is on disk now: the VERSION written in world_monitor.py. The page offers a restart only when it differs
    from the running one (2.17.5: not when a program file is merely saved, which happens over and over while it is
    being edited). The page's files are read fresh on every request, so only the program needs a restart."""
    try:
        with open(os.path.join(folder or HERE, "world_monitor.py"), "r", encoding="utf-8") as f:
            found = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    except OSError:
        found = None
    return {"version": found.group(1) if found else None}


def page_allowed(headers, port, what):
    """Only this page on this PC may change something (restart the program, save the NM checklist): the Host a browser
    sends for 127.0.0.1 (no other site's name pointed here), its Origin when there is one, and a header that a plain
    form or link from another page cannot send (X-World-Monitor: what)."""
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
    if headers.get("Host") not in hosts:
        return False
    origin = headers.get("Origin")
    if origin is not None and origin not in {"http://%s" % h for h in hosts}:
        return False
    return headers.get("X-World-Monitor") == what


def restart_allowed(headers, port):
    return page_allowed(headers, port, "restart")


def child_cmd(port):
    """The command for a fresh copy of this program on `port`, started the way this one was: python world_monitor.py,
    or the packaged launcher exe's --run mode (launcher_core.py_cmd)."""
    script = os.path.abspath(__file__)
    head = [sys.executable, "--run", script] if getattr(sys, "frozen", False) else [sys.executable, script]
    kit = ["--kit", paths.KIT] if paths.KIT else []
    return head + kit + ["--no-browser", "--port", str(port)]


def port_answers(port, timeout=0.3, host="127.0.0.1"):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def hand_over(port, wait=HAND_OVER_WAIT_S, popen=subprocess.Popen, log_path=None):
    """Starts a fresh copy on `port` (this copy has let go of it) and waits until it answers. Returns None when it
    does, else why not with the end of its output (logs/world_monitor.log), and this copy takes the port back."""
    log_path = log_path or paths.kit_file("logs", "world_monitor.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    start_at = os.path.getsize(log_path) if os.path.exists(log_path) else 0
    flags = 0x08000000 | 0x00000200 if os.name == "nt" else 0   # no console window, own process group
    with open(log_path, "ab") as log:
        opts = {"cwd": HERE, "stdin": subprocess.DEVNULL, "stdout": log, "stderr": subprocess.STDOUT}
        try:        # leave a job object that would end the new copy with this one (when the job allows it)
            proc = popen(child_cmd(port), creationflags=flags | (0x01000000 if os.name == "nt" else 0), **opts)
        except OSError:
            try:
                proc = popen(child_cmd(port), creationflags=flags, **opts)
            except OSError as e:
                return "the new copy could not be started: %s" % e
    end = time.time() + wait
    while time.time() < end:
        if port_answers(port):
            return None
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    else:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        with open(log_path, "rb") as f:
            f.seek(start_at)
            tail = f.read().decode("utf-8", "replace").strip()[-600:]
    except OSError:
        tail = ""
    why = "it stopped" if proc.poll() is not None else "it did not answer within %d s" % wait
    return "the new copy did not start (%s)%s" % (why, ": %s" % tail if tail else "")


# ---------------------------------------------------------------- database
def db_problem(cfg, error):
    """What the page says when the database does not answer: which one, where, and the driver's error."""
    return ("The game database (MariaDB on %s:%s) is not answering. It runs while the server runs: start the server "
            "from the launcher. (%s)" % (cfg.get("db_host", "127.0.0.1"), cfg.get("db_port", 3306), error))


def fame_ranks(server):
    """(2.131.0) The points each fame rank starts at on this server: the old, steeper ones (before February 2014) while
    its content ends before Rhapsodies of Vana'diel, as its era module sets them."""
    old = spells_info.server_setting(server, "RESTRICT_CONTENT", 0) and not spells_info.server_setting(server, "ENABLE_ROV", 1)
    files = [os.path.join("scripts", "data", "fame.lua")]
    if old:
        files.insert(0, os.path.join("modules", "era", "lua", "data", "fame_rank_points.lua"))
    for name in files:
        try:
            with open(os.path.join(server, name), "r", encoding="utf-8", errors="replace") as f:
                block = re.search(r"rankPoints\s*=\s*\{(.*?)\}", f.read(), re.S)
        except OSError:
            continue
        found = {int(k): int(v) for k, v in re.findall(r"\[(\d+)\]\s*=\s*(\d+)", block.group(1))} if block else {}
        if sorted(found) == list(range(1, 10)):
            return tuple(found[k] for k in range(1, 10))
    return fame_info.RANKS


class Database:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.conn = None
        self.cache = None
        self.cache_at = 0
        self.zone_names = {}
        self.failed = None      # (time, error) of the last connect that failed: no new try for DB_RETRY_S

    def problem(self, error):
        return db_problem(self.cfg, error)

    def _connect(self):
        """Connect, failing at once while the database is down (2.10.4): the driver waits its whole connect timeout
        for a port nobody listens on, and every reader (page, Server tab, perf sampler) waited for it in turn."""
        if self.failed and time.time() - self.failed[0] < DB_RETRY_S:
            raise self.failed[1]
        c = self.cfg
        try:
            port = int(c.get("db_port", 3306))
        except (TypeError, ValueError):
            port = 3306
        host = c.get("db_host", "127.0.0.1")
        try:
            if not port_answers(port, host=host):
                raise ConnectionRefusedError("nothing answers on port %d" % port)
            self._driver_connect()
        except Exception as e:
            self.failed = (time.time(), e)
            raise
        self.failed = None

    def _driver_connect(self):
        import mariadb
        c = self.cfg
        self.conn = mariadb.connect(host=c.get("db_host", "127.0.0.1"), port=int(c.get("db_port", 3306)),
                                    user=c["db_user"], password=c["db_pass"], database=c["db_name"],
                                    connect_timeout=3, autocommit=True)

    def query(self, sql, params=()):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.conn is None:
                        self._connect()
                    cur = self.conn.cursor()
                    cur.execute(sql, params)
                    rows = cur.fetchall()
                    cur.close()
                    return rows
                except Exception:
                    self.conn = None
                    if attempt == 2:
                        raise

    def zones(self):
        if not self.zone_names:
            self.zone_names = {int(z): area_name(n) for z, n in self.query("SELECT zoneid, name FROM zone_settings")}
        return self.zone_names

    def roster(self):
        if self.cache is not None and time.time() - self.cache_at < ROSTER_CACHE_S:
            return self.cache
        names = self.zones()
        rows = self.query(
            "SELECT c.charid, c.charname, c.nation, c.pos_zone, s.mjob, s.mlvl, s.sjob, s.slvl, l.race, "
            "c.timecreated, c.last_logout, i.quantity, a.charid "
            "FROM chars c LEFT JOIN char_stats s ON s.charid = c.charid LEFT JOIN char_look l ON l.charid = c.charid "
            "LEFT JOIN accounts_sessions a ON a.charid = c.charid "
            "LEFT JOIN char_inventory i ON i.charid = c.charid AND i.location = 0 AND i.slot = 0 "
            "WHERE c.charid >= ?", (BOT_ID_BASE,))
        out = []
        for cid, name, nation, zone, mjob, mlvl, sjob, slvl, race, created, last, gil, session in rows:
            out.append({
                "id": int(cid), "name": name, "nation": NATIONS.get(nation, "?"), "zone": int(zone or 0),
                "area": names.get(int(zone or 0), "?"), "job": JOBS[mjob] if mjob and mjob < len(JOBS) else "?",
                "lvl": int(mlvl or 0), "sub": JOBS[sjob] if sjob and sjob < len(JOBS) else "",
                "slvl": int(slvl or 0), "race": RACES.get(race, "?"), "gil": int(gil or 0),
                "created": created.strftime("%Y-%m-%d %H:%M") if created else "",
                "last_seen": last.strftime("%Y-%m-%d %H:%M") if last else "",
                "session": session is not None,
            })
        self.cache, self.cache_at = out, time.time()
        return out

    def bots_online(self):
        return int(self.query("SELECT COUNT(*) FROM accounts_sessions WHERE charid >= ?", (BOT_ID_BASE,))[0][0])

    def players_online(self):
        """Real players logged in to the game now (sessions of characters that are not bots)."""
        return int(self.query("SELECT COUNT(*) FROM accounts_sessions WHERE charid < ?", (BOT_ID_BASE,))[0][0])

    def players(self):
        """Your own characters (not bots) with their GM level, for the Commands tab."""
        rows = self.query("SELECT charid, charname, gmlevel FROM chars WHERE charid < ? ORDER BY charid", (BOT_ID_BASE,))
        return [{"id": int(i), "name": n, "gm": int(g or 0)} for i, n, g in rows]

    def job_levels(self, char_id):
        rows = self.query("SELECT %s FROM char_jobs WHERE charid = ?" % ", ".join(JOB_COLUMNS), (char_id,))
        if not rows:
            return {}
        return {j.upper(): int(v) for j, v in zip(JOB_COLUMNS, rows[0]) if v}

    def skill_values(self, char_id):
        """(2.117.0) (the numbers of the Timeline page's skills now, {craft skill id: rank}) of one character."""
        def one(table, cols):
            try:
                rows = self.query("SELECT %s FROM %s WHERE charid = ?" % (", ".join(cols), table), (char_id,))
            except Exception:       # (a server without one of these columns)
                return None
            return dict(zip(cols, rows[0])) if rows else None
        nation = self.query("SELECT nation FROM chars WHERE charid = ?", (char_id,))
        skills = self.query("SELECT skillid, value, rank FROM char_skills WHERE charid = ?", (char_id,))
        gil = self.query("SELECT quantity FROM char_inventory WHERE charid = ? AND location = 0 AND slot = 0 AND itemId = 65535", (char_id,))
        values = level_history.values_of([r[:2] for r in skills], one("char_profile", level_history.NATION_RANK + level_history.FAMES),
                                         one("char_points", level_history.NATION_CP), one("char_history", ("enemies_defeated", "times_knocked_out")),
                                         gil[0][0] if gil else None, int(nation[0][0]) if nation else None)
        return values, {int(i): int(rank or 0) for i, _, rank in skills if i >= 48}

    def progress_bits(self, char_id):
        """(2.70.0) (quests, missions, zones) bit fields of one character, or None."""
        rows = self.query("SELECT quests, missions, zones FROM chars WHERE charid = ?", (char_id,))
        return rows[0] if rows else None

    def owned_items(self, char_id, item_ids):
        """(2.73.0) {item id: {bag: count}} of the given items in all of a character's bags."""
        ids = sorted({int(i) for i in item_ids})
        if not ids:
            return {}
        rows = self.query("SELECT itemId, location, SUM(quantity) FROM char_inventory WHERE charid = ? AND itemId IN (%s) "
                          "GROUP BY itemId, location" % ", ".join("?" * len(ids)), (char_id, *ids))
        out = {}
        for iid, loc, qty in rows:
            out.setdefault(int(iid), {})[int(loc)] = int(qty or 0)
        return out

    def bags(self, char_id):
        """(2.100.0) [(item id, bag, count)] of everything a character has, gil left out."""
        return [(int(i), int(b), int(n or 0)) for i, b, n in self.query(
            "SELECT itemId, location, SUM(quantity) FROM char_inventory WHERE charid = ? AND itemId <> 65535 "
            "GROUP BY itemId, location", (char_id,))]

    def worn(self, char_id):
        """(2.102.0) [(item id, equipment slot)] of what a character has equipped."""
        return [(int(i), int(s)) for i, s in self.query(
            "SELECT i.itemId, e.equipslotid FROM char_equip e JOIN char_inventory i ON i.charid = e.charid "
            "AND i.location = e.containerid AND i.slot = e.slotid WHERE e.charid = ?", (char_id,))]

    def item_facts(self, item_id):
        """(2.102.0) What this server says of an item, for its box (world_monitor_item_book.item_box)."""
        rows = self.query("SELECT b.type, b.aH, b.stackSize, b.flags, e.level, e.jobs, e.slot, w.skill FROM item_basic b "
                          "LEFT JOIN item_equipment e ON e.itemId = b.itemid LEFT JOIN item_weapon w ON w.itemId = b.itemid "
                          "WHERE b.itemid = ?", (item_id,))
        if not rows:
            return {}
        kind, ah, stack, flags, level, jobs, slot, skill = (int(v or 0) for v in rows[0])
        return {"t": kind, "c": ah, "stack": stack, "rare": bool(flags & book_info.RARE), "ex": bool(flags & book_info.EX),
                "lv": level, "j": jobs, "s": slot, "w": skill}

    def item_recipes(self, item_id, content_ok=None):
        """(2.102.0) The recipes that use an item, and the guilds that take it for points (book_info.craft_uses)."""
        rows = self.query(
            "SELECT Desynth, Wood, Smith, Gold, Cloth, Leather, Bone, Alchemy, Cook, Crystal, Ingredient1, Result, content_tag "
            "FROM synth_recipes WHERE ? IN (Crystal, Ingredient1, Ingredient2, Ingredient3, Ingredient4, Ingredient5, "
            "Ingredient6, Ingredient7, Ingredient8)", (item_id,))
        recipes = [r[:12] for r in rows if content_ok is None or content_ok(r[12])]
        return recipes, self.query("SELECT guildid, `rank`, points FROM guild_item_points WHERE itemid = ?", (item_id,))

    def bag_slots(self, char_id):
        """(2.100.1) ({bag: slots taken}, {bag: its size, 0 while it is not open}) of a character's bags. The size of
        Storage hangs on the furniture placed, so it is not known here."""
        used = {int(b): int(n) for b, n in self.query("SELECT location, COUNT(*) FROM char_inventory WHERE charid = ? "
                                                      "AND itemId <> 65535 GROUP BY location", (char_id,))}
        cols = {"inventory": 0, "safe": 1, "locker": 4, "satchel": 5, "sack": 6, "case": 7, "wardrobe": 8, "wardrobe2": 10,
                "wardrobe3": 11, "wardrobe4": 12, "wardrobe5": 13, "wardrobe6": 14, "wardrobe7": 15, "wardrobe8": 16}
        rows = self.query("SELECT %s FROM char_storage WHERE charid = ?" % ", ".join("`%s`" % c for c in cols), (char_id,))
        sizes = {bag: int(n or 0) for bag, n in zip(cols.values(), rows[0])} if rows else {}
        if sizes:
            sizes[9] = sizes[1]                     # the server gives Mog Safe 2 the Mog Safe's size
        return used, sizes

    def all_jobs(self, char_id):
        """(2.100.0) {job: level} of the jobs a character has unlocked, as the job menu shows them."""
        rows = self.query("SELECT unlocked, %s FROM char_jobs WHERE charid = ?" % ", ".join(j.lower() for j in JOBS[1:]),
                          (char_id,))
        if not rows:
            return {}
        unlocked = int(rows[0][0] or 0)
        return {j: int(v) for n, (j, v) in enumerate(zip(JOBS[1:], rows[0][1:]), 1) if v and unlocked >> n & 1}

    def rank_points(self, char_id):
        r = self.query("SELECT rank_points FROM char_profile WHERE charid = ?", (char_id,))
        return int(r[0][0] or 0) if r else None

    def fame(self, char_id):
        """(2.131.0) {"sandoria", "bastok", "windurst", "norg", "adoulin": points} of a character, or None."""
        cols = ("sandoria", "bastok", "windurst", "norg", "adoulin")
        r = self.query("SELECT %s FROM char_profile WHERE charid = ?" % ", ".join("fame_" + c for c in cols), (char_id,))
        return {c: int(v or 0) for c, v in zip(cols, r[0])} if r else None

    def gil_and_keys(self, char_id):
        """(2.73.0) (gil, chars.keyitems blob) of a character."""
        g = self.query("SELECT quantity FROM char_inventory WHERE charid = ? AND location = 0 AND slot = 0 AND itemId = 65535",
                       (char_id,))
        k = self.query("SELECT keyitems FROM chars WHERE charid = ?", (char_id,))
        return (int(g[0][0] or 0) if g else 0), (bytes(k[0][0] or b"") if k else b"")

    def item_sources(self, item_id, zone_ok=None):
        """(2.73.0) How to get an item: {"drops": [{"mob", "zone", "rate" (%), "kind"}], "crafts": [{"craft", "level"}],
        "ah": {"count", "min"}} (the monsters that drop or let you steal it, the recipes that make it, the auction house
        now)."""
        out = {"drops": [], "crafts": [], "ah": {}}
        best = {}
        for name, zone, rate, kind, group_rate in self.query(
                "SELECT g.name, g.zoneid, d.itemRate, d.dropType, d.groupRate FROM mob_droplist d "
                "JOIN mob_groups g ON g.dropid = d.dropId WHERE d.itemId = ? AND d.dropType IN (0, 1, 2, 4)", (item_id,)):
            if zone_ok is not None and not zone_ok(int(zone)):
                continue
            pct = (int(rate or 0) * (int(group_rate or 1000) if int(kind) == 1 else 1000)) / 10000.0
            key = (str(name), int(zone), guide_info.DROP_KINDS.get(int(kind), "drop"))
            best[key] = max(best.get(key, 0), pct)
        drops = sorted(best.items(), key=lambda kv: (kv[0][1] in guide_info.INSTANCED, -kv[1], kv[0][0]))
        out["drops"] = [{"mob": n.replace("_", " "), "zone": z, "kind": k, "rate": round(r, 1)} for (n, z, k), r in drops[:10]]
        cols = ["Wood", "Smith", "Gold", "Cloth", "Leather", "Bone", "Alchemy", "Cook"]
        for row in self.query("SELECT %s FROM synth_recipes WHERE Desynth = 0 AND (Result = ? OR ResultHQ1 = ?) LIMIT 3" % ", ".join(cols),
                              (item_id, item_id)):
            levels = [int(v or 0) for v in row]
            main = max(range(len(levels)), key=lambda i: levels[i])
            out["crafts"].append({"craft": guide_info.CRAFTS[main], "level": levels[main]})
        try:
            ah = self.query("SELECT COUNT(*), MIN(price) FROM auction_house WHERE itemid = ? AND sale = 0", (item_id,))
            if ah and int(ah[0][0] or 0):
                out["ah"] = {"count": int(ah[0][0]), "min": int(ah[0][1] or 0)}
        except Exception:
            pass
        return out

    def learnt(self, char_id):
        """(2.122.0) What the Magic page asks: (spell ids, the learnt abilities' bits, the unlocked automaton parts'
        blob) of a character."""
        spells = {int(r[0]) for r in self.query("SELECT spellid FROM char_spells WHERE charid = ?", (char_id,))}
        a = self.query("SELECT abilities FROM chars WHERE charid = ?", (char_id,))
        p = self.query("SELECT unlocked_attachments FROM char_pet WHERE charid = ?", (char_id,))
        return spells, (bytes(a[0][0] or b"") if a else b""), (bytes(p[0][0] or b"") if p else b"")

    def char_stats(self, char_id):
        """(2.70.0) One of your characters for the My stats tab: who it is, its bit fields and the game's counters."""
        rows = self.query(
            "SELECT c.charname, c.nation, c.pos_zone, c.playtime, c.timecreated, c.quests, c.missions, c.zones, "
            "s.mjob, s.mlvl, s.sjob, s.slvl FROM chars c LEFT JOIN char_stats s ON s.charid = c.charid "
            "WHERE c.charid = ?", (char_id,))
        if not rows:
            return None
        name, nation, zone, playtime, created, quests, missions, zones, mjob, mlvl, sjob, slvl = rows[0]
        out = {"id": int(char_id), "name": name, "nation": NATIONS.get(nation, "?"), "nation_id": nation,
               "zone": int(zone or 0), "playtime": int(playtime or 0),
               "created": int(created.timestamp()) if created else None,
               "job": JOBS[mjob] if mjob and mjob < len(JOBS) else "?", "lvl": int(mlvl or 0),
               "sub": JOBS[sjob] if sjob and sjob < len(JOBS) else "", "slvl": int(slvl or 0),
               "quests": quests, "missions": missions, "zones": zones, "history": {}, "genkai": None, "rank": None}
        try:
            cols = ["enemies_defeated", "times_knocked_out", "mh_entrances", "joined_parties", "joined_alliances",
                    "spells_cast", "abilities_used", "ws_used", "items_used", "chats_sent", "npc_interactions",
                    "battles_fought", "distance_travelled"]
            h = self.query("SELECT %s FROM char_history WHERE charid = ?" % ", ".join(cols), (char_id,))
            if h:
                out["history"] = {c: int(v or 0) for c, v in zip(cols, h[0])}
        except Exception:
            pass
        try:
            g = self.query("SELECT genkai FROM char_jobs WHERE charid = ?", (char_id,))
            out["genkai"] = int(g[0][0]) if g and g[0][0] is not None else None
        except Exception:
            pass
        try:
            r = self.query("SELECT rank_sandoria, rank_bastok, rank_windurst, rank_points FROM char_profile "
                           "WHERE charid = ?", (char_id,))
            if r and nation in (0, 1, 2):
                out["rank"] = int(r[0][nation] or 0)
        except Exception:
            pass
        return out


# ---------------------------------------------------------------- the web server
class Monitor:
    def __init__(self, cfg, perf_csv=None, atlas_dir=None, stats_dir=None, online_dir=None):
        self.cfg = cfg
        self.paths = server_paths(cfg)
        self.db = Database(cfg)
        self.travel = travel_info.Travel(self.paths["server"], self.db.query)    # (2.98.0) Suggest route
        self.teleports = teleports_info.Teleports(self.travel, self.db.query)    # (2.100.0) which teleports you unlocked
        self.key_names = None                       # (2.100.0) the client's key item names
        self.commands_cache, self.commands_at = None, 0
        self.features_cache, self.features_at = None, 0
        self.addon_result = None                    # what main() got from installing the server add-on
        self.addon_cache, self.addon_at = None, 0
        self.updater = update_info.Updater(VERSION)  # (2.6.0) newer versions on GitHub, and updating to one
        self.status = ai_info.Status(paths.kit_dir())
        self.activity = ollama_log.Activity(paths.kit_dir())
        # (2.16.0) HD map packs the game loads through XIPivot (the Remapster maps) are what the page shows too
        self.maps = maps_info.Maps(cfg.get("ffxi_client_dir") or "",
                                   overlays=maps_info.pivot_overlays(cfg.get("ashita_dir") or ""))
        self.nms = nms_info.Nms(self.paths["server"], self.db, self.maps)
        self.nms.items = items_info.Items(cfg.get("ffxi_client_dir") or "")
        # (2.79.0) a trade's summary on a drop: the items' Japanese names and the quest's name from the client
        self.nms.items_ja = items_info.Items(cfg.get("ffxi_client_dir") or "", files=items_info.JA_FILES)
        self.item_book = book_info.ItemBook(os.path.join(PAGE_DIR, "item_book.json.gz"))     # (2.102.0) what each item is for
        self.nms.quest_name = lambda log, qid: self.story_name("q", log, qid)
        # (2.84.0) your level and job at NM kills and deaths logged before the NM log carried them: travel history
        self.nms.levels_at = lambda asks: self.atlas_store().levels_at(asks)
        # (2026-12-03) the database row of the Server tab is the process on the database port the game uses (this PC
        # also ran a MariaDB service on 3306 that was read instead, and Windows refused its numbers)
        try:
            db_port = int(cfg.get("db_port", 3306))
        except (TypeError, ValueError):
            db_port = 3306
        self.perf = perf.PerfSampler(perf_csv or paths.kit_file("logs", "world_monitor_perf.csv"),
                                     self.paths["map_log"], self.bots_online, db_port=db_port)
        self.control = control_info.Control(paths.kit_dir(), players=self.players_online, cfg=cfg)   # the Server tab's Start / Stop
        self.walks = maps_info.Walks()              # (2.97.3) the floor of those in the game, between requests
        self.walker = walk_info.Walker(self.paths["server"])    # (2.99.0) travel lines around walls
        self.atlas = None                           # (2.31.0) the World map's travel history (atlas_store())
        # (2.39.2) its folder: the kit's logs/atlas/, or a test's own (a test monitor once wrote its stand-in logs there)
        self.atlas_dir = atlas_dir or paths.kit_file("logs", "atlas")
        self.atlas_lock = threading.Lock()
        # (2.70.0) the My stats tab's own files: the kit's logs/stats/ (kills, dates of quests done, day summaries)
        self.stats_dir = stats_dir or paths.kit_file("logs", "stats")
        self.stats_parts = None
        self.level_store = None
        self.skill_log = None
        self.skill_table = None
        self.backups_dir = paths.kit_file("backups")
        self.stats_lock = threading.Lock()
        self.quest_ids = self.mission_ids = self.quest_areas = None
        self.mission_chapters = {}
        self.quest_local, self.mission_local, self.chapters_ja = {}, {}, {}
        self.guide_parts = None                     # (2.73.0) the quest guide: scripts, enums, client texts, wiki
        self.guide_lock = threading.Lock()
        self.magic_parts = None                     # (2.96.0) the Maps page: (the server's switches, MagicMaps)
        self.magic_sources = None
        self.magic_lock = threading.Lock()
        self.spell_parts = None                     # (2.122.0) the Magic page: (SpellBook, the client's spells and names)
        # (2.91.0) the Live Players tab: its settings are in the kit's logs/online/ (or a test's own folder).
        # online_service_url in config.json, or XIFO_ONLINE_URL: another shared service (for trying one on this PC)
        self.online = online_info.Online(online_dir or paths.kit_file("logs", "online"), self.live_players,
                                         recent=lambda: self.atlas_store().names()[:8], place=self.placed_players,
                                         url=os.environ.get("XIFO_ONLINE_URL") or cfg.get("online_service_url") or None,
                                         version=VERSION)
        # (2.135.0) the Bots tab's Watch view and your team on the NMs tab (kept in the kit's logs/bots/, or beside a test's stats)
        self.bots = bots_info.Bots(self.paths, parse_story, self.db.query, self.nms,
                                   os.path.join(os.path.dirname(os.path.abspath(self.stats_dir)), "bots") if stats_dir else paths.kit_file("logs", "bots"),
                                   self.item_names, lambda: [p["name"] for p in self.db.players()])
        self.bot_walks = maps_info.Walks()
        self.restart_wanted = threading.Event()     # set by POST /api/restart; main() hands the port over
        self.restart_error = None                   # why the last restart failed (this copy took the port back)
        self.lan = None                             # (2.118.0) the page on other PCs, view only (set by main)
        self.intro = None                           # (2.119.0) the new features to introduce (set by main)

    def program(self):
        """This running copy against the files on disk, for the page's Restart monitor offer."""
        return {"version": VERSION, "pid": os.getpid(), "started": int(STARTED), "files": files_state(),
                "restart_error": self.restart_error}

    def live_players(self):
        """(2.91.0) The real players in the game now, from the live file; [] when it is old or missing."""
        live = read_live(self.paths["live"])
        return live.get("players") or [] if live.get("ok") and not live.get("stale") else []

    def online_report(self):
        """(2.91.0) GET /api/online: the Live Players tab, with the job icon sets of the player's own XIUI add-on."""
        return dict(self.online.report(), icons=online_info.icon_themes(self.cfg.get("ashita_dir")))

    def players_online(self):
        """Real players logged in now: the live file when it is fresh, else the database's sessions; None unknown."""
        live = read_live(self.paths["live"])
        if live.get("ok") and not live.get("stale"):
            return len(live.get("players") or [])
        try:
            return self.db.players_online()
        except Exception:
            return None

    def bots_online(self):
        """Bots online now: the live file when it is fresh, else the database's logged-in sessions."""
        live = read_live(self.paths["live"])
        if live.get("ok") and not live.get("stale"):
            return len(live.get("bots") or [])
        return self.db.bots_online()

    def world(self):
        live = read_live(self.paths["live"])
        server = self.status.server()
        server_up = server["up"] if server else None
        if server_up is False:              # the last live file of a stopped server is history, not the world now
            live = {"ok": False, "stopped": True, "reason": "the server is stopped",
                    "age": live.get("age"), "time": live.get("time")}
        elif live.get("ok") and live.get("stale"):
            # (2026-12-03) the server runs but its bot status is old: the bots play only while a real player is logged
            # in (bots.cpp logs them all out a minute after the last one leaves, and the status file stops). The old
            # file is the last session, not now: who is online comes from the database's sessions instead (the map
            # server clears those when it starts). It said "390 online" just after a start, with nobody logged in.
            live = {"ok": False, "asleep": True, "stale": True, "age": live.get("age"), "time": live.get("time"),
                    "reason": "the bots are waiting for you: they play only while you are logged in to the game"}
        elif live.get("ok") and not live.get("bots") and not live.get("players"):
            # (2.7.1) the same when the file is fresh but nobody is in it: the server add-on keeps writing it every
            # 5 s while no bot and no player is online (the old writer stopped, so its file went stale)
            live = {"ok": False, "asleep": True, "age": live.get("age"), "time": live.get("time"),
                    "reason": "the bots are waiting for you: they play only while you are logged in to the game"}
        try:
            roster = self.db.roster()
            zone_names = self.db.zones()
            db_error = None
        except Exception as e:
            roster, zone_names, db_error = [], {}, db_problem(self.cfg, e)
        rows = merge(roster, live, read_retired(self.paths["retired"]), server_up)
        if getattr(self, "bots", None) is not None:
            self.bots.monsters.dress(rows)
        totals, zones = summarize(rows, live, zone_names)
        # (2026-12-03) the Online tile: "current / setting", and what the server aims for (bots_life.lua onlineTarget)
        setting = read_bot_config(self.paths.get("config", "")).get("online")
        totals["online_max"] = setting
        totals["online_target"] = min(setting, int(totals["roster"] * ONLINE_SHARE + 0.5)) if setting is not None else None
        live_info = {k: live.get(k) for k in ("ok", "reason", "age", "stale", "time", "every", "stopped", "asleep", "basic")}
        players = self.placed_players(live.get("players") or [] if live.get("ok") else [], walking=True)
        return {"version": VERSION, "program": self.program(), "live": live_info, "server": server, "db_ok": db_error is None,
                "db_error": db_error, "totals": totals, "zones": zones, "bots": rows,
                "players": players, "last": [] if players else self.last_seen(), "now": int(time.time()),
                "world_file": self.world_file(), "east_file": self.east_file(), "map_v": self.map_version(), "features": self.features(), "addon": self.addon_state(),
                # (2.135.0) what bots said and the monsters they beat, the last seconds (the server add-on's bot_watch.lua)
                "says": live.get("says") or [], "kills": live.get("kills") or [],
                "online": self.online.brief()}      # (2.94.0) the top bar's sharing switch

    def item_names(self, iid):
        return {"en": self.nms.item_name(iid), "ja": (self.nms.items_ja.text(iid) or {}).get("name") or ""}

    def stage(self, zone):
        """(2.135.0) GET /api/bots/stage: everyone in one area as the live file has them, each at its spot on the area's maps
        ("map", "c"), for the Watch view's camera. No database: the camera asks every 5 seconds."""
        live = read_live(self.paths["live"])
        ok = bool(live.get("ok")) and not live.get("stale")
        maps = self.maps if self.maps.available() else None
        here = lambda key: [r for r in live.get(key) or [] if r.get("zone") == zone] if ok else []
        bots = maps_info.place_players(here("bots"), maps, self.nms.floor_heights, self.bot_walks)
        for row in bots:
            row.pop("walk", None)
        return {"zone": zone, "time": live.get("time"), "maps_ok": maps is not None, "maps": maps.maps_of(zone) if maps else [],
                "bots": self.bots.monsters.dress(bots), "players": self.placed_players(here("players"), walking=True), "map_v": self.map_version()}

    def bots_side(self, favs=()):
        """(2.135.0) GET /api/bots/side: stories, boards, catches and crafts, and the lives of the favourites (bot ids)."""
        cached = getattr(self, "_fav_roster", None)     # (the names and jobs of those offline: read again after a minute)
        if favs and (cached is None or time.time() - cached[0] > 60):
            cached = self._fav_roster = (time.time(), {r["id"]: r for r in self.db.roster()})
        lives = {b.get("id"): b for b in read_live(self.paths["live"]).get("bots") or []}
        known = dict(cached[1]) if favs else {}
        known.update((i, lives[i]) for i in favs if i in lives)
        return self.bots.side([(known[i]["name"], known[i].get("job")) for i in favs if i in known],
                              items=[(b.get("work") or {}).get("item") for b in lives.values()],
                              crafting=[i for i, b in lives.items() if b.get("kind") == "craft"])

    def bots_team(self):
        """(2.135.0) GET /api/bots/team: the bots of your parties, and the NMs you beat with them."""
        live = self.live_players()
        seen = live or self.last_seen()
        me = seen[0]["name"] if seen else next((p["name"] for p in self.db.players()), None)
        return self.bots.team_report(me)

    def placed_players(self, players, walking=False):
        """(2.15.0) The real players with their floor and spot on their area's map (maps_info.place_players).
        walking: those in the game now, whose floor is followed from one request to the next (2.97.3)."""
        maps = getattr(self, "maps", None)
        nms = getattr(self, "nms", None)    # (2.17.0) the floors' spawn heights put a player's floor right
        rows = maps_info.place_players(players, maps if maps is not None and maps.available() else None,
                                       nms.floor_heights if nms is not None else None,
                                       getattr(self, "walks", None) if walking else None)
        for row in rows:
            row.pop("walk", None)
        return rows

    def last_seen(self, most=8):
        """(2.83.0, user 2026-12-21: "If I am logged out, show me the last on location") Where the players of the
        travel history were last seen, newest first, placed on their area's maps like the players online (map, c,
        grid): [{name, t, zone, x, y, z, lvl, job, ...}]. Sent only while nobody is logged in."""
        try:
            store = self.atlas_store()
            store.ingest()
            rows = store.last_seen()[:most]
        except Exception as e:
            print("[world monitor] travel log: %s" % e, file=sys.stderr)
            return []
        key = [(r["name"], r["t"], r["zone"], r["x"], r["z"]) for r in rows]
        cached = getattr(self, "_seen_placed", None)
        if cached and cached[0] == key:
            return cached[1]
        placed = self.placed_players(rows)
        self._seen_placed = (key, placed)
        return placed

    def area_bots(self, zone):
        """(2.18.0) One area's maps with its online bots and the real players at their spots, for the Bots tab's area
        map: {"zone", "maps_ok", "maps", "bots": [{id, name, lvl, job, sub, kind, doing, hpp, map, c, grid}],
        "players"}. A bot is placed like a player (maps_info.place_players: its floor by the pictures and the NM
        spawns' heights); one the live file gives no position, or the maps cannot place, has no "c"."""
        zone = int(zone)
        w = self.world()
        maps = getattr(self, "maps", None)
        ok = maps is not None and maps.available()
        here = [b for b in w["bots"] if b.get("online") and b.get("zone") == zone]
        keep = ("id", "name", "lvl", "job", "sub", "kind", "doing", "hpp", "map", "c", "grid")
        return {"zone": zone, "maps_ok": ok, "maps": maps.maps_of(zone) if ok else [],
                "bots": [{k: b[k] for k in keep if k in b} for b in self.placed_players(here)],
                "players": [p for p in w["players"] if p.get("zone") == zone],
                "last": [p for p in w.get("last", [])[:1] if p.get("zone") == zone], "map_v": w["map_v"]}

    def map_version(self):
        """(2.20.2) The mark of the HD map packs in use (maps.version(), "game" without packs or the client): the Bots
        tab puts it in its picture addresses as the NMs tab does, so a pack added or taken off is not hidden by a
        picture the browser kept for a day."""
        maps = getattr(self, "maps", None)
        return maps.version() if maps is not None and maps.available() and hasattr(maps, "version") else "game"

    def world_file(self):
        """The game's world map picture for the Areas mini map (as on the NMs tab), or None without the client."""
        maps = getattr(self, "maps", None)
        if maps is None or not maps.available() or maps.pixels(maps.WORLD) is None:   # (2.40.1) no whole decode to see it is there
            return None
        return maps.WORLD

    def east_file(self):
        """(2.25.0) the game's Near East map picture, for Aht Urhgan's map (both tabs), or None without the client."""
        maps = getattr(self, "maps", None)
        if maps is None or not maps.available() or maps.pixels(maps.EAST) is None:
            return None
        return maps.EAST

    def bot(self, char_id):
        rows = [r for r in self.world()["bots"] if r.get("id") == char_id]
        if not rows:
            return None
        row = rows[0]
        try:
            row["jobs"] = self.db.job_levels(char_id)
        except Exception:
            row["jobs"] = {}
        story = [(t, text) for t, name, text in read_story(self.paths["story"]) if name == row.get("name")]
        row["story"] = [{"t": t, "text": text} for t, text in reversed(story)]
        return row

    def warm_commands(self):
        """(2.10.7) Reads the command list once in the background at start, so the Commands tab opens at once (the
        server's git history and its command files took about 3.7 s the first time)."""
        try:
            self.commands()
        except Exception as e:
            print("[world monitor] reading the commands ahead failed: %s" % e, file=sys.stderr)

    def warm_nms(self):
        """(2.10.8) Makes the NM list and the expansion logos once in the background at start, so the NMs tab opens
        at once (its first open took over a second)."""
        try:
            self.nms.catalogue()
            for key in maps_info.LOGOS:
                self.maps.logo(key, "ja")
                self.maps.logo(key, "en")
            self.nms.warm_places()      # (2.11.1) every area's NM placements and map pictures, once (then from disk)
        except Exception as e:
            print("[world monitor] making the NM list ahead failed: %s" % e, file=sys.stderr)

    def warm_guide(self, wait=WARM_GUIDE_S):
        """(2.121.2) Reads what the quest guide needs (guide_data) once in the background, so the first mission or quest
        clicked opens at once (the server's scripts took about 4 s then)."""
        time.sleep(wait)
        try:
            self.stats()                # (the quest and mission names)
            self.guide_data()
        except Exception as e:
            print("[world monitor] reading the quest guide ahead failed: %s" % e, file=sys.stderr)

    def commands(self):
        """Every command of the server (world_monitor_commands.py) and your characters' GM levels."""
        if self.commands_cache is None or time.time() - self.commands_at > COMMANDS_CACHE_S:
            notes = commands_info.load_notes()
            out = commands_info.read_commands(self.paths["server"], notes)
            out["set_level"] = notes.get("set_level") or []
            out["group_order"] = notes.get("group_order") or []
            out["origin_info"] = notes.get("origin_info") or []
            self.commands_cache, self.commands_at = out, time.time()
        out = dict(self.commands_cache)
        try:
            out["players"], out["db_error"] = self.db.players(), None
        except Exception as e:
            out["players"], out["db_error"] = [], db_problem(self.cfg, e)
        out["version"] = VERSION
        return out

    def addon_state(self):
        """(2.6.0) the server add-on for the page: {"install": what installing it said at this start (or None),
        "pending": True when its files changed after the running map server started (that copy has the old ones),
        "server_dir"}. The map server reads its Lua modules only when it starts. Read again at most every 30 s."""
        # (2.66.0) read afresh while the Server tab or the banner's Restart add-on restarts something, so the banner
        # goes as soon as the new map server runs
        if self.addon_cache is not None and time.time() - self.addon_at < 30 and not self.control.busy:
            return self.addon_cache
        server = self.paths.get("server") or ""
        pending, started, changed = None, None, None
        try:
            dest = addon_info.target(server)[0]
            changed = max((os.path.getmtime(os.path.join(dest, n)) for n in os.listdir(dest) if n.endswith(".lua")),
                          default=None)
            procs = perf.list_processes() or []
            pid = next((pid for name, pid in procs if name == control_info.core.exe_name("xi_map").lower()), None)
            started = perf.process_started(pid) if pid else None
            if changed and started:
                pending = changed > started + 1
        except (OSError, ValueError):
            pass
        self.addon_cache = {"install": self.addon_result, "pending": pending, "server_dir": server,
                            "map_started": int(started) if started else None, "changed": int(changed) if changed else None}
        self.addon_at = time.time()
        return self.addon_cache

    def restart_addon(self, confirmed=False):
        """(2.66.0, user 2026-12-13: "Add restart add-on on monitor") the add-on banner's Restart add-on: installs the
        server add-on again from this program's server-addon/ (as at every start), then restarts the map server, which
        reads its Lua modules only when it starts (the launcher's map server through the launcher). With players
        logged in it asks first, as the Server tab does: {"ok": False, "confirm": True, "error": question}."""
        result = install_addon(self.paths.get("server") or "")
        self.addon_result = result
        self.addon_cache = None
        if not result["ok"]:
            return {"ok": False, "error": result["message"]}
        return self.control.restart_one("xi_map", self.status.server(), confirmed=confirmed)

    def features(self):
        """Which live feeds this server's modules write (world_monitor_features.py): a plain XIFO server has no live
        bot file or party feed, and the NM feeds only with the server add-on. Read again at most every 30 s."""
        if self.features_cache is None or time.time() - self.features_at > COMMANDS_CACHE_S:
            try:
                self.features_cache = features_info.server_features(self.paths["server"])
            except Exception as e:      # (the page carries on as if every feed were there)
                print("World monitor: could not read the server's modules: %s" % e, file=sys.stderr, flush=True)
                self.features_cache = {}
            self.features_at = time.time()
        return self.features_cache

    def party(self, limit=300):
        """The Party chat feed: what the squad (and you) said, newest first."""
        out = feed_report(read_feed(self.paths["feed"]), time.time(), limit)
        out["file"] = self.paths["feed"]
        out["exists"] = os.path.exists(self.paths["feed"])
        out["feature"] = self.features().get("party_feed")
        return out

    def nms_live(self):
        server = self.status.server()
        out = self.nms.live_states(server["up"] if server else None)
        feats = self.features()
        out["features"] = {k: feats[k] for k in ("nm_status", "nm_events") if k in feats}
        return out

    def news(self, limit=60):
        lines = read_story(self.paths["story"])[-limit:]
        return [{"t": t, "name": n, "text": text} for t, n, text in reversed(lines)]

    # ---------------------------------------------------------------- (2.31.0) the World map (atlas/)
    def nm_ids(self):
        """{mob id: (NM index, NM name)} from the NM list, for the travel history's NM events."""
        out = {}
        for i, nm in enumerate(self.nms._data().get("nms") or []):
            for mid in nm.get("ids") or []:
                out.setdefault(int(mid), (i, nm["name"]))
        return out

    def atlas_store(self):
        """The travel history and heatmap in the kit's logs/atlas/ (world_monitor_atlas.Store), made once."""
        with self.atlas_lock:
            if self.atlas is None:
                maps = self.maps if self.maps.available() else None
                self.atlas = atlas_info.Store(self.paths["server"], folder=self.atlas_dir, maps=maps,
                                              floors=self.nms.floor_heights, nm_index=self.nm_ids)
            return self.atlas

    def save_atlas(self, release=False):
        """(2.42.1) Writes the travel history taken in and not written yet (the store writes once a minute); release
        lets the fresh copy of a restart write it at once."""
        with self.atlas_lock:
            store = self.atlas
        if store is None:
            return
        try:
            store.release() if release else store.save()
        except Exception as e:
            print("[world monitor] saving the travel history failed: %s" % e, file=sys.stderr)

    def warm_atlas(self):
        """Reads the travel log's backlog into the store in the background at start."""
        try:
            self.atlas_store().ingest()
        except Exception as e:
            print("[world monitor] reading the travel log failed: %s" % e, file=sys.stderr)

    def stats(self):
        """(2.70.0) (Kills, Progress, TrailStats) of the My stats tab, made once."""
        with self.stats_lock:
            if self.stats_parts is None:
                d = self.stats_dir
                self.stats_parts = (stats_info.Kills(self.paths["server"], os.path.join(d, "kills.json")),
                                    stats_info.Progress(os.path.join(d, "progress.json")),
                                    stats_info.TrailStats(os.path.join(d, "trail_days.json")))
                self.quest_ids = stats_info.quest_names(self.paths["server"])
                self.mission_chapters = {}
                self.mission_ids = stats_info.mission_names(self.paths["server"], self.mission_chapters)
                # (2.72.0) the game client's own names of the quests and missions, in English and Japanese
                try:
                    lists = stats_info.client_lists(self.cfg.get("ffxi_client_dir") or "")
                    self.quest_local = stats_info.localize(self.quest_ids, lists["q"])
                    self.mission_local = stats_info.localize(self.mission_ids, lists["m"])
                    self.chapters_ja = stats_info.chapter_ja(self.mission_chapters, lists["m"])
                except Exception as e:      # (the server's English names still do)
                    print("[world monitor] reading the quest names from the game client failed: %s" % e, file=sys.stderr)
            return self.stats_parts

    def quest_starts(self, zone_names):
        """(2.133.0) {quest log: {quest id: the area it starts in}}, read once from the game client's quest log."""
        if self.quest_areas is None:
            try:
                self.quest_areas = stats_info.quest_starts(self.cfg.get("ffxi_client_dir") or "", zone_names)
            except Exception as e:      # (the page then lists the quests without their areas)
                print("[world monitor] reading where the quests start failed: %s" % e, file=sys.stderr)
                self.quest_areas = {}
        return self.quest_areas

    def level_backups(self):
        """(2.116.0) Your jobs' levels from before the travel log (world_monitor_level_history.py), made once."""
        with self.stats_lock:
            if self.level_store is None:
                self.level_store = level_history.LevelBackups(self.backups_dir, os.path.join(self.stats_dir, "level_backups.json"))
            return self.level_store

    def read_level_backups(self):
        """Reads the backups from before the travel log began; only stats_loop does (a big one takes a moment)."""
        since = [t for t in (self.stats()[2].summary(self.atlas_store(), p["name"])["since"] for p in self.db.players()) if t]
        self.level_backups().ingest(self.db.players(), max(since) if since else time.time())

    def skill_store(self):
        """(2.117.0) Your skills, gil, fame and so on over time (world_monitor_skills.py), made once."""
        with self.stats_lock:
            if self.skill_log is None:
                self.skill_log = skills_info.SkillLog(os.path.join(self.stats_dir, "skill_values.json"))
            return self.skill_log

    def track_skills(self, now=None):
        """Keeps what changed since the last look; before the first one, what the backups say goes in (stats_loop)."""
        log = self.skill_store()
        players = [dict(p, nation=(self.db.query("SELECT nation FROM chars WHERE charid = ?", (p["id"],)) or [[None]])[0][0])
                   for p in self.db.players()]
        level_history.read_values(self.backups_dir, log, players)
        for p in players:
            log.look(p["id"], self.db.skill_values(p["id"])[0], now or time.time())

    def skill_cards(self, char_id, created):
        if self.skill_table is None:
            self.skill_table = skill_caps.read_caps(self.paths["server"])
        values, ranks = self.db.skill_values(char_id)
        caps = skill_caps.caps_for(self.db.job_levels(char_id), self.skill_table)
        caps.update({skills_info.skill_key(i): (skills_info.craft_cap(r), "") for i, r in ranks.items() if i <= 57})
        log = self.skill_store()
        if (log.data["chars"].get(str(char_id)) or {}).get("live"):     # (the backups go in first)
            log.look(char_id, values, time.time())
        return log.of(char_id, caps, created)

    def me_skills(self, char_id, created):
        try:
            return self.skill_cards(char_id, created)
        except Exception as e:      # (the rest of the page does without)
            print("[world monitor] reading your skills failed: %s" % e, file=sys.stderr)
            return None

    def track_stats(self, now=None):
        """(2.70.0) Counts new kills and keeps the time each quest, mission and area of your characters first shows
        done (the database keeps no dates). Run once a minute (stats_loop) and when the tab asks."""
        kills, progress, _ = self.stats()
        kills.ingest()
        for p in self.db.players():
            bits = self.db.progress_bits(p["id"])
            if bits is None:
                continue
            q, m = stats_info.done_keys(stats_info.decode_quests(bits[0]), stats_info.decode_missions(bits[1]),
                                        self.mission_ids)
            progress.update(p["id"], q, m, stats_info.decode_zones(bits[2]), now)

    def stats_loop(self, every=60):
        while True:
            try:
                self.track_stats()
            except Exception as e:
                print("[world monitor] keeping your stats failed: %s" % e, file=sys.stderr)
            try:
                self.read_level_backups()
            except Exception as e:
                print("[world monitor] reading levels from the backups failed: %s" % e, file=sys.stderr)
            try:
                self.track_skills()
            except Exception as e:
                print("[world monitor] keeping your skills failed: %s" % e, file=sys.stderr)
            self.bots.ingest_team()     # (2.135.0) who joined your party, before the map log starts again
            time.sleep(every)

    def me(self, char_id=None):
        """(2.70.0) The My stats tab: one of your characters (the first when none is asked for)."""
        players = self.db.players()
        if not players:
            return {"chars": [], "char": None}
        ids = [p["id"] for p in players]
        char_id = char_id if char_id in ids else ids[0]
        try:
            self.track_stats()
        except Exception as e:
            print("[world monitor] keeping your stats failed: %s" % e, file=sys.stderr)
        kills, progress, trail_stats = self.stats()
        c = self.db.char_stats(char_id)
        zone_names = self.db.zones()
        name = c["name"]
        prog = progress.of(char_id) or {}
        quests = stats_info.decode_quests(c.pop("quests"))
        missions = stats_info.decode_missions(c.pop("missions"))
        zones = stats_info.decode_zones(c.pop("zones"))
        store = self.atlas_store()
        store.ingest()
        trail = trail_stats.summary(store, name)
        with store.lock:
            heat = json.loads(json.dumps((store.heat.get("names") or {}).get(name) or {}))
        try:
            self.nms.sync_history()
            hist = self.nms.history or nms_info.load_history(self.nms.history_path)
        except Exception:
            hist = None
        kill_rec = kills.of(name)
        c["area"] = zone_names.get(c["zone"], "")
        deaths = [{"t": t, "zone": z, "area": zone_names.get(z, ""), "lvl": lvl, "job": job,
                   "by": stats_info.mob_name(by)} for t, z, lvl, job, by in sorted(trail["ko"], reverse=True)]
        feats = self.features()
        settings = nms_info.read_settings(self.paths["server"])

        # (the client's own names, where it has them: the database leaves out apostrophes)
        area_names = {**zone_names, **{int(z): n["en"] for z, n in self.maps.area_names().items() if n.get("en")}}

        def enabled(key):
            """(2.71.0) An expansion's content is on unless RESTRICT_CONTENT is on and its ENABLE_ switch is off."""
            return nms_info.content_on(key, settings)

        return {
            "chars": players, "char": c, "now": int(time.time()),
            "tracking_since": prog.get("since"), "trail_since": trail["since"],
            "time": {"online": c["playtime"], "logged": trail["play"], "move": trail["move"], "days": trail["days"]},
            "kills": stats_info.kill_summary(kill_rec, zone_names),
            "kill_log": {"on": bool((feats.get("kill_log") or {}).get("on")), "file": kills.log_exists()},
            "nms": stats_info.nm_kills(hist, kill_rec, zone_names),
            "deaths": deaths,
            "places": stats_info.places(zones, prog, trail, heat, zone_names),
            "job_levels": trail["jobs"],
            "skills": self.me_skills(char_id, c["created"]),
            "timeline": {"start": c["created"], "days": trail["job_days"],
                         "early": self.level_backups().of(char_id, c["created"], trail["since"] or time.time())},
            "limit": stats_info.limit_breaks(quests, prog, trail["lv"], c["genkai"], self.quest_local),
            "quests": stats_info.quest_lists(quests, self.quest_ids, prog, enabled, self.quest_local,
                                              self.quest_starts(area_names), area_names),
            "missions": stats_info.mission_lists(missions, self.mission_ids, prog, c.get("nation_id"), enabled,
                                                 self.mission_chapters, self.mission_local, self.chapters_ja),
            "expansions_off": stats_info.expansions_off(enabled),
        }

    def guide_data(self):
        """(2.73.0) What the quest guide reads once: the server's scripts (ScriptIndex), its enums, the client's quest /
        mission log texts and key item names, the Japanese item names, and the wiki store."""
        with self.guide_lock:
            if self.guide_parts is None:
                server, game = self.paths["server"], self.cfg.get("ffxi_client_dir") or ""
                enum = os.path.join(server, "scripts", "enum")
                self.guide_parts = {
                    "index": guide_info.ScriptIndex(server).build(),
                    "enums": {"item": guide_info.enum_ids(os.path.join(enum, "item.lua")),
                              "ki": guide_info.enum_ids(os.path.join(enum, "key_item.codegen.lua")),
                              "zone": guide_info.enum_ids(os.path.join(enum, "zone.codegen.lua"))},
                    "q_texts": guide_info.client_texts(game, stats_info.CLIENT_QUESTS),
                    "m_texts": guide_info.client_texts(game, stats_info.CLIENT_MISSIONS),
                    "ki_names": guide_info.key_item_names(game),
                    "items_ja": items_info.Items(game, files=items_info.JA_FILES),
                    "wiki": guide_info.Wiki(os.path.join(self.stats_dir, "wiki")),
                }
            return self.guide_parts

    def magic_maps(self, char_id=None):
        """(2.96.0) GET /api/me/maps: the magical maps by region, which ones a character of yours holds, and where to get
        each on this server (world_monitor_magic_maps.py). Apart from /api/me, since its first look reads the server's
        scripts (a few seconds)."""
        ids = [p["id"] for p in self.db.players()]
        if not ids:
            return {"char": None}
        char_id = char_id if char_id in ids else ids[0]
        g = self.guide_data()
        settings = nms_info.read_settings(self.paths["server"])
        switches = sorted((k, v) for k, v in settings.items() if k == "RESTRICT_CONTENT" or k.startswith("ENABLE_"))
        with self.magic_lock:
            if self.magic_sources is None:
                self.magic_sources = magic_info.Sources(self.paths["server"], g["index"],
                                                        commands_info.loaded_module_files(self.paths["server"]))
            if self.magic_parts is None or self.magic_parts[0] != switches:
                self.magic_parts = (switches, magic_info.MagicMaps(
                    self.magic_sources, g["ki_names"], g["enums"]["ki"], g["enums"]["zone"], self.maps.region_names(),
                    self.db.zones(), g["index"].npc_at, self.spot_on_map, self.story_name,
                    lambda tag: nms_info.content_on(tag, settings)))
            magic = self.magic_parts[1]
        gil, keys = self.db.gil_and_keys(char_id)
        return dict(magic.of(lambda ki: guide_info.has_key_item(keys, ki)), char=char_id, gil=gil)

    def magic(self, char_id=None):
        """(2.122.0) GET /api/me/magic: every spell, Phantom Roll and automaton part of this server, which ones a
        character of yours has, and where to get the others (world_monitor_spells.py)."""
        ids = [p["id"] for p in self.db.players()]
        if not ids:
            return {"char": None}
        char_id = char_id if char_id in ids else ids[0]
        with self.magic_lock:
            if self.spell_parts is None:
                self.spell_parts = (spells_info.SpellBook(os.path.join(PAGE_DIR, "spell_book.json.gz")),
                                    spells_info.Client(self.cfg.get("ffxi_client_dir") or ""))
            book, client = self.spell_parts
        server = self.paths["server"]
        settings = nms_info.read_settings(server)
        spells, abilities, pet = self.db.learnt(char_id)
        parts = spells_info.held_parts(book.puppet, pet[0], pet[1], pet[4:]) if len(pet) > 4 else set()

        def item_name(iid):
            return {"en": self.nms.item_name(iid), "ja": (self.nms.items_ja.text(iid) or {}).get("name") or ""}

        out = spells_info.page(
            book, client, spells, {r for r in book.rolls if spells_info.bit(abilities, r)}, parts,
            enabled=lambda tag: nms_info.content_on(tag, settings), zone_ok=self.zone_open(),
            areas=self.maps.area_names(), item_name=item_name,
            max_level=spells_info.server_setting(server, "MAX_LEVEL"),
            trusts=bool(spells_info.server_setting(server, "ENABLE_TRUST_CASTING", 1)))
        return dict(out, char=char_id, jobs=self.db.all_jobs(char_id))

    def character(self, char_id=None):
        """(2.100.0) GET /api/me/character: the Character and Teleports pages of one of your characters: every job's
        level, gil, rank points, key items, everything in the bags, and which teleports are unlocked."""
        ids = [p["id"] for p in self.db.players()]
        if not ids:
            return {"char": None}
        char_id = char_id if char_id in ids else ids[0]
        c = self.db.char_stats(char_id)
        gil, blob = self.db.gil_and_keys(char_id)
        if self.key_names is None:
            self.key_names = guide_info.key_item_names(self.cfg.get("ffxi_client_dir") or "")
        keys = []
        for ki in teleports_info.key_items_held(blob):
            name = self.key_names.get(ki) or {}
            keys.append({"id": ki, "en": name.get("en") or "Key item #%d" % ki, "ja": name.get("ja") or ""})
        items = {}
        for iid, bag, count in self.db.bags(char_id):
            rec = items.get(iid)
            if rec is None:
                rec = items[iid] = {"id": iid, "en": self.nms.item_name(iid), "count": 0, "bags": [],
                                    "ja": (self.nms.items_ja.text(iid) or {}).get("name") or ""}
            rec["count"] += count
            rec["bags"].append({"bag": guide_info.BAGS.get(bag, "Bag %d" % bag), "n": count})
        for iid, slot in sorted(self.db.worn(char_id), key=lambda r: r[1]):
            if iid in items:
                items[iid].setdefault("worn", []).append(slot)
        by_name = lambda r: r["en"].lower()
        return {"char": char_id, "jobs": self.db.all_jobs(char_id), "gil": gil, "rank": c["rank"],
                "rankpoints": self.db.rank_points(char_id), "fame": self.fame(char_id),
                "keyitems": sorted(keys, key=by_name),
                "items": sorted(items.values(), key=by_name), "bags": guide_info.open_bags(*self.db.bag_slots(char_id)),
                "teleports": self.teleports.of(char_id, self.zone_open(), self.db.zones(), self.maps.region_names(),
                                               self.spot_on_map, self.floor_spot)}

    def fame(self, char_id):
        """(2.131.0) The Character page's fame: the database's points, as ranks by the server's own table."""
        try:
            points = self.db.fame(char_id)
        except Exception:               # (a server without one of these columns: the rest of the page still comes)
            points = None
        if points is None:
            return []
        points.update(fame_info.shared(points))
        server = self.paths["server"]
        soa = nms_info.content_on("soa", {k: spells_info.server_setting(server, k, d)
                                          for k, d in (("RESTRICT_CONTENT", 0), ("ENABLE_SOA", 1))})
        return fame_info.rows({k: {"points": v} for k, v in points.items()}, fame_ranks(server),
                              skip=() if soa else ("adoulin",))

    def bags(self, char_id=None):
        """(2.134.0) GET /api/me/bags: the quests that make your bag and Mog Safe bigger (world_monitor_bags.py)."""
        ids = [p["id"] for p in self.db.players()]
        if not ids:
            return {"char": None}
        char_id = char_id if char_id in ids else ids[0]
        g, server = self.guide_data(), self.paths["server"]
        settings = nms_info.read_settings(server)
        texts = []
        for path in commands_info.loaded_module_files(server):
            if not re.search(r"gobbiebag|moogle", os.path.basename(path)):
                continue
            text = stats_info._read(path)
            pre = re.search(r"Module:new\s*\([^,()]+,\s*xi\.pre\s*\(\s*xi\.expansion\.(\w+)", text)
            if pre and not nms_info.content_on(pre.group(1), settings):
                texts.append(text)
        old = bags_info.old_rules(texts)
        jeuno = (guide_info.log_ids(server)[0][1].get(3) or {}) if old["fame"] else {}
        old["fame"] = {(3, jeuno[name]): rank for name, rank in old["fame"].items() if name in jeuno}
        nation = self.db.char_stats(char_id).get("nation_id")
        return {"char": char_id, "lines": bags_info.page(
            self.db.bag_slots(char_id)[1], lambda log, qid: self.guide(char_id, "q", log, qid),
            lambda log, qid: (g["index"].scripts.get(("q", log, qid)) or {}).get("fame"), self.fame(char_id), nation, old)}

    def item_box(self, iid):
        """(2.102.0) GET /api/item/box?id=: an item as the game shows it, what it is used for and its crafts, by this
        server's own values where the database has them (world_monitor_item_book.py)."""
        settings = nms_info.read_settings(self.paths["server"])
        record = self.nms.items.record(iid)
        facts = book_info.client_facts(record) if record else {}
        try:
            facts.update(self.db.item_facts(iid))
            recipes, guilds = self.db.item_recipes(iid, lambda tag: nms_info.content_on(tag, settings))
        except Exception:               # (the database is away: what the client and the scripts say)
            recipes, guilds = [], []
        name = lambda i: {"en": self.nms.item_name(i), "ja": (self.nms.items_ja.text(i) or {}).get("name") or ""}
        uses = self.item_book.uses(iid, self.zone_open(), lambda exp: settings.get("ENABLE_" + exp, 1) != 0)
        if not (facts or uses or recipes):
            return None
        return book_info.item_box(iid, facts, self.nms.uses_rows(uses), book_info.craft_uses(iid, recipes, guilds, name),
                                  (self.nms.items.text(iid), self.nms.items_ja.text(iid)), self.nms.items.icon_png(iid))

    def zone_open(self):
        """(2.100.0) zone -> whether the area is part of this server: open, and its expansion on."""
        settings = nms_info.read_settings(self.paths["server"])
        listed, tags = self.nms._data().get("zones") or {}, self.teleports.expansions()

        def is_open(zid):
            if str(zid) in listed:
                return nms_info.zone_on(listed[str(zid)], settings)
            # (a town has no NMs, so it is not in their list)
            return settings.get("ENABLE_%s" % (tags.get(zid) or "").upper(), 1) != 0
        return is_open

    def teleport_marks(self, players):
        """(2.100.0) For the World map: {name: {mark: 1 unlocked, 0 not yet}} (world_monitor_teleports.marks)."""
        out = {}
        for p in players:
            try:
                out[p["name"]] = self.teleports.marks(p["name"], self.zone_open)
            except Exception as e:      # (the database is away: the marks keep their plain look)
                print("[world monitor] unlocked teleports: %s" % e, file=sys.stderr)
                break
        return out

    def story_name(self, kind, log, qid):
        """(English, Japanese) of a quest or mission."""
        self.stats()
        local, ids = (self.quest_local, self.quest_ids) if kind == "q" else (self.mission_local, self.mission_ids)
        en, ja = ((local or {}).get(log) or {}).get(qid) or ((ids or {}).get(log, {}).get(qid) or "", "")
        return en, ja

    def spot_on_map(self, zone, pos):
        """{"map", "c", "grid"} of a quest guide's spot (pos: x, height, north), {} where no map has it."""
        row = self.placed_players([{"zone": zone, "x": pos[0], "y": pos[1], "z": pos[2]}])[0]
        return {k: row[k] for k in ("map", "c", "grid") if k in row}

    def guide(self, char_id, kind, log, qid):
        """(2.73.0) One quest's or mission's guide for one of your characters (world_monitor_guide.build_guide)."""
        g = self.guide_data()
        self.stats()
        c = self.db.char_stats(char_id) if char_id else None
        state = {"done": False, "current": False, "at": None}
        prog = (self.stats()[1].of(char_id) or {}) if char_id else {}
        if c and kind == "q":
            rec = stats_info.decode_quests(c["quests"]).get(log) or {"done": [], "current": []}
            state["done"], state["current"] = qid in rec["done"], qid in rec["current"]
            state["at"] = ((prog.get("q") or {}).get("%d:%d" % (log, qid))) or None
        elif c and kind == "m":
            rec = stats_info.decode_missions(c["missions"]).get(log) or {"current": stats_info.NONE_MISSION, "flags": []}
            state["done"] = qid in stats_info.missions_done(log, rec, (self.mission_ids or {}).get(log) or {})
            state["current"] = rec.get("current") == qid and not state["done"]
            state["at"] = ((prog.get("m") or {}).get("%d:%d" % (log, qid))) or None
        script = g["index"].scripts.get((kind, log, qid))
        texts = (g["q_texts"] if kind == "q" else g["m_texts"]).get(log) or ({}, {})
        ja_text, en_text = guide_info.log_text(texts[0].get(qid)), guide_info.log_text(texts[1].get(qid))
        enums = g["enums"]
        item_ids = guide_info.item_ids(script, enums["item"])
        owned = self.db.owned_items(char_id, item_ids) if char_id else {}
        gil, keys = self.db.gil_and_keys(char_id) if char_id else (0, b"")
        en_items = self.nms.items
        # (drops only where you can go: an area that is open and whose expansion is on)
        settings = nms_info.read_settings(self.paths["server"])
        zones = self.nms._data().get("zones") or {}

        def zone_ok(zid):
            z = zones.get(str(zid))
            return True if z is None else nms_info.zone_on(z, settings)

        def item_name(iid):
            en = (en_items.text(iid) or {}).get("name") if en_items else None
            ja = (g["items_ja"].text(iid) or {}).get("name") or ""
            return en or self.nms.item_name(iid), ja

        return guide_info.build_guide(
            kind, log, qid, rec=script, title=self.story_name(kind, log, qid), state=state, texts=(ja_text, en_text),
            enums=enums, names={"item": item_name, "ki": lambda kid: g["ki_names"].get(kid),
                                "story": self.story_name},
            owned=owned, gil=gil, ki_owned=lambda kid: guide_info.has_key_item(keys, kid),
            item_sources=lambda iid: self.db.item_sources(iid, zone_ok), ki_sources=g["index"].ki_sources,
            shops=g["index"].shops,
            zone_names=self.db.zones(), npc_at=g["index"].npc_at, place=self.spot_on_map)

    def guide_wiki(self, kind, log, qid, lang, refresh=False):
        """(2.73.0) The walkthrough of a quest or mission from a wiki: BG Wiki (en) or FF11用語辞典 (ja)."""
        en, ja = self.story_name(kind, log, qid)
        wiki = self.guide_data()["wiki"]
        if lang == "ja":
            return wiki.page("ja", ja or en, None, refresh)
        return wiki.page("en", en, ("%s (Mission)" % en) if kind == "m" else None, refresh)

    def atlas_live(self, since=0):
        """What the World map shows live, asked every few seconds: the real players at their spots, every NM's state
        (the up ones placed on their area's map), the NM log since `since`, and which feeds the server writes."""
        live = read_live(self.paths["live"])
        server = self.status.server()
        server_up = server["up"] if server else None
        fresh = bool(live.get("ok")) and not live.get("stale") and server_up is not False
        players = self.placed_players(live.get("players") or [], walking=True) if fresh else []
        nml = self.nms_live()
        rows = atlas_info.nm_rows(self.nms._data().get("nms") or [], nml.get("states") or {})
        ups = [r for r in rows if r["s"] == "up" and r.get("x") is not None and r.get("z") is not None]
        maps = self.maps if self.maps.available() else None
        for r, p in zip(ups, maps_info.place_players([{"zone": r["zone"], "x": r["x"], "z": r["z"]} for r in ups], maps)):
            if p.get("c"):
                r["map"], r["c"] = p["map"], p["c"]
        events = self.nms.events(since, atlas_info.LIVE_EVENTS)
        recent = []
        try:
            store = self.atlas_store()
            store.ingest()
            recent = store.names()[:8]
        except Exception as e:
            print("[world monitor] travel log: %s" % e, file=sys.stderr)
        last = [] if players else self.last_seen()     # (2.83.0) where you were, while you are logged out
        feats = self.features()
        live_info = {k: live.get(k) for k in ("ok", "reason", "age", "stale", "time")}
        if server_up is False:
            live_info.update({"ok": False, "reason": "the server is stopped"})
        return {"v": 1, "version": VERSION, "now": int(time.time()), "server_up": server_up, "live": live_info,
                "players": players, "last": last, "recent": recent, "nms": rows, "nm_live": nml.get("live"), "events": events["events"],
                "history": events.get("history"),
                "features": {k: feats.get(k) for k in ("world_status", "nm_status", "nm_events", "player_trail")},
                "addon": {"pending": self.addon_state().get("pending")}, "maps": maps is not None,
                "travel": self.travel_of(players or last), "teleports": self.teleport_marks(players or last)}

    def travel_of(self, players):
        """(2.98.0) For the World map's "Suggest route": {name: what gets that character about} (world_monitor_travel)."""
        out = {}
        for p in players:
            try:
                ways = self.travel.of(p["name"])
            except Exception as e:      # (the database is away: the page shows walking and ships)
                print("[world monitor] suggested routes: %s" % e, file=sys.stderr)
                break
            if ways:
                out[p["name"]] = ways
        return out

    def atlas_kills(self):
        """The newest kill of each NM, from the NM history (kept for ever)."""
        self.nms.sync_history()
        hist = self.nms.history or nms_info.load_history(self.nms.history_path)
        return atlas_info.last_kills(hist, self.nms._id_keys()[1])

    def atlas_trail(self, name, t0, t1, with_events=False):
        """Where a player went (Store.trail); with the NM events, each drop also carries its item's name ("itemName"),
        for the World map's "NMs you beat" list (2.61.0). (2.99.0) Where the straight line between two points would
        cross a wall, the corners of the way round are added (world_monitor_walk.py)."""
        out = self.atlas_store().trail(name, t0, t1, with_events=with_events, heights=True)
        out["segs"] = self.walker.trail(out["segs"], self.floor_spot)
        drops = [e for e in out.get("nm") or [] if e.get("e") == "drop" and e.get("item")]
        if drops:
            slugs, names = self.nms._slug_of_item(), {}
            for e in drops:
                if e["item"] not in names:
                    try:
                        names[e["item"]] = self.nms.item_name(e["item"], slugs)
                    except Exception:   # (a name is a help: the drop still shows its icon without one)
                        names[e["item"]] = None
                if names[e["item"]]:
                    e["itemName"] = names[e["item"]]
        return out

    def floor_spot(self, zone, floor, x, z):
        """Where a game position lands on one floor's 512 x 512 map: (px, py), or (None, None)."""
        m = next((m for m in self.maps.maps_of(zone) if m["map"] == floor), None)
        px, py = maps_info.to_pixel(m, x, z) if m else (-1, -1)
        return (round(px, 1), round(py, 1)) if 0 <= px < 512 and 0 <= py < 512 else (None, None)

    def atlas_nm(self, zone, name):
        """One NM's kills, drops and your deaths to it (by its area and name), for its card on the World map, and
        (2.37.0) how it comes out with this server's rules (beside "Not up")."""
        nms = self.nms._data().get("nms") or []
        i = self.nms._nm_index().get((zone, name))
        if i is None:
            return None
        out = self.nms.history_of(nms[i])
        try:
            out.update(self.nms.how_of(nms[i]))
        except Exception:       # the words are a help: the history still answers without them
            pass
        return out


def make_handler(monitor):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):     # quiet: the page asks every 5 s
            pass

        def send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store", framed=False):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                                        "img-src 'self' data: https://static.wikia.nocookie.net; frame-ancestors %s"
                             % ("'self'" if framed else "'none'"))   # (2.34.0) the atlas opens in the World map tab's frame
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            try:
                if url.path == "/api/world":
                    return self.send(200, monitor.world())
                if url.path.startswith("/api/guide"):         # (2.73.0) the My stats tab's quest guide
                    return self.guide_get(url)
                if url.path in ("/api/me", "/api/me/maps", "/api/me/magic", "/api/me/character", "/api/me/bags"):   # (2.70.0) the My stats tab's pages
                    try:
                        cid = int((parse_qs(url.query).get("char") or ["0"])[0])
                    except ValueError:
                        cid = 0
                    page = {"/api/me": monitor.me, "/api/me/maps": monitor.magic_maps,
                            "/api/me/magic": monitor.magic, "/api/me/bags": monitor.bags}.get(url.path, monitor.character)
                    return self.send(200, page(cid or None))
                if url.path.startswith("/api/atlas/"):        # (2.31.0) the World map's live data and history
                    return self.atlas_get(url)
                if url.path == "/api/online":                 # (2.91.0) the Live Players tab
                    return self.send(200, monitor.online_report())
                if url.path == "/api/online/job":
                    q = parse_qs(url.query)
                    png = online_info.job_icon(monitor.cfg.get("ashita_dir"), (q.get("set") or [""])[0], (q.get("job") or [""])[0])
                    return self.send(200, png, "image/png", "max-age=86400") if png else self.send(404, {"error": "no such icon"})
                if url.path == "/api/update":
                    return self.send(200, monitor.updater.status())
                if url.path == "/api/program":
                    return self.send(200, monitor.program())
                if url.path == "/api/lan":                    # (2.118.0) the top bar's Other PCs
                    return self.send(200, monitor.lan.report()) if monitor.lan else self.send(404, {"error": "not here"})
                if url.path == "/api/intro":                  # (2.119.0) what the page still has to introduce
                    return self.send(200, monitor.intro.report()) if monitor.intro else self.send(404, {"error": "not here"})
                if url.path == "/api/perf":
                    q = parse_qs(url.query)
                    try:
                        hours = min(168, max(1, int((q.get("hours") or ["2"])[0])))
                    except ValueError:
                        return self.send(400, {"error": "bad hours"})
                    return self.send(200, monitor.perf.report(hours))
                if url.path == "/api/ai/activity":
                    q = parse_qs(url.query)
                    try:
                        hours = min(168, max(1, int((q.get("hours") or ["2"])[0])))
                    except ValueError:
                        return self.send(400, {"error": "bad hours"})
                    return self.send(200, monitor.activity.report(hours))
                if url.path == "/api/ai":
                    return self.send(200, monitor.status.read()["ai"])
                if url.path == "/api/commands":
                    return self.send(200, monitor.commands())
                if url.path == "/api/party":
                    return self.send(200, monitor.party())
                if url.path == "/api/nms":
                    return self.send(200, monitor.nms.catalogue())
                if url.path == "/api/nms/lists":
                    return self.send(200, monitor.nms.lists())
                if url.path == "/api/nms/live":
                    return self.send(200, monitor.nms_live())
                if url.path == "/api/server/control":
                    return self.send(200, monitor.control.report(monitor.status.server()))
                if url.path == "/api/server/patch":
                    return self.send(200, monitor.control.version.patch())
                if url.path == "/api/nms/checklist":
                    return self.send(200, monitor.nms.checklist())
                if url.path == "/api/nms/events":
                    try:
                        since = int((parse_qs(url.query).get("since") or ["0"])[0])
                    except ValueError:
                        return self.send(400, {"error": "since must be a number"})
                    return self.send(200, monitor.nms.events(since))
                if url.path == "/api/area":
                    try:
                        zone = int((parse_qs(url.query).get("zone") or [""])[0])
                    except ValueError:
                        return self.send(400, {"error": "zone must be a number"})
                    return self.send(200, monitor.area_bots(zone))
                if url.path in ("/api/nms/area", "/api/map"):
                    q = parse_qs(url.query)
                    try:
                        key = int((q.get("zone" if url.path == "/api/nms/area" else "file") or [""])[0])
                    except ValueError:
                        return self.send(400, {"error": "bad number"})
                    if url.path == "/api/nms/area":
                        return self.send(200, monitor.nms.area(key))
                    known = {m["file"] for maps in monitor.maps.table.values() for m in maps} | {maps_info.WORLD_FILE, maps_info.EAST_FILE}
                    # (2.16.0) the picture the game shows (an HD pack's when one has it); size=512 for the small maps
                    size = (q.get("size") or [""])[0]
                    if size not in ("", str(maps_info.Maps.SMALL)):
                        return self.send(400, {"error": "size can only be %d" % maps_info.Maps.SMALL})
                    data = monitor.maps.shown_png(key, int(size) if size else None) if key in known else None
                    if data is None:
                        return self.send(404, b"no such map", "text/plain; charset=utf-8")
                    return self.send(200, data, "image/png", "max-age=86400")
                if url.path in ("/api/nms/detail", "/api/nms/photo"):
                    try:
                        idx = int((parse_qs(url.query).get("i") or [""])[0])
                    except ValueError:
                        return self.send(400, {"error": "bad number"})
                    if url.path == "/api/nms/detail":
                        row = monitor.nms.detail(idx)
                        return self.send(200, row) if row else self.send(404, {"error": "no such NM"})
                    return self.send(200, monitor.nms.photo(idx) or {"src": None})
                if url.path == "/api/item/box":               # (2.102.0) an item of the Character page's bags
                    iid = (parse_qs(url.query).get("id") or [""])[0]
                    box = monitor.item_box(int(iid)) if iid.isdecimal() and 0 < int(iid) < 65535 else None
                    return self.send(200, box) if box else self.send(404, {"error": "no such item"})
                if url.path == "/api/item/icon":
                    try:
                        item_id = int((parse_qs(url.query).get("id") or [""])[0])
                    except ValueError:
                        return self.send(400, {"error": "bad number"})
                    data = monitor.nms.items.icon_png(item_id) if 0 < item_id < 65536 else None
                    if data is None:
                        return self.send(404, b"no icon", "text/plain; charset=utf-8")
                    return self.send(200, data, "image/png", "max-age=86400")
                if url.path == "/api/regions":      # (2.10.1) {English region name: Japanese} from the game client
                    return self.send(200, monitor.maps.region_names())
                if url.path == "/api/areas":        # (2.10.0) {zone id: {"en", "ja"}} from the game client
                    return self.send(200, {str(k): v for k, v in monitor.maps.area_names().items()})
                if url.path == "/api/logo":
                    q = parse_qs(url.query)
                    key = (q.get("exp") or [""])[0]
                    data = monitor.maps.logo(key, (q.get("lang") or ["ja"])[0])
                    if data is None:
                        return self.send(404, b"no such logo", "text/plain; charset=utf-8")
                    return self.send(200, data, "image/png", "max-age=86400")
                if url.path == "/api/news":
                    return self.send(200, monitor.news())
                if url.path == "/api/bots/stage":             # (2.135.0) the Bots tab's Watch view
                    zone = (parse_qs(url.query).get("zone") or [""])[0]
                    return self.send(200, monitor.stage(int(zone))) if zone.isdecimal() else self.send(400, {"error": "zone must be a number"})
                if url.path == "/api/bots/side":
                    favs = [int(x) for x in (parse_qs(url.query).get("favs") or [""])[0].split(",") if x.isdecimal()][:30]
                    return self.send(200, monitor.bots_side(favs))
                if url.path == "/api/bots/team":
                    return self.send(200, monitor.bots_team())
                if url.path == "/api/bot":
                    q = parse_qs(url.query)
                    try:
                        cid = int((q.get("id") or ["0"])[0])
                    except ValueError:
                        return self.send(400, {"error": "bad id"})
                    row = monitor.bot(cid)
                    return self.send(200, row) if row else self.send(404, {"error": "no such bot"})
            except Exception as e:      # keep the page alive; say what went wrong
                print("[world monitor] %s: %s" % (url.path, e), file=sys.stderr)
                return self.send(500, {"error": str(e)})

            if url.path == "/atlas":
                return self.redirect("/atlas/")
            if url.path.startswith("/atlas/"):
                return self.atlas_file(url.path[len("/atlas/"):])
            name = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
            path = os.path.normpath(os.path.join(PAGE_DIR, name))
            if not path.startswith(PAGE_DIR + os.sep) or not os.path.isfile(path):
                return self.send(404, b"not found", "text/plain; charset=utf-8")
            with open(path, "rb") as f:
                return self.send(200, f.read(), STATIC_TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))

        def redirect(self, where):
            self.send_response(301)
            self.send_header("Location", where)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def atlas_file(self, rel):
            """(2.31.0) The atlas's page (atlas/public); its area maps and item icons from the game client."""
            want = atlas_info.map_request(rel)
            if want is not None:
                data = atlas_info.area_map_png(monitor.maps, *want)
                return self.send(200, data, "image/png", "max-age=300") if data else self.send(404, b"no such map", "text/plain; charset=utf-8")
            item = atlas_info.icon_request(rel)
            if item is not None:
                data = monitor.nms.items.icon_png(item)
                return self.send(200, data, "image/png", "max-age=86400") if data else self.send(404, b"no icon", "text/plain; charset=utf-8")
            path = atlas_info.atlas_path(rel)
            if path is None:
                return self.send(404, b"not found", "text/plain; charset=utf-8")
            ext = os.path.splitext(path)[1].lower()
            cache = "max-age=86400" if rel.startswith(("tiles/", "game/pics/")) else "no-cache"
            with open(path, "rb") as f:
                return self.send(200, f.read(), atlas_info.STATIC_TYPES.get(ext, "application/octet-stream"), cache, framed=True)

        def guide_get(self, url):
            """(2.73.0) /api/guide?char&kind&log&id, /api/guide/wiki?kind&log&id&lang[&refresh=1], /api/guide/img?u="""
            q = parse_qs(url.query)

            def num(key):
                try:
                    return int((q.get(key) or [""])[0])
                except ValueError:
                    return None

            if url.path == "/api/guide/img":
                got = monitor.guide_data()["wiki"].image((q.get("u") or [""])[0])
                if not got:
                    return self.send(404, b"no picture", "text/plain; charset=utf-8")
                return self.send(200, got[0], got[1], "max-age=604800")
            kind, log, qid = (q.get("kind") or [""])[0], num("log"), num("id")
            if kind not in ("q", "m") or log is None or qid is None:
                return self.send(400, {"error": "kind (q or m), log and id are needed"})
            if url.path == "/api/guide/wiki":
                lang = "ja" if (q.get("lang") or [""])[0] == "ja" else "en"
                return self.send(200, monitor.guide_wiki(kind, log, qid, lang, (q.get("refresh") or [""])[0] == "1"))
            if url.path == "/api/guide":
                return self.send(200, monitor.guide(num("char"), kind, log, qid))
            return self.send(404, {"error": "no such route"})

        def atlas_get(self, url):
            q = parse_qs(url.query)

            def num(key, default=None):
                try:
                    return int(float((q.get(key) or [""])[0]))
                except ValueError:
                    return default

            name = (q.get("name") or [""])[0] or None
            if url.path == "/api/atlas/live":
                return self.send(200, monitor.atlas_live(num("since", 0) or 0))
            store = monitor.atlas_store()
            store.ingest()
            if url.path == "/api/atlas/sessions":
                return self.send(200, {"names": store.names(), "sessions": store.sessions(name), "kept": store.kept()})
            if url.path == "/api/atlas/trail":
                if not name:
                    return self.send(400, {"error": "name is needed"})
                t1 = num("to") or atlas_info.FAR_T
                return self.send(200, monitor.atlas_trail(name, num("from", 0) or 0, t1, with_events=(q.get("events") or [""])[0] == "1"))
            if url.path == "/api/atlas/heat":
                if not name:
                    return self.send(400, {"error": "name is needed"})
                zone = num("zone", -1)
                heat = store.heat_of(name, zone if zone is not None and zone >= 0 else None)
                if num("rev", 0) == heat["rev"]:
                    return self.send(200, {"same": True, "rev": heat["rev"]})
                return self.send(200, heat)
            if url.path == "/api/atlas/kills":
                return self.send(200, monitor.atlas_kills())
            if url.path == "/api/atlas/nm":
                row = monitor.atlas_nm(num("zone", -1), (q.get("name") or [""])[0])
                return self.send(200, row) if row is not None else self.send(404, {"error": "no such NM"})
            return self.send(404, {"error": "no such route"})

        def do_POST(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if 0 < length <= 16384 else b""
            if url.path == "/api/atlas/clear":     # (2.31.0) the World map's "Clear my history"
                if not page_allowed(self.headers, self.server.server_address[1], "atlas"):
                    return self.send(403, {"error": "only the World map on this PC can clear the history"})
                if not monitor.atlas_store().clear():
                    return self.send(409, {"error": "another World monitor on this PC keeps the history: clear it there"})
                return self.send(200, {"ok": True})
            if url.path == "/api/atlas/forget":    # (2.68.0) a session's Forget: {"name", "from", "to"}
                if not page_allowed(self.headers, self.server.server_address[1], "atlas"):
                    return self.send(403, {"error": "only the World map on this PC can change the history"})
                try:
                    body = json.loads(raw.decode("utf-8") or "{}") or {}
                    name, t0, t1 = str(body["name"]), int(body["from"]), int(body["to"])
                except (ValueError, KeyError, TypeError):
                    return self.send(400, {"error": "name, from and to are needed"})
                if not name or t1 < t0:
                    return self.send(400, {"error": "name, from and to are needed"})
                try:
                    gone = monitor.atlas_store().forget(name, t0, t1)
                except ValueError as e:
                    return self.send(409, {"error": str(e)})
                if gone is False:
                    return self.send(409, {"error": "another World monitor on this PC keeps the history: forget it there"})
                return self.send(200, {"ok": True, "points": gone})
            if url.path == "/api/online":           # (2.91.0) the Live Players tab's settings: {share, name, anon, board, every, me}
                if not page_allowed(self.headers, self.server.server_address[1], "online"):
                    return self.send(403, {"error": "only the World map on this PC can change what is shared"})
                try:
                    monitor.online.change(json.loads(raw.decode("utf-8") or "null"))
                except ValueError as e:         # (also bad JSON)
                    return self.send(400, {"error": str(e)})
                except OSError as e:
                    return self.send(500, {"error": "the settings could not be saved: %s" % e})
                return self.send(200, monitor.online_report())
            if url.path == "/api/lan" and monitor.lan:      # (2.118.0) {"on"}: other PCs may view the page, or not
                if not page_allowed(self.headers, self.server.server_address[1], "lan"):
                    return self.send(403, {"error": "only the World monitor page on this PC can change this"})
                try:
                    return self.send(200, monitor.lan.change(json.loads(raw.decode("utf-8") or "null")))
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
                except OSError as e:
                    return self.send(500, {"error": "the setting could not be saved: %s" % e})
            if url.path == "/api/intro" and monitor.intro:  # (2.119.0) {"seen": [...]} or {"done": true}: introduced
                if not page_allowed(self.headers, self.server.server_address[1], "intro"):
                    return self.send(403, {"error": "only the World monitor page on this PC can change this"})
                try:
                    return self.send(200, monitor.intro.change(json.loads(raw.decode("utf-8") or "null")))
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
                except OSError as e:
                    return self.send(500, {"error": "it could not be saved: %s" % e})
            if url.path == "/api/nms/checklist":
                if not page_allowed(self.headers, self.server.server_address[1], "checklist"):
                    return self.send(403, {"error": "only the World monitor page on this PC can change the checklist"})
                try:
                    return self.send(200, monitor.nms.mark(json.loads(raw.decode("utf-8") or "null")))
                except ValueError as e:      # (also bad JSON)
                    return self.send(400, {"error": str(e)})
                except OSError as e:
                    print("[world monitor] checklist: %s" % e, file=sys.stderr)
                    return self.send(500, {"error": "the checklist could not be saved: %s" % e})
            if url.path == "/api/addon/restart":    # (2.66.0) the add-on banner's Restart add-on: {"confirm"}
                if not page_allowed(self.headers, self.server.server_address[1], "server"):
                    return self.send(403, {"error": "only the World monitor page on this PC can restart the map server"})
                try:
                    body = json.loads(raw.decode("utf-8") or "{}") or {}
                except ValueError:
                    return self.send(400, {"error": "bad request"})
                try:
                    result = monitor.restart_addon(confirmed=bool(body.get("confirm")))
                except Exception as e:
                    print("[world monitor] %s: %s" % (url.path, e), file=sys.stderr)
                    return self.send(500, {"error": str(e)})
                return self.send(200 if result.get("ok") else 409, result)
            if url.path in ("/api/server/start", "/api/server/stop", "/api/server/restart", "/api/server/program"):
                # (2026-12-03) the Server tab's Start / Stop buttons (world_monitor_control.py)
                if not page_allowed(self.headers, self.server.server_address[1], "server"):
                    return self.send(403, {"error": "only the World monitor page on this PC can start or stop the server"})
                try:
                    body = json.loads(raw.decode("utf-8") or "{}") or {}
                except ValueError:
                    return self.send(400, {"error": "bad request"})
                server = monitor.status.server()
                try:
                    if url.path == "/api/server/program":       # one game server: {"name", "action": start|stop|restart}
                        name, action = str(body.get("name") or ""), body.get("action")
                        if action == "start":
                            result = monitor.control.start_one(name, server)
                        elif action == "stop":
                            result = monitor.control.stop_one(name, server, confirmed=bool(body.get("confirm")))
                        elif action == "restart":
                            result = monitor.control.restart_one(name, server, confirmed=bool(body.get("confirm")))
                        else:
                            return self.send(400, {"error": "action must be start, stop or restart"})
                    elif url.path == "/api/server/start":
                        result = monitor.control.start(server)
                    elif url.path == "/api/server/restart":
                        result = monitor.control.restart(server, confirmed=bool(body.get("confirm")))
                    else:
                        result = monitor.control.stop(server, confirmed=bool(body.get("confirm")))
                except Exception as e:
                    print("[world monitor] %s: %s" % (url.path, e), file=sys.stderr)
                    return self.send(500, {"error": str(e)})
                return self.send(200 if result.get("ok") else 409, result)
            if url.path == "/api/ai/model":     # (2.11.0) the Local AI tab's Load / Unload: {"action", "name"}
                if not page_allowed(self.headers, self.server.server_address[1], "ai"):
                    return self.send(403, {"error": "only the World monitor page on this PC can load or unload models"})
                try:
                    body = json.loads(raw.decode("utf-8") or "{}") or {}
                    action, name = body.get("action"), body.get("name")
                except (ValueError, AttributeError):
                    return self.send(400, {"error": "bad request"})
                if action not in ("load", "unload", "start", "stop"):
                    return self.send(400, {"error": "action must be load, unload, start or stop"})
                # (2.13.0) start / (2.14.0) stop: Ollama itself
                if action == "start":
                    result = monitor.status.start_ollama()
                elif action == "stop":
                    result = monitor.status.stop_ollama()
                else:
                    result = monitor.status.act(action, name)
                return self.send(200 if result.get("ok") else 409, result)
            if url.path == "/api/update":       # (2.6.0) {"action": "check" | "apply"}
                if not page_allowed(self.headers, self.server.server_address[1], "update"):
                    return self.send(403, {"error": "only the World monitor page on this PC can update it"})
                try:
                    action = (json.loads(raw.decode("utf-8") or "{}") or {}).get("action")
                except ValueError:
                    return self.send(400, {"error": "bad request"})
                if action == "check":
                    return self.send(200, monitor.updater.check())
                if action != "apply":
                    return self.send(400, {"error": "action must be check or apply"})
                result = monitor.updater.apply()
                if result.get("ok"):
                    monitor.restart_error = None
                    monitor.restart_wanted.set()        # the new files run in a fresh copy (it installs the add-on too)
                return self.send(200 if result.get("ok") else 409, result)
            if url.path != "/api/restart":
                return self.send(404, {"error": "not found"})
            if not restart_allowed(self.headers, self.server.server_address[1]):
                return self.send(403, {"error": "only the World monitor page on this PC can restart it"})
            monitor.restart_error = None
            monitor.restart_wanted.set()
            return self.send(202, {"restarting": True, "pid": os.getpid()})

    return Handler


class PageServer(ThreadingHTTPServer):
    # (2.91.0) the World map asks for dozens of files at once; with the usual queue of 5 a busy moment (reading map
    # pictures) refused some of them and the map stayed empty until a reload
    request_queue_size = 128
    # (2.93.1) Python asks for SO_REUSEADDR, with which Windows lets two programs listen on one port: a second monitor ran
    # unseen beside the first. Elsewhere it only means a port just let go of can be taken again
    allow_reuse_address = os.name != "nt"


def monitor_answers(port):
    """True when a World monitor (not another program) answers on the port."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/program" % port, timeout=3) as res:
            return "version" in json.loads(res.read())
    except (OSError, ValueError, http.client.HTTPException):
        return False


def take_port(port, handler, wait=TAKE_PORT_WAIT_S):
    """(2.93.1) The page's server on `port`, or None when another World monitor has it: this copy is not needed. OSError
    when another program keeps the port."""
    end = time.time() + wait
    while True:
        try:
            return PageServer(("127.0.0.1", port), handler)
        except OSError:
            if monitor_answers(port):
                return None
            if time.time() >= end:
                raise
        time.sleep(0.2)


def _stop_on_restart(monitor, httpd):
    monitor.restart_wanted.wait()
    time.sleep(0.3)             # the page gets its answer first
    httpd.shutdown()


def install_addon(server):
    """Installs or updates the server add-on in the game server folder from config.json (server_dir). Returns
    {"ok", "message", "changed"} for the page; a server_dir that is not a game server folder is said in words."""
    if not os.path.isfile(os.path.join(server, "modules", "init.txt")):
        return {"ok": False, "changed": [],
                "message": ("The game server folder was not found, so the server add-on could not be installed: %s "
                            "(server_dir in the kit's config.json). Set it to the folder the launcher starts the server "
                            "from." % server)}
    try:
        code, message, changed = addon_info.ensure(server)
    except Exception as e:
        return {"ok": False, "changed": [], "message": "The server add-on could not be installed in %s: %s" % (server, e)}
    return {"ok": code in (0, 1), "message": message, "changed": changed}


def self_check(here=None):
    """(2.80.2) --self-check: imports every module of this copy with the Python that runs it, compiles its other
    scripts, prints one line and ends. The updater runs a downloaded version this way before it puts it in place, so a
    module the launcher's Python lacks (html.parser broke 2.76.0 there) or a feature of a newer Python shows before
    the swap, not after it. Any error ends it with a traceback and a non-zero code."""
    here = here or os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    names = sorted(f[:-3] for f in os.listdir(here) if f.startswith("world_monitor_") and f.endswith(".py"))
    for name in names:
        importlib.import_module(name)
    for f in sorted(os.listdir(here)):
        if f.endswith(".pyw"):
            with open(os.path.join(here, f), encoding="utf-8") as src:
                compile(src.read(), f, "exec")
    print("World monitor %s self-check: ok (%d modules, Python %s)" % (VERSION, len(names) + 1,
                                                                       platform.python_version()), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="World monitor: what the bot players are doing (a local web page).")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="do not open the page in a browser")
    ap.add_argument("--kit", help="the XI: Forever Offline kit folder (config.json, logs); found by itself when left out")
    ap.add_argument("--no-addon", action="store_true",
                    help="do not install or update the server add-on in the game server (world_monitor_addon.py)")
    ap.add_argument("--self-check", action="store_true",
                    help="import every module with this Python and end (the updater checks a new version this way)")
    args = ap.parse_args(argv)
    if args.self_check:
        return self_check()
    if args.kit:
        paths.set_kit(args.kit)
    if not os.path.exists(paths.kit_file("config.json")):
        print("World monitor: no config.json in %s. Start it with --kit <the kit folder>, or set XIFO_KIT." % paths.kit_dir(),
              file=sys.stderr, flush=True)
        return 2

    url = "http://127.0.0.1:%d/" % args.port

    def already_running():
        print("World monitor: one is running already: %s" % url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    if port_answers(args.port) and monitor_answers(args.port):      # (2.93.1; take_port settles two starts at once)
        return already_running()
    cfg = load_config()
    addon_result = None
    if not (args.no_addon or os.environ.get("XIFO_WM_NO_ADDON") == "1"):     # (the tests' real starts set it)
        # (2.3.0) the live feeds come from the server add-on: installed or brought up to date at every start, so it
        # always matches this monitor (the map server loads it at its next start)
        addon_result = install_addon(server_paths(cfg)["server"])
        print("World monitor: %s" % addon_result["message"], flush=True)
    monitor = Monitor(cfg)
    monitor.addon_result = addon_result
    try:
        httpd = take_port(args.port, make_handler(monitor))     # (before anything is written or sent)
    except OSError as e:
        print("World monitor: port %d is used by another program (%s). Close it, or start the monitor on another port "
              "(--port)." % (args.port, e), file=sys.stderr, flush=True)
        return 1
    if httpd is None:
        return already_running()
    monitor.lan = lan_info.Lan(args.port, make_handler(monitor), PageServer, paths.store("lan.json"))    # (2.118.0)
    monitor.lan.start()
    monitor.intro = intro_info.Intro(VERSION, paths.kit_file("logs", "world_monitor_intro.json"),      # (2.119.0)
                                     paths.kit_file("logs", "world_monitor.log"), paths.kit_file("logs", "world_monitor_updates"))
    monitor.perf.rewrite()          # (keeps the readings file to its last few days)
    monitor.perf.start()
    monitor.status.start()
    threading.Thread(target=monitor.warm_commands, daemon=True).start()    # (2.10.7) the Commands tab ready to open
    threading.Thread(target=monitor.warm_nms, daemon=True).start()         # (2.10.8) and the NMs tab
    threading.Thread(target=monitor.warm_atlas, daemon=True).start()       # (2.31.0) the travel log's backlog
    threading.Thread(target=monitor.stats_loop, daemon=True).start()       # (2.70.0) kills and dates for My stats
    threading.Thread(target=monitor.online.loop, daemon=True).start()      # (2.91.0) sharing with other players, if on
    threading.Thread(target=monitor.warm_guide, daemon=True).start()       # (2.121.2) a mission's guide ready to open
    print("World monitor %s: %s  (Ctrl+C to stop)" % (VERSION, url), flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    while True:
        # (2026-12-03) Restart monitor on the page: this copy lets go of the port, a fresh copy takes it, and this
        # one ends; if the fresh copy does not come up, this one takes the port back and the page says why
        threading.Thread(target=_stop_on_restart, args=(monitor, httpd), daemon=True).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            monitor.save_atlas()
            return 0
        httpd.server_close()
        monitor.lan.stop()          # (the fresh copy opens the page to other PCs again)
        if not monitor.restart_wanted.is_set():
            monitor.save_atlas()
            return 0
        monitor.restart_wanted.clear()
        print("World monitor: restarting on port %d" % args.port, flush=True)
        monitor.save_atlas(release=True)    # (2.42.1) the fresh copy writes the travel history from its start
        error = hand_over(args.port)
        if error is None:
            os._exit(0)         # the fresh copy answers; end at once (sampler threads, open requests)
        monitor.restart_error = error
        httpd = take_port(args.port, make_handler(monitor))
        if httpd is None:       # (2.93.1) another copy came up meanwhile, such as the launcher's
            os._exit(0)
        monitor.lan.start()
        print("World monitor: restart failed, carrying on: %s" % error, file=sys.stderr, flush=True)


if __name__ == "__main__":
    sys.exit(main())
