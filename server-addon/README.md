# World monitor server add-on

The Lua modules that write the World monitor's live data. They are installed into the game server, read the game,
and write files the monitor reads. Nothing in the game or the database is changed.

| File | Writes | Shown as |
|---|---|---|
| `world_status.lua` | `log/world_status.json` every 5 s | **Bots** tab: each online bot's area, position on the map, HP/MP, level, jobs, gil, linkshell, party leader and what it is doing. Also the real players online, and the town crowds and field parties, the monster each one fights (name, level, HP), what the fishers and crafters are at, the last words said and the monsters beaten |
| `bot_watch.lua` | `log/bot_work.jsonl`, always | **Bots** tab: each fish caught and each thing made by a bot. It also gives `world_status.lua` the monster of each fight, the bots' words and the kills |
| `party_feed.lua` | `log/squad_chat_feed.log`, a line at a time | **Local AI** tab, bottom: what your squad says in party chat and on the linkshell, and what you say to them |
| `nm_status.lua` | `log/nm_status.json` every 10 s, only while the NMs tab is open | **NMs** tab: each NM up or not, its HP and place, respawn timer, lottery cooldown; where the lottery NMs' placeholders stand |
| `nm_events.lua` | `log/nm_events.jsonl`, always | **NMs** tab: the NM log: spawns, kills (and who killed them, and whether you did), drops (each item put in a treasure pool), despawns, placeholder rolls, your deaths to an NM, and the bots that were with you at a kill |
| `player_trail.lua` | `log/player_trail.jsonl`, always | **World map** tab: where each real player goes (a line every few seconds while moving, one a minute while standing still), when you log out and when you are knocked out, for your travel lines, the heatmap and replays |
| `kill_log.lua` | `log/kill_log.jsonl`, always | **My stats** tab: each monster your party defeats (its name, level and area, NM or not, whether you held the claim), with your level and job |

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

## On a plain XIFO server

| Feed (written by) | Plain XIFO server with the add-on |
|---|---|
| NM state and the NM log (`nm_status.lua`, `nm_events.lua`) | full |
| Travel log (`player_trail.lua`) | full |
| Kill log (`kill_log.lua`) | full |
| Live bots (`world_status.lua`) | full since v0.5.8: positions, HP/MP, level, jobs, gil, party, linkshell, what each bot plans in its own words, town crowds and field parties. On an older server what a bot does is what the game shows (fighting, resting, knocked out, in your party, in town, in the field) |
| The Bots tab's fights, catches and crafts (`bot_watch.lua`) | full since v0.5.8; an older server has no catches and crafts |
| Party chat feed (`party_feed.lua`) | the mates' lines, their pull and skillchain calls, the AI's answers and what you say to them. Not there: the lines about juices and medicines, and the answers to a request |

### Optional inputs

The add-on uses what a server shares, and finds it by itself where the server does not:

| Input | What the add-on does with it | Without it |
|---|---|---|
| `xi.bots.plans` (`state`, `describe(st)`, `realLeader(bot)`, `linkshellOf(bot)`) | `world_status.lua` shows each bot's plan in its own words (a quest, a battlefield, crafting, fishing, a bot party hunt). `bot_watch.lua` reads the plan's `task` for what is fished and made | the same from `xi.bots.state(id)`, `xi.bots.lsName(bot)` and the bots files' own `describe(st)` |
| the global `BotChat(bot, channel, text)` | `bot_watch.lua` keeps the last words for the speech bubbles | no speech bubbles |
| `xi.crowds.status()` | `world_status.lua` adds crowd sizes and field parties per area | counted from what the `!crowd` command and `crowds_field.lua` hold |
| calls to the global `squadChatLog(kind, name, text, channel)` | `party_feed.lua` defines it and writes each line to the party chat feed | it listens to the functions the squad speaks through (`squadPartyEcho`, `xi.squad.onPartyChat`, `xi.squad.shell.say` and a few more); each still does its own work |
| `mob:getLotteryCooldown()` | `nm_status.lua` says how long a beaten lottery NM stays away | counted from its death with `log/nm_cooldowns.txt`, which the installer writes from the monitor's NM list, and the Lottery cooldown setting |

A server that writes these feeds with its own modules (`bots_status.lua`, `nm_status.lua`, `nm_events.lua`) keeps
them: the installer leaves those feeds out, and `world_status.lua` stands aside for a loaded `bots_status.lua`.

## Tests

- `tests/test_world_monitor_addon_feeds.py`: `world_status.lua` (basic and full) and `party_feed.lua` in LuaJIT, and
  the server's Lua style check on every file here.
- `tests/test_world_monitor_addon_lua.py`: runs `tests/lua/test_nm_status.lua`, `test_nm_events.lua`,
  `test_player_trail.lua`, `test_kill_log.lua`, `test_bot_watch.lua` and `test_any_server.lua` (a server that shares
  nothing by itself).
- `tests/test_world_monitor_features.py`: installing, updating, moving and the feed detection, also against real copies
  of real game servers' `modules/`.
