-- One row per player who shares, kept while they play (3 hours at most after the last sync).
-- id: a hash of the random id their monitor made; the id itself is never stored. name: NULL = Anonymous.
-- hidden: 1 keeps a player off everyone's map (set by the host by hand; such a row is not cleaned up).
CREATE TABLE players (
  id      TEXT PRIMARY KEY,
  name    TEXT,
  job     TEXT NOT NULL,
  sub     TEXT NOT NULL DEFAULT '',
  lv      INTEGER NOT NULL,
  slv     INTEGER NOT NULL DEFAULT 0,
  zone    INTEGER NOT NULL,
  x       INTEGER NOT NULL,
  y       INTEGER NOT NULL,
  z       INTEGER NOT NULL,
  doing   TEXT NOT NULL,
  every_s INTEGER NOT NULL,
  seen    TEXT NOT NULL,
  syncs   INTEGER NOT NULL DEFAULT 1,
  hidden  INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;

-- How busy each day was, added up when rows are removed (no names).
CREATE TABLE days (
  day    TEXT PRIMARY KEY,
  visits INTEGER NOT NULL,
  syncs  INTEGER NOT NULL
) WITHOUT ROWID;
