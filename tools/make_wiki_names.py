"""Makes atlas/public/game/wiki.json: the wiki page of every NM whose page is not simply its name.

The server's names drop the apostrophes and dots ("NoMho Crimsonarmor" is the wikis' "No'Mho Crimsonarmor") and copy
an NM for its battles ("Kirin ER", "Pandemonium Warden 2"), so a link or a photo asked for by that name finds no page.
This asks FFXIclopedia and BG Wiki for their page titles once and keeps only what differs:

    {"nms": {name: {"ffx": title, "bg": title, "pic": file}}}

"" = the wiki has no page: the program searches the wiki instead. "pic": the FFXIclopedia page has a picture named after
the NM but does not mark it as the page's picture, so the program asks for that file.

The names are those of world_monitor/nm_data.json and the atlas's key monsters, so run it after either is made again:

    python tools/make_wiki_names.py [--cache <folder>]     # ~5 minutes; --cache keeps the answers for another run
"""
import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "world_monitor", "nm_data.json")
MOBS = os.path.join(ROOT, "atlas", "public", "game", "mobs.json")
OUT = os.path.join(ROOT, "atlas", "public", "game", "wiki.json")
APIS = {"ffx": "https://ffxiclopedia.fandom.com/api.php", "bg": "https://www.bg-wiki.com/api.php"}
AGENT = "wiki-link-check/1.0"

# what the server puts after a name for its copies of a monster (a battle, an area, a job, a size)
SUFFIX = re.compile(
    r" (\d+|past|ER|SA|TVR|NM|bv2|clone|pet|qm|ASA|WTB|TBE|TBF|TBI|TBL|TBW|TSTBE|TSTBF|TSTBI|TSTBL|TSTBW|HTBF|"
    r"blm|blu|brd|bst|cor|drg|drk|mnk|nin|pld|rdm|rng|sam|smn|thf|war|whm|mage|melee|einherjar|assault|campaign|"
    r"Besieged|Strange Happenings|Apoc Nigh|WTC|DN|WD|BS|QD|COS|TR|PX|NI|PD|PH|PM|PV|SG|FdH|TSM|VNM|provenance|"
    r"BLM|BRD|BST|DRG|DRK|MNK|NIN|PLD|RDM|RNG|SAM|SMN|THF|WAR|WHM|B|Boss|Letum|Nox|Somnus|Umbra|"
    r"fished|grow|Large|Small|XLarge|V1|V2|Beaucedine|Ranguemont|Movalpolos|Korroloka|Qufim|Zeruhn|Gwora|Corridor|Throne|"
    r"Eldieme|Beadeaux|LaVaule|Quicksand|Dark|Ice|Wind|S|D|A|V|E)$|(?<=[a-z])(S|V1|V2)$")
NOT_MONSTER = {"Weather", "Magic", "Spells", "Skillchain", "Terminology"}
# looked at by hand (2026-12-24): the server and a wiki spell these differently by a letter
BOTH = {"Ambuscader Antlion": "Ambusher Antlion", "Koshchei": "Koschei"}
ALIASES = {
    "ffx": dict(BOTH, **{"Alpluachra": "Alphuachra", "Ashtaerh the Gallvexed": "Ashtaerth the Gallvexed",
                         "Demishagin White Mage": "Demisahagin White Mage", "Elemental Gyves": "Elemental Gyve",
                         "Rainbringer Yjatvot": "Rainbringer Vjatvot"}),
    "bg": dict(BOTH, **{"Exoplates": "Exoplate", "Gosspix Blabberlips": "Gosspix Blabblerlips",
                        "Vermilion-eared Noberry": "Vermillion-eared Noberry"}),
}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def forms(name):
    """The name, then the name with the server's suffixes taken off one at a time."""
    out = [name]
    while True:
        short = SUFFIX.sub("", out[-1])
        if short == out[-1] or not short:
            return out
        out.append(short)


def is_monster(cats):
    return any(c in ("Bestiary", "HNM", "NM Stub") or "Notorious Monster" in c for c in cats)


def candidates(form, index):
    """Page titles that are the name written another way, and its "(NM)" page; the exact spelling first."""
    out = []
    for key in (norm(form) + "nm", norm(form)):
        out += sorted(index.get(key, []), key=lambda t: (t != form, t))
    return out


def asked_forms(name, wiki):
    """The names to look a wiki up by: forms(), each followed by its spelling on that wiki when that differs."""
    out = []
    for form in forms(name):
        out += [form] + ([ALIASES[wiki][form]] if form in ALIASES[wiki] else [])
    return out


def pick(name, wiki, index, pages):
    """The monster's page title on one wiki, or "" when it has none. pages: {asked title: {"title", "cats",
    "missing"}}. A monster's page comes before another kind of page about it (an NPC you fight), and a spell or a
    skillchain that only shares the word is never taken."""
    for form in asked_forms(name, wiki):
        usable = []
        for t in candidates(form, index):
            p = pages.get(t)
            if p and not p["missing"] and not NOT_MONSTER & set(p["cats"]):
                usable.append((not is_monster(p["cats"]), t))
        if usable:
            title = min(usable, key=lambda u: u[0])[1]      # (a monster's page first, else the first)
            return pages[title]["title"]                    # (a redirect is linked where it ends)
    return ""


# ---------------------------------------------------------------- asking the wikis
def api(base, **params):
    params.update(format="json", formatversion="2")
    url = base + "?" + urllib.parse.urlencode(params)
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=40) as r:
                return json.loads(r.read())
        except OSError as e:
            if i == 3:
                raise
            print("  asking again:", e, flush=True)
            time.sleep(3 + 5 * i)


def all_titles(base):
    out, cont = [], {}
    while True:
        r = api(base, action="query", list="allpages", apnamespace="0", aplimit="max", apfilterredir="all", **cont)
        out += [p["title"] for p in r["query"]["allpages"]]
        if "continue" not in r:
            return out
        cont = r["continue"]
        time.sleep(0.2)


def page_info(base, titles):
    """{title: {"title": where it leads, "cats": [...], "missing": bool}}"""
    out = {}
    for i in range(0, len(titles), 50):
        part, cont, pages, moved = titles[i:i + 50], {}, {}, {}
        while True:
            r = api(base, action="query", titles="|".join(part), redirects="1", prop="categories", cllimit="max", **cont)
            q = r.get("query", {})
            moved.update({x["from"]: x["to"] for x in q.get("normalized", []) + q.get("redirects", [])})
            for p in q.get("pages", []):
                d = pages.setdefault(p["title"], {"cats": [], "missing": bool(p.get("missing") or p.get("invalid"))})
                d["cats"] += [c["title"].split(":", 1)[1] for c in p.get("categories", [])]
            if "continue" not in r:
                break
            cont = r["continue"]
        for t in part:
            end, seen = t, set()
            while end in moved and end not in seen:
                seen.add(end)
                end = moved[end]
            out[t] = dict(pages.get(end, {"cats": [], "missing": True}), title=end)
        time.sleep(0.3)
    return out


def pictures(titles):
    """{title: {"main": bool, "files": [...]}} for FFXIclopedia pages: has it a page picture, and which files are on it."""
    out = {}
    for i in range(0, len(titles), 50):
        cont = {}
        while True:
            r = api(APIS["ffx"], action="query", titles="|".join(titles[i:i + 50]), prop="pageimages|images",
                    pilimit="max", imlimit="max", **cont)
            for p in r.get("query", {}).get("pages", []):
                d = out.setdefault(p["title"], {"main": False, "files": []})
                d["main"] = d["main"] or bool(p.get("pageimage"))
                d["files"] += [x["title"] for x in p.get("images", [])]
            if "continue" not in r:
                break
            cont = r["continue"]
        time.sleep(0.3)
    return out


def own_file(title, page):
    """The file on the NM's page that is named after it, when the page has no picture of its own; None."""
    if not page or page["main"]:
        return None
    want = norm(re.sub(r" \(NM\)$", "", title))
    for f in page["files"]:
        stem = f.split(":", 1)[-1].rsplit(".", 1)[0]
        if re.search(r"\.(jpe?g|png)$", f, re.I) and want in norm(stem) and not re.search(r"map|nms", stem, re.I):
            return f
    return None


def names_here():
    with open(DATA, encoding="utf-8") as f:
        names = {n["name"] for n in json.load(f)["nms"]}
    with open(MOBS, encoding="utf-8") as f:
        names |= {k[3] for k in json.load(f)["keys"] if k[0] != "tp"}
    return sorted(names)


def kept(cache, file, make):
    if not cache:
        return make()
    path = os.path.join(cache, file)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    got = make()
    os.makedirs(cache, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(got, f, ensure_ascii=False)
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", help="a folder that keeps the wikis' answers")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    names = names_here()
    found = {}
    for wiki, base in APIS.items():
        print(wiki, "page titles", flush=True)
        index = {}
        for t in kept(args.cache, wiki + "-titles.json", lambda: all_titles(base)):
            index.setdefault(norm(t), []).append(t)
        ask = sorted({t for n in names for form in asked_forms(n, wiki) for t in candidates(form, index)})
        print(wiki, len(ask), "pages to look at", flush=True)
        pages = kept(args.cache, wiki + "-pages.json", lambda: page_info(base, ask))
        found[wiki] = {n: pick(n, wiki, index, pages) for n in names}
        print(wiki, "no page for", sum(1 for t in found[wiki].values() if not t), "of", len(names), flush=True)
    print("ffx pictures", flush=True)
    have = sorted({t for t in found["ffx"].values() if t})
    seen = kept(args.cache, "ffx-pictures.json", lambda: pictures(have))
    nms = {}
    for n in names:
        differ = {w: found[w][n] for w in APIS if found[w][n] != n}
        pic = own_file(found["ffx"][n], seen.get(found["ffx"][n]))
        if pic:
            differ["pic"] = pic
        if differ:
            nms[n] = differ
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"note": "tools/make_wiki_names.py", "nms": nms}, f, ensure_ascii=True, separators=(",", ":"),
                  sort_keys=True)
        f.write("\n")
    print(args.out, len(nms), "names written")


if __name__ == "__main__":
    main()
