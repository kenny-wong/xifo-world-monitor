"""What this program has of its own where shared modules ask for it (see core_files.json for the shared files)."""

USER_AGENT = "XIFO-World-Monitor/1.0"       # said to the wikis when a picture is looked up
NO_NM_LOG = "no NM log yet: it starts when the map server runs with nm_events.lua (restart the server once)"
LIMIT_SHOWN = 5                             # limit breaks always listed: the era's five; later ones only once started
GUIDE_AGENT = "xifo-world-monitor (local quest guide)"      # said to the wikis when a walkthrough is fetched
# the quest and NPC scripts whose text the guide's index keeps: those that hand out or sell a magical map
KEPT_SCRIPTS = r"\.MAP_OF_|xi\.maps\.onTrigger|xi\.besieged\.onTrigger|hourglassAndCurrencyExchangeNPCOnTrigger"
