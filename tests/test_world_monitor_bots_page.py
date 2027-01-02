"""The Bots tab's Watch view without a page (world_monitor/bots-core.js), in Node: who is with whom, what just happened, what
they fight, which group the camera goes to, where it stands, and the words for it.

    python tests/test_world_monitor_bots_page.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
SCRIPT = r"""
const c = await import(process.argv[1]);
const bot = (id, name, more) => ({ id, name, online: true, zone: 100, lvl: 10, job: 'WAR', hpp: 100, mpp: 100, kind: 'hunt', ...more });
const world = (rows, players = []) => c.people({ bots: rows, players });
const out = {};
const rows = [bot(1, 'Anna'), bot(2, 'Bob', { leader: 'Anna', lvl: 12, hpp: 30, fight: true, mob: { id: 9, name: 'Bee', lvl: 14, hpp: 60 } }),
  bot(3, 'Cara', { leader: 'Anna', zone: 101 }), bot(4, 'Dora', { kind: 'town', zone: 230 }), bot(5, 'Eve', { kind: 'town', zone: 230 }),
  bot(6, 'Finn', { leader: 'Kenny' }), bot(7, 'Off', { online: false }), bot(8, 'Gus', { kind: 'fish', doing: 'fishing', work: { caught: 1, item: 5 } })];
const all = world(rows, [{ name: 'Kenny', zone: 100, lvl: 60 }, { name: 'Nowhere', zone: null }]);
const groups = c.makeGroups(all), by = (k) => groups.find((g) => g.key === k);
out.groups = groups.map((g) => [g.key, g.type, g.ids, c.title(g, all), c.levels(g)]);
const g = by('pAnna/100');
out.low = [g.low, g.minHp, g.fights];
const next = world(rows.map((r) => (r.id === 2 ? { ...r, hpp: 0 } : r.id === 1 ? { ...r, lvl: 11 } : r.id === 4 ? { ...r, zone: 231 } : r.id === 8 ? { ...r, work: { caught: 3, item: 6 } } : r)));
out.changes = c.changes(all, next).map((e) => [e.n, e.type, e.lvl ?? e.from ?? e.k ?? null]);
out.newTrip = c.changes(new Map([['8', { zone: 1, work: { caught: 7 } }]]), new Map([['8', { name: 'G', zone: 1, work: { caught: 1, item: 2 } }]])).map((e) => e.k);
out.first = c.changes(null, all).length;
out.tough = [-9, -3, 0, 1, 3, 5].map((d) => c.toughness(20, 20 + d));
const foes = new c.Foes(), noMob = world(rows.map(({ mob, ...r }) => r)), gone = c.makeGroups(noMob);
foes.take(groups, all, [], 0);
const at = () => { const f = foes.of('pAnna/100'); return f && [f.name, f.hpp, f.down, f.tough]; };
out.foe = [at()];
foes.take(gone, noMob, [{ id: 9, t: 1 }], 5); out.foe.push(at());
foes.take(gone, noMob, [{ id: 9, t: 1 }], 10); out.foe.push(at());
foes.take(gone, noMob, [{ id: 9, t: 1 }], 15); out.foe.push(at());
foes.take(groups, all, [], 20); foes.take(gone, noMob, [], 25); out.foe.push(at()); // (it got away)
const town = by('t230'), you = by('pKenny/100'), solo = by('s8');
out.score = [c.score(g, { foe: {} }) > c.score(you), c.score(you) > c.score(town), c.score(solo, { events: [{ type: 'fish' }] }) > c.score(solo), c.score(solo, { fav: true }) > c.score(solo)];
const r = (g, s, urgent = false) => ({ g, s, urgent }), pick = (o) => c.choose({ t: 1000, age: 0, ...o })?.key ?? null;
out.choose = [pick({ rows: [r(g, 5), r(you, 50)], live: g }), pick({ rows: [r(g, 5), r(you, 50, true)], live: g, age: 8 }), pick({ rows: [r(g, 50), r(you, 5)], live: g, age: 30 }),
  pick({ rows: [r(g, 50), r(you, 5)], live: g, force: true }), pick({ rows: [r(g, 30), r(you, 20)], live: null, seen: { 'pAnna/100': 950 } }), pick({ rows: [], live: null }), pick({ rows: [r(g, 50)], live: g, force: true })];
const say = (g, a, o) => c.status(g, a, o);
out.status = [say(g, all, { foe: { name: 'Bee', lvl: 14 } }), say(g, all, { foe: { name: 'Bee', down: true } }), say(g, all, { events: [{ type: 'up', n: 'Anna', lvl: 11 }] }), say(town, all),
  say(solo, all), say(solo, all, { events: [{ type: 'fish', item: 5, k: 1 }], item: () => 'Moat Carp' }), say(you, all)];
const cam = c.cameraFor([[500, 500], [510, 505]], 1000, 600), view = [cam.x - 500 / cam.s, cam.x + 500 / cam.s, cam.y - 300 / cam.s, cam.y + 300 / cam.s];
out.cam = [view.every((v) => v >= -0.01 && v <= 512.01), c.cameraFor([], 1000, 600).s > 0];
const boxes = [[500, 300], [502, 300], [500, 303], [20, 590]].map(([x, y]) => ({ x, y, w: 104, h: 84, focus: true })), foe = { x: 503, y: 297, w: 184, h: 204, heavy: true };
const sign = { x: 120, y: 550, w: 240, h: 100 };
c.arrange([...boxes, foe], [sign], 1000, 600);
const apart = (a, b) => Math.hypot((a.x - b.x) / ((a.w + b.w) / 2), (a.y - b.y) / ((a.h + b.h) / 2));
const every = [...boxes, foe, sign];
out.apart = Math.min(...every.flatMap((a, i) => every.slice(i + 1).map((b) => apart(a, b))));
out.inside = [...boxes, foe].every((b) => b.x >= b.w / 2 - 1 && b.x <= 1000 - b.w / 2 + 1 && b.y >= b.h / 2 - 1 && b.y <= 600 - b.h / 2 + 1);
out.sign = [sign.x, sign.y];
out.hull = c.hull([[0, 0], [10, 0], [5, 5], [10, 10], [0, 10]]).length;
const t = 9000, news = [[t, 'A', 'got killed in Xarcabard'], [t - 60, 'B', 'got killed in Xarcabard'], [t - 61, 'B', 'got killed in Xarcabard'], [t - 900, 'C', 'got killed in Xarcabard'],
  [t - 901, 'D', 'hit level 50 on WAR'], [t - 902, 'D', 'passed a limit break (cap 55)'], [t - 903, 'E', 'finished the quest a limit break quest'], [t - 904, 'F', 'switched to THF'],
  [t - 905, 'F', 'reached level 9 on WAR while you were away (from 2)']].map(([t, n, text]) => ({ t, n, text }));
out.stories = c.storyLines(news).map((l) => [l.names, l.zone || l.text, !!l.big]);
out.race = c.race([bot(1, 'B', { lvl: 75 }), bot(2, 'A', { lvl: 75 }), bot(3, 'C', { lvl: 9 }), bot(4, 'D', { lvl: 80, retired: true })], 2);
out.ls = c.linkshells([bot(1, 'A', { ls: 'X', lvl: 10 }), bot(2, 'B', { ls: 'X', lvl: 21 }), bot(3, 'C', { ls: 'Y', online: false }), bot(4, 'D')], { gain: { A: 2, C: 5 }, ko: { B: 1 } });
out.spot = [c.spotOf({ zone: 100, ids: ['1', '2'], name: 'N' }, [{ id: 2, map: 1, c: [10, 20], grid: 'A-1' }, { id: 1 }]), c.spotOf({ zone: 5, ids: ['9'], name: 'N' }, [])];
const at2 = world([bot(1, 'Anna', { kind: 'craft', work: { item: 50, made: 0, left: 3 } }), bot(2, 'Bob', { kind: 'craft', work: { item: 60, made: 2, left: 1 } }),
  bot(3, 'Cara', { kind: 'craft', doing: 'crafting (bonecraft, Beetle Mask)' }), bot(4, 'Dora', { kind: 'town' })]);
const log = [{ id: 1, n: 'Anna', t: 9, last: 9, item: 50, made: 0, parts: [] }, { id: 2, n: 'Bob', t: 5, last: 8, item: 70, made: 4, parts: [] }, { id: 4, n: 'Dora', t: 2, last: 3, item: 80, made: 1, parts: [] }, { id: 4, n: 'Dora', t: 1, last: 1, item: 81, made: 0, parts: [] }];
out.crafts = [c.craftRows(at2, log).map((r) => [r.n, r.item ?? null, r.made, !!r.now]), c.craftRows(at2, log, 2).length, c.craftRows(new Map(), log).map((r) => r.item)];
const gr = (key, zone, top, type = 'party') => ({ key, zone, type, lv: [1, top] });
out.areas = c.byArea([gr('a', 1, 20), gr('b', 2, 30), gr('c', 1, 40), gr('d', 3, 10), gr('me', 3, 5, 'you')], (g) => ({ 1: 'Zeruhn', 2: 'Altepa', 3: 'Jugner' })[g.zone]).map((a) => [a.name, a.rows.map((r) => r.key)]);
out.words = [c.poss('Lars'), c.poss('Anna'), c.few(1, 'party', 'parties'), c.few(2, 'party', 'parties')];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "Node is not installed")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        res = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT, (ROOT / "world_monitor" / "bots-core.js").as_uri()],
                             capture_output=True, text=True, timeout=30, encoding="utf-8")
        assert res.stdout.strip(), res.stderr
        cls.got = json.loads(res.stdout)

    def test_who_is_with_whom(self):
        groups = {g[0]: g[1:] for g in self.got["groups"]}
        self.assertEqual(groups["pAnna/100"], ["party", ["1", "2"], "Anna's party", "Lv 10-12"])
        self.assertEqual(groups["pAnna/101"][:2], ["solo", ["3"]])          # (a party in two areas is two groups)
        self.assertEqual(groups["pKenny/100"], ["you", ["you:Kenny", "6"], "Your party", "Lv 10-60"])
        self.assertEqual(groups["t230"][2], "2 bots in town")
        self.assertEqual(groups["s8"][0], "solo")
        self.assertEqual(len(groups), 5)                                    # (nobody offline, nobody without an area)
        self.assertEqual(self.got["low"], ["2", 30, 1])

    def test_what_just_happened(self):
        self.assertEqual(self.got["changes"], [["Anna", "up", 11], ["Bob", "ko", None], ["Dora", "move", 230], ["Gus", "fish", 2]])
        self.assertEqual((self.got["newTrip"], self.got["first"]), ([1], 0))

    def test_the_monster(self):
        self.assertEqual(self.got["tough"], ["easy prey", "decent challenge", "even match", "tough", "very tough", "incredibly tough"])
        self.assertEqual(self.got["foe"], [["Bee", 60, False, "tough"], ["Bee", 0, True, "tough"], ["Bee", 0, True, "tough"], None, None])

    def test_where_the_camera_goes(self):
        self.assertEqual(self.got["score"], [True] * 4)
        # too soon; urgent; still the best; Next scene; shown a moment ago; nobody; nowhere else
        self.assertEqual(self.got["choose"], [None, "pKenny/100", None, "pKenny/100", "pKenny/100", None, None])
        self.assertEqual(self.got["cam"], [True, True])

    def test_nobody_behind_the_signs(self):
        self.assertGreater(self.got["apart"], 0.85)
        self.assertTrue(self.got["inside"])
        self.assertEqual(self.got["sign"], [120, 550])
        self.assertEqual(self.got["hull"], 4)

    def test_the_words(self):
        self.assertEqual(self.got["status"], [["Hard fight with Bee: Bob at 30% HP", "bad"], ["Bee is beaten", "good"], ["Anna reached level 11", "good"],
                                              ["Shopping and talking", ""], ["Fishing", ""], ["Caught Moat Carp", "good"], ["Between fights", ""]])
        self.assertEqual(self.got["stories"], [[["A", "B"], "Xarcabard", False], [["C"], "Xarcabard", False], [["D"], "reached level 50 on WAR", True],
                                               [["D"], "passed a limit break (can now reach level 55)", True], [["E"], "finished a limit break quest", True]])
        self.assertEqual(self.got["words"], ["Lars'", "Anna's", "1 party", "2 parties"])

    def test_the_spot_for_the_world_map(self):
        self.assertEqual(self.got["spot"], [{"zone": 100, "name": "N", "map": 1, "x": 10, "y": 20, "grid": "A-1"}, {"zone": 5, "name": "N"}])

    def test_the_parties_under_their_areas(self):
        self.assertEqual(self.got["areas"], [["Jugner", ["me", "d"]], ["Altepa", ["b"]], ["Zeruhn", ["c", "a"]]])

    def test_who_crafts_now_comes_first(self):
        # (Bob's row in the log is an older job; Cara has none; Dora's empty job is left out)
        self.assertEqual(self.got["crafts"][0], [["Anna", 50, 0, True], ["Bob", 60, 2, True], ["Cara", None, 0, True], ["Bob", 70, 4, False], ["Dora", 80, 1, False]])
        self.assertEqual(self.got["crafts"][1:], [3, [70, 80]])

    def test_the_boards(self):
        self.assertEqual(([b["name"] for b in self.got["race"]["top"]], self.got["race"]["at75"]), (["A", "B"], 2))
        self.assertEqual([(r["name"], r["online"], r["avg"], r["gain"], r["ko"]) for r in self.got["ls"]], [("X", 2, 16, 2, 1), ("Y", 0, None, 5, 0)])

    def test_the_switch_and_the_stars_in_the_list(self):
        # (2.138.1) the Watch / List switch is above both views, in neither; every name of the List has its star
        def text(name):
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "world_monitor", name), encoding="utf-8") as f:
                return f.read()
        page = text("index.html")
        self.assertEqual(page.count('id="bw-switch"'), 1)
        self.assertLess(page.index('id="bw-switch"'), page.index('id="bw"'))
        self.assertLess(page.index('id="bw-switch"'), page.index('id="tiles"'))
        self.assertIn("${star(b.id, 'in')}${esc(b.name)}</td>", text("app.js"))
        # in the List the line has no height and lies on the tiles: without a z-index they take the switch's clicks
        rule = text("bots.css").split(".view-world:not(.watching) > .bw-topline {")[1].split("}")[0]
        self.assertIn("position: relative; z-index: 1;", rule)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
