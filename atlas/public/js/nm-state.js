// What an NM is doing now, from the live feed: its timer and the words for it, what comes up next, and the camps for
// your level. Free of the DOM (live-nms.js draws it).

// An NM's timer now: the seconds left counted down from when the monitor answered.
export function timeLeft(row, askedAt, now) {
  if (row?.left == null) return null;
  if (row.paused) return row.left;
  return Math.max(0, row.left - Math.max(0, now - askedAt));
}

// The chip an NM gets on the world map: { cls, key, left } (key: the words' i18n key).
//   up: it is up; soon: its timer ends within 30 minutes; respawn / cooldown: a timer runs; ready: a lottery NM whose
//   placeholder may roll it; waiting: after its partner; down: nothing runs; (monitor 2.67.0) hours: outside the game
//   hours it may come out in, left = until they start. null when nothing is known.
export function nmChip(row, askedAt, now) {
  if (!row) return null;
  const left = timeLeft(row, askedAt, now);
  if (row.s === "up") return { cls: "up", key: "nmUp", left: null };
  if (row.s === "respawn" || row.s === "cooldown") {
    if (left === 0) return { cls: "soon", key: row.s === "respawn" ? "nmDue" : "nmReady", left: 0 };
    return { cls: left <= 1800 ? "soon" : row.s, key: row.s === "respawn" ? "nmRespawn" : "nmCooldown", left };
  }
  if (row.s === "ready") return { cls: "ready", key: "nmReady", left: null };
  if (row.s === "hours") return { cls: "waiting", key: "nmHours", left };
  if (row.s === "waiting") return { cls: "waiting", key: "nmWaiting", left: null };
  if (row.s === "down") return { cls: "down", key: "nmDown", left: null };
  return null;
}

// The NMs whose timers end soonest (up ones first), for the "next up" list: [{ row, left }].
export function nextUp(rows, askedAt, now, keep = () => true, most = 8) {
  return (rows || [])
    .filter((r) => keep(r) && (r.s === "up" || ((r.s === "respawn" || r.s === "cooldown") && r.left != null)))
    .map((r) => ({ row: r, left: r.s === "up" ? -1 : timeLeft(r, askedAt, now) }))
    .sort((a, b) => a.left - b.left)
    .slice(0, most);
}

// The best places to camp for a level from the hunting ranks (library.js rankHunting), with how many areas away each
// is from where you stand (routes.js findRoute; null when there is no way): the top `most`.
export function campsFrom(ranked, meZone, route, most = 5) {
  return (ranked || []).slice(0, most).map((h, i) => {
    const steps = meZone != null && route ? route(meZone, h.zone) : null;
    return { ...h, n: i + 1, hops: steps ? steps.length - 1 : null };
  });
}
