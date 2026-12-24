// Which teleports your character has unlocked (the monitor's /api/atlas/live "teleports"), for the marks on the world
// map and the area maps. A mark is named by its area, its kind and which of that area's marks of the kind it is (0 for
// the first, in the data's order). DOM-free.
export const UNLOCK_KINDS = ["home", "guide", "crag", "waypoint"];

// each item's place among those of the same key: [a, b, a] by itself -> [0, 0, 1]
export function ordinals(list, keyOf) {
  const seen = new Map();
  return list.map((it) => {
    const k = keyOf(it);
    const n = seen.get(k) || 0;
    seen.set(k, n + 1);
    return n;
  });
}

// true: unlocked, false: not yet, null: not known (no monitor, or the game has not sent the list)
export function unlockState(marks, zone, kind, n) {
  const v = marks?.[`${zone}:${kind}:${n}`];
  return v === 1 ? true : v === 0 ? false : null;
}

// the class of a mark in that state
export const unlockClass = (state) => (state === true ? "tp-yes" : state === false ? "tp-no" : "");

// whose list to show: the character you are (or were last), else the first there is
export const marksFor = (all, name) => all?.[name] || Object.values(all || {})[0] || {};
