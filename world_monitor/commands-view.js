// Commands page: the DOM-free parts (filtering, grouping, usage lines, counts). Checked by
// dev/launcher-tests/test_world_monitor_commands.py through Node.

const words = (c) => [
  c.name, ...(c.aliases || []), c.summary, c.note?.what, c.note?.effect, c.group,
  ...(c.usage || []), ...(c.help || []), ...(c.note?.how || []).flat(),
].filter(Boolean).join(' ').toLowerCase();

// view: { q, level (null = any), group, origin ('' = any), mine, gm (the chosen character's GM level, null = none chosen) }
export function filterCommands(commands, view) {
  const terms = String(view.q || '').toLowerCase().replace(/^!/, '').split(/\s+/).filter(Boolean);
  return commands.filter((c) => {
    if (view.level != null && c.level !== view.level) return false;
    if (view.group && c.group !== view.group) return false;
    if (view.origin && c.origin !== view.origin) return false;
    if (view.mine && view.gm != null && c.level > view.gm) return false;
    if (!terms.length) return true;
    const text = words(c);
    return terms.every((t) => text.includes(t));
  });
}

// [[group, [commands...]], ...] in the given order; groups not in it come after, by name
export function groupCommands(commands, order) {
  const by = new Map();
  for (const c of commands) {
    const g = c.group || 'Other';
    if (!by.has(g)) by.set(g, []);
    by.get(g).push(c);
  }
  const rank = (g) => {
    const i = order.indexOf(g);
    return i === -1 ? order.length : i;
  };
  return [...by.entries()].sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0]));
}

// [[usage, meaning], ...]: the hand-written lines first, else the command's own help and usage lines
export function howLines(c) {
  if (c.note?.how?.length) return c.note.how.map(([u, m]) => [u, m || '']);
  const out = [];
  const seen = new Set();
  for (const line of [...(c.help || []), ...(c.usage || [])]) {
    // help lines put two spaces between the usage and its meaning: "!choco  call your raised chocobo"
    const gap = line.search(/\s{2,}/);
    const [u, meaning] = gap > 0 ? [line.slice(0, gap), line.slice(gap).trim()] : [line, ''];
    if (seen.has(u)) continue;
    seen.add(u);
    out.push([u, meaning]);
  }
  return out;
}

// { at: [count at level 0..5], upTo: [count usable at level 0..5] }
export function levelCounts(commands) {
  const at = [0, 0, 0, 0, 0, 0];
  for (const c of commands) at[Math.max(0, Math.min(5, c.level))] += 1;
  const upTo = at.map((_, i) => at.slice(0, i + 1).reduce((a, b) => a + b, 0));
  return { at, upTo };
}

// { lsb: n, phoenix: n, xifo: n, mine: n } for the commands given
export function originCounts(commands) {
  const out = { lsb: 0, phoenix: 0, xifo: 0, mine: 0 };
  for (const c of commands) if (c.origin in out) out[c.origin] += 1;
  return out;
}
