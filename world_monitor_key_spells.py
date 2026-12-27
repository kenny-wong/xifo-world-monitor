"""The spells worth learning first: the Magic page marks them "Important" and says why.

The game's files rank nothing, so this list is picked by hand: what a party expects from the job, and what gets you
about safely. Names are the server's spell and roll names (tests/test_world_monitor_spells.py checks each one exists).
A job without spells, and the Trusts and automaton parts, have none.
"""

# job: ((why, spell names), ...)
_PICKS = {
    "WHM": (
        ("your main heal", "cure cure_ii cure_iii cure_iv cure_v cure_vi"),
        ("heals the whole party at once", "curaga curaga_ii curaga_iii curaga_iv curaga_v"),
        ("brings a knocked-out player back", "raise raise_ii raise_iii"),
        ("you can get up where you fell", "reraise reraise_ii reraise_iii"),
        ("takes off status problems", "poisona paralyna blindna silena cursna viruna stona erase"),
        ("party defence, cast before the fight",
         "protectra protectra_ii protectra_iii protectra_iv protectra_v shellra shellra_ii shellra_iii shellra_iv shellra_v"),
        ("makes the fighters attack faster", "haste"),
        ("slips past monsters on the way", "sneak invisible"),
        ("takes the party across the world", "teleport_holla teleport_dem teleport_mea"),
    ),
    "BLM": (
        ("your damage from the start", "stone water aero fire blizzard thunder"),
        ("your biggest damage", "blizzard_ii blizzard_iii blizzard_iv blizzard_v thunder_ii thunder_iii thunder_iv thunder_v"),
        ("puts extra monsters to sleep", "sleep sleep_ii sleepga sleepga_ii"),
        ("stops a dangerous spell or move", "stun"),
        ("gets you MP back", "aspir aspir_ii"),
        ("heals you while it hurts them", "drain"),
        ("gets you (and others) home or out", "warp warp_ii escape"),
    ),
    "RDM": (
        ("keeps the mages' MP coming", "refresh refresh_ii refresh_iii"),
        ("makes the fighters attack faster", "haste haste_ii"),
        ("weakens the monster: cast these first", "dia dia_ii dia_iii slow slow_ii paralyze paralyze_ii"),
        ("strips the monster's buffs", "dispel"),
        ("healing when there is no White Mage", "cure cure_ii cure_iii cure_iv"),
        ("holds back extra monsters and casters", "sleep sleep_ii silence gravity"),
        ("keeps you alive", "stoneskin blink phalanx phalanx_ii"),
    ),
    "PLD": (
        ("holds the monster's attention", "flash"),
        ("heals, and draws the monster to you", "cure cure_ii cure_iii cure_iv"),
        ("blocks and hits back", "reprisal"),
        ("brings a knocked-out player back", "raise"),
    ),
    "DRK": (
        ("stops a dangerous spell or move", "stun"),
        ("heals you while it hurts them", "drain drain_ii"),
        ("gets you MP back", "aspir"),
        ("takes the monster's TP", "absorb_tp"),
        ("drains every monster that hits you", "dread_spikes"),
    ),
    "BRD": (
        ("gives the party MP back", "mages_ballad mages_ballad_ii mages_ballad_iii"),
        ("makes the party attack faster", "advancing_march victory_march"),
        ("raises the party's attack", "valor_minuet valor_minuet_ii valor_minuet_iii valor_minuet_iv valor_minuet_v"),
        ("raises the party's accuracy", "sword_madrigal blade_madrigal"),
        ("puts monsters to sleep", "foe_lullaby horde_lullaby"),
        ("slows the monster down", "battlefield_elegy carnage_elegy"),
        ("strips the monster's buffs", "magic_finale"),
        ("the party runs faster", "raptor_mazurka chocobo_mazurka"),
    ),
    "NIN": (
        ("shadows that take the hits: the heart of the job", "utsusemi_ichi utsusemi_ni utsusemi_san"),
        ("sneak and invisible without MP", "tonko_ichi tonko_ni monomi_ichi"),
        ("weakens the monster", "kurayami_ichi kurayami_ni hojo_ichi hojo_ni"),
    ),
    "SMN": (
        ("your first avatar", "carbuncle"),
        ("the six main avatars", "ifrit titan leviathan garuda shiva ramuh"),
        ("strong extra avatars", "fenrir diabolos"),
    ),
    "BLU": (
        ("stuns the monster", "head_butt"),
        ("heals you", "pollen wild_carrot healing_breeze magic_fruit"),
        ("puts monsters to sleep", "sheep_song"),
        ("raises your defence", "cocoon metallic_body"),
        ("gets you MP back", "battery_charge"),
        ("makes you attack faster", "refueling"),
        ("strong damage", "death_scissors disseverment hysteric_barrage"),
    ),
    "COR": (
        ("more EXP for the party", "corsairs_roll"),
        ("raises the party's attack", "chaos_roll"),
        ("raises the party's accuracy", "hunters_roll"),
        ("gives the mages MP back", "evokers_roll"),
        ("gives the fighters TP", "samurai_roll"),
        ("raises magic damage", "wizards_roll"),
    ),
    "SCH": (
        ("your heal", "cure cure_ii cure_iii cure_iv"),
        ("heals over time", "regen regen_ii"),
        ("brings a knocked-out player back", "raise raise_ii raise_iii"),
        ("takes off status problems", "poisona paralyna silena cursna"),
        ("puts extra monsters to sleep", "sleep sleep_ii"),
        ("slips past monsters on the way", "sneak invisible"),
    ),
    "GEO": (
        ("gives the party MP back", "indi_refresh geo_refresh"),
        ("makes the party attack faster", "indi_haste geo_haste"),
        ("raises the party's attack", "indi_fury geo_fury"),
        ("raises the party's accuracy", "indi_precision geo_precision"),
        ("raises magic damage", "indi_acumen geo_acumen"),
        ("lowers the monster's defence", "indi_frailty geo_frailty"),
    ),
    "RUN": (
        ("holds the monster's attention", "flash foil"),
        ("cuts the damage you take", "phalanx"),
    ),
}

KEY = {}        # spell or roll name: {job: why}
for _job, _picks in _PICKS.items():
    for _why, _names in _picks:
        for _name in _names.split():
            KEY.setdefault(_name, {})[_job] = _why
