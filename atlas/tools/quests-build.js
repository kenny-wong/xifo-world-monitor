// Which NPCs quests and missions use, read from a LandSandBoat server's scripts and zone data. Pure functions.

// "A_FOREMANS_BEST_FRIEND" -> "A Foremans Best Friend" (for quests with no script title of their own)
export function prettyEnum(name) {
  return String(name).toLowerCase().split("_").filter(Boolean)
    .map((w) => (/^(of|the|a|an|and|in|on|to|for|at|by|from|with)$/.test(w) ? w : w[0].toUpperCase() + w.slice(1)))
    .join(" ")
    .replace(/^./, (c) => c.toUpperCase());
}

// Lua source with comments and string contents blanked (same length), so braces can be counted safely.
// Strings keep their quotes so keys like ['Gudav'] can still be read from the original text at the same offsets.
function maskLua(src) {
  let out = "";
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (c === "-" && src[i + 1] === "-") {
      const long = src.slice(i + 2).match(/^\[(=*)\[/);
      const end = long ? src.indexOf(`]${long[1]}]`, i) : src.indexOf("\n", i);
      const stop = end < 0 ? src.length : long ? end + long[1].length + 2 : end;
      out += src.slice(i, stop).replace(/[^\n]/g, " ");
      i = stop - 1;
    } else if (c === "'" || c === '"') {
      let j = i + 1;
      while (j < src.length && src[j] !== c && src[j] !== "\n") j += src[j] === "\\" ? 2 : 1;
      out += c + " ".repeat(Math.max(0, j - i - 1)) + (src[j] === c ? c : "");
      i = src[j] === c ? j : j - 1;
    } else {
      out += c;
    }
  }
  return out;
}

// { ZONE_NAME: [npc names] } from the [xi.zone.X] = { ['Npc'] = ... } blocks of an interaction script.
export function zoneNpcs(src) {
  const masked = maskLua(src);
  const out = {};
  const re = /\[\s*xi\.zone\.([A-Z0-9_]+)\s*\]\s*=\s*\{/g;
  let m;
  while ((m = re.exec(masked))) {
    const zone = m[1];
    let depth = 1;
    let i = m.index + m[0].length;
    const keys = out[zone] || (out[zone] = []);
    for (; i < masked.length && depth > 0; i++) {
      const c = masked[i];
      if (c === "{") depth++;
      else if (c === "}") depth--;
      else if (c === "[" && depth === 1) {
        const k = src.slice(i).match(/^\[\s*(['"])(.+?)\1\s*\]\s*=/);
        if (k && !keys.includes(k[2])) keys.push(k[2]);
      }
    }
  }
  for (const z of Object.keys(out)) if (!out[z].length) delete out[z];
  return out;
}

// One quest or mission script: what it is, its title, and the NPCs it uses per zone. null if it is neither.
export function parseInteraction(src) {
  const q = src.match(/Quest:new\(\s*xi\.questLog\.([A-Z_]+)\s*,\s*xi\.quest\.id\.(\w+)\.([A-Z0-9_]+)/);
  const ms = src.match(/Mission:new\(\s*xi\.mission\.log_id\.([A-Z_]+)\s*,\s*xi\.mission\.id\.(\w+)\.([A-Z0-9_]+)/);
  if (!q && !ms) return null;
  const head = src.split(/\r?\n/).slice(0, 4).filter((l) => /^--\s*\S/.test(l) && !/^-+$/.test(l.trim()))
    .map((l) => l.replace(/^--\s*/, "").trim());
  if (q) {
    return { kind: "quest", log: q[1], id: `${q[2]}.${q[3]}`, title: head[0] || prettyEnum(q[3]), zones: zoneNpcs(src) };
  }
  const num = head[1] && /\d/.test(head[1]) && head[1].length < 40 ? head[1] : "";
  return { kind: "mission", log: ms[1], id: `${ms[2]}.${ms[3]}`, title: head[0] || prettyEnum(ms[3]), num, zones: zoneNpcs(src) };
}

// The quests and missions an old-style NPC script refers to: { quests: ["bastok.X"], missions: ["cop.Y"] }.
export function npcRefs(src) {
  const code = maskLua(src);
  const pick = (re) => [...new Set([...code.matchAll(re)].map((m) => `${m[1]}.${m[2]}`))];
  return {
    quests: pick(/xi\.quest\.id\.(\w+)\.([A-Z0-9_]+)/g),
    missions: pick(/xi\.mission\.id\.(\w+)\.([A-Z0-9_]+)/g),
  };
}

// The NPCs of a zone's npcs.yaml: [{ id, script, name, at: [x, y, z] | null }]. A line reader for its fixed layout.
export function parseNpcsYaml(text) {
  const out = [];
  let cur = null;
  for (const line of text.split(/\r?\n/)) {
    const id = line.match(/^ {2}(\d+):\s*$/);
    if (id) {
      cur = { id: Number(id[1]), script: "", name: "", at: null };
      out.push(cur);
      continue;
    }
    if (!cur) continue;
    const kv = line.match(/^ {4}(script|display_name|at):\s*(.*?)\s*$/);
    if (!kv) continue;
    if (kv[1] === "at") {
      const n = kv[2].replace(/[[\]]/g, "").split(",").map(Number);
      if (n.length >= 3 && n.slice(0, 3).every(Number.isFinite)) cur.at = n.slice(0, 3);
    } else {
      cur[kv[1] === "script" ? "script" : "name"] = kv[2].replace(/^['"]|['"]$/g, "");
    }
  }
  return out;
}
