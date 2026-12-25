"""NM names against the wikis: atlas/public/game/wiki.json, the links and the photo of an NM's card, and the matching
rules of tools/make_wiki_names.py. Nothing is asked over the network.

    python tests/test_world_monitor_wiki.py
"""
import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_wiki_names as maker  # noqa: E402
import world_monitor_nms as nms  # noqa: E402

FAILED = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


print("== matching")
index = {}
for t in ("No'Mho Crimsonarmor", "Lamie No.9", "Darkness", "Kirin", "Hydra", "Hydra (NM)", "Koschei"):
    index.setdefault(maker.norm(t), []).append(t)
pages = {t: {"title": t, "cats": ["Bestiary"], "missing": False} for ts in index.values() for t in ts}
pages["Darkness"] = {"title": "Darkness", "cats": ["Weather"], "missing": False}
pages["Hydra"] = {"title": "Category:Hydra", "cats": [], "missing": False}
check(maker.pick("NoMho Crimsonarmor", "ffx", index, pages) == "No'Mho Crimsonarmor", "apostrophes come back")
check(maker.pick("NoMho Crimsonarmor past", "ffx", index, pages) == "No'Mho Crimsonarmor", "a copy of an NM: its page")
check(maker.pick("Lamie No9", "ffx", index, pages) == "Lamie No.9", "dots too")
check(maker.pick("Kirin ER", "bg", index, pages) == "Kirin", "a battle's copy")
check(maker.pick("Koshchei", "bg", index, pages) == "Koschei", "a spelling looked at by hand")
check(maker.pick("Hydra", "ffx", index, pages) == "Hydra (NM)", "the monster's page before another kind")
check(maker.pick("Darkness", "ffx", index, pages) == "", "a page about the weather is not the NM's")
check(maker.pick("Yagudo Centurion", "ffx", index, pages) == "", "a word of the name is never taken off")
page = {"main": False, "files": ["File:Abyssea map.png", "File:Chasmic Hornet.jpg"]}
check(maker.own_file("Chasmic Hornet", page) == "File:Chasmic Hornet.jpg", "a picture the page does not mark")
check(maker.own_file("Chasmic Hornet", dict(page, main=True)) is None, "not needed when it marks one")

print("== wiki.json")
data = nms.wiki_names()
with open(maker.DATA, encoding="utf-8") as f:
    here = {n["name"] for n in json.load(f)["nms"]}
with open(maker.MOBS, encoding="utf-8") as f:
    here |= {k[3] for k in json.load(f)["keys"] if k[0] != "tp"}
check(len(data) > 500 and not set(data) - here,
      "every name is one of this world's (else run tools/make_wiki_names.py): %s" % sorted(set(data) - here)[:5])
check(data.get("NoMho Crimsonarmor") == {"bg": "No'Mho Crimsonarmor", "ffx": "No'Mho Crimsonarmor"}, "No'Mho")

print("== links")
links = nms.wiki_links("NoMho Crimsonarmor")
check(links["ffxiclopedia"] == "https://ffxiclopedia.fandom.com/wiki/No'Mho_Crimsonarmor"
      and links["bgwiki"] == "https://www.bg-wiki.com/ffxi/No'Mho_Crimsonarmor" and links["search"] == [], "No'Mho's pages")
links = nms.wiki_links("Darkness")
check(links["search"] == ["bgwiki", "ffxiclopedia"] and "search=Darkness" in links["bgwiki"]
      and "Special:Search?query=Darkness" in links["ffxiclopedia"], "no page: the searches, and said so")
check(links.get("google") == "https://www.google.com/search?q=Darkness+FFXI", "and Google's")
check("google" not in nms.wiki_links("NoMho Crimsonarmor"), "not when a wiki has a page")

print("== family pictures")
cards = nms.fam_cards()
with open(maker.DATA, encoding="utf-8") as f:
    every = json.load(f)["nms"]
files = {r[0] for r in list(cards["fam"].values()) + list(cards["mob"].values())}
folder = os.path.join(os.path.dirname(nms.FAM_CARDS), "famcard")
check(len(files) > 150 and files == set(os.listdir(folder)), "famcard.json names the pictures there are")
lost = sorted({n["species"] for n in every if n.get("species") and n["species"] not in cards["species"]})
check(len(lost) < 10, "nearly every NM's family is known (else run atlas/tools/make_fam_cards.py): %s" % lost[:8])
species, fam = next((s, f) for s, f in cards["species"].items() if f == "quadav")
got = nms.family_picture("Some Quadav", species)
check(got and got["family"] == "Quadav" and got["src"] == "/atlas/game/famcard/quadav.webp" and got["by"] == "BG Wiki"
      and got["page"].startswith("https://www.bg-wiki.com/ffxi/File:"), "the family's, said to be one")
got = nms.family_picture("Fervid Funguar", None)
check(got and got["family"] == "" and got["by"] == "FFXIclopedia", "a monster's own picture")
got = nms.family_picture("Erupting Geyser", None)
check(got is None or got["src"].endswith("mob-steam-spout.webp"), "a borrowed one")
check(nms.family_picture("Nobody", "no_such_species") is None, "none for a family without a picture")

print("== photo")
calls = []


def opener(answer):
    def open_url(url):
        calls.append(url)
        return io.BytesIO(json.dumps(answer).encode())
    return open_url


SRC = "https://static.wikia.nocookie.net/ffxi/images/a/x.jpg"
thumb = {"query": {"pages": {"1": {"thumbnail": {"source": SRC}}}}}
info = {"query": {"pages": {"1": {"imageinfo": [{"thumburl": SRC}]}}}}
now = 1800000000
cache = os.path.join(tempfile.mkdtemp(), "photos.json")
# (a miss kept under the server's spelling, from before the page was known)
with open(cache, "w", encoding="utf-8") as f:
    json.dump({"NoMho Crimsonarmor": {"src": None, "at": now,
                                      "page": "https://ffxiclopedia.fandom.com/wiki/NoMho_Crimsonarmor"}}, f)
got = nms.photo_source("NoMho Crimsonarmor", cache, opener(thumb), now=now)
check(got and got["src"] == SRC and len(calls) == 1 and "No%27Mho_Crimsonarmor" in calls[0],
      "asked by the wiki's name, though an old miss was kept")
nms.photo_source("NoMho Crimsonarmor", cache, opener(thumb), now=now)
check(len(calls) == 1, "and kept")
calls.clear()
check(nms.photo_source("Darkness", cache, opener(thumb), now=now) is None and not calls, "no page: nothing asked")
got = nms.photo_source("Chasmic Hornet", cache, opener(info), now=now)
check(got and got["src"] == SRC and "imageinfo" in calls[0] and "File%3AChasmic%20Hornet.jpg" in calls[0],
      "a picture by its file name")

print("\n%d failed" % len(FAILED) if FAILED else "\nall ok")
sys.exit(1 if FAILED else 0)
