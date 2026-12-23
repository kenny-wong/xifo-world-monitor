// (2.85.0, user 2026-12-22: "Add sorting function on the NM tab") the column headers of the NMs tab's tables: "NMs
// here", Up now and the NMs found by name. A click sorts by that column, a second one the other way round, a third one
// puts the table's own order back. All DOM-free (tested in Node) but markHeads.

// levels and "Up for" start with the highest / longest, every other column starts from the top of its own order
const HIGH_FIRST = new Set(['lvl', 'upfor']);

// the sort after a click on column `key`: sort = { key, dir: 1 | -1 } or null (the table's own order)
export function nextSort(sort, key) {
  const first = HIGH_FIRST.has(key) ? -1 : 1;
  if (sort?.key !== key) return { key, dir: first };
  return sort.dir === first ? { key, dir: -first } : null;
}

// a sort as kept in the browser's storage, or null
export const savedSort = (s) => (s && typeof s.key === 'string' && (s.dir === 1 || s.dir === -1) ? { key: s.key, dir: s.dir } : null);

const isEmpty = (v) => v == null || v === '' || Number.isNaN(v);

function compare(a, b) {
  if (Array.isArray(a)) {
    for (let k = 0; k < Math.min(a.length, b.length); k += 1) {
      const c = compare(a[k], b[k]);
      if (c) return c;
    }
    return a.length - b.length;
  }
  if (typeof a === 'number') return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true }); // (G-8 before G-10)
}

// rows in the order of `sort`, valueOf(row, key) giving a number, a text or a list of them. Rows with no value stay at
// the end both ways round; rows with the same value keep the table's own order.
export function sortRows(rows, sort, valueOf) {
  if (!sort) return rows;
  return rows.map((row) => [row, valueOf(row, sort.key)])
    .sort(([, a], [, b]) => {
      if (isEmpty(a) || isEmpty(b)) return isEmpty(a) - isEmpty(b);
      return sort.dir * compare(a, b);
    })
    .map(([row]) => row);
}

// the Now column: up (lowest HP first), then can pop, then by the time left, waiting, not up; nothing known: no value
export function stateRank(st) {
  switch (st?.s) {
    case 'up': return [0, st.hpp ?? 101];
    case 'ready': return [1, 0];
    case 'respawn':
    case 'cooldown':
    case 'hours': return [2, st.left ?? 0];
    case 'waiting': return [3, 0];
    case 'down': return [4, 0];
    default: return null;
  }
}

// marks the headers under `root` that can be sorted: which one is, which way, and reachable by keyboard
export function markHeads(root, sort) {
  for (const th of root.querySelectorAll('th[data-sort]')) {
    const on = sort?.key === th.dataset.sort;
    th.classList.toggle('sorted', on);
    th.dataset.dir = on ? (sort.dir === 1 ? 'asc' : 'desc') : '';
    th.setAttribute('aria-sort', on ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none');
    th.tabIndex = 0;
  }
}
