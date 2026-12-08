// (2.51.1) The page's guard for a start that never happens. app.js and the 15 modules it imports load as one graph:
// when one file of it does not arrive (the monitor restarting, or busy, as the page loads), none of it runs, and the
// top bar said "Connecting..." for good, which only app.js replaces. This file loads on its own (no imports): when
// app.js fails to load, or has not started within START_MS, the pill says so and the page loads again, at most
// MAX_TRIES times in a row (the count is kept in sessionStorage and cleared once app.js starts).

export const START_MS = 15000;
export const RETRY_MS = 2000;
export const MAX_TRIES = 4;
export const TRIES_KEY = 'xifo:wm:bootTries:v1';

// What the page does when app.js did not start, after `tries` loads in a row that also failed: { reload, pill, title }.
export function bootPlan(tries, max = MAX_TRIES) {
  if (tries < max) {
    return { reload: true, pill: 'Loading the page again...',
      title: `The page did not finish loading (try ${tries + 1} of ${max}): it loads again by itself.` };
  }
  return { reload: false, pill: 'Page did not load',
    title: 'The page did not finish loading after several tries. Press F5 to load it again; restart the World monitor if this stays.' };
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  const readTries = () => { try { return Number(sessionStorage.getItem(TRIES_KEY)) || 0; } catch { return 0; } };
  const writeTries = (n) => {
    try {
      if (n) sessionStorage.setItem(TRIES_KEY, String(n));
      else sessionStorage.removeItem(TRIES_KEY);
    } catch { /* storage blocked: no count, so at most the first plan */ }
  };
  let handled = false;
  const failed = () => {
    if (handled || window.wmStarted) return;
    handled = true;
    const tries = readTries();
    const plan = bootPlan(tries);
    const el = document.getElementById('live');
    if (el) {
      el.className = 'live off';
      el.textContent = plan.pill;
      el.title = plan.title;
    }
    if (!plan.reload) return;
    writeTries(tries + 1);
    setTimeout(() => { if (!window.wmStarted) location.reload(); }, RETRY_MS);
  };
  // a module graph that fails to load fires "error" at its script element (it does not bubble: caught on the way down)
  window.addEventListener('error', (e) => { if (e.target instanceof HTMLScriptElement) failed(); }, true);
  setTimeout(failed, START_MS);
  window.addEventListener('wm-started', () => writeTries(0));
}
