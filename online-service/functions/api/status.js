// POST /api/status: a monitor sends its player's status and gets everyone's back. There is no way to read the list
// without sending: only players who share see the others.
import { COLS, DAILY_SYNCS, KEEP_S, MIN_GAP_S, OFFLINE_S, PACES, isoAt, listOf, movedTo, peakOf, publicId, readStatus } from "../../lib/status.js";
import { failed, json, readBody } from "../../lib/http.js";
import { HISTORY_DAYS, bookStatements, count, ended, listStatement, readExtras, readPend } from "../../lib/records.js";
import { EXTRAS_MS, LIST_MS, dropStatement, dueClean, fresh, keptOf, keptStatement } from "../../lib/kept.js";

// (monitor 2.101.0) Notes how many play now, if that is the most of this hour, and reads the most of the last 24 hours
// and the most ever. A failure here never stops a sync.
async function peaks(db, now, count) {
  try {
    const at = isoAt(now);
    const [, day, ever] = await db.batch([
      db.prepare("INSERT INTO peaks (hour, n, at, ever) VALUES (?, ?, ?, (SELECT n FROM counters WHERE key = 'ever')) ON CONFLICT (hour) DO UPDATE SET n = MAX(n, excluded.n), "
        + "at = CASE WHEN excluded.n > peaks.n THEN excluded.at ELSE peaks.at END, ever = excluded.ever WHERE excluded.n > peaks.n OR excluded.ever > COALESCE(peaks.ever, 0)").bind(at.slice(0, 13), count, at),
      // (+n: by the hours of the last day, not by the index of the counts)
      db.prepare("SELECT n, at FROM peaks WHERE hour >= ? AND at > ? ORDER BY +n DESC, at DESC LIMIT 1").bind(isoAt(now - 86400000).slice(0, 13), isoAt(now - 86400000)),
      db.prepare("SELECT n, at FROM peaks ORDER BY n DESC, at LIMIT 1"),
    ]);
    return peakOf(day.results[0], ever.results[0], now);
  } catch (err) {
    console.error("peaks", err);
    return null;
  }
}

// What a sync adds to the records: someone new is counted, the name in the list follows the sync, and the visit's
// seconds go in when it is time. A failure here never stops a sync.
// kept: the copies read with this sync; one that no longer holds is dropped from both places.
async function record(db, now, id, row, prev, visit, kept) {
  try {
    const statements = [];
    if (!prev) {
      const added = await db.prepare("INSERT OR IGNORE INTO people (id, first) VALUES (?, ?)").bind(id, isoAt(now)).run();
      if (added.meta.changes) statements.push(db.prepare("UPDATE counters SET n = n + 1 WHERE key = 'ever'"));
    }
    if (visit.book) statements.push(...bookStatements(db, id, visit.book, row)); // (before the list: turned off wipes it)
    if (visit.fresh || prev.stats !== row.stats || prev.name !== row.name) statements.push(listStatement(db, id, row));
    if (prev?.stats && !row.stats) { // (no longer listed: the kept records still name them)
      statements.push(dropStatement(db, "extras"));
      kept.extras = null;
    }
    if (statements.length) await db.batch(statements);
  } catch (err) {
    console.error("record", err);
  }
}

// id: who is asking. Someone the kept list does not have yet gets a fresh one, so they are in it (and counted) at once
// (not a hidden player, who is never in it).
function readList(db, now, budget, id, hidden, held) {
  const make = async () => {
    const { results } = await db.prepare("SELECT id, name, job, sub, lv, slv, zone, x, y, z, doing, every_s, seen, keep, off FROM players WHERE hidden = 0 AND (seen > ? OR keep = 1 AND seen > ?)")
      .bind(isoAt(now - KEEP_S * 1000), isoAt(now - OFFLINE_S * 1000)).all();
    const read = listOf(results, now, budget);
    return { ...read, peak: read.count ? await peaks(db, now, read.count) : null };
  };
  return fresh(db, "list", held, now, LIST_MS, make, !hidden && !held?.data?.players.some((p) => p[0] === id));
}

// The graph and the records. A failure here never stops a sync.
async function readMore(db, now, held) {
  try {
    return await fresh(db, "extras", held, now, EXTRAS_MS, () => readExtras(db, now));
  } catch (err) {
    console.error("records", err);
    return held?.data ? held : null;
  }
}

// Visits that ended without a word (a PC switched off): their last seconds go to the records.
async function bookQuiet(db, old) {
  const { results } = await db.prepare("SELECT id, job, lv, stay, pend FROM players WHERE hidden = 0 AND pend IS NOT NULL AND seen <= ?").bind(old).all();
  const statements = results.flatMap((r) => {
    const book = ended(r.stay, readPend(r.pend));
    return [...(book ? bookStatements(db, r.id, book, r) : []), db.prepare("UPDATE players SET pend = NULL, stay = 0 WHERE id = ?").bind(r.id)];
  });
  if (statements.length) await db.batch(statements);
}

// Once an hour, after the answer has gone. A failure here never stops a sync.
async function tidy(db, now, held, waitUntil) {
  try {
    if (await dueClean(db, held, now)) waitUntil(clean(db, now).catch((err) => console.error("clean", err)));
  } catch (err) {
    console.error("clean", err);
  }
}

// Rows nobody has renewed: the visit is added to its day (once: syncs goes back to 0), and the row goes, at once or
// after a day as offline.
async function clean(db, now) {
  const old = isoAt(now - KEEP_S * 1000);
  await bookQuiet(db, old);
  await db.batch([
    db.prepare("INSERT INTO days (day, visits, syncs) SELECT substr(seen, 1, 10), COUNT(*), SUM(syncs) FROM players WHERE hidden = 0 AND syncs > 0 AND seen <= ? GROUP BY 1 "
      + "ON CONFLICT (day) DO UPDATE SET visits = visits + excluded.visits, syncs = syncs + excluded.syncs").bind(old),
    db.prepare("UPDATE players SET syncs = 0 WHERE hidden = 0 AND syncs > 0 AND seen <= ?").bind(old),
    db.prepare("DELETE FROM players WHERE hidden = 0 AND (keep = 0 AND seen <= ? OR seen <= ?)").bind(old, isoAt(now - OFFLINE_S * 1000)),
    db.prepare("DELETE FROM peaks WHERE hour < ? AND hour NOT IN (SELECT hour FROM peaks ORDER BY n DESC, at LIMIT 1)").bind(isoAt(now - HISTORY_DAYS * 86400000).slice(0, 13)),
  ]);
}

export async function onRequestPost({ request, env, waitUntil }) {
  const { body, refuse } = await readBody(request);
  if (refuse) return refuse;
  const moved = movedTo(env.MOVED_TO, new URL(request.url).host);
  if (moved) return json({ v: 1, moved });
  const { install, row, error } = readStatus(body);
  if (error) return json({ error }, 400);
  const now = Date.now(), budget = Number(env.DAILY_SYNCS) || DAILY_SYNCS;
  try {
    const id = await publicId(install);
    const [was, copies] = await env.DB.batch([
      env.DB.prepare("SELECT name, job, zone, doing, every_s, seen, off, stay, pend, stats, hidden FROM players WHERE id = ?").bind(id),
      keptStatement(env.DB),
    ]);
    const prev = was.results[0] ?? null, kept = keptOf(copies.results);
    // (no kept list, as after someone leaves: the shortest pace still holds, so a visit is not cut short)
    const visit = count(prev, row.every, now, Math.max(kept.list?.data?.pace ?? 0, PACES[0]));
    const res = await env.DB.prepare("INSERT INTO players (id, name, job, sub, lv, slv, zone, x, y, z, doing, every_s, seen, keep, stay, pend, stats) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
      + "ON CONFLICT (id) DO UPDATE SET name = excluded.name, job = excluded.job, sub = excluded.sub, lv = excluded.lv, slv = excluded.slv, zone = excluded.zone, "
      + "x = excluded.x, y = excluded.y, z = excluded.z, doing = excluded.doing, every_s = excluded.every_s, seen = excluded.seen, keep = excluded.keep, stay = excluded.stay, pend = excluded.pend, stats = excluded.stats, off = 0, syncs = syncs + 1 WHERE players.seen <= ?")
      .bind(id, row.name, row.job, row.sub, row.lv, row.slv, row.zone, row.x, row.y, row.z, row.doing, row.every, isoAt(now), row.keep, visit.stay, visit.pend, row.stats, isoAt(now - MIN_GAP_S * 1000)).run();
    if (!res.meta.changes) return json({ error: "too soon", next: MIN_GAP_S }, 429);
    if (!prev?.hidden) await record(env.DB, now, id, row, prev, visit, kept);
    const list = await readList(env.DB, now, budget, id, prev?.hidden, kept.list);
    const more = await readMore(env.DB, now, kept.extras);
    await tidy(env.DB, now, kept.clean, waitUntil);
    const all = list.data, age = (at) => Math.max(0, Math.round((now - at) / 1000));
    return json({ v: 1, you: id, next: Math.max(row.every, all.pace), pace: all.pace, held: age(list.at), cols: COLS, players: all.players, offline: all.offline, peak: all.peak,
      ...(more && { ever: more.data.ever, trend: more.data.trend, records: more.data.records, aged: age(more.at) }) });
  } catch (err) {
    return failed(err, "status");
  }
}
