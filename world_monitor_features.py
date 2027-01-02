"""Which of the World monitor's live feeds this game server writes (DOM-free, tested by tests/test_world_monitor_features.py).

The World monitor works with any XI: Forever Offline server. The database, the bots' stories, the commands, the NM
list and saved NM timers, the server's programs and the local AI come from every server. The live feeds are written
by the World monitor's server add-on (server-addon/, installed by world_monitor_addon.py into
<server>/modules/custom/late/world_monitor/):

  world_status   log/world_status.json: each online bot's area, position, HP/MP and what it is doing (world_status.lua).
                 What a bot does is its plan (xi.bots.plans, or xi.bots.state, in every server since v0.5.8); basic on
                 an older one: what a bot does is seen from the game.
  party_feed     log/squad_chat_feed.log: the squad's party chat and linkshell lines (party_feed.lua). The squad code
                 reports each line (calls squadChatLog), or the add-on listens to what it speaks through
                 (squadPartyEcho).
  nm_status      log/nm_status.json: each NM up or not, HP, place, respawn and lottery cooldown (nm_status.lua)
  nm_events      log/nm_events.jsonl: the NM log: spawns, kills, despawns, placeholder rolls (nm_events.lua)
  player_trail   log/player_trail.jsonl: where each real player goes, for the World map (player_trail.lua)
  kill_log       log/kill_log.jsonl: the monsters your party defeats, for the My stats tab (kill_log.lua)
  bot_work       log/bot_work.jsonl: what the bots catch and make, for the Bots tab's Watch view (bot_watch.lua)

A server that writes these with its own modules (bots_status.lua, a squad.lua with its own writer, nm_status.lua and
nm_events.lua outside the add-on's folder) counts as the server's own ("via": "server").

What a server loads is read from modules/init.txt (world_monitor_commands.loaded_module_files, which walks listed
folders and follows the files those require).
"""
import os

import world_monitor_commands as commands_info

ADDON = "the World monitor's server add-on"
ADDON_DIRS = (os.path.join("modules", "custom", "late", "world_monitor"),   # where it is installed
              os.path.join("modules", "world_monitor"))                    # (2.0.0-2.2.0: its own init.txt line)
PLANS_MARKERS = ("xi.bots.plans", "xi.bots.state")          # bots.lua publishes each bot's plans, or its state
HOOK_MARKERS = ("squadChatLog(", "function squadPartyEcho(")   # the squad code reports each line, or can be listened to

FEEDS = {
    "world_status": {"own": "bots_status.lua", "addon": "world_status.lua",
                     "what": "live bot activities, positions and HP"},
    "party_feed": {"own": "squad.lua", "own_marker": "squad_chat_feed", "addon": "party_feed.lua",
                   "what": "the squad's party chat feed"},
    "nm_status": {"own": "nm_status.lua", "addon": "nm_status.lua",
                  "what": "live NM state: up, HP, place, respawn and cooldown"},
    "nm_events": {"own": "nm_events.lua", "addon": "nm_events.lua",
                  "what": "the NM log: spawns, kills, despawns and placeholder rolls"},
    "player_trail": {"own": "player_trail.lua", "addon": "player_trail.lua",
                     "what": "the travel log: where you go, for the World map's travel lines, heatmap and replay"},
    "kill_log": {"own": "kill_log.lua", "addon": "kill_log.lua",
                 "what": "the kill log: the monsters you defeat, for the My stats tab"},
    "bot_work": {"own": "bot_watch.lua", "addon": "bot_watch.lua",
                 "what": "what the bots catch, make and say"},
}


def _text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def addon_dirs(server):
    return [os.path.normcase(os.path.join(server, d)) + os.sep for d in ADDON_DIRS]


def server_features(server, loaded=None):
    """{feed: {"on", "via": "addon" | "server" | None, "basic", "twice", "file", "what", "why"}} for the game server folder.
    via server: the server's own (older) module writes it. basic: the add-on's world status without the bots' plans.
    twice: two modules write it. why: when off, the sentence the page shows. loaded: the loaded .lua paths (default: read
    from the server's modules/init.txt)."""
    loaded = commands_info.loaded_module_files(server) if loaded is None else loaded
    dirs = addon_dirs(server)
    in_addon = [any(os.path.normcase(p).startswith(d) for d in dirs) for p in loaded]
    server_files = [p for p, a in zip(loaded, in_addon) if not a]
    addon_files = [p for p, a in zip(loaded, in_addon) if a]
    plans = any(os.path.basename(p).lower() == "bots.lua" and any(m in _text(p) for m in PLANS_MARKERS)
                for p in server_files)
    hooked = any(m in _text(p) for p in server_files for m in HOOK_MARKERS)
    out = {}
    for key, feed in FEEDS.items():
        own = [p for p in server_files if os.path.basename(p).lower() == feed["own"]
               and (not feed.get("own_marker") or feed["own_marker"] in _text(p))]
        add = [p for p in addon_files if os.path.basename(p).lower() == feed["addon"]]
        on, via, why = False, None, None
        if own:
            on, via = True, "server"
        elif add and key == "party_feed" and not hooked:
            why = "This server's squad code is too old for the party chat feed. Update the game to see it."
        elif add:
            on, via = True, "addon"
        else:
            why = "This server does not write %s: %s is not installed (%s)." % (feed["what"], feed["addon"], ADDON)
        out[key] = {"on": on, "via": via, "basic": key == "world_status" and via == "addon" and not plans,
                    "twice": key.startswith("nm_") and len(own) + len(add) > 1,
                    "file": feed["addon"], "what": feed["what"], "why": why}
    return out


def missing_text(feature):
    """The page's sentence for a feed that is off (featureMissing in monitor-state.js)."""
    return feature.get("why") or ""
