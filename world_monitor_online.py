"""Adventurers online (2.91.0): the Live Players tab (a page of the World map until 2.92.0). A player who turns sharing on is seen by the others who
share, and sees them; everyone still plays in their own world. Off until it is turned on: nothing is sent or received.

This is the monitor's half: the settings (the kit's logs/online/settings.json), what you are doing (from the server
add-on's live file), and a sync every 1 to 60 minutes with the shared service, whose code is in online-service/.

What a sync sends: a random id made on this PC (the service keeps only a hash of it), the name you chose or none, job,
support job, levels, area, position rounded to 10 yalms, what you are doing, how often you sync and whether you want to be in the records. The answer is
everyone's list and how long to wait before the next sync; the service has no other way to read the list.

(2.120.0) The answer also has the players over time and the records (the most time online, the longest visits, the
favourite areas and jobs). "stats": true in a sync asks to be listed there by name; turning that off, or sharing, wipes
your name and times from them.

(2.94.0) Logging out leaves your last row there for a day, shown as offline ("keep" in a sync asks for that; the service
drops the rows of older monitors, which told their players so). Turning sharing off takes it away at once: that is
tried again until the service has heard it, also after a restart ("leave" in the settings).

(2.114.2) The last answer is kept beside the settings (last.json) while you share and play. A restart soon after a sync
shows it at once: the service refuses a second sync within 15 s, and the list used to stay empty until the next try.

Tested by tests/test_world_monitor_online.py with a stand-in service.
"""
import json
import os
import random
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import world_monitor_paths as paths
import world_monitor_update as update_info

SERVICE_URL = "https://xifo-world-monitor.pages.dev"      # the shared service; "" = there is none, and the page says so
EVERY = (60, 300, 900, 1800, 3600)      # how often to sync, the player's choice (seconds)
WATCH_S = 5                     # how often the live file is looked at while sharing is on
WATCH_OUT_S = 2                 # and while nobody is logged in: the list comes soon after you log in
OUT_S = 120                     # logged out this long (longer than a change of area): offline on the others' maps
OFFLINE_S = 86400               # (2.94.0) who logged out shows there for a day, greyed, at the last place
STILL_S = 600                   # nothing done for this long: away
FIGHT_S = 45                    # still fighting this long after the last fight (the walk to the next monster)
CRAFT_S = 60                    # the same for crafting and fishing (the pause between two tries)
MOVE_YALMS = 2                  # a step, not the rounding of a position
SOON_S = 20                     # a changed setting is sent this long after the last sync at the earliest
BACKOFF_S = (60, 120, 300, 600)         # after an error
MOVE_TRIES = 5                  # failures before a new address is given up for the old one
PLACE_AT_ONCE = 10
MAX_REPLY = 4 * 1024 * 1024
JOBS = ("WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST", "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU",
        "COR", "PUP", "DNC", "SCH", "GEO", "RUN")
DOING = ("fighting", "resting", "travelling", "town", "crafting", "fishing", "away")
HEALING, SYNTH = 33, 44         # the game's animation numbers
FISHING = {6, 38, 39, 40, 41, 42, 43, 50, 56, 57, 58, 59, 60, 61, 62}
NAME = re.compile(r"[A-Za-z]{3,15}")
ICON_THEMES = ("FFXI", "Classic", "FFXIV-1")    # XIUI's job icon sets


def round10(v):
    return int(round(float(v) / 10.0)) * 10


def next_utc_midnight(now):
    return (int(now) // 86400 + 1) * 86400


def city_zones(here=None):
    """The ids of the towns, from the World map's list of areas."""
    try:
        with open(os.path.join(here or paths.HERE, "atlas", "public", "data", "zones.json"), encoding="utf-8") as f:
            return {int(z["id"]) for z in json.load(f)["zones"] if z.get("kind") == "city"}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def read_peak(data, now):
    """(2.101.0) The answer's most players at once -> {"day": {"n", "t"}, "ever": {"n", "t"}} on this PC's clock, or None
    (a service from before, or a bad one)."""
    try:
        held, out = data.get("held") or 0, {}
        for key in ("day", "ever"):
            n, age = data["peak"][key]
            out[key] = {"n": int(n), "t": int(now - held - int(age))}
        return out
    except (KeyError, TypeError, ValueError):
        return None


def read_trend(data, now):
    """(2.120.0) The answer's players over time -> {"t": the first hour on this PC's clock, "n": [most online, one an
    hour], "ever": [all who had shared by then, or None], "days": the same with one a day, or None}, or None (a service
    from before, or a bad one)."""
    def line(d):
        n, ever = [int(v) for v in d["n"][:2500]], [None if v is None else int(v) for v in d["ever"][:2500]]
        if not n or len(n) != len(ever):
            raise ValueError("uneven")
        return {"t": int(now - int(data["aged"]) - int(d["age"])), "n": n, "ever": ever}

    try:
        out = line(data["trend"])
    except (KeyError, TypeError, ValueError):
        return None
    try:
        out["days"] = line(data["trend"]["days"])
    except (KeyError, TypeError, ValueError):
        out["days"] = None
    return out


def read_records(data, now):
    """(2.120.0) The answer's records -> {"since", "played", "total": [rows], "stay": [rows], "areas": [[zone, s]],
    "jobs": [[job, s]], "doing": [[activity, s]]}; a row is {"id", "name", "job", "lvl", "s"}. A row that is not as it should be is left out."""
    def people(rows):
        out = []
        for r in rows[:10]:
            try:
                pid, name, job, lv, s = r
                if (name is not None and not NAME.fullmatch(name)) or job not in JOBS:
                    continue
                out.append({"id": str(pid)[:16], "name": name, "job": job, "lvl": int(lv), "s": int(s)})
            except (TypeError, ValueError):
                continue
        return out

    try:
        d = data["records"]
        return {"since": int(now - int(data["aged"]) - int(d["age"])), "played": int(d["played"]), "total": people(d["total"]),
                "stay": people(d["stay"]), "areas": [[int(z), int(s)] for z, s in d["areas"][:10]],
                "jobs": [[j, int(s)] for j, s in d["jobs"][:10] if j in JOBS],
                "doing": [[k, int(s)] for k, s in d["doing"][:10] if k in DOING]}
    except (KeyError, TypeError, ValueError):
        return None


def post_json(url, body, version="", timeout=20):
    """POST body as JSON -> (HTTP status, the answer as a dict or None, its text). Network trouble raises OSError."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "XIFO-World-Monitor/%s" % version})
    ctx = update_info._context() if url.startswith("https:") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            code, raw = r.status, r.read(MAX_REPLY)
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read(20000)
    text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    return code, data if isinstance(data, dict) else None, text


def good_address(url):
    """An address the service may send monitors to: https and nothing but a host."""
    try:
        u = urllib.parse.urlparse(str(url))
        ok = u.scheme == "https" and u.hostname and not u.username and u.path in ("", "/") and not u.query and not u.fragment
    except ValueError:
        return None
    return "https://%s" % u.netloc if ok else None


class Online:
    """players(): the live file's real players now ([] when nobody is in the game). recent(): the names of the travel
    history, the latest first. place(rows): the rows with their spot on the area maps."""

    def __init__(self, folder, players, recent=lambda: [], place=lambda rows: rows, url=None, version="",
                 post=post_json, clock=time.time, cities=None):
        self.path = os.path.join(folder, "settings.json")
        self.last_path = os.path.join(folder, "last.json")
        self.read_players, self.read_recent, self.place = players, recent, place
        self.home = (SERVICE_URL if url is None else url).rstrip("/")
        self.version, self.post, self.clock = version, post, clock
        self.cities = city_zones() if cities is None else cities
        self.lock = threading.RLock()       # the settings and the state below
        self.net = threading.Lock()         # one request at a time
        self.wake = threading.Event()
        self.set = self._load()
        self.seen = {}                      # name -> what it did lately (observe)
        self.here = []                      # the players logged in at the last look
        self.here_at = 0
        self.on_map = False                 # the service has a row of ours that says we play
        # "gone": sharing was turned off, the row must go. "off": logged out, it stays as offline
        self.leave_due, self.leave_at, self.leave_fails = "gone" if self.set["leave"] else None, 0, 0
        self.rows, self.offline, self.rows_at = [], [], None
        self.spots = {}                     # (area, x, y, z) -> its place on the area's map
        self.pace, self.you = 60, None
        self.peak = None                    # the most players at once (read_peak)
        self.ever, self.trend, self.records = None, None, None     # (2.120.0) read_trend, read_records
        self.next_at, self.last_try, self.fails = 0, 0, 0
        self.trouble, self.paused_until = None, 0
        self._take_last(self.clock())

    # ---- the last answer, for a restart (2.114.2) ----
    def _take_last(self, now):
        """Goes on from the last answer when it is younger than SOON_S. An older one is not needed: a sync can go at once."""
        if not self.set["share"]:
            return
        try:
            with open(self.last_path, encoding="utf-8") as f:
                d = json.load(f)
            if d["v"] != 1 or d["url"] != self.url() or not 0 <= now - d["at"] < SOON_S:
                return
            rows, offline = ([dict(r, t=int(r["t"])) for r in d[key]] for key in ("players", "offline"))
            at, pace, you, peak = float(d["at"]), int(d["pace"]), str(d["you"]), d["peak"]
            more = d.get("ever"), d.get("trend"), d.get("records")
        except (OSError, ValueError, KeyError, TypeError):
            return
        self.rows, self.offline, self.rows_at = rows, offline, at
        self.pace, self.you, self.peak = pace, you, peak
        self.ever, self.trend, self.records = more
        self.on_map, self.last_try, self.next_at = True, at, at + SOON_S

    def _keep_last(self):
        """Writes the last answer down (with self.lock held)."""
        try:
            os.makedirs(os.path.dirname(self.last_path), exist_ok=True)
            tmp = self.last_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": 1, "url": self.url(), "at": self.rows_at, "pace": self.pace, "you": self.you,
                           "peak": self.peak, "players": self.rows, "offline": self.offline,
                           "ever": self.ever, "trend": self.trend, "records": self.records}, f)
            os.replace(tmp, self.last_path)
        except OSError:
            pass            # (only a restart is slower without it)

    def _forget(self):
        """Drops the others' list, here and in the file: only who shares and plays sees it (with self.lock held)."""
        self.rows, self.offline, self.rows_at = [], [], None
        self.ever, self.trend, self.records = None, None, None
        try:
            os.remove(self.last_path)
        except OSError:
            pass

    # ---- the settings ----
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        name = d.get("name")
        out = {"v": 1, "share": d.get("share") is True, "anon": d.get("anon") is True,
               "name": name if isinstance(name, str) and NAME.fullmatch(name) else "",
               "board": d.get("board") is not False,      # (2.120.0) listed by name in the records
               "every": d.get("every") if d.get("every") in EVERY else EVERY[0],
               "me": d.get("me") if isinstance(d.get("me"), str) else "",
               "install": d.get("install") if re.fullmatch(r"[0-9a-f]{32}", str(d.get("install") or "")) else "",
               "moved": None}
        # (2.93.0) the player has said on or off, so the popup does not ask. Before, only the id told: made at the first "on"
        out["chosen"] = d.get("chosen") is True or out["share"] or bool(out["install"])
        out["leave"] = d.get("leave") is True and not out["share"] and bool(out["install"])
        moved = d.get("moved")
        # an address the service gave us counts only while this version still has the address that gave it
        if isinstance(moved, dict) and moved.get("from") == self.home and good_address(moved.get("to")):
            out["moved"] = {"from": self.home, "to": good_address(moved["to"])}
        return out

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.set, f, indent=1)
        os.replace(tmp, self.path)

    def url(self):
        return self.set["moved"]["to"] if self.set["moved"] else self.home

    def change(self, body):
        """The page's changes: any of share, name ("" = the character's), anon, board, every, me. ValueError on a bad one."""
        if not isinstance(body, dict):
            raise ValueError("bad request")
        new = {}
        for key in ("share", "anon", "board"):
            if key in body:
                if not isinstance(body[key], bool):
                    raise ValueError("%s must be true or false" % key)
                new[key] = body[key]
        if "share" in new:
            new["chosen"] = True
        if "every" in body:
            if body["every"] not in EVERY or isinstance(body["every"], bool):
                raise ValueError("every must be one of %s" % ", ".join(map(str, EVERY)))
            new["every"] = body["every"]
        for key in ("name", "me"):
            if key in body:
                name = str(body[key] or "").strip()
                if name and not NAME.fullmatch(name):
                    raise ValueError("a name is 3 to 15 letters, without spaces or numbers")
                new[key] = name[:1].upper() + name[1:].lower()
        with self.lock:
            if new.get("share") and not self.home:
                raise ValueError("the shared service is not running yet")
            was = dict(self.set)
            self.set.update(new)
            if self.set["share"] and not self.set["install"]:
                self.set["install"] = secrets.token_hex(16)     # (made only when sharing is first turned on)
            if was["share"] != self.set["share"]:
                self.set["leave"] = was["share"]
            try:
                self._save()
            except OSError:
                self.set = was
                raise
            if self.set == was:
                return
            if was["share"] and not self.set["share"]:
                self.leave_due, self.leave_at, self.leave_fails = "gone", 0, 0
                self.trouble = None
                self._forget()
            elif self.set["share"]:
                if self.leave_due == "gone":
                    self.leave_due = None
                # sent soon, not at once: a name typed in steps is one sync. A pause of the service still holds
                self.next_at = max(self.last_try + SOON_S, self.paused_until) if was["share"] else self.paused_until
        self.wake.set()

    # ---- what you are doing ----
    def observe(self, players, now):
        """Remembers when each player last moved, fought and crafted or fished (one look at the live file)."""
        for p in players:
            s = self.seen.get(p["name"])
            if s is None:
                s = self.seen[p["name"]] = {"moved": now, "fight": 0, "craft": 0, "fish": 0, "at": None}
            at, old = (p.get("zone"), p.get("x") or 0, p.get("z") or 0), s["at"]
            if old is None or old[0] != at[0] or abs(old[1] - at[1]) + abs(old[2] - at[2]) >= MOVE_YALMS:
                s["at"] = at
                s["moved"] = now
            if p.get("fight"):
                s["fight"] = now
            if p.get("anim") == SYNTH:
                s["craft"] = now
            if p.get("anim") in FISHING:
                s["fish"] = now

    def doing(self, p, now):
        s = self.seen.get(p["name"]) or {"moved": now, "fight": 0, "craft": 0, "fish": 0}
        if now - s["fight"] <= FIGHT_S:
            return "fighting"
        if p.get("anim") == HEALING:
            return "resting"
        if now - s["fish"] <= CRAFT_S:
            return "fishing"
        if now - s["craft"] <= CRAFT_S:
            return "crafting"
        if now - max(s["moved"], s["fight"], s["fish"], s["craft"]) > STILL_S:
            return "away"
        return "town" if p.get("zone") in self.cities else "travelling"

    def me(self):
        """The player who is you: the one the World map shows as you, else the last one of the travel history, else the
        first by name (as pickMe in the atlas's live.js)."""
        if not self.here:
            return None
        by = {p["name"]: p for p in self.here}
        names = [self.set["me"]]
        if len(by) > 1:
            try:
                names += list(self.read_recent())
            except Exception:
                pass
        return next((by[n] for n in names if n in by), by[min(by)])

    def payload(self, now):
        """What a sync sends, or None while there is nobody to send (or a job this knows nothing of)."""
        p = self.me()
        if p is None or p.get("job") not in JOBS or p.get("zone") is None:
            return None
        name = None if self.set["anon"] else self.set["name"] or p["name"]
        if name is not None and not NAME.fullmatch(name):
            name = None
        sub = p.get("sub") if p.get("sub") in JOBS else ""
        return {"v": 1, "install": self.set["install"] or "(made when you turn sharing on)", "name": name, "job": p["job"],
                "sub": sub, "lv": int(p.get("lvl") or 1), "slv": int(p.get("slvl") or 0) if sub else 0,
                "zone": int(p["zone"]), "pos": [round10(p.get(k) or 0) for k in ("x", "y", "z")],
                "doing": self.doing(p, now), "every": self.set["every"], "keep": True, "stats": self.set["board"]}

    # ---- the syncs ----
    def look(self, now):
        """One look at who is in the game."""
        try:
            players = [p for p in self.read_players() or [] if p.get("name")]
        except Exception as e:
            print("[world monitor] players online: %s" % e, file=sys.stderr)
            players = []
        with self.lock:
            if players:
                self.here, self.here_at = players, now
                self.observe(players, now)
            elif self.here and now - self.here_at > OUT_S:
                self.here, self.seen = [], {}
                self.leave_due = self.leave_due or ("off" if self.on_map else None)
                self._forget()
                self.next_at = self.paused_until

    def tick(self, now=None):
        """Looks at the live file and syncs when it is time. Called every few seconds by loop()."""
        now = self.clock() if now is None else now
        self.look(now)
        with self.lock:
            leave = self.leave_due if now >= self.leave_at else None
            due = self.set["share"] and bool(self.home) and now >= self.next_at
            body = self.payload(now) if due else None
        if leave:
            self.leave(leave, now)
        elif body:
            self.sync(body, now)

    def leave(self, kind, now):
        """Tells the service we are offline ("off": tried once, a row nobody renews turns offline by itself) or gone
        ("gone": the row stays a day otherwise, so this is tried until it is heard)."""
        with self.net:
            with self.lock:
                if self.leave_due != kind:      # (turned on again, or off, meanwhile)
                    return
                self.leave_due, self.on_map = None, False
                url, install = self.url(), self.set["install"]
            body = {"v": 1, "install": install}
            try:
                code = self.post(url + "/api/leave", dict(body, off=True) if kind == "off" else body, self.version)[0]
            except (OSError, ValueError):
                code = 0
            with self.lock:
                if kind != "gone" or self.set["share"]:
                    return
                if code in (200, 400):          # (400: it would never take it)
                    self.set["leave"] = False
                    try:
                        self._save()
                    except OSError:
                        pass
                    return
                self.leave_fails += 1
                self.leave_due = "gone"
                self.leave_at = now + BACKOFF_S[min(self.leave_fails, len(BACKOFF_S)) - 1]

    def sync(self, body, now):
        with self.net:
            with self.lock:
                self.last_try = now
                url = self.url()
            try:
                code, data, text = self.post(url + "/api/status", body, self.version)
            except (OSError, ValueError) as e:
                code, data, text = 0, None, str(getattr(e, "reason", e))
            rows, offline = None, []
            if code == 200 and data and isinstance(data.get("players"), list):
                rows = self._read_rows(data, data["players"], now)
                if isinstance(data.get("offline"), list):       # (a service from before 2.94.0 has none)
                    offline = self._read_rows(data, data["offline"], now)
            with self.lock:
                self._answer(code, data, text, rows, offline, now)
            if rows or offline:
                self._place(rows, offline)
            with self.lock:
                if rows is not None and self.rows_at == now:    # (not turned off or logged out meanwhile)
                    self._keep_last()

    def _read_rows(self, data, given, now):
        """One of the answer's lists as rows, without our own, each with "t" (when it was news, on this PC's clock). A row that
        is not as it should be is left out."""
        cols, held, rows = data.get("cols") or [], data.get("held") or 0, []
        for r in given:
            try:
                d = dict(zip(cols, r))
                if d["id"] == data.get("you"):
                    continue
                name = d["name"]
                if name is not None and not NAME.fullmatch(name) or d["job"] not in JOBS or d["sub"] and d["sub"] not in JOBS:
                    continue
                rows.append({"id": str(d["id"])[:16], "name": name, "job": d["job"], "sub": d["sub"] or "",
                             "lvl": int(d["lv"]), "slvl": int(d["slv"]), "zone": int(d["zone"]), "x": int(d["x"]),
                             "y": int(d["y"]), "z": int(d["z"]), "doing": str(d["doing"]), "every": int(d["every"]),
                             "keep": bool(d.get("keep")), "t": int(now - held - int(d["age"]))})
            except (KeyError, TypeError, ValueError):
                continue
        return rows

    def _place(self, rows, offline=()):
        """Puts the rows on their area's maps (map, c, grid). After the list is shown: the first look at an area's
        pictures takes a while, and the world map does not need it. Spots are remembered (they are rounded, so few)."""
        def key(r):
            return r["zone"], r["x"], r["y"], r["z"]
        new = [r for r in {key(r): r for r in [*rows, *offline]}.values() if key(r) not in self.spots]
        try:
            for i in range(0, len(new), PLACE_AT_ONCE):     # (a few at a time: the page's own requests go in between)
                for r in self.place(new[i:i + PLACE_AT_ONCE]):
                    self.spots[key(r)] = {k: r[k] for k in ("map", "c", "grid") if k in r}
                time.sleep(0.02)
        except Exception as e:
            print("[world monitor] placing the players online failed: %s" % e, file=sys.stderr)
        placed, placed_off = ([dict(r, **self.spots.get(key(r), {})) for r in some] for some in (rows, offline))
        if len(self.spots) > 20000:
            self.spots.clear()
        with self.lock:
            if self.rows is rows:       # (not turned off or logged out meanwhile)
                self.rows, self.offline = placed, placed_off

    def _answer(self, code, data, text, rows, offline, now):
        every = self.set["every"]
        if code == 200 and data and data.get("moved"):
            to = good_address(data["moved"])
            if to and to != self.url():
                # asks the new address at once; after a second move in a row a minute later, so that two addresses
                # that point at each other are not asked without end
                self.next_at = now + (60 if self.set["moved"] else 0)
                self.set["moved"] = {"from": self.home, "to": to} if to != self.home else None
                try:
                    self._save()
                except OSError:
                    pass
                return
            code, text = 0, "the service moved"
        if rows is not None:
            self.fails, self.trouble, self.paused_until = 0, None, 0
            self.on_map = True
            if not self.set["share"]:           # turned off meanwhile: that answer is not for us any more
                self.leave_due = "gone"
                return
            self.you = str(data.get("you") or "")[:16]
            self.pace = min(3600, max(60, int(data.get("pace") or 60)))
            self.rows, self.offline, self.rows_at = rows, offline, now
            self.peak = read_peak(data, now)
            self.ever = data["ever"] if isinstance(data.get("ever"), int) else None
            self.trend, self.records = read_trend(data, now), read_records(data, now)
            self.next_at = now + min(3600, max(every, int(data.get("next") or 0)))
            return
        if code == 429 and data and data.get("next"):
            self.next_at = now + min(3600, max(SOON_S, int(data["next"])))
            return
        # the host's daily limit: Cloudflare's own page (error 1027), or the service saying so
        if (data or {}).get("paused") or (code in (429, 503) and "1027" in text):
            # back a little after midnight UTC, not everyone in the same second
            self.paused_until = self.next_at = next_utc_midnight(now) + random.randint(30, 600)
            self.trouble = "limit"
            return
        self.fails += 1
        self.trouble = "refused" if code == 400 else "error"
        self.next_at = now + max(BACKOFF_S[min(self.fails, len(BACKOFF_S)) - 1], every if code == 400 else 0)
        if self.set["moved"] and self.fails >= MOVE_TRIES:
            self.set["moved"], self.fails = None, 0
            try:
                self._save()
            except OSError:
                pass

    def loop(self):
        while True:
            try:
                self.tick()
            except Exception as e:
                print("[world monitor] players online: %s" % e, file=sys.stderr)
            self.wake.wait(60 if not (self.set["share"] or self.leave_due) else WATCH_S if self.here else WATCH_OUT_S)
            self.wake.clear()

    # ---- the page ----
    def _state(self, me):
        return ("none" if not self.home else "off" if not self.set["share"] else "out" if me is None
                else self.trouble or ("ok" if self.rows_at else "wait"))

    def brief(self):
        """(2.94.0) The top bar's sharing switch (in GET /api/world)."""
        with self.lock:
            return {"share": self.set["share"], "chosen": self.set["chosen"], "state": self._state(self.me())}

    def report(self, now=None):
        """What the Live Players tab shows (GET /api/online). "me" and "here" (everyone logged in here) stay on this PC."""
        now = self.clock() if now is None else now
        if not self.set["share"]:       # (the loop hardly looks while sharing is off, and the page shows what would go)
            self.look(now)
        with self.lock:
            p, s = self.me(), self.set
            sends = self.payload(now)
            if sends and s["install"]:
                sends["install"] = s["install"][:6] + "..."     # (whoever has all of it can sync in your place)
            state = self._state(p)
            return {"v": 1, "now": int(now), "state": state, "share": s["share"], "chosen": s["chosen"], "name": s["name"], "anon": s["anon"],
                    "every": s["every"], "pace": self.pace, "char": p["name"] if p else None,
                    "me": {"name": p["name"], "job": p.get("job"), "sub": p.get("sub") or "", "lvl": p.get("lvl"),
                           "slvl": p.get("slvl") or 0, "zone": p.get("zone"), "x": p.get("x"), "y": p.get("y"), "z": p.get("z"),
                           "doing": self.doing(p, now)} if p else None,
                    "here": sorted(q["name"] for q in self.here),
                    "you": self.you, "last": int(self.rows_at) if self.rows_at else None,
                    "next": int(max(0, self.next_at - now)), "sends": sends,
                    "players": self.rows if s["share"] and p else [],
                    "peak": self.peak if s["share"] and p else None,
                    "board": s["board"],
                    "ever": self.ever if s["share"] and p else None,
                    "trend": self.trend if s["share"] and p else None,
                    "records": self.records if s["share"] and p else None,
                    "offline": [r for r in self.offline if now - r["t"] < OFFLINE_S] if s["share"] and p else []}


def icon_folder(ashita_dir):
    """The job icons of the XIUI add-on in the player's own game folder, or None. The monitor carries no game art: the
    page has plain symbols of its own for a game without XIUI."""
    folder = os.path.join(ashita_dir or "", "addons", "xiui", "assets", "jobs")
    return folder if ashita_dir and os.path.isdir(folder) else None


def icon_themes(ashita_dir):
    folder = icon_folder(ashita_dir)
    return [t for t in ICON_THEMES if folder and os.path.isfile(os.path.join(folder, t, "war.png"))]


def job_icon(ashita_dir, theme, job):
    """One icon's PNG bytes, or None."""
    folder = icon_folder(ashita_dir)
    if folder is None or theme not in ICON_THEMES or str(job).upper() not in JOBS:
        return None
    try:
        with open(os.path.join(folder, theme, "%s.png" % job.lower()), "rb") as f:
            data = f.read(200000)
    except OSError:
        return None
    return data if data.startswith(b"\x89PNG") else None
