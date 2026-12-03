# World monitor server add-on

Three Lua modules that give the World monitor live data on any XI: Forever Offline server:

| File | Writes | Shown as |
|---|---|---|
| `bots_status_basic.lua` | `log/world_status.json` every 5 s | **Bots** tab: each online bot's area, position on the map, HP/MP, level, jobs, gil, linkshell, party leader, and what it is doing as the game shows it. Also the real players online |
| `nm_status.lua` | `log/nm_status.json` every 10 s, only while the NMs tab is open | **NMs** tab: each NM up or not, its HP and place, respawn timer, lottery cooldown |
| `nm_events.lua` | `log/nm_events.jsonl`, always | **NMs** tab: the NM log: spawns, kills (and who killed them), despawns, placeholder rolls |

They only read the game and write those files. Nothing in the game or the database is changed.

## The basic live bot status

The XIFO custom server's own `bots_status.lua` gets each bot's plans from `bots.lua`. A plain XIFO server's `bots.lua`
keeps those plans to itself, so `bots_status_basic.lua` works out what a bot is doing from what the game shows:

| The game shows | Doing |
|---|---|
| knocked out | knocked out |
| its party leader is a real player | in a party with *you* |
| fighting | fighting (in a bot party, or alone) |
| sitting to rest | resting in town / resting between fights |
| in a town area | in town |
| anywhere else | out in the field (with a bot party, or alone) |

Not shown: crafting, quests, battlefields and the auction house as their own activities, and the town crowds and
field parties. The page marks this with "basic: seen from the game" on "What they are doing".

It reads the bots from `BotList()` (XIFO's `bots.cpp`). A server without bot players writes nothing. If the server
also loads its own `bots_status.lua`, that one wins and the basic one does nothing.

## Which server needs which file

The installer adds only the files whose data the server doesn't already write:

- **Plain XIFO server:** all three.
- **XIFO custom server** ([kenny-wong/xifo-server](https://github.com/kenny-wong/xifo-server)): none. It already has
  its own `nm_status.lua` and `nm_events.lua` in `modules/custom/late/`, and its own `bots_status.lua`. The installer
  says the add-on is not needed.

## Install

```sh
python tools/install_server_addon.py <server folder>            # copies to modules/world_monitor/, adds it to modules/init.txt
python tools/install_server_addon.py <server folder> --status   # what the server writes, and from where
python tools/install_server_addon.py <server folder> --remove   # takes it out again
```

Then restart the game server. These are Lua files, so no rebuild is needed.

A server update that replaces `modules/init.txt` drops the add-on's line. The World monitor then says so on its tabs:
run the installer again.

## What it cannot add

The **party chat feed** (bottom of the Local AI tab) is written by the XIFO custom server's `squad.lua` as part of the
squad's own chat. It can't be added from outside.

On a server without its own lottery-cooldown call, an NM's cooldown comes only from its placeholder timer. That call
is `getLotteryCooldown()`, built into the XIFO custom server's engine.

## Keeping the copies in step

`nm_status.lua` and `nm_events.lua` are copies of the XIFO custom server's `modules/custom/late/` files. After
changing them there, copy them here:

```sh
python tools/sync_server_addon.py <XIFO custom server folder>
```

`tests/test_world_monitor_features.py` fails while the copies differ (when that server folder is found).
`bots_status_basic.lua` is the add-on's own file. Its tests are in `tests/test_world_monitor_basic_status.py`.
