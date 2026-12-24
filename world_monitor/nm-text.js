// Small texts of the NMs tab: how long, and an NM's level. A shared file (core_files.json); DOM-free (tested).

export function clock(s) {
  s = Math.max(0, Math.round(s || 0));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h >= 48) return `${Math.round(h / 24)} d`;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function levelText(lvl) {
  if (!lvl || lvl[0] == null) return '';
  return lvl[0] === lvl[1] ? String(lvl[0]) : `${lvl[0]}-${lvl[1]}`;
}
