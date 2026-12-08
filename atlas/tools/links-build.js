// Which areas connect to which: read from the server's zone lines and ship / airship runs
// (LandSandBoat data/zones/<zone>/zone.yaml). Pure functions, so they can be tested without the server tree.

// "    BATALLIA_DOWNS = 105," lines of scripts/enum/zone.codegen.lua -> { batallia_downs: 105 }
export function parseZoneEnum(lua) {
  const ids = {};
  for (const m of lua.matchAll(/^\s*([A-Z0-9_]+)\s*=\s*(\d+)\s*,/gm)) ids[m[1].toLowerCase()] = Number(m[2]);
  return ids;
}

// Each zone line of a zone.yaml's zonelines: block: { to: zone name, from: [x, y, z] | null } (where you step out).
export function parseZonelineList(yaml) {
  const out = [];
  let inBlock = false, cur = null;
  for (const line of yaml.split(/\r?\n/)) {
    if (/^\S/.test(line)) inBlock = /^zonelines:/.test(line); // a new top-level key ends the block
    if (!inBlock) continue;
    if (/^ {2}\S/.test(line)) out.push((cur = { to: null, from: null, at: null }));
    const to = line.match(/^\s+to:\s*([a-z0-9_]+)/);
    if (cur && to) cur.to = to[1];
    // from: where the line is in this zone; at: where it lands you in the next one (x, y, z[, rotation])
    for (const key of ["from", "at"]) {
      const m = line.match(new RegExp(String.raw`^\s+${key}:\s*\[([^\]]*)\]`));
      if (!cur || !m) continue;
      const n = m[1].split(",").map(Number);
      if (n.length >= 3 && n.slice(0, 3).every(Number.isFinite)) cur[key] = n.slice(0, 3);
    }
  }
  return out.filter((z) => z.to);
}

// The zone names that a zone.yaml's zonelines: block leads to.
export function parseZonelines(yaml) {
  return [...new Set(parseZonelineList(yaml).map((z) => z.to))];
}

// The ship / airship runs of a zone.yaml's transport: block: [{ run, door, voyage: [zone names] }].
export function parseTransport(yaml) {
  const out = [];
  let inBlock = false, inRuns = false, inVoyage = false, cur = null;
  for (const line of yaml.split(/\r?\n/)) {
    if (/^\S/.test(line)) inBlock = /^transport:/.test(line);
    if (!inBlock) continue;
    if (/^ {2}\S/.test(line)) inRuns = /^ {2}runs:/.test(line);
    if (!inRuns) continue;
    const run = line.match(/^ {4}([a-z0-9_]+):\s*$/);
    if (run) {
      out.push((cur = { run: run[1], door: null, voyage: [] }));
      inVoyage = false;
      continue;
    }
    if (!cur) continue;
    const kv = line.match(/^ {6}([a-z_]+):\s*(.*?)\s*$/);
    if (kv) {
      inVoyage = kv[1] === "voyage";
      if (kv[1] === "door" && kv[2]) cur.door = kv[2];
      continue;
    }
    const item = line.match(/^ {8}-\s*([a-z0-9_]+)/);
    if (inVoyage && item) cur.voyage.push(item[1]);
  }
  return out;
}

// Runs that go both ways between two ports ("selbina_mhaura_boat" in Selbina, "mhaura_selbina_boat" in Mhaura):
// [{ a, b, kind: "boat" | "airship", via: [voyage zone names], doorA, doorB }]. runs: [{ zone, run, door, voyage }].
export function pairRuns(runs) {
  const key = (r) => r.run.match(/^([a-z]+)_([a-z]+)_(boat|airship)$/);
  const out = [];
  for (const r of runs) {
    const k = key(r);
    if (!k) continue;
    const back = runs.find((o) => o !== r && key(o)?.[1] === k[2] && key(o)?.[2] === k[1] && key(o)?.[3] === k[3]);
    if (!back || r.zone > back.zone) continue; // each pair once
    out.push({ a: r.zone, b: back.zone, kind: k[3], via: [...new Set([...r.voyage, ...back.voyage])], doorA: r.door, doorB: back.door });
  }
  return out;
}

// Undirected pairs [low id, high id], each once, sorted; no links from an area to itself.
export function linkPairs(edges) {
  const seen = new Set();
  const out = [];
  for (const [a, b] of edges) {
    if (a == null || b == null || a === b) continue;
    const p = a < b ? [a, b] : [b, a];
    const k = p.join("-");
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(p);
  }
  return out.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
}
