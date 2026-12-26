-- The list, and the graph with the records, kept ready as one row each: a sync reads a row instead of the tables (the
-- free plan counts every row read, 5 million a day for the whole account).
-- at: when it was made (ms). claim: when a sync last set out to make it again, so that only one does.
-- The row "clean" holds nothing but when the old rows were last tidied away.
CREATE TABLE cache (
  key   TEXT PRIMARY KEY,
  at    INTEGER NOT NULL,
  claim INTEGER NOT NULL DEFAULT 0,
  json  TEXT
) WITHOUT ROWID;
