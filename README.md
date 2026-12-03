# XI: Forever Offline World monitor

A local web page that shows what is happening in your [XI: Forever Offline](https://github.com/kenny-wong/xifo-kit)
world while you play: the bot players and what they are doing, notorious monsters and their timers, the server's
programs and performance, the local AI, and every in-game command.

It runs on your own PC at `http://127.0.0.1:8870/`. Nothing outside this PC can open it.

## Tabs

- **World:** bots online, areas by nation and region, a mini map of where the bots are, each bot's level, jobs, gil
  and what it is doing, and the world's news (levels, ranks, linkshells, deaths).
- **NMs:** every notorious monster on Vana'diel's map and on each area's own map (the game client's pictures), with
  how it spawns, its level and drops. Live: whether it is up, its HP, its respawn timer and its lottery cooldown. Also
  the NM log (spawns, kills, despawns, placeholder rolls) and your own checklist of beaten NMs and drops.
- **Local AI:** Ollama, its models and their memory use, every AI answer while you played, and your squad's party chat.
- **Server:** the five server programs and the database, with Start / Stop / Restart buttons, and the map server's
  CPU and memory against the number of bots online.
- **Commands** (`commands.html`): every `!` command of the server by GM level, where it comes from and how to use it.

## Plain XIFO server or the XIFO custom server

The monitor works with both. Its live data comes from its own [server add-on](server-addon/README.md), which the
monitor installs into the game server when it starts:

| | Plain XIFO | XIFO custom server |
|---|:-:|:-:|
| Bots from the database (online, levels, jobs, gil, last area), news | yes | yes |
| NM list, maps, drops, saved NM timers, your checklist | yes | yes |
| Commands, server programs and performance, local AI | yes | yes |
| Live NM state (up, HP, place, respawn, cooldown) and the NM log | yes | yes |
| Live bots: positions on the map, HP/MP, level, party | yes | yes |
| What each bot is doing | basic: seen from the game (fighting, resting, in town, in the field, in your party) | full: its plans (quests, battlefields, crafting, fishing, bot party hunts) |
| Town crowds and field parties | no | yes |
| Squad party chat feed | no | yes |

The XIFO custom server is [kenny-wong/xifo-server](https://github.com/kenny-wong/xifo-server). It keeps only three small
hooks for the monitor (`xi.bots.plans`, `xi.crowds.status`, `squadChatLog`). When a feed is missing, the tab that needs
it says why. `python tools/install_server_addon.py <server> --status` lists what a server writes.

## Run it

You need Python 3.10+ and the `mariadb` package (`pip install mariadb`), as for the kit's other database tools.

**From the desktop:** make the icon once, then double-click it:

```sh
python tools/make_desktop_shortcut.py          # a "World monitor" icon on your desktop (--remove takes it away)
```

The icon opens the page if the monitor is already running. Otherwise it starts the monitor in the background (no
console window) and opens the page when it answers. The monitor keeps running after you close the page. Its log is
the kit's `logs/world_monitor.log`, and a problem shows in a message box.

**From the launcher:** World page → **Open World monitor**. The launcher finds this folder in either of these places:

- `world-monitor/` inside the kit. The kit's release carries it there.
- `world_monitor_dir` in the kit's `config.json`.

**By hand:**

```sh
python world_monitor.py                       # opens the page in your browser
python world_monitor.py --no-browser --port 8870 --kit C:\FFXISOLO
```

The monitor reads the kit's `config.json` (`server_dir`, `db_port`, `ffxi_client_dir`) and keeps its log, caches and
your NM checklist in the kit's folder. It finds the kit by itself in this order:

1. `--kit`
2. `XIFO_KIT`
3. the folder above this one
4. a `xifo-kit` folder beside this one
5. `C:\FFXISOLO`

## Project layout

| Path | What |
|---|---|
| `world_monitor.py` | the web server and the World tab's data |
| `world_monitor_*.py` | one module per part: `nms`, `maps`, `items`, `commands`, `perf`, `ai`, `ollama`, `control`, `features` (which live feeds a server writes), `addon` (installs the server add-on), `paths` (where the kit is) |
| `world_monitor/` | the page: plain HTML, CSS and JavaScript modules, no build step |
| `server-addon/` | the Lua the monitor installs into the game server: `world_status.lua`, `party_feed.lua`, `nm_status.lua`, `nm_events.lua` |
| `start_world_monitor.pyw` | what the desktop icon runs: open the page, starting the monitor first when it is not running |
| `tools/` | data makers (`make_nm_data.py`, `make_map_table.py`, `make_regions.py`), the add-on installer, the desktop icon (`make_icon.py`, `make_desktop_shortcut.py`), the test runner |
| `tests/` | one script per part |

## Tests

```sh
python tools/run_tests.py [<XIFO custom server folder>]
python tests/test_world_monitor_nms.py        # one file
```

The tests need no running server. Some also check the real server folder when it is given (or found at
`../xifo-server`), and a few use Node to test the page's DOM-free modules.

## License

GNU GPL v3 (see `LICENSE`). Final Fantasy XI and its pictures belong to Square Enix. The monitor reads the map
pictures from your own game client and ships none.
