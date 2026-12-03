# World monitor server add-on

The Lua modules that write the World monitor's live data. They are installed into the game server, read the game,
and write files the monitor reads. Nothing in the game or the database is changed.

| File | Writes | Shown as |
|---|---|---|
| `world_status.lua` | `log/world_status.json` every 5 s | **Bots** tab: each online bot's area, position on the map, HP/MP, level, jobs, gil, linkshell, party leader and what it is doing. Also the real players online, and the town crowds and field parties |
| `party_feed.lua` | `log/squad_chat_feed.log`, a line at a time | **Local AI** tab, bottom: what your squad says in party chat and on the linkshell, and what you say to them |
| `nm_status.lua` | `log/nm_status.json` every 10 s, only while the NMs tab is open | **NMs** tab: each NM up or not, its HP and place, respawn timer, lottery cooldown |
| `nm_events.lua` | `log/nm_events.jsonl`, always | **NMs** tab: the NM log: spawns, kills (and who killed them), despawns, placeholder rolls |

## Installed by itself

The World monitor installs the add-on into the game server (`server_dir` in the kit's `config.json`) every time it
starts, and updates it when the monitor has a newer one. Restart the game server once afterwards to load it. These are
Lua files, so no rebuild is needed.

The add-on goes to `modules/custom/late/world_monitor/`. Every XI: Forever Offline server's `modules/init.txt` already
loads `custom/late` and the folders in it, so nothing else in the server changes:

- In a git checkout of the server, the folder is listed in `.git/info/exclude`. It never shows as a change, and the
  server's own release never carries it.
- A server whose `init.txt` doesn't load `custom/late` gets `modules/world_monitor/` and one line in `init.txt` instead.

By hand:

```sh
python tools/install_server_addon.py <server folder>            # install or update it
python tools/install_server_addon.py <server folder> --status   # which live feeds the server writes, and from where
python tools/install_server_addon.py <server folder> --remove   # take it out again
python world_monitor.py --no-addon                              # start the monitor without touching the server
```

## What it writes on each server

The add-on writes every feed, on any server. What it can put in some of them depends on what the server lets it read:

| Feed (written by) | Add-on on a plain XIFO server | Add-on on the XIFO custom server ([kenny-wong/xifo-server](https://github.com/kenny-wong/xifo-server)) |
|---|---|---|
| NM state and the NM log (`nm_status.lua`, `nm_events.lua`) | full | full |
| Live bots (`world_status.lua`) | **basic**: what a bot does is seen from the game (fighting, resting, knocked out, in your party, in town, in the field) | **full**: it also reads each bot's plans, so the page shows quests, battlefields, crafting, fishing and bot party hunts in the bot's own words |
| Crowds and field parties (`world_status.lua`) | none: the server keeps them to itself | yes |
| Party chat feed (`party_feed.lua`) | none: the server's squad code never reports its lines | yes: every line your squad says, and yours |

### The server's part

The add-on can't reach a bot's plans, the crowds or the squad's lines on its own: they live in private variables of
the server's own Lua. The XIFO custom server opens three small read-only hooks for it, and writes nothing itself:

| Hook in the XIFO custom server | What the add-on gets from it |
|---|---|
| `xi.bots.plans` (`bots.lua`) | each bot's plan and the sentence it would use, its linkshell |
| `xi.crowds.status` (`crowds.lua`) | crowd size and field parties of each area |
| `squadChatLog(kind, name, text, channel)` (an empty function in `squad.lua`, called by the squad code for every line) | `party_feed.lua` replaces the empty function, so it receives each line and writes it to the feed |

A plain XIFO server has none of these hooks, which is why those rows say "basic" or "none" there.

An older XIFO custom server that still has its own `bots_status.lua`, `nm_status.lua` and `nm_events.lua` keeps them.
The installer then leaves those feeds out, and `world_status.lua` stands aside for the server's own `bots_status.lua`.

## Tests

- `tests/test_world_monitor_addon_feeds.py`: `world_status.lua` (basic and full) and `party_feed.lua` in LuaJIT, and
  the server's Lua style check on every file here.
- `tests/test_world_monitor_addon_lua.py`: runs `tests/lua/test_nm_status.lua` and `test_nm_events.lua`.
- `tests/test_world_monitor_features.py`: installing, updating, moving and the feed detection, also against real copies
  of the custom server's and upstream XIFO's `modules/`.
