# World monitor server add-on

Two Lua modules that give the World monitor's **NMs** tab its live data on any XI: Forever Offline server:

| File | Writes | Shown on the NMs tab as |
|---|---|---|
| `nm_status.lua` | `log/nm_status.json` every 10 s, only while the tab is open | each NM up or not, its HP and place, respawn timer, lottery cooldown |
| `nm_events.lua` | `log/nm_events.jsonl`, always | the NM log: spawns, kills (and who killed them), despawns, placeholder rolls |

They only read the game and write those two files. Nothing in the game or the database is changed.

The XIFO custom server ([kenny-wong/xifo-server](https://github.com/kenny-wong/xifo-server)) already has both in
`modules/custom/late/`. **Don't install the add-on there.** The installer checks and refuses.

## Install

```sh
python tools/install_server_addon.py <server folder>            # copies to modules/world_monitor/, adds it to modules/init.txt
python tools/install_server_addon.py <server folder> --status   # what the server has
python tools/install_server_addon.py <server folder> --remove   # takes it out again
```

Then restart the game server. These are Lua files, so no rebuild is needed.

A server update that replaces `modules/init.txt` drops the add-on's line. The World monitor then says so on the NMs
tab: run the installer again.

## What it cannot add

Two feeds need the XIFO custom server. They can't be added as a module, because they are part of its own code:

- **Live bot activity** (World tab: positions, HP, what each bot is doing) comes from `bots_status.lua`, which `bots.lua` feeds.
- **Party chat feed** (bottom of the Local AI tab) is written by `squad.lua`.

Without them, the World tab shows what the database knows: who is online, their levels, jobs and last areas.

On a server without its own lottery-cooldown call, an NM's cooldown comes only from its placeholder timer. That call
is `getLotteryCooldown()`, built into the XIFO custom server's engine.

## Keeping the copies in step

These files are copies of the XIFO custom server's `modules/custom/late/nm_status.lua` and `nm_events.lua`. After
changing them there, copy them here:

```sh
python tools/sync_server_addon.py <XIFO custom server folder>
```

`tests/test_world_monitor_features.py` fails while the two copies differ (when that server folder is found).
