// (2.94.0, user 2026-12-23: "Show a status on the top bar which u are sharing the live status, can be turn on / off
// there as well") The top bar's switch for Live Players: whether you share, and how it goes. It comes with every
// /api/world answer ("online": {share, chosen, state}). shareLook() is DOM-free (tested).
const LOOKS = {
  ok: { cls: 'on', text: 'Sharing live', title: 'The other players who share see you on the Live Players map.' },
  wait: { cls: 'wait', text: 'Sharing on', title: 'Connecting to the Live Players service.' },
  out: { cls: 'wait', text: 'Sharing on', title: 'It starts when you log in to the game.' },
  limit: { cls: 'warn', text: 'Sharing paused', title: 'The Live Players service reached its limit for today; it carries on by itself.' },
  error: { cls: 'warn', text: 'Sharing paused', title: 'The Live Players service does not answer; it is tried again by itself.' },
  refused: { cls: 'warn', text: 'Sharing paused', title: 'The Live Players service did not accept your status. A newer World monitor may be needed.' },
};

// What the switch shows, or null for no switch (a program from before 2.94.0, or no service).
export function shareLook(online) {
  if (!online || online.state === 'none') return null;
  if (!online.share) {
    return { on: false, cls: 'off', text: 'Not sharing', title: online.chosen
      ? 'Nobody sees you, and you do not see the others. Click to share again.'
      : 'Live Players: see who else plays, and let them see you. Click to read about it and turn it on.' };
  }
  const look = LOOKS[online.state] || LOOKS.wait;
  return { on: true, ...look, title: `${look.title} Click to stop sharing: you are taken off the map at once.` };
}

let button = null, now = null, busy = false, sentAt = 0, failed = '';

export function drawShare(online) {
  if (online !== undefined) now = online;
  if (!button) return;
  const look = shareLook(now);
  button.hidden = !look;
  if (!look) return;
  button.className = `share-switch ${failed ? 'warn' : look.cls}`;
  button.setAttribute('aria-checked', String(look.on));
  button.disabled = busy;
  button.querySelector('span').textContent = failed ? 'Not changed' : look.text;
  button.title = failed || look.title;
}

// An /api/world answer that was on its way while the switch was used is older than what the switch knows.
export const shareFromWorld = (w) => { if (w && !busy && Date.now() - sentAt > 3000) drawShare(w.online || null); };

// openTab(): shows the Live Players tab. frame: that tab's page, told about a change made here, and heard about its own.
export function setupShare(openTab, frame) {
  button = document.querySelector('#share-switch');
  button.addEventListener('click', async () => {
    if (!now || busy) return;
    if (!now.share && !now.chosen) return openTab(); // (the first time: the tab says what is shared, and has the button)
    busy = true;
    failed = '';
    drawShare();
    try {
      const r = await fetch('/api/online', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'online' }, body: JSON.stringify({ share: !now.share }) });
      const d = await r.json();
      if (r.ok) now = { share: d.share, chosen: d.chosen, state: d.state };
      else failed = `Not changed: ${d.error || r.status}`;
    } catch {
      failed = 'Not changed: the World monitor does not answer.';
    }
    busy = false;
    sentAt = Date.now();
    drawShare();
    if (failed) setTimeout(() => { failed = ''; drawShare(); }, 6000);
    if (frame.getAttribute('src')) frame.contentWindow?.postMessage({ wmOnline: true }, location.origin);
  });
  window.addEventListener('message', (e) => {
    if (e.origin !== location.origin || e.source !== frame.contentWindow || !e.data?.wmShare || busy) return;
    sentAt = Date.now();
    drawShare(e.data.wmShare);
  });
}
