"""Fame (reputation) on the Character page of My stats: one row for each part of the world that keeps its own.

The game counts points and turns them into a rank from 1 to 9. Jeuno has none of its own: it is half of what San d'Oria,
Bastok and Windurst have together; Selbina and Rabao are two thirds of what San d'Oria and Bastok have together.
A caller may know the points, only the rank, or nothing yet.
"""

# the points each rank starts at (since February 2014; https://wiki.ffo.jp/html/2683.html has them divided by ten)
RANKS = (0, 50, 125, 225, 325, 425, 488, 550, 613)
MOST = 2500

# key, English, Japanese, what else goes by it
AREAS = (
    ("sandoria", "San d'Oria", "サンドリア", ""),
    ("bastok", "Bastok", "バストゥーク", ""),
    ("windurst", "Windurst", "ウィンダス", "also Mhaura and Kazham"),
    ("jeuno", "Jeuno", "ジュノ", "rises with the fame of the three nations"),
    ("selbina", "Selbina and Rabao", "セルビナ・ラバオ", "rises with San d'Oria and Bastok"),
    ("norg", "Norg", "ノーグ", "also the Tenshodo"),
    ("adoulin", "Adoulin", "アドゥリン", ""),
)


def rank_of(points, ranks=RANKS):
    """The rank (1 to 9) these points give."""
    return max(1, sum(1 for start in ranks if points >= start))


def shared(points):
    """{"jeuno", "selbina"}: the points of the two that follow the nations', from {"sandoria", "bastok", "windurst"}."""
    s, b, w = (int(points.get(k) or 0) for k in ("sandoria", "bastok", "windurst"))
    return {"jeuno": min(MOST, (s + b + w) // 2), "selbina": min(MOST, (s + b) * 2 // 3)}


def rows(known, ranks=RANKS, more=None, skip=()):
    """The rows of the page, in order. known: {key: {"points" or "rank", "at" (when it was learnt)}};
    more: {key: {...}} to add to a row; skip: keys to leave out.
    A row: {key, en, ja, also, rank (None: not known), points, start (this rank's first point), next (None at rank 9), at}"""
    out = []
    for key, en, ja, also in AREAS:
        if key in skip:
            continue
        k = known.get(key) or {}
        points = k.get("points")
        rank = rank_of(points, ranks) if points is not None else k.get("rank")
        row = {"key": key, "en": en, "ja": ja, "also": also, "rank": rank, "points": points, "start": None, "next": None,
               "at": k.get("at")}
        if rank and points is not None:
            row["start"] = ranks[rank - 1]
            row["next"] = ranks[rank] if rank < len(ranks) else None
        row.update((more or {}).get(key) or {})
        out.append(row)
    return out
