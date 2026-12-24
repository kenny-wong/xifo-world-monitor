// (2.93.0, user 2026-12-23: "remember which last tab they are on and by default go back there") The tab the page opens
// on: the one the address asks for, or with a plain address (the desktop icon, the launcher, a bookmark) the tab this
// browser had open last. No DOM. The first tab and the old names of tabs are each page's own (site.js).
import { HOME_TAB, KEYS, OLD_TABS } from './site.js';

const KEY = `${KEYS}tab:v1`;

const tabOf = (t) => OLD_TABS[t] || t;

// An address with anything after the # is a link or a bookmark and says what it wants: filters without a tab
// (#show=all) are the first tab's, and so is a tab this version does not have.
export function startTab(hash, last, tabs) {
  const asked = String(hash || '').replace(/^#/, '');
  const tab = tabOf(asked ? new URLSearchParams(asked).get('tab') : last);
  return tabs.includes(tab) ? tab : HOME_TAB;
}

export function lastTab() {
  try { return localStorage.getItem(KEY); } catch { return null; }
}
export function keepTab(tab) {
  try { localStorage.setItem(KEY, tab); } catch { /* storage blocked: a plain address opens the first tab */ }
}
