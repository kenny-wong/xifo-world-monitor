"""Levels from before the travel log, read from the kit's backups (world_monitor_level_history.py), on made-up ones."""
import gzip
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import world_monitor_level_history as history
import world_monitor_skill_caps as skill_caps
import world_monitor_skills as skills_info

DUMP = """CREATE TABLE `char_exp` (
  `charid` int(10) unsigned NOT NULL,
  `war` smallint(5) unsigned NOT NULL DEFAULT 0,
  PRIMARY KEY (`charid`)
);
INSERT INTO `char_exp` VALUES
(1,999);
CREATE TABLE `char_jobs` (
  `charid` int(10) unsigned NOT NULL,
  `unlocked` int(10) unsigned NOT NULL DEFAULT 126,
  `genkai` tinyint(2) unsigned NOT NULL DEFAULT 50,
  `war` tinyint(2) unsigned NOT NULL DEFAULT 0,
  `mnk` tinyint(2) unsigned NOT NULL DEFAULT 0,
  `pld` tinyint(2) unsigned NOT NULL DEFAULT 0,
  PRIMARY KEY (`charid`)
) ENGINE=InnoDB;
/*!40000 ALTER TABLE `char_jobs` DISABLE KEYS */;
INSERT INTO `char_jobs` VALUES
%s;
UNLOCK TABLES;
CREATE TABLE `char_later` (
(1,126,50,75,75,75);
"""


def stamp(text):
    return int(time.mktime(time.strptime(text, "%Y%m%d-%H%M%S")))


class Backups(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "backups")
        os.makedirs(os.path.join(self.dir, "world"))
        self.store = os.path.join(self.tmp.name, "stats", "level_backups.json")
        self.players = [{"id": 1, "name": "Kenny"}, {"id": 2, "name": "Alt"}]
        self.dump("db-before-coop-20261201-034112.sql", "(1,126,50,8,1,0),\n(16000000,126,50,30,1,0)")
        self.dump(os.path.join("world", "db-nightly-20261204-180215.sql.gz"), "(1,126,50,18,1,0),(2,126,50,1,5,0)")
        self.zip("Kenny-before-editor-20261207-010427.zip", "Kenny", [126, 50, 30, 13, 0])
        self.zip("Bot-before-editor-20261207-020427.zip", "Bot", [126, 50, 60, 60, 0])
        self.zip("Kenny-before-editor-20261220-010427.zip", "Kenny", [126, 50, 60, 44, 0])
        self.before = stamp("20261209-000000")

    def tearDown(self):
        self.tmp.cleanup()

    def dump(self, name, rows):
        with (gzip.open if name.endswith(".gz") else open)(os.path.join(self.dir, name), "wb") as f:
            f.write((DUMP % rows).encode())

    def zip(self, name, who, row):
        with zipfile.ZipFile(os.path.join(self.dir, name), "w") as z:
            z.writestr("passport.json", json.dumps({"name": who, "tables": {"char_jobs": {
                "cols": ["unlocked", "genkai", "war", "mnk", "pld"], "rows": [row]}}}))

    def test_read_once_and_kept(self):
        b = history.LevelBackups(self.dir, self.store)
        self.assertEqual(b.ingest(self.players, self.before), 4, "not the one made after the travel log began")
        want = [[stamp("20261201-034112"), {"WAR": 8, "MNK": 1}], [stamp("20261204-180215"), {"WAR": 18, "MNK": 1}],
                [stamp("20261207-010427"), {"WAR": 30, "MNK": 13}]]
        self.assertEqual(b.of(1, stamp("20261130-000000"), self.before), want)
        self.assertEqual(b.of(2, None, self.before), [[stamp("20261204-180215"), {"WAR": 1, "MNK": 5}]])
        self.assertEqual(b.ingest(self.players, self.before), 0, "not read again")
        os.remove(os.path.join(self.dir, "world", "db-nightly-20261204-180215.sql.gz"))
        again = history.LevelBackups(self.dir, self.store)
        again.ingest(self.players, self.before)
        self.assertEqual(again.of(1, None, self.before), want, "a backup deleted later is still known")

    def test_another_world_and_same_again(self):
        b = history.LevelBackups(self.dir, self.store)
        for day in ("20261207-030000", "20261207-040000", "20261207-050000"):
            self.zip("Kenny-before-editor-%s.zip" % day, "Kenny", [126, 50, 30, 13, 0])
        b.ingest(self.players, self.before)
        self.assertEqual([t for t, _ in b.of(1, stamp("20261202-000000"), self.before)],
                         [stamp("20261204-180215"), stamp("20261207-010427"), stamp("20261207-050000")],
                         "none from before the character was made; of the same levels only the first and last")

    def test_broken_and_odd_files(self):
        for name, data in (("Kenny-x-20261202-000000.zip", b"not a zip"), ("db-x-20261203-000000.sql", b"nothing here"),
                           (os.path.join("world", "db-x-20261203-000001.sql.gz"), b"\x1f\x8bcut"), ("notes.sql", b"")):
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(data)
        b = history.LevelBackups(self.dir, self.store)
        self.assertEqual(b.ingest(self.players, self.before), 7)
        self.assertEqual(len(b.of(1, None, self.before)), 3)
        self.assertEqual(b.ingest(self.players, self.before), 0, "a broken one is not tried again")
        self.assertEqual(history.LevelBackups(os.path.join(self.dir, "none"), self.store + "2").ingest(self.players, self.before), 0)


VALUES = b"""CREATE TABLE `char_points` (
  `charid` int(10) unsigned NOT NULL,
  `sandoria_cp` int(10) NOT NULL DEFAULT 0,
  `bastok_cp` int(10) NOT NULL DEFAULT 0,
  PRIMARY KEY (`charid`)
);
INSERT INTO `char_points` VALUES
(1,500,7),(2,9,60);
CREATE TABLE `char_profile` (
  `charid` int(10) unsigned NOT NULL,
  `rank_sandoria` tinyint(2) NOT NULL,
  `rank_bastok` tinyint(2) NOT NULL,
  `fame_sandoria` smallint(4) NOT NULL,
  PRIMARY KEY (`charid`)
);
INSERT INTO `char_profile` VALUES
(1,3,1,70),(2,1,4,0),(9,1,1,1);
INSERT INTO `char_skills` VALUES
(1,3,1660,0),(1,48,42,0),(2,3,10,0),(9,3,999,0);
INSERT INTO `char_inventory` VALUES
(1,0,0,65535,1234,0,'',0,NULL),(1,0,1,4096,12,0,'',0,NULL),
(2,0,0,65535,55,0,'',0,NULL);
"""


class Skills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.players = [{"id": 1, "name": "Kenny", "nation": 0}, {"id": 2, "name": "Alt", "nation": 1}]

    def test_a_database(self):
        got = history.dump_values(VALUES.splitlines(True), {1: 0, 2: 1})
        self.assertEqual(got[1], {"s3": 166.0, "s48": 4.2, "fame_sandoria": 70, "rank": 3, "cp": 500, "gil": 1234})
        self.assertEqual((got[2]["rank"], got[2]["cp"], got[2]["gil"], sorted(got)), (4, 60, 55, [1, 2]))

    def test_read_into_the_log_once(self):
        with open(os.path.join(self.tmp.name, "db-x-20261202-000000.sql"), "wb") as f:
            f.write(VALUES)
        with zipfile.ZipFile(os.path.join(self.tmp.name, "Kenny-x-20261203-000000.zip"), "w") as z:
            z.writestr("passport.json", json.dumps({"name": "Kenny", "tables": {
                "char_skills": {"cols": ["skillid", "value", "rank"], "rows": [[3, 1700, 0]]},
                "char_inventory": {"cols": ["location", "slot", "itemId", "quantity"], "rows": [[0, 1, 4096, 12], [0, 0, 65535, 2000]]}}}))
        with open(os.path.join(self.tmp.name, "Kenny-x-20261204-000000.zip"), "wb") as f:
            f.write(b"not a zip")
        log = skills_info.SkillLog(os.path.join(self.tmp.name, "v.json"))
        self.assertEqual(history.read_values(self.tmp.name, log, self.players), 3)
        self.assertEqual(history.read_values(self.tmp.name, log, self.players), 0)
        for p in self.players:
            log.look(p["id"], {"s3": 180.0}, stamp("20261210-000000"))
        cards = {c["key"]: c["pts"] for c in log.of(1)["cards"]}
        self.assertEqual([v for _, v in cards["s3"]], [166.0, 170.0, 180.0])
        self.assertEqual([v for _, v in cards["gil"]], [1234, 2000])

    def test_caps(self):
        os.makedirs(os.path.join(self.tmp.name, "data"))
        with open(os.path.join(self.tmp.name, "data", "skills.yaml"), "w") as f:
            f.write("skills:\n    sword:   {war: b, rdm: a}\n    evasion: {war: c}\ncaps:\n    10: {a: 30, b: 28, c: 25}\n    20: {a: 60, b: 57, c: 54}\n")
        table = skill_caps.read_caps(self.tmp.name)
        self.assertEqual(skill_caps.caps_for({"WAR": 20, "RDM": 10}, table), {"s3": (57, "WAR20"), "s29": (54, "WAR20")})
        self.assertEqual(skill_caps.caps_for({"RDM": 20}, table), {"s3": (60, "RDM20")})
        self.assertEqual(skill_caps.caps_for({"WAR": 20}, skill_caps.read_caps(os.path.join(self.tmp.name, "none"))), {})


if __name__ == "__main__":
    sys.exit(0 if unittest.main(argv=sys.argv[:1], exit=False).result.wasSuccessful() else 1)
