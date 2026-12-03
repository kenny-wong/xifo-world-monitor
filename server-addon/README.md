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

## What the server gives it

The add-on needs nothing from the server for the NM feeds. For the other two, it uses what the server makes public:

| Feed | Plain XIFO server | XIFO custom server ([kenny-wong/xifo-server](https://github.com/kenny-wong/xifo-server)) |
|---|---|---|
| NM state and the NM log | full | full |
| Live bots | **basic**: what a bot does is seen from the game (fighting, resting, knocked out, in your party, in town, in the field) | **full**: `bots.lua` publishes each bot's plans (`xi.bots.plans`), so the page shows quests, battlefields, crafting, fishing and bot party hunts in the bot's own words |
| Crowds and field parties | no | yes: `crowds.lua` publishes them (`xi.crowds.status`) |
| Party chat feed | no: its squad code reports no lines | yes: the squad code calls `squadChatLog(kind, name, text, channel)` for every line, and `party_feed.lua` writes them |

Those three hooks (`xi.bots.plans`, `xi.crowds.status`, the `squadChatLog` calls) are all the XIFO custom server keeps
for the monitor. They read private state that only that code can reach. Everything that writes files is here.

An older XIFO custom server that still has its own `bots_status.lua`, `nm_status.lua` and `nm_events.lua` keeps them.
The installer then leaves those feeds out, and `world_status.lua` stands aside for the server's own `bots_status.lua`.

## Tests

- `tests/test_world_monitor_addon_feeds.py`: `world_status.lua` (basic and full) and `party_feed.lua` in LuaJIT, and
  the server's Lua style check on every file here.
- `tests/test_world_monitor_addon_lua.py`: runs `tests/lua/test_nm_status.lua` and `test_nm_events.lua`.
- `tests/test_world_monitor_features.py`: installing, updating, moving and the feed detection, also against real copies
  of the custom server's and upstream XIFO's `modules/`.
