// The graph and the records (monitor 2.120.0): how time online is counted, and what is written and read for it.
//
// A visit's seconds are counted in the player's own row (stay, pend), which a sync writes anyway. They go to the
// records only every FLUSH_S, and when the visit ends: the free plan counts every row written.

export const FLUSH_S = 900;
export const HISTORY_DAYS = 90; // hourly counts kept
export const TREND_DAYS = 7; // and shown
export const TOP = 5;

const empty = () => ({ s: 0, a: {}, j: {} });
export function readPend(text) {
  try {
    const p = JSON.parse(text);
    return p && typeof p.s === "number" ? { s: p.s, a: p.a || {}, j: p.j || {} } : empty();
  } catch {
    return empty();
  }
}

// A sync after the player's last one. prev: the row as it was (or nothing). Two syncs within two and a half intervals
// are one visit; the time between them went to the area and job of the earlier one (not while away).
// -> { fresh: a new visit, stay, pend: what the row keeps (or null), book: what to add to the records now (or null) }
export function count(prev, every, nowMs, pace = 0) {
  if (!prev) return { fresh: true, stay: 0, pend: null, book: null };
  const gap = Math.round((nowMs - Date.parse(prev.seen)) / 1000);
  const same = !prev.off && gap >= 0 && gap <= Math.max(prev.every_s, every, pace) * 2.5 + 5;
  const pend = readPend(prev.pend);
  if (!same) return { fresh: true, stay: 0, pend: null, book: ended(prev.stay, pend) };
  const stay = prev.stay + gap;
  pend.s += gap;
  if (prev.doing !== "away" && gap > 0) {
    pend.a[prev.zone] = (pend.a[prev.zone] || 0) + gap;
    pend.j[prev.job] = (pend.j[prev.job] || 0) + gap;
  }
  if (pend.s >= FLUSH_S) return { fresh: false, stay, pend: null, book: { ...pend, stay } };
  return { fresh: false, stay, pend: pend.s ? JSON.stringify(pend) : null, book: null };
}

// What is left to add when a visit is over.
export const ended = (stay, pend) => (pend.s ? { ...pend, stay } : null);

// The statements that add one player's seconds: their own totals (listed players only) and everyone's by area and job.
export function bookStatements(db, id, book, who) {
  const out = [db.prepare("UPDATE people SET s = s + ?, best = MAX(best, ?), job = ?, lv = ? WHERE id = ? AND board = 1").bind(book.s, book.stay, who.job, who.lv, id)];
  for (const kind of ["a", "j"]) {
    if (!Object.keys(book[kind]).length) continue;
    out.push(db.prepare("INSERT INTO tallies (kind, key, s) SELECT ?1, key, value FROM json_each(?2) WHERE true ON CONFLICT (kind, key) DO UPDATE SET s = s + excluded.s").bind(kind, JSON.stringify(book[kind])));
  }
  return out;
}

// Who is listed, and under what name. Off the list: name and times are wiped, only the hashed id stays (to count).
export const listStatement = (db, id, row) => (row.stats
  ? db.prepare("UPDATE people SET board = 1, name = ?, job = ?, lv = ? WHERE id = ?").bind(row.name, row.job, row.lv, id)
  : db.prepare("UPDATE people SET board = 0, name = NULL, job = NULL, lv = NULL, s = 0, best = 0 WHERE id = ? AND board = 1").bind(id));

// The hourly rows as the graph takes them: one value an hour from the first to now. An hour without a row had nobody
// (n = 0); ever is carried on, and null before it was counted.
export function trendOf(rows, sinceS, nowMs) {
  const hour = 3600000, last = Math.floor(nowMs / hour) * hour;
  const first = Math.max(Math.floor((sinceS * 1000) / hour) * hour, last - (TREND_DAYS * 24 - 1) * hour);
  const by = new Map(rows.map((r) => [r.hour, r]));
  const n = [], ever = [];
  let held = null;
  for (let t = first; t <= last; t += hour) {
    const r = by.get(new Date(t).toISOString().slice(0, 13));
    if (r?.ever != null) held = r.ever;
    n.push(r ? r.n : 0);
    ever.push(held);
  }
  return { age: Math.round((nowMs - first) / 1000), n, ever };
}

// The graph and the records, read together.
export async function readExtras(db, nowMs) {
  const from = new Date(nowMs - TREND_DAYS * 86400000).toISOString().slice(0, 13);
  const top = (col) => db.prepare(`SELECT id, name, job, lv, ${col} AS t FROM people WHERE board = 1 AND ${col} > 0 AND id NOT IN (SELECT id FROM players WHERE hidden = 1) ORDER BY ${col} DESC LIMIT ${TOP}`);
  const tally = (kind) => db.prepare(`SELECT key, s FROM tallies WHERE kind = ? ORDER BY s DESC LIMIT ${TOP}`).bind(kind);
  const [hours, counters, total, stay, areas, jobs, all] = await db.batch([
    db.prepare("SELECT hour, n, ever FROM peaks WHERE hour >= ? ORDER BY hour").bind(from),
    db.prepare("SELECT key, n FROM counters"),
    top("s"), // (col is one of these two names, never from a request)
    top("best"),
    tally("a"),
    tally("j"),
    db.prepare("SELECT COALESCE(SUM(s), 0) AS s FROM tallies WHERE kind = 'j'"),
  ]);
  const c = Object.fromEntries(counters.results.map((r) => [r.key, r.n]));
  const people = (res) => res.results.map((r) => [r.id, r.name, r.job, r.lv, r.t]);
  return {
    ever: c.ever || 0,
    trend: trendOf(hours.results, c.since || nowMs / 1000, nowMs),
    records: {
      age: Math.max(0, Math.round(nowMs / 1000 - (c.counted || nowMs / 1000))),
      played: all.results[0]?.s || 0,
      total: people(total),
      stay: people(stay),
      areas: areas.results.map((r) => [Number(r.key), r.s]),
      jobs: jobs.results.map((r) => [r.key, r.s]),
    },
  };
}
