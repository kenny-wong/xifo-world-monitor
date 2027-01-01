"""The Bags page of My stats: the quests that make your bags bigger, how far you are with them, and how to do each.
DOM-free.

Two lines of quests, each part open only after the one before it:
  * the Gobbiebag (ten parts): Bluffnix in Lower Jeuno takes four items and makes your own bag 5 slots bigger, 30 to 80.
  * the Moogle quests (three): the Moogle in the Mog House of your own nation makes the Mog Safe 10 slots bigger, 50 to
    80. Each wants a certain bed placed first.

What each part asks for (items, fame, the bed) comes from its script, read for its guide (world_monitor_guide.py). The
waits of the Moogle quests were longer before July 2014, and the fame Bluffnix asks for higher before February 2014: a
caller whose game still has those gives them (old_rules reads them from the files that set them).
"""
import re

LINES = (
    {"key": "bag", "log": 3, "quests": (27, 28, 29, 30, 74, 75, 93, 94, 123, 124), "first": 30, "step": 5,
     "bags": (0,), "fame": "jeuno"},
    {"key": "safe", "log": 4, "quests": (100, 101, 102), "first": 50, "step": 10, "bags": (1, 9), "fame": "nation"},
)
NATION_FAME = {0: "sandoria", 1: "bastok", 2: "windurst"}
# how long the Moogle waits: after the bed is placed, and after the items are handed over
WAITS = {"bed": "minute", "gift": "minute"}


def old_rules(texts):
    """{"fame": {quest's enum name: rank}, "waits": {"bed", "gift"}} of the files that put the older rules back, from
    their code. texts: [code]."""
    fame, waits = {}, {}
    for text in texts:
        if "GobbiebagQuest" in text:
            fame.update((name, int(rank)) for name, rank in
                        re.findall(r"\[\s*xi\.quest\.id\.jeuno\.(THE_GOBBIEBAG_PART_\w+?)\s*\]\s*=\s*(\d+)", text))
        if "bedPlacedTime" in text and "NextConquestTally" in text:
            waits["bed"] = "tally"
        if "onEventFinish" in text and "MOGHOUSE" in text.upper() and "JstMidnight" in text:
            waits["gift"] = "midnight"
    return {"fame": fame, "waits": waits}


def page(sizes, guide, asked, fame, nation, old=None):
    """The page: [{"key", "size" (None: not known), "first", "most", "done", "steps": [...]}], a step: {"log", "id",
    "name", "ja", "state": "done" | "now" (accepted) | "next" | "later" (a part before it is not done), "from", "to",
    "adds": whether it makes your bag bigger, "fame": {"need", "have" (None: not known), "en", "ja", "also", "who"},
    "needs", "instead", "where"}, and for the Moogle "waits".
    sizes: {bag: its slots}; guide: (log, id) -> build_guide(); asked: (log, id) -> the fame rank asked for; fame:
    world_monitor_fame.rows(); nation: 0, 1, 2 or None; old: {"fame": {(log, id): rank}, "waits"} (old_rules)."""
    old = old or {}
    ranks = {r["key"]: r for r in fame or []}
    out = []
    for line in LINES:
        size = sizes.get(line["bags"][0]) or None
        key = NATION_FAME.get(nation) if line["fame"] == "nation" else line["fame"]
        row = ranks.get(key) or {}
        steps, before = [], True
        for i, qid in enumerate(line["quests"]):
            at = (line["log"], qid)
            g = guide(*at)
            state = "done" if g["state"]["done"] else "now" if g["state"]["current"] else "next" if before else "later"
            before = state == "done"
            start = line["first"] + i * line["step"]
            need = (old.get("fame") or {}).get(at) or asked(*at) or 1
            steps.append({"log": at[0], "id": qid, "name": g["name"], "ja": g["ja"], "state": state, "from": start,
                          "to": start + line["step"], "adds": size is None or size < start + line["step"],
                          "fame": {"need": need, "have": row.get("rank"), "en": row.get("en", ""), "ja": row.get("ja", ""),
                                   "also": row.get("also", ""), "who": row.get("who")},
                          "needs": g["needs"], "instead": g.get("instead") or [], "where": g["where"]})
        block = {"key": line["key"], "size": size, "first": line["first"], "most": steps[-1]["to"], "steps": steps,
                 "done": sum(1 for s in steps if s["state"] == "done")}
        if line["key"] == "safe":
            block["waits"] = dict(WAITS, **(old.get("waits") or {}))
        out.append(block)
    return out
