"""Which of the World monitor's live feeds this game server can write (DOM-free, tested by tests/test_world_monitor_features.py).

The World monitor works with any XI: Forever Offline server. The database, the bots' stories, the commands, the NM
list and saved NM timers, the server's programs and the local AI come from every server. Four live feeds come from
Lua modules that not every server has:

  world_status   log/world_status.json: each online bot's area, position, HP/MP and what it is doing
                 (bots_status.lua, wired into bots.lua; comes with the XIFO custom server, kenny-wong/xifo-server)
  party_feed     log/squad_chat_feed.log: the squad's party chat and linkshell lines
                 (squad.lua's squadChatLog; comes with the XIFO custom server)
  nm_status      log/nm_status.json: each NM up or not, HP, place, respawn and lottery cooldown
                 (nm_status.lua: the XIFO custom server, or this project's server add-on, server-addon/)
  nm_events      log/nm_events.jsonl: the NM log: spawns, kills, despawns, placeholder rolls
                 (nm_events.lua: the XIFO custom server, or the server add-on; needs nm_status.lua)

A feed is "on" when the Lua file that writes it is among the files modules/init.txt loads (world_monitor_commands.
loaded_module_files, which also follows the files those require). The page then knows to say "this server does not
write it" and what would add it, instead of waiting for a file that will never come.
"""
import os

import world_monitor_commands as commands_info

CUSTOM_SERVER = "the XIFO custom server (github.com/kenny-wong/xifo-server)"
ADDON = "the World monitor's server add-on (python tools/install_server_addon.py <server folder>)"

FEEDS = {
    "world_status": {"file": "bots_status.lua", "from": CUSTOM_SERVER,
                     "what": "live bot activities, positions and HP"},
    "party_feed": {"file": "squad.lua", "marker": "squad_chat_feed", "from": CUSTOM_SERVER,
                   "what": "the squad's party chat feed"},
    "nm_status": {"file": "nm_status.lua", "from": CUSTOM_SERVER + " or " + ADDON,
                  "what": "live NM state: up, HP, place, respawn and cooldown"},
    "nm_events": {"file": "nm_events.lua", "from": CUSTOM_SERVER + " or " + ADDON,
                  "what": "the NM log: spawns, kills, despawns and placeholder rolls"},
}
ADDON_FOLDER = "world_monitor"     # <server>/modules/world_monitor/, one line in init.txt (tools/install_server_addon.py)


def _has_marker(path, marker):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return marker in f.read()
    except OSError:
        return False


def server_features(server, loaded=None):
    """{feed: {"on": bool, "via": "addon" | "server" | None, "file", "what", "from"}} for the game server folder.
    loaded: the loaded .lua paths (default: read from the server's modules/init.txt)."""
    loaded = commands_info.loaded_module_files(server) if loaded is None else loaded
    addon_dir = os.path.normcase(os.path.join(server, "modules", ADDON_FOLDER)) + os.sep
    by_name = {}
    for path in loaded:
        by_name.setdefault(os.path.basename(path).lower(), []).append(path)
    out = {}
    for key, feed in FEEDS.items():
        hits = by_name.get(feed["file"].lower(), [])
        if feed.get("marker"):
            hits = [p for p in hits if _has_marker(p, feed["marker"])]
        via = None
        if hits:
            via = "addon" if any(os.path.normcase(p).startswith(addon_dir) for p in hits) else "server"
        out[key] = {"on": bool(hits), "via": via, "file": feed["file"], "what": feed["what"], "from": feed["from"],
                    "twice": len(hits) > 1}
    return out


def missing_text(feature):
    """One sentence for the page when a feed is off: what is missing and where it comes from."""
    return "This server does not write %s (%s comes with %s)." % (feature["what"], feature["file"], feature["from"])
