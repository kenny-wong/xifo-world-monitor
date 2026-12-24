-- (monitor 2.101.0) The most players sharing at the same time, for each hour (UTC): no names. Old hours are removed,
-- except the one with the record.
CREATE TABLE peaks (
  hour TEXT PRIMARY KEY,   -- "2026-12-24T14"
  n    INTEGER NOT NULL,
  at   TEXT NOT NULL       -- when that many were first seen in the hour
) WITHOUT ROWID;
