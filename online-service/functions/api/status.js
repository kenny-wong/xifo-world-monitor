// POST /api/status: a monitor sends its player's status and gets everyone's back. There is no way to read the list
// without sending: only players who share see the others.
import { COLS, DAILY_SYNCS, KEEP_S, MIN_GAP_S, OFFLINE_S, isoAt, listOf, movedTo, peakOf, publicId, readStatus } from "../../lib/status.js";
import { failed, json, readBody } from "../../lib/http.js";

const LIST_MS = 60000; // the list is read from the table at most once a minute (by each copy of this program)
const CLEAN_MS = 3600000;
let list = null; // { at, pace, count, players, offline, peak }
let cleanedAt = 0;

// (monitor 2.101.0) Notes how many play now, if that is the most of this hour, and reads the most of the last 24 hours
// and the most ever. A failure here never stops a sync.
async function peaks(db, now, count) {
  try {
    const at = isoAt(now);
    const [, day, ever] = await db.batch([
      db.prepare("INSERT INTO peaks (hour, n, at) VALUES (?, ?, ?) ON CONFLICT (hour) DO UPDATE SET n = excluded.n, at = excluded.at WHERE excluded.n > peaks.n").bind(at.slice(0, 13), count, at),
      db.prepare("SELECT n, at FROM peaks WHERE at > ? ORDER BY n DESC, at DESC LIMIT 1").bind(isoAt(now - 86400000)),
      db.prepare("SELECT n, at FROM peaks ORDER BY n DESC, at LIMIT 1"),
    ]);
    return peakOf(day.results[0], ever.results[0], now);
  } catch (err) {
    console.error("peaks", err);
    return null;
  }
}

// id: who is asking. Someone the kept list does not have yet gets a fresh one, so they are in it (and counted) at once.
async function readList(db, now, budget, id) {
  if (list && now - list.at < LIST_MS && list.players.some((p) => p[0] === id)) return list;
  const { results } = await db.prepare("SELECT id, name, job, sub, lv, slv, zone, x, y, z, doing, every_s, seen, keep, off FROM players WHERE hidden = 0 AND (seen > ? OR keep = 1 AND seen > ?)")
    .bind(isoAt(now - KEEP_S * 1000), isoAt(now - OFFLINE_S * 1000)).all();
  const read = listOf(results, now, budget);
  list = { at: now, ...read, peak: read.count ? await peaks(db, now, read.count) : null };
  return list;
}

// Rows nobody has renewed: the visit is added to its day (once: syncs goes back to 0), and the row goes, at once or
// after a day as offline.
async function clean(db, now) {
  const old = isoAt(now - KEEP_S * 1000);
  await db.batch([
    db.prepare("INSERT INTO days (day, visits, syncs) SELECT substr(seen, 1, 10), COUNT(*), SUM(syncs) FROM players WHERE hidden = 0 AND syncs > 0 AND seen <= ? GROUP BY 1 "
      + "ON CONFLICT (day) DO UPDATE SET visits = visits + excluded.visits, syncs = syncs + excluded.syncs").bind(old),
    db.prepare("UPDATE players SET syncs = 0 WHERE hidden = 0 AND syncs > 0 AND seen <= ?").bind(old),
    db.prepare("DELETE FROM players WHERE hidden = 0 AND (keep = 0 AND seen <= ? OR seen <= ?)").bind(old, isoAt(now - OFFLINE_S * 1000)),
    db.prepare("DELETE FROM peaks WHERE hour < ? AND hour NOT IN (SELECT hour FROM peaks ORDER BY n DESC, at LIMIT 1)").bind(isoAt(now - 2 * 86400000).slice(0, 13)),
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
    const res = await env.DB.prepare("INSERT INTO players (id, name, job, sub, lv, slv, zone, x, y, z, doing, every_s, seen, keep) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
      + "ON CONFLICT (id) DO UPDATE SET name = excluded.name, job = excluded.job, sub = excluded.sub, lv = excluded.lv, slv = excluded.slv, zone = excluded.zone, "
      + "x = excluded.x, y = excluded.y, z = excluded.z, doing = excluded.doing, every_s = excluded.every_s, seen = excluded.seen, keep = excluded.keep, off = 0, syncs = syncs + 1 WHERE players.seen <= ?")
      .bind(id, row.name, row.job, row.sub, row.lv, row.slv, row.zone, row.x, row.y, row.z, row.doing, row.every, isoAt(now), row.keep, isoAt(now - MIN_GAP_S * 1000)).run();
    if (!res.meta.changes) return json({ error: "too soon", next: MIN_GAP_S }, 429);
    const all = await readList(env.DB, now, budget, id);
    if (now - cleanedAt > CLEAN_MS) {
      cleanedAt = now;
      waitUntil(clean(env.DB, now).catch((err) => console.error("clean", err)));
    }
    return json({ v: 1, you: id, next: Math.max(row.every, all.pace), pace: all.pace, held: Math.round((now - all.at) / 1000), cols: COLS, players: all.players, offline: all.offline, peak: all.peak });
  } catch (err) {
    return failed(err, "status");
  }
}
