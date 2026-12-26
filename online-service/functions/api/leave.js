// POST /api/leave {v, install}: takes the player off the map at once (sharing turned off; an older monitor's logout).
// {v, install, off: true}: logged out. The row stays for a day as offline when its monitor asked for that (keep), else
// it goes too.
import { movedTo, publicId, validInstall } from "../../lib/status.js";
import { failed, json, readBody } from "../../lib/http.js";
import { bookStatements, ended, listStatement, readPend } from "../../lib/records.js";
import { dropStatement } from "../../lib/kept.js";

export async function onRequestPost({ request, env }) {
  const { body, refuse } = await readBody(request);
  if (refuse) return refuse;
  if (!validInstall(body?.install)) return json({ error: "install must be 32 hex digits" }, 400);
  const moved = movedTo(env.MOVED_TO, new URL(request.url).host);
  if (moved) return json({ v: 1, moved });
  try {
    const id = await publicId(body.install);
    const off = body.off === true;
    const was = await env.DB.prepare("SELECT job, lv, stay, pend, hidden FROM players WHERE id = ?").bind(id).first();
    const book = was && !was.hidden ? ended(was.stay, readPend(was.pend)) : null;
    await env.DB.batch([
      ...(book ? bookStatements(env.DB, id, book, was) : []),
      // (sharing turned off, not only logged out: off the records too)
      ...(off ? [] : [listStatement(env.DB, id, { stats: 0 })]),
      env.DB.prepare("INSERT INTO days (day, visits, syncs) SELECT substr(seen, 1, 10), 1, syncs FROM players WHERE id = ? AND hidden = 0 AND syncs > 0 "
        + "ON CONFLICT (day) DO UPDATE SET visits = visits + excluded.visits, syncs = syncs + excluded.syncs").bind(id),
      env.DB.prepare("DELETE FROM players WHERE id = ? AND hidden = 0 AND (keep = 0 OR ? = 0)").bind(id, off ? 1 : 0),
      env.DB.prepare("UPDATE players SET off = 1, syncs = 0, stay = 0, pend = NULL WHERE id = ? AND hidden = 0").bind(id),
      // (sharing turned off: the kept list and records must not go on showing them)
      ...(off || !was ? [] : [dropStatement(env.DB, "list"), dropStatement(env.DB, "extras")]),
    ]);
    return json({ v: 1, ok: true });
  } catch (err) {
    return failed(err, "leave");
  }
}
