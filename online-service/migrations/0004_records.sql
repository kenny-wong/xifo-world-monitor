-- (monitor 2.120.0) The graph of players over time, and the records.
-- A player's row now also counts the visit going on: stay = its seconds so far, pend = seconds not yet added to the
-- records (JSON {"s": n, "a": {area: n}, "j": {job: n}}), stats = 1 when the monitor asks to be listed by name.
ALTER TABLE players ADD COLUMN stay INTEGER NOT NULL DEFAULT 0;
ALTER TABLE players ADD COLUMN pend TEXT;
ALTER TABLE players ADD COLUMN stats INTEGER NOT NULL DEFAULT 0;

-- Everyone who has ever shared, by the same hashed id. Kept, to count them. Name, job, level and times are filled in
-- only while board = 1 (the monitor asked for it) and are wiped when sharing is turned off.
CREATE TABLE people (
  id    TEXT PRIMARY KEY,
  first TEXT NOT NULL,
  board INTEGER NOT NULL DEFAULT 0,
  name  TEXT,
  job   TEXT,
  lv    INTEGER,
  s     INTEGER NOT NULL DEFAULT 0,   -- seconds online, all visits
  best  INTEGER NOT NULL DEFAULT 0    -- seconds of the longest visit
) WITHOUT ROWID;
CREATE INDEX people_s ON people (s DESC) WHERE board = 1;
CREATE INDEX people_best ON people (best DESC) WHERE board = 1;

-- Seconds played by everyone together, by area ("a"), job ("j") and activity ("d"): no names. Time away counts only as
-- an activity, not for an area or a job.
CREATE TABLE tallies (
  kind TEXT NOT NULL,
  key  TEXT NOT NULL,
  s    INTEGER NOT NULL,
  PRIMARY KEY (kind, key)
) WITHOUT ROWID;

-- ever: how many are in people. since: when the graph's history starts. counted: when the records start (seconds).
CREATE TABLE counters (
  key TEXT PRIMARY KEY,
  n   INTEGER NOT NULL
) WITHOUT ROWID;

INSERT INTO people (id, first) SELECT id, strftime('%Y-%m-%dT%H:%M:%SZ', 'now') FROM players;
INSERT INTO counters (key, n) SELECT 'ever', COUNT(*) FROM people;
INSERT INTO counters (key, n) VALUES ('counted', CAST(strftime('%s', 'now') AS INTEGER));
INSERT INTO counters (key, n) SELECT 'since', CAST(COALESCE(strftime('%s', MIN(hour) || ':00:00'), strftime('%s', 'now')) AS INTEGER)
  FROM peaks WHERE hour >= strftime('%Y-%m-%dT%H', 'now', '-2 days');

-- The hourly counts are now kept for the graph, with how many had ever shared by then.
ALTER TABLE peaks ADD COLUMN ever INTEGER;
CREATE INDEX peaks_n ON peaks (n DESC, at);
