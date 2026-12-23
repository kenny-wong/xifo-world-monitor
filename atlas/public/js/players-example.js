// Made-up players for players.html?example (monitor 2.92.0): what the Live Players tab looks like when people share.
// Free of the DOM so it can be tested; nothing here comes from the shared service, and nothing is sent.
import { JOBS } from "./online.js";

// the lands they are on, for the first view (world map pixels)
export const EXAMPLE_BOX = { x: 5500, y: 1050, w: 4650, h: 4150 };

const FIELDS = [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 115, 116, 117, 118, 119, 120, 123, 124, 126, 4, 24, 25];
const TOWNS = [230, 231, 234, 235, 238, 240, 241, 243, 244, 245, 246, 248, 249];
const SOUNDS = ["ka", "ri", "to", "mo", "ze", "lu", "ve", "ro", "an", "el", "mi", "ko", "ta", "shi", "va", "ne"];

// A small random generator with a seed, so the example is the same each time.
function dice(seed) {
  let s = seed;
  return () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

// boxOf(zone) gives an area's [x0, z0, x1, z1] in game coordinates (null: an area this page has no map spot for).
export function exampleWorld(boxOf, now, count = 46, seed = 11) {
  const rnd = dice(seed), pick = (list) => list[Math.floor(rnd() * list.length)];
  const used = new Set();
  const name = () => {
    for (;;) {
      const n = pick(SOUNDS) + pick(SOUNDS) + (rnd() < 0.5 ? pick(SOUNDS) : "");
      if (n.length > 3 && !used.has(n)) {
        used.add(n);
        return n[0].toUpperCase() + n.slice(1);
      }
    }
  };
  const fields = FIELDS.filter(boxOf), towns = TOWNS.filter(boxOf);
  const spotIn = (zone) => {
    const [x0, z0, x1, z1] = boxOf(zone); // (well inside the area)
    return { x: x0 + (x1 - x0) * (0.25 + rnd() * 0.5), z: z0 + (z1 - z0) * (0.25 + rnd() * 0.5) };
  };
  const rows = Array.from({ length: count }, (_, i) => {
    const town = rnd() < 0.25, zone = pick(town ? towns : fields), lvl = rnd() < 0.3 ? 75 : 5 + Math.floor(rnd() * 69);
    const job = pick(JOBS.slice(0, 18)), sub = lvl >= 18 ? pick(JOBS.slice(0, 15).filter((j) => j !== job)) : "";
    return { id: ((i + 3) * 0x5bd1e99).toString(16).padStart(10, "0").slice(-8), name: rnd() < 0.08 ? null : name(), job, sub, lvl, slvl: sub ? Math.floor(lvl / 2) : 0, zone, y: 0, ...spotIn(zone),
      doing: pick(town ? ["town", "town", "crafting", "away"] : ["fighting", "fighting", "travelling", "resting", "fishing"]), every: 60, t: now - Math.floor(rnd() * 50) };
  });
  const me = { name: "", job: "RDM", sub: "WHM", lvl: 24, slvl: 12, zone: 103, y: 0, ...spotIn(103), doing: "fighting" };
  // each step a few of them walk on, stop to fight or rest, or have news
  const step = (t) => {
    for (const r of rows) {
      if (t - r.t >= 60) r.t = t;
      if (rnd() > 0.3 || TOWNS.includes(r.zone)) continue;
      r.doing = rnd() < 0.6 ? "travelling" : pick(["fighting", "fighting", "resting", "fishing"]);
      if (r.doing !== "travelling") continue;
      const to = spotIn(r.zone);
      r.x += (to.x - r.x) * 0.4;
      r.z += (to.z - r.z) * 0.4;
    }
  };
  // a few who logged out some hours ago
  const offline = Array.from({ length: 6 }, (_, i) => {
    const zone = pick(i % 2 ? towns : fields), lvl = 10 + Math.floor(rnd() * 65);
    return { id: `off${i}`, name: name(), job: pick(JOBS.slice(0, 18)), sub: "", lvl, slvl: 0, zone, y: 0, ...spotIn(zone), doing: "away", every: 60, t: now - 1800 - Math.floor(rnd() * 40000) };
  });
  return { rows, me, offline, step };
}
