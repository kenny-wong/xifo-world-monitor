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


if __name__ == "__main__":
    sys.exit(0 if unittest.main(argv=sys.argv[:1], exit=False).result.wasSuccessful() else 1)
