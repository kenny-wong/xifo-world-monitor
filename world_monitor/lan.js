// The top bar's "Other devices": a switch that lets phones, tablets and other PCs of the home network open this page, and
// the address to open there (world_monitor_lan.py). On those the page is view only: it says so here, and hides what changes things.
// viewOnlyAt, lanLook and lanLines are DOM-free (tested).

// the program takes changes only from its own PC, where the page is at one of these
export const viewOnlyAt = (host) => Boolean(host) && !['127.0.0.1', 'localhost'].includes(host);
export const viewOnly = viewOnlyAt(globalThis.location?.hostname);

// how the button looks for an /api/lan answer
export function lanLook(d) {
  if (!d.on) return { cls: '', title: 'Off: only this PC can open the page. Click to let phones, tablets and other PCs on your network view it.' };
  const open = d.addresses.filter((a) => !a.error);
  if (open.length) return { cls: 'on', title: `On: other devices on your network can view this page at ${open[0].url}` };
  return { cls: 'warn', title: 'On, but other devices cannot open the page now. Click to see why.' };
}

// what the panel says: the address to open, the others to try, and what is wrong
export function lanLines(d) {
  const open = d.on ? d.addresses.filter((a) => !a.error).map((a) => a.url) : [];
  let problem = '';
  if (d.on && !d.addresses.length) problem = 'This PC is not on a home network now. The address shows here once it is.';
  else if (d.on && !open.length) problem = `Other devices cannot open the page: ${d.addresses[0].error}.`;
  return { main: open[0] || '', more: [...open.slice(1), ...(open.length && d.name ? [d.name] : [])], problem };
}

const ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="4" width="13" height="9.5" rx="1.5"/><path d="M9 13.5V17M5.5 17h7"/><rect x="14" y="10" width="7.5" height="10" rx="1.5"/><path d="M17 17h1.5"/></svg>';
const PANEL = `<h2>Open this page on another device</h2>
  <button type="button" class="lan-switch" role="switch" aria-checked="false"><i aria-hidden="true"></i><span>Let other devices on my network view it</span></button>
  <p class="lan-problem" role="alert" hidden></p>
  <p class="lan-off">Off: only this PC can open the page.</p>
  <div class="lan-on" hidden>
    <div class="lan-open"><p>On your phone, tablet or other PC, open this address in the browser:</p>
      <p class="lan-main"><code></code> <button type="button" class="lan-copy">Copy</button></p>
      <p class="lan-more"></p></div>
    <ul>
      <li>It must be on the same home network (Wi-Fi). It can look, but not change anything.</li>
      <li>There is no password: anyone on your network can open it. Turn it off on a public network.</li>
      <li>This PC must be on, with the monitor running.</li>
    </ul>
    <p class="lan-wall" hidden>It does not open there? Windows Firewall may be blocking it. If Windows asks, choose <b>Allow</b>.
      Or search Windows for <b>Allow an app through Windows Firewall</b>, and tick Private and Public on each
      <b class="lan-prog"></b> line.</p>
  </div>`;

export function setupLan(box) {
  if (viewOnly) {
    document.documentElement.classList.add('view-only');
    box.innerHTML = '<span class="lan-view" title="You can look at everything here. Changes are made on the PC that runs the monitor.">View only</span>';
    return;
  }
  box.innerHTML = `<button type="button" class="lan-btn" aria-expanded="false" hidden>${ICON}<span>Other devices</span><i aria-hidden="true"></i></button>
    <section class="lan-panel" aria-label="Open this page on another device" hidden>${PANEL}</section>`;
  const $ = (sel) => box.querySelector(sel);
  const btn = $('.lan-btn'), panel = $('.lan-panel'), sw = $('.lan-switch');
  let now = null, busy = false, failed = '';

  function draw() {
    btn.hidden = !now;
    if (!now) return;
    const look = lanLook(now);
    btn.className = `lan-btn ${look.cls}`;
    btn.title = look.title;
    btn.setAttribute('aria-label', `Other devices. ${look.title}`);
    const { main, more, problem } = lanLines(now);
    sw.setAttribute('aria-checked', String(now.on));
    sw.disabled = busy;
    $('.lan-problem').hidden = !(failed || problem);
    $('.lan-problem').textContent = failed || problem;
    $('.lan-off').hidden = now.on;
    $('.lan-on').hidden = !now.on;
    $('.lan-open').hidden = !main;
    $('.lan-main code').textContent = main;
    $('.lan-more').textContent = more.length ? `If that one does not open, try ${more.join(' or ')}` : '';
    $('.lan-wall').hidden = !(now.program && main);
    $('.lan-prog').textContent = now.program || '';
  }

  async function ask(options) {
    const res = await fetch('/api/lan', { cache: 'no-store', signal: AbortSignal.timeout(20000), ...options });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || `HTTP ${res.status}`);
    return d;
  }

  async function refresh() {
    if (busy) return;
    try {
      const d = await ask();
      if (!busy) now = d;
    } catch { /* the page's own status says that the program does not answer */ }
    draw();
  }

  // under the button, and inside the window whatever row and side the button is on
  function place() {
    if (panel.hidden) return;
    const b = btn.getBoundingClientRect();
    panel.style.top = `${b.bottom + 10}px`;
    panel.style.left = `${Math.max(12, Math.min(b.right, window.innerWidth - 12) - panel.offsetWidth)}px`;
  }

  function show(on) {
    panel.hidden = !on;
    place();
    btn.setAttribute('aria-expanded', String(on));
    if (on) refresh();
  }

  btn.addEventListener('click', () => show(panel.hidden));
  window.addEventListener('resize', place);
  window.addEventListener('scroll', place, true);
  document.addEventListener('pointerdown', (e) => { if (!panel.hidden && !box.contains(e.target)) show(false); });
  window.addEventListener('blur', () => { if (document.activeElement?.tagName === 'IFRAME') show(false); });   // (a click on the map)
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || panel.hidden) return;
    show(false);
    btn.focus();
  });
  sw.addEventListener('click', async () => {
    busy = true;
    failed = '';
    draw();
    try {
      now = await ask({ method: 'POST', headers: { 'Content-Type': 'application/json', 'X-World-Monitor': 'lan' }, body: JSON.stringify({ on: !now.on }) });
    } catch (e) {
      failed = `Not changed: ${e.name === 'TimeoutError' ? 'the monitor does not answer' : e.message}`;
    }
    busy = false;
    draw();
  });
  $('.lan-copy').addEventListener('click', async (e) => {
    const b = e.currentTarget;
    try {
      await navigator.clipboard.writeText($('.lan-main code').textContent);
      b.textContent = 'Copied';
    } catch {
      b.textContent = 'Copy failed';
    }
    setTimeout(() => { b.textContent = 'Copy'; }, 1500);
  });
  refresh();
  setInterval(refresh, 15000);
}
