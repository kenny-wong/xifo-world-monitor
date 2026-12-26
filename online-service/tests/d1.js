// Just enough of D1 over SQLite, with the real migrations, for the tests of the routes. log: every statement run.
import { readFileSync, readdirSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

export function makeDb() {
  const db = new DatabaseSync(":memory:");
  const dir = new URL("../migrations/", import.meta.url);
  for (const f of readdirSync(dir).sort()) db.exec(readFileSync(new URL(f, dir), "utf8"));
  const log = [];
  const prepare = (sql) => {
    let args = [];
    const run = () => {
      log.push(sql);
      const st = db.prepare(sql);
      if (/^\s*SELECT/i.test(sql)) return { results: st.all(...args), meta: { changes: 0 } };
      return { results: [], meta: { changes: Number(st.run(...args).changes) } };
    };
    const s = { bind: (...a) => ((args = a), s), run: async () => run(), all: async () => run(), first: async () => run().results[0] ?? null, exec: run };
    return s;
  };
  return { raw: db, log, prepare, batch: async (list) => list.map((s) => s.exec()) };
}

export const install = (c) => c.repeat(32);
export const body = (who, more = {}) => ({ v: 1, install: install(who), name: "Ayvel", job: "RDM", sub: "WHM", lv: 24, slv: 12, zone: 103, pos: [0, 0, 0], doing: "fighting", every: 60, keep: true, stats: true, ...more });
let asked = 0; // (each from an address of its own: the flood limit goes by the real clock)
export const post = (handler, env, b) => handler({ env, waitUntil: (p) => p, request: new Request("https://x.example/api", { method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": String(asked++) }, body: JSON.stringify(b) }) });
