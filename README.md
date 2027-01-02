<img src="world_monitor/icon-128.png" width="96" height="96" align="right" alt="">

# XIFO World Monitor

**See your whole offline world at a glance.** A local web page for [XI: Forever Offline](https://github.com/Hurami89/xi-forever-offline)
that shows what is happening while you play: hundreds of bot adventurers and what each one is doing, every notorious
monster and its timers, your server's programs and performance, the local AI, and every in-game command.

![Bots tab: 370 bot players online by region on the map of Vana'diel, your area's own map (Selbina) with every bot where it stands, the bot list, what they are doing and the world news](docs/screenshots/bots.png)

It runs on your own PC at `http://127.0.0.1:8870/` and refreshes itself every few seconds. Nothing outside this PC can
open it, unless you turn on **Other devices** in the top bar: then phones, tablets and other PCs on your home network can open it too, at the
address shown there. They can look but not change anything. There is no password, so turn it off on a public network.

## What you can see

The page opens on the tab you had open last. After an update, a popup introduces the big features that are newer than the
version you had, each with a moving example and once only. (`http://127.0.0.1:8870/whats-new.html` shows how that looks for
someone from three older versions.)

### Live Players

![Live Players tab: other players on a dimmed map of Vana'diel with their job icons, names and what they are doing, who is online now by area, job and level, and the list of players](docs/screenshots/players.png)

The first tab: see the other people who are playing XI: Forever Offline, and let them see you. **It is off until you turn
it on**: choose **On, show me**. Everyone stays in their own world: you can't meet, party or trade. After the update a
popup shows what it looks like, with made-up players; **See an example** on the tab opens it again. Your choice is kept:
once you turned sharing on or off, the popup does not come up again. The switch in the top bar shows whether you are
sharing, on every tab, and turns it on or off.

- **The map**: each player's job icon with a coloured dot for what they are doing (fighting, resting, travelling, in
  town, crafting, fishing, away), the level and name of everyone online, and you in gold. Untick **Level badges** to
  hide the levels. Who is online outside the part you look at has a tag at the edge
  of the map, pointing their way; click it to go there. Drag to move, scroll to zoom, point at a
  player for more. Zoomed far out, crowded regions show a count. A player who logs out, or misses two syncs, turns grey.
  The job icons are your own XIUI add-on's when you have it, else plain symbols. The bots of your own world
  show too, smaller than players, and grow as you zoom in; untick **Bots in my world** to hide them. Tick **Online
  only** to leave out who is offline, on the map and in the list.
- **Arriving and leaving**: the map shows who comes and goes. Players get a magic circle and a short tag, blue
  arriving and orange leaving; your bots a small warp light. It plays on logging in or out, sharing off, and turning
  up in an area that does not connect to the last one (a Warp or Teleport). Walking or riding into the next area, or a
  boat or airship, shows none. With animations turned off in Windows there is none either.
- **Offline now**: who logged out within the last day, in a list of their own with when they were last active, and grey
  on the map at their last place. After a day without playing they are gone.
- **Most online at the same time**: the highest number in the last 24 hours and ever, among those who share.
- **The graph**: players online over the last 24 hours, 7 days or 30 days, with everyone who has ever shared in grey.
  The 24 hours also show the usual number at each hour of the day and the busiest one, in your own time. Above it: who
  shared for the first time today.
- **Records**: most time online, longest single visit, what people do, favourite areas and jobs, and hours played
  together. Who is playing now is marked; click the name to find them on the map.
- **Online now**: how many play, the busiest areas, the jobs and levels, and a list to search, grouped by
  what they are doing (fighting, resting, in town and so on) or ordered by level, name, area or latest news.
- **What is sent**, only while sharing is on and you are in the game: a name (your character's, one you type, or
  none), job, levels, area, your position rounded to 10 yalms, what you are doing, whether you want to be in the records,
  and a random code made on your PC.
  The tab shows it word for word. When you log out, your last place stays on the others' map in grey for up to a day;
  turning sharing off takes you off at once.
- **How often**: every 1, 5, 15, 30 or 60 minutes, as you like; less often for everyone while many people play.
- **The shared service** is a small program in this project ([online-service/](online-service/README.md)). It keeps one
  row for each player, deleted a day after they last played, and no IP addresses. For the graph and the records it also
  keeps counts without names, a scrambled code of everyone who has ever shared, and, unless you untick **Show me in the
  records**, your name, job, level, time online and longest visit until you untick it or turn sharing off.

### Bots

**Watch** shows the world as it lives. A camera goes to the liveliest place by itself: a hard fight, a level up, a
knockout, a catch. You see the bots on the area's map, the monster they fight with its level and health, and what they say.

- **Choose what to see.** Click a party, a region or a bot, or **Next scene**. **Stay here** keeps the camera in its place.
- **Right-click a party or a bot** for a route to it from where you are, or to see its spot on the World map. The route
  goes to where it stands at that moment.
- **Around the camera:** the world map with what happens where, every party and the monster it fights, the bots' stories,
  the day's boards (the most dangerous areas, the race to level 75, the linkshells), and who grew while you were away.
- **Parties by area.** Each party with its leader's name, under the area it is in. **Busiest** puts the hardest fights on top.
- **Fishing and crafting.** What each bot caught and made, and from what.
- **Favourites.** Click the star of a bot to follow its life. They are kept in your browser.

**List** is the full list, with filters and a page for each bot: who is online, by nation, region and area, on a map of Vana'diel. San d'Oria, Bastok, Windurst and Jeuno each tint
their lands and regions, with each city drawn as its nation's crest, and your region has a gold ring. Aht Urhgan has
a map of its own, east of the main one. The area you are in shows its own game map by default; pick another area to
open its map in a column beside the list, with every bot (and you) where it really stands, coloured by what it is
doing, and who is there by level and job; click a dot to open that bot. Each bot shows its level, jobs, HP, gil and what
it is doing: hunting, in a bot party, on a quest, crafting, fishing, at the auction house, or in your party. A news
feed follows their lives: levels, ranks, linkshells and deaths. While nobody plays, the tab shows the database
instead: every bot's level, jobs and last area.

### NMs

![NMs tab: the areas by region, Valkurm Dunes' map with its NMs beside it, and every NM up now](docs/screenshots/nms.png)

Every notorious monster on Vana'diel's map and on each area's own map, filtered by expansion and by how it spawns.
For each NM: its level, family, drops with the retail chance and yours (equipment with its level, and what each drop
is used for: the NM it calls at a ???, quests, missions, battlefields, NPC trades; an item the list rolls more than
once is one block with each roll's chance), steal, how it spawns (a lottery NM's placeholder and when its roll comes;
for a pop NM, the item to trade to its ??? and, on pointing at it, where to get that item), and live from the game whether it is up, its HP, its respawn timer and its
lottery cooldown. The area maps and the region's small maps mark where each NM that is up stands now, and where each
lottery NM's placeholders are. The NM log lists spawns, kills (and who killed them), drops, despawns and
placeholder rolls, and says why an NM left or how it came. Your checklist of beaten NMs and drops marks itself when
you, your squad or your pet kill an NM, and each NM's card keeps its whole kill and drop history, and counts the
times it killed you.

- **Pick an area.** The list on the left has every region and its areas, with how many NMs are there and how many are
  up. **Map** shows the world map and each area's own map instead.
- **Filters.** The **Filters** button opens the choice of expansions and of ways to spawn, and says how many are on.
- **Up now, Within an hour, Can pop, Cooling.** Click one of these numbers to show only those NMs, again to show all.
- **An NM's card.** Click an NM: its card opens on the right, in the place of Up now / NM log. The button on top, or Esc,
  goes back.
- **To the World map and back.** **World map** above an area's map shows that area there. On the World map, right-click
  an area and choose **NMs here**, or use the same button on the area's card.
- **Change the panels' sizes.** Drag the bar between two panels (or click it and use the arrow keys). Your sizes are
  kept in your browser. Double-click a bar for the usual size. A narrow window has no bars: the panels are under each other.
- **More about each NM in a wide list.** The wider you make a list, the more it shows: drops (equipment and Rare items
  first; point at one for its details), how the NM spawns, family, job, HP and behaviour.
- **Sort the lists.** Click a column heading in the area's NMs, Up now or the NMs found by name: again for the other way
  round, a third time for the usual order.
- **Your team.** The third list on the right: every bot that was in your party, how often, the NMs you beat together and
  who gave the last hit. Star them one by one or all at once. Who was at each kill is written down by the server add-on
  from 2.135.0; for older kills it is worked out from who joined your party that day.
- **The game's own maps.** The area maps are the pictures your game client shows. With an XIPivot map pack such as
  Remapster's 2048 x 2048 maps, they are the pack's maps, the same as the game's map screen.
- **Zoom and drag.** The area map zooms with the mouse wheel (up to 8x) or the - / + buttons and moves by dragging;
  NM marks and names keep their size.
- **Where you are.** While you are logged in, the maps show your region, your area's card and a "You" mark at your
  spot on the area's map, on the right floor (worked out from your height in many-floored areas).

### Server

![Server tab: the five server programs with Start, Stop and Restart, and the map server's CPU against bots online](docs/screenshots/server.png)

The five server programs and the database, each with Start / Stop / Restart, and buttons for the whole server. When
the launcher window holds the server (it runs it with administrator rights), the buttons ask the launcher to do it.
The map server's CPU and memory over time against the number of bots online, with an estimate of how many bots your
PC can run.

### English and Japanese names

The **EN / JA** button in the top bar chooses which language game names come first in: items, areas, regions and
the expansion logos are shown in both (the maps' region labels in the chosen language), for players who read English but play the Japanese client, or the other way round.
The page's own words stay English. NM names stay English: the client keeps monster names in its own language only.

### Local AI

![Local AI tab: Ollama running with its loaded model, graphics card memory, and every AI answer over time](docs/screenshots/ai.png)

Ollama, its models and their memory use on your graphics card, every AI answer while you played (who asked, how long
it took, reading and writing speed), and your squad's party chat. **Start Ollama** and **Stop Ollama** buttons, a
**Load** picker to load any installed model ahead of play, and **Unload** to free a model's graphics memory.

### World map

![World map tab, Live page: the best five hunting areas for your level numbered on the map, NM timers and the NM log; King Behemoth's card with how it comes up and its pop item, Savory Shank, whose box says where to get it and what it pops](docs/screenshots/world-map.png)

The **World map** tab (after NMs) shows the [Vana'diel Atlas](atlas/README.md) (an older copy of it stays at
[vanadiel-map.pages.dev](https://vanadiel-map.pages.dev), no longer updated) inside the monitor's page, with your world on it. Its side panel has pages: **Live** and **Travels** (below), **Map**
(colours, expansions, layers, key places), **Monsters** (where to hunt, the monster library), **Items** (below) and
**Areas**.
On the **Live** and **Travels** pages:

- **You on the map**: a green mark with your name and the way you are heading, exact in the areas fitted to the game
  (dashed where only roughly placed). Other real players in blue. **Find me** flies to you; **Follow me** keeps the map
  on you until you drag it.
- **Who is in town**: click an area's map for the big one. Its list has the area's exits, teleports, shops, guilds, services
  (auction house, delivery, chocobos, conquest guards), quest NPCs, townspeople, monsters and NMs, each part with its own
  switch. Click a shop for everything it sells and the prices (as the server is set up by default: what a shop has can change
  with the expansions you turn on). Beside each exit is the name of the area it leads to; click it to go there.
- **From map to map**: in a dungeon with several maps, each map marks the stairs, lifts, drops and gates to the others
  ("To Map 2"). Click one to open that map at the spot where you come out. A few ways are not known (Garlaige Citadel [S],
  teleporters inside an area).
- **The area map where you are**: opened with no area in the address, the map selects your area and its card shows
  your floor with your dot. It follows you from area to area until you pick another area yourself.
- **NMs live**: when a big NM pops, red sonar rings pulse on the ground where it stands (at its card's feet when its
  exact spot is not known) and a green dot beats before its name; its HP is in the tooltip. The others carry a
  countdown chip (respawn, placeholder cooldown, ready). An NM killed in the last day is greyed with who killed it and
  when. Other NMs that are up are red marks; the NMs up on an area map pulse there. **Hide NMs that are not up** leaves
  only the ones up now. The **NM log** lists the newest spawns, kills and drops.
- **A big NM's card** (click it): its state now and how it comes up with your server's rules ("Not up - Comes up:
  called at its ??? with ..."), a countdown beside its picture while a timer runs, the **pop items** (point at one for
  what it is, where to get it and what it is used for, in English and Japanese; a click opens its BG-Wiki page), and
  its **History**: kills, drops (with their icons) and the times it knocked you out, for today, 7 days or all.
- **Where to camp**: the atlas's Where to hunt ranking at your level, **Solo** or **Party (6)**, the best five numbered
  on the map, each with how many areas away it is and **Route there** from where you stand (also on each area's card).
![Travels page with the heatmap on: the map darkened, a red glow where you stayed in Dangruf Wadi on the world map and on the area's own map, Replay everything and the sessions to replay](docs/screenshots/travels.png)

- **Your travels**: your travel lines (this session, today, the last 7 days or everything kept) on the world map and
  on each area's map, joined by dashes where you changed area; a mark where you were knocked out (when, by what, at
  what level). The lines and the replay go round walls: where a straight line between two recorded spots would cross
  one, they follow the walkable ground of the server's navmeshes (a good guess at your way, not a record of it).
- **Heatmap**: a switch at the bottom of the map (or on the Travels page). While it is on, the map is darkened and
  shows only a red glow, deep red to white, at every spot you went, inside each area and on the area maps, from all
  your kept history; brightest where you spend the most time or, with **Visits**, where you pass most often.
- **Replay**: pick one of your play sessions (when, how long, which areas, knockouts), or **Replay everything** to play
  all your kept travels from the first to now with the time away from the game skipped (each break cut to 5 s).
  Watch your dot move at 1x to 300x, the map following it, with the NM pops, kills, drops and your knockouts of that
  time flashing where they happened. Drag the bar to any moment; **Back to live** ends it.
- **Recorded by the server add-on** (`player_trail.lua`). The monitor keeps your travels in the kit folder
  (`logs/atlas/`): the last 3,000 hours of play, and the heatmap for good. **Clear my history** forgets them. It
  writes them once a minute; Replay everything and long ranges read a thinned copy of each day, so they stay quick.

**Suggest route**: right-click any spot on the world map or an area map (long-press on a touch screen) for the ways
there from where you are, the quickest and simplest first, with the one you pick drawn on the map. **Start from here**
plans from another spot. It uses what your character really has, read from the game's database: the Home Points and
Survival Guides you unlocked, teleport crags you can cast to or have a ring for, outposts and Runic Portals, Warp to the
home point you set, airship and boat passes, a mount, and on foot. Adoulin's waypoints and your warp runes are used
while the map's Seekers of Adoulin button is on, by the game's rules for which waypoint reaches which. Only the game's own ways, never an add-on's or a
server command. Hardcore characters get only what their mode allows. Times are estimates; a walk is measured along
the area's walkable ground, round walls and between floors, so a mine or a tower counts as far as it is. The route is a bright yellow line with a dark edge, and the
rest of the map (other areas, NMs, travel lines) fades until you close it; **Fade the rest while a route is shown**
turns that off. A hint at the bottom of the map tells of the right click until you close it.

**Region frames** (Map page): one line around each region, such as Ronfaure or Zulkheim. Point at a region's name to
light its frame.

**Map background** (Map page): **Original**, the map's own colours; **Soft**, calmer and a little darker, so lines and
marks stand out (the usual one); **Night**, dark land and sea with light names. NMs that are not up and have no timer
about to end are paler than the ones that are up, and your travels before the last day are thinner than that day's.

On the **Items** page:

- **Every item monsters drop**, about 2,900, sorted by what it is for: weapons, armour, accessories, crafting
  materials, food and medicine, scrolls and tools, pops / keys / quests, seals and tokens, furnishings and the rest.
  Each kind opens into its sections (Sword, Head, Bonecraft, Armour seals...); gear filters by job and level. Search
  in English or Japanese; point at an item for its details.
- **Pick one** and the map shows only the areas where it drops, each with the monsters there, their levels and the
  best chance. Its card ranks the places: highest chance first, then the most monsters, with a Treasure Hunter switch.
- **An area's card** lists what drops there, by kind; click an item to see all of its places.

Home Points, Survival Guides, crags, maws and waypoints are marked on the world map and the area maps as unlocked or not
yet, for the character you play.

The atlas's area maps and item icons come from your game client through the monitor, as on the NMs tab.

### My stats

Your character's own record, one of your characters at a time, on nine pages: **Overview**, **Timeline**, **Character**,
**Magic**, **Maps**, **Teleports**, **Missions**, **Quests** and **Bags** (Character to Quests with a find box that takes
English or Japanese):

- **Totals**: monsters defeated, NMs beaten, knockouts, time online, time on the move, areas visited, quests and
  missions done.
- **Limit breaks**: the Jeuno quests that raise the level cap, done, in progress or not yet, and when each was done.
- **Monsters defeated**: each monster with its level, area, how many and when last, and the latest kills one by one.
- **NMs beaten**, **knockouts** (when, where, by what and at which level), **areas visited** (time spent and first
  visit).
- **How fast you level**: a graph of each job's level against the hours you played on it (steeper is faster), with how
  long each level took and the average for each job. Click a job for the list: when you reached each level, and how long
  it took.
- **Timeline**: every job's level by date from the day you made the character, and the hours you played each day. Levels
  from before the travel log began are read from the launcher's and the character editor's backups, where there are any,
  and drawn dashed. **Skills, crafts and more** at the top switches to a small graph for fishing and each craft, each
  weapon, defence and magic skill with its cap for your jobs, gil, rank, conquest points, fame, monsters defeated and
  knockouts, with what you gained in the last 7 days.
- **Character**: your gil, rank and rank points, the level of every job you have unlocked, your fame (rank 1 to 9) in each
  nation, Jeuno, Selbina and Rabao, and Norg, with the points the next rank takes, every key item you hold, and
  every item you own with its count and which bags it is in; pick one bag to see only that, and how
  full it is. Point at an item to see it as the game shows it (slot, races, stats, level, jobs), what it is used for
  (the NM it calls, quests, missions, battlefields, trades, crafts and guild points) and where you have it, or what you
  wear it on. Click it to keep that open: names open their wiki page, an NM opens its card.
- **Magic**: every spell by job, with the icon of its scroll and how many you have. The spells each job should learn
  first are starred Important (a list picked by hand, the box says why). Point at one you are missing (or tap it; a
  click keeps the box open) to see where to get it on your server: which shops sell it and for how much, the quest,
  mission or battlefield, which monsters drop it and how often, the craft that makes it or the treasure chest. Each
  job's own collection is there: a Summoner's avatars and spirits, a Blue Mage's blue magic (the monsters to learn
  each move from, with their levels and areas), a Corsair's Phantom Rolls and a Puppetmaster's automaton heads, frames
  and attachments. Show all, only the missing or only the ones you have, or only what your level lets you learn now, or only the important ones.
  All of it is read from the game server's own files; spells of expansions that are off and levels over your server's
  cap are left out unless you have them.
- **Maps**: the magical maps (the key items that show an area's map in the game) by region, with a tick on each one you
  hold. For the others it says where to get them on your server: which towns' map shops sell it and for how much, the
  quest or mission (click it for its guide), the treasure chest or coffer, or the trader, with map squares that pop up
  the area's map. Beside them, each town's map shop with what you have not bought there yet. All of it is read from the
  game server's own scripts; maps of expansions that are off are left out.
- **Teleports**: every Home Point, Survival Guide, outpost, teleport crag, Runic Portal, Cavernous Maw and Waypoint of
  your server by region, with a tick on each one you have unlocked; show only the missing ones, or one kind. An outpost
  says when another nation holds its region. Points of expansions that are off are left out. Click a point to see where it is on its area's map.
- **Missions**: every mission of your nation's story (by rank, 1-1 to 9-2) and of each expansion your server has on
  (Promathia by chapter), with a tick on each one done and the current one marked. The other two nations' stories are
  there too, after yours: click one to open it. They count in your totals once you have done any of them. **Quests**: every quest of each
  quest log, grouped by the area it starts in (Bastok Mines, Bastok Markets...) with how many you did there, ticked when
  done; the find box takes area names too. Quest, mission and chapter names come from your game client's own quest and mission
  logs, in English and Japanese: with **JP** on, the Japanese name comes first.
- **Bags** has the quests that make your bags bigger: the ten Gobbiebag quests (your own bag, 30 to 80 slots) and the three
  Moogle quests (the Mog Safe, 50 to 80). It shows how big each is now, which quests are done and which is next, and for each
  one what to do step by step: the fame it needs beside yours, its items with the ones you have ticked and where to get the
  rest, and how long to wait on your server.
- **A guide for each one**: click a mission, quest or limit break and a panel opens with the game's own log text in
  English and Japanese, a checklist of the items and key items it needs (ticked when you have them, with the bag
  they are in) and how to get each one (where the quest hands it out, with its map square; the key items an item is
  made of; the monsters that drop it; the shops that sell it; the recipes that make it; the auction house now),
  where to go, the reward, and the walkthroughs of BG Wiki and FF11用語辞典 side by side with their pictures. Click a
  place's map square, such as (H-8), and the area's map pops up with the spot marked, to zoom and drag (its **World map** button shows it
  there too). The
  checklist comes from the game server's own scripts and database; the wiki pages are fetched the first time you
  open a guide and kept in the kit folder (`logs/stats/wiki/`). The panel takes two thirds of the window: drag its left edge for
  another width, use **A− / A+** for its text size (both are remembered), and its **Google** links search the
  quest or mission by its English and its Japanese name.

Totals, quests, missions and areas come from the game's database, so they reach back to the character's start. The
database keeps no dates: the monitor looks once a minute and keeps the time each quest, mission or area first shows
done. Anything done before that shows "before" the day it started looking; a limit break's date then comes from
the travel history, as the first time a level above its old cap showed. The list of monsters comes from the server
add-on's kill log (`kill_log.lua`), so it starts once the game server has loaded it. The monitor keeps these in the
kit folder (`logs/stats/`).

### Commands

Every `!` command of the server by GM level, where it comes from (LSB, Phoenix, XIFO) and how to use it. Pick one of
your characters to see what it can use.

## A plain XIFO server and the add-on

The monitor works with a plain XI: Forever Offline server. Its live data comes from its own
[server add-on](server-addon/README.md), which the monitor installs into the game server when it starts:

| | Plain XIFO | Plain XIFO + add-on |
|---|:-:|:-:|
| Bots from the database (online, levels, jobs, gil, last area), news | yes | yes |
| NM list, maps, drops, saved NM timers, your checklist | yes | yes |
| Commands, server programs and performance, local AI | yes | yes |
| Live NM state (up, HP, place, respawn, cooldown) and the NM log, where you are on the NM maps | no | yes |
| Live bots: positions on the map, HP/MP, level, party, what each is doing, the monster it fights | no | yes |
| Bots' plans (quests, battlefields, crafting, fishing), their catches, crafts and words; town crowds and field parties | no | yes (v0.5.8 or later) |
| The squad's party chat and linkshell lines (Local AI tab) | no | yes |
| World map: the atlas with its NMs, areas, routes and monster library | yes | yes |
| World map: you on the map, live NMs, your travel history and heatmap | no | yes |
| Live Players (other people who share) | no | yes |
| My stats: totals, limit breaks, jobs, bags, magic, maps, teleports, quests, missions, areas visited | yes | yes |
| My stats: each monster you defeat, time on the move, knockouts, first visits and dates | no | yes |

When a feed is missing, the tab that needs it says why. `python tools/install_server_addon.py <server> --status`
lists what a server writes.

## Run it

**Prerequisite:** XI: Forever Offline installed, server and client.

**From the desktop:** make the icon once, then double-click it:

```sh
python tools/make_desktop_shortcut.py          # a "World monitor" icon on your desktop (--remove takes it away)
```

The icon opens the page if the monitor is already running. Otherwise it starts the monitor in the background (no
console window) and opens the page when it answers. The monitor keeps running after you close the page. Its log is
the kit's `logs/world_monitor.log`, and a problem shows in a message box.

**From the launcher:** if your launcher has an **Open World monitor** button (World page), it starts the monitor from
a `world-monitor/` folder inside the kit, or from the folder named by `world_monitor_dir` in the kit's `config.json`.

**By hand:**

```sh
python world_monitor.py                       # opens the page in your browser
python world_monitor.py --no-browser --port 8870 --kit C:\FFXISOLO
```

### Where it finds things

Run the monitor on the PC where the game server runs: it reads the server's folder, its logs and its database there.

**The kit** (the folder with XI: Forever Offline's launcher and its `config.json`). The monitor keeps its log, caches
and your NM checklist and kill history (`nm_checklist.json`, `nm_history.json`) there, and finds it by itself in
this order:

1. `--kit`
2. `XIFO_KIT`
3. the folder above this one
4. a kit folder beside this one
5. `C:\FFXISOLO`

**The game server**: `server_dir` in the kit's `config.json`, the folder the launcher starts the server from (the
launcher's setup writes it). It works the same for the ready-built server download and a server you build yourself,
wherever it is. The database is `db_port` there, and the map pictures come from your game client (`ffxi_client_dir`).

**The server add-on**: at every start the monitor installs or updates its [server add-on](server-addon/README.md) in
that server folder (`--no-addon` skips it). It is plain Lua, so nothing needs building: restart the map server once
afterwards so it loads. If `server_dir` is not a game server folder, the page says so.

## Updates

The page tells you when a newer World monitor is out: a green notice at the top with what's new, **Update now** and
**Later**. The monitor asks GitHub about once an hour while its page is open (one small request, nothing about you);
**Check for updates**, under the version at the top, asks right away. **Update now** downloads
the new version's zip from its GitHub release (GitHub counts these downloads, which is how the project sees how many
copies update; nothing else is sent), keeps the files it
replaces in the kit's `logs/world_monitor_updates/`, restarts the monitor and reloads the page. Your NM checklist,
kill history, logs and settings are not touched. A git checkout is only told: update it with `git pull`.

When the server add-on is new or has changed, restart the map server once so it loads it (the map server reads its Lua
only when it starts). The page says so until you do.

## Project layout

| Path | What |
|---|---|
| `world_monitor.py` | the web server and the World tab's data |
| `world_monitor_*.py` | one module per part: `nms`, `maps`, `items`, `commands`, `perf`, `ai`, `ollama`, `control`, `features` (which live feeds a server writes), `addon` (installs the server add-on), `update` (newer versions from GitHub), `paths` (where the kit is), `atlas` (the World map's files, live data and travel history), `stats` (the My stats tab), `guide` (its quest guides), `spells` (its Magic page), `magic_maps` (its Maps page), `teleports` (its Teleports page), `bags` (its Bags page), `travel` (what Suggest route may use), `walk` (travel lines around walls) |
| `world_monitor/` | the page: plain HTML, CSS and JavaScript modules, no build step |
| `online-service/` | the shared service of the Live Players tab ([its README](online-service/README.md)); not needed on your PC |
| `atlas/` | the Vana'diel Atlas, served as the World map at `/atlas/` ([its README](atlas/README.md)); vanadiel-map.pages.dev keeps an older copy, no longer updated |
| `server-addon/` | the Lua the monitor installs into the game server: `world_status.lua`, `party_feed.lua`, `nm_status.lua`, `nm_events.lua`, `player_trail.lua`, `kill_log.lua`, `bot_watch.lua` |
| `start_world_monitor.pyw` | what the desktop icon runs: open the page, starting the monitor first when it is not running |
| `tools/` | data makers (`make_nm_data.py` with `nm_quest_pops.py`, `make_item_book.py` (what every item is used for), `make_spell_book.py` (where every spell comes from), `make_map_table.py`, `make_regions.py`), `nm_data_check.py` (are the NM list's mob ids the server's?), the add-on installer, the icon and desktop shortcut (`make_icon.py` from `art/icon-source.png`, `make_desktop_shortcut.py`), `make_release.py` (publishes a version), the test runner |
| `tests/` | one script per part |
| `docs/screenshots/` | the pictures in this README |

## Tests

```sh
python tools/run_tests.py [<game server folder>]
python tests/test_world_monitor_nms.py        # one file
```

The tests need no running server. Some also check a real game server folder when it is given (or `XIFO_SERVER`), and a
few use Node to test the page's DOM-free modules. With Node installed the runner also runs the atlas's own tests
(`atlas/tests`, `npm test` in `atlas/`).
They pass with the kit as it is. Checks of launcher parts a kit may not have (the launcher's World monitor button,
a world's stop request) run only when the kit has them, and print a "skipped" line otherwise.

## License

GNU GPL v3 (see `LICENSE`). Final Fantasy XI and its pictures belong to Square Enix. The monitor reads the area map
pictures and item icons from your own game client. The atlas (`atlas/`) carries a fan-made world map of Vana'diel
(author unknown), the expansion logos and area names read from the game client, and NM pictures from BG Wiki,
FFXIclopedia and the Final Fantasy Wiki (credited on the page); the Bots tab's craft symbols are BG Wiki's, coloured; this is an unofficial fan project, not affiliated with
Square Enix. The screenshots above show those pictures as the page draws them.
