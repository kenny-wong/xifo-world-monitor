// (2.93.0, user 2026-12-23: "remember which last tab they are on and by default go back there") The tab the page opens
// on: the one the address asks for, or with a plain address (the desktop icon, the launcher, a bookmark) the tab this
// browser had open last. No DOM; tested in tests/test_world_monitor_online.py.
const KEY = 'xifo:wm:tab:v1';

const tabOf = (t) => (t === 'chat' ? 'ai' : t); // (2026-12-03) Party chat is now at the bottom of Local AI

// An address with anything after the # is a link or a bookmark and says what it wants: filters without a tab
// (#show=all) are the Bots tab's. A tab this version does not have: Bots.
export function startTab(hash, last, tabs) {
  const asked = String(hash || '').replace(/^#/, '');
  const tab = tabOf(asked ? new URLSearchParams(asked).get('tab') : last);
  return tabs.includes(tab) ? tab : 'world';
}

export function lastTab() {
  try { return localStorage.getItem(KEY); } catch { return null; }
}
export function keepTab(tab) {
  try { localStorage.setItem(KEY, tab); } catch { /* storage blocked: a plain address opens Bots */ }
}
