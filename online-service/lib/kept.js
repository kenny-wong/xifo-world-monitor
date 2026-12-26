// What many syncs would otherwise each work out again (the list, the graph and records) is kept as one row each in the
// table "cache". In the database and not in memory: Cloudflare runs many short-lived copies of this program, so what
// one remembers the next does not.

export const LIST_MS = 60000; // the list is made at most once a minute
export const EXTRAS_MS = 900000; // the graph and the records at most every quarter of an hour
export const CLEAN_MS = 3600000;
export const CLAIM_MS = 30000; // how long one sync has to make a copy before another may try

export const keptStatement = (db) => db.prepare("SELECT key, at, json FROM cache WHERE key IN ('list', 'extras', 'clean')");

// The rows of keptStatement -> {list: {at, data}, extras: ..., clean: ...}
export function keptOf(rows) {
  const out = {};
  for (const r of rows) {
    let data = null;
    try {
      data = r.json ? JSON.parse(r.json) : null;
    } catch {
      // (a row nobody can read is made again)
    }
    out[r.key] = { at: r.at, data };
  }
  return out;
}

async function claim(db, key, now) {
  const res = await db.prepare("INSERT INTO cache (key, at, claim) VALUES (?1, 0, ?2) ON CONFLICT (key) DO UPDATE SET claim = ?2 WHERE cache.claim <= ?3")
    .bind(key, now, now - CLAIM_MS).run();
  return res.meta.changes > 0;
}

// The kept copy while it is young enough. Else one sync makes it again, and the others take the old one meanwhile.
// held: keptOf()[key]. force: make it now, whatever its age.
export async function fresh(db, key, held, now, ttl, make, force = false) {
  if (held?.data && !force && (now - held.at < ttl || !(await claim(db, key, now)))) return held;
  const data = await make();
  await db.prepare("INSERT INTO cache (key, at, json) VALUES (?1, ?2, ?3) ON CONFLICT (key) DO UPDATE SET at = ?2, json = ?3 WHERE cache.at <= ?2")
    .bind(key, now, JSON.stringify(data)).run();
  return { at: now, data };
}

// The copy goes at once (someone turned sharing off): the next sync makes it anew.
export const dropStatement = (db, key) => db.prepare("DELETE FROM cache WHERE key = ?").bind(key);

// True for the one sync an hour that tidies the old rows away, for everyone.
export async function dueClean(db, held, now) {
  if (held && now - held.at < CLEAN_MS) return false;
  const res = await db.prepare("INSERT INTO cache (key, at) VALUES ('clean', ?1) ON CONFLICT (key) DO UPDATE SET at = ?1 WHERE cache.at <= ?2")
    .bind(now, now - CLEAN_MS).run();
  return res.meta.changes > 0;
}
