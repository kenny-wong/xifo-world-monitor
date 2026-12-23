-- (monitor 2.94.0) A player who logged out stays for a day, greyed, at the last place.
-- keep: 1 when that player's monitor asked for it (older ones told their players that logging out removes them).
-- off: 1 once logged out. syncs starts again at 0 when a visit has been added to its day.
ALTER TABLE players ADD COLUMN keep INTEGER NOT NULL DEFAULT 0;
ALTER TABLE players ADD COLUMN off INTEGER NOT NULL DEFAULT 0;
