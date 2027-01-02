// The browser half of test_world_monitor_clicks.py: opens the page in a hidden Chrome (or Edge) at several window sizes,
// looks on every tab for things you can click that something else lies on, and presses the main buttons with a real mouse.
//   node browser_clicks.mjs <browser program> <empty profile folder> <page address> <"width"x"height"> ...
// Prints one JSON line: {"sizes": [[size, [problem, ...], things looked at], ...]}
import { spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const [program, profile, base, ...sizes] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// (port 0: the browser picks a free one and writes it down; no address but this PC's own can be reached)
const browser = spawn(program, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-component-update', '--disable-sync', '--disable-renderer-backgrounding', '--disable-background-timer-throttling',
  '--disable-backgrounding-occluded-windows', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', 'about:blank'], { stdio: 'ignore' });
// (stuck: say so and leave no hidden browser behind)
setTimeout(() => { browser.kill(); console.error('not done after 80 seconds'); process.exit(1); }, 80000);
const note = join(profile, 'DevToolsActivePort');
for (let i = 0; i < 150 && !(existsSync(note) && readFileSync(note, 'utf8').includes('\n')); i++) await sleep(100);
const [port, path] = readFileSync(note, 'utf8').trim().split('\n');
const ws = new WebSocket(`ws://127.0.0.1:${port}${path.trim()}`);
await new Promise((r, no) => { ws.onopen = r; ws.onerror = () => no(new Error('the browser does not answer')); });
let n = 0;
const waiting = new Map(), thrown = new Map(), asked = new Map();    // (asked: per page, the requests without an answer yet)
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id) { waiting.get(d.id)?.(d); waiting.delete(d.id); }
  else if (d.method === 'Network.requestWillBeSent') asked.get(d.sessionId)?.add(d.params.requestId);
  else if (d.method === 'Network.responseReceived' || d.method === 'Network.loadingFinished' || d.method === 'Network.loadingFailed') asked.get(d.sessionId)?.delete(d.params.requestId);
  else if (d.method === 'Runtime.exceptionThrown') thrown.get(d.sessionId)?.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
};
const send = (method, params = {}, sessionId) => new Promise((ok, no) => {
  const id = ++n;
  waiting.set(id, (d) => (d.error ? no(new Error(`${method}: ${d.error.message}`)) : ok(d.result)));
  ws.send(JSON.stringify({ id, method, params, sessionId }));
});

// runs in the page: what can be clicked, and what the mouse would really hit in the middle of it. inside: only that part
// (an open box covers what is behind it, as it should). The marks on the maps are left out: they may lie on each other.
// known: [what, what lies on it] pairs that are as they are for now.
const LOOK = (inside, known) => `(() => {
  const MARKS = '.marker, .kp, .mark, .live-mark, .lp, .fx', known = ${JSON.stringify(known)};
  const CAN = 'button, a[href], input, select, textarea, summary, [role=button], [role=tab], [role=switch], th[data-sort]';
  const say = (el) => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + [...el.classList].map((c) => '.' + c).join('')
    + [...el.attributes].filter((a) => a.name.startsWith('data-')).slice(0, 2).map((a) => '[' + a.name + '=' + a.value.slice(0, 20) + ']').join('');
  const bad = [], many = new Map();
  let looked = 0;
  const docs = [document, ...[...document.querySelectorAll('iframe')].filter((f) => f.checkVisibility()).map((f) => f.contentDocument).filter(Boolean)];
  for (const doc of docs) for (const el of doc.querySelectorAll(CAN)) {
    if (el.matches(MARKS) || !el.closest(${JSON.stringify(inside)})) continue;
    if (!el.checkVisibility({ checkVisibilityCSS: true })) continue;
    const like = el.tagName + el.className + '|' + el.parentElement.className + '|' + Object.keys(el.dataset);
    many.set(like, (many.get(like) || 0) + 1);
    if (many.get(like) > 12) continue;                 // (a long list: its first rows stand for the rest)
    const mine = [el, ...(el.labels || [])];           // (a tick box is also pressed by its label)
    el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    const r = [...el.getClientRects()].find((b) => b.width > 1 && b.height > 1);
    if (!r) continue;
    looked++;
    const x = r.left + r.width / 2, y = r.top + r.height / 2, hit = doc.elementFromPoint(x, y);
    if (!hit) bad.push(say(el) + ' is off the screen');
    else if (!mine.some((m) => m.contains(hit)) && !known.some(([a, b]) => el.matches(a) && hit.closest(b))) bad.push(say(el) + ' lies under ' + say(hit));
  }
  for (const doc of docs) doc.scrollingElement.scrollTop = 0;
  return { bad, looked, wide: Math.max(innerWidth, document.scrollingElement.scrollWidth) };
})()`;

// On the World map an open info card lies on the zoom buttons and, on a phone, on the hint (closing the card frees them). On
// the NMs tab the bar that changes the map's height lies on the list when the area has no map picture, as here.
const KNOWN = [['.zoombar button, #mapHintClose', '#info'], ['#nm-table *', '.nm-grip']];

async function run(size) {
  const [width, height] = size.split('x').map(Number), problems = [];
  let looked = 0;
  // (a browser context of its own: what one size remembers, the others do not see)
  const { browserContextId } = await send('Target.createBrowserContext');
  const { targetId } = await send('Target.createTarget', { url: 'about:blank', browserContextId, width, height });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const tell = (method, params) => send(method, params, sessionId);
  thrown.set(sessionId, []);
  asked.set(sessionId, new Set());
  await tell('Network.enable');
  await tell('Runtime.enable');
  await tell('Page.enable');
  await tell('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  await tell('Emulation.setFocusEmulationEnabled', { enabled: true });
  const js = async (expression) => {
    const r = await tell('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const until = async (what, ms = 10000) => {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) if (await js(`!!(${what})`).catch(() => false)) return true;
    return false;
  };
  // the page has the answers it asked for, and drew them (a notice that comes in late pushes the buttons down)
  const quiet = async () => {
    for (let i = 0, still = 0; i < 160 && still < 5; i++) { await sleep(50); still = asked.get(sessionId).size ? 0 : still + 1; }
  };
  // (where it is, once it stands still: what comes in late can push it along)
  const place = (selector) => js(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); if (!el) return null;
      el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' }); const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
  const press = async (selector) => {
    await quiet();
    let at = await place(selector);
    for (let i = 0; at && i < 30; i++) {
      await sleep(60);
      const now = await place(selector), still = now && Math.hypot(now[0] - at[0], now[1] - at[1]) < 1;
      at = now;
      if (still) break;
    }
    if (!at) return false;
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await tell('Input.dispatchMouseEvent', { type, x: at[0], y: at[1], button: type === 'mouseMoved' ? 'none' : 'left', clickCount: type === 'mouseMoved' ? 0 : 1 });
    return true;
  };
  // one press, and what must be true after it
  const check = async (what, selector, after) => {
    if (!(await press(selector))) problems.push(`${what}: ${selector} is not on the page`);
    else if (!(await until(after, 4000))) problems.push(`${what}: a click on ${selector} did nothing`);
  };
  const look = async (where, inside = 'html') => {
    await quiet();
    const got = await js(LOOK(inside, KNOWN));
    looked += got.looked;
    if (got.wide > width) problems.push(`${where}: the page is ${got.wide} px wide on a screen of ${width}`);
    problems.push(...got.bad.map((b) => `${where}: ${b}`));
  };

  try {
    await tell('Page.navigate', { url: `${base}/#tab=world&view=list` });
    if (!(await until(`document.querySelector('#bots tbody [data-star]')`))) throw new Error('the List shows no bots');
    await look('Bots, List');
    const on = (view) => `document.querySelector('[data-bots-view=${view}]').getAttribute('aria-pressed') === 'true' && document.querySelector('#bw').hidden === ${view === 'list'}`;
    await check('Bots, a star in the List', '#bots tbody [data-star]', `document.querySelector('#bots tbody [data-star]').getAttribute('aria-pressed') === 'true'`);
    await check('Bots, to Watch', '[data-bots-view=watch]', on('watch'));
    await until(`document.querySelector('#bw-parties button, #bw-parties [data-key]')`, 3000);
    await look('Bots, Watch');
    await check('Bots, back to the List', '[data-bots-view=list]', on('list'));
    await check('Bots, to Watch again', '[data-bots-view=watch]', on('watch'));
    for (const tab of await js(`[...document.querySelectorAll('.tabs [data-tab]')].map((a) => a.dataset.tab)`)) {
      await check(`the tab ${tab}`, `.tabs [data-tab=${tab}]`, `!document.querySelector('.view[data-view=${tab}]').hidden`);
      if (tab === 'world') continue;
      const framed = `.view[data-view=${tab}] > iframe`;
      await until(`!document.querySelector('${framed}') || document.querySelector('${framed}').contentDocument?.readyState === 'complete'`);
      await look(tab);
      if (tab === 'nms') {
        await check('NMs, Filters', '#nm-filter', `!document.querySelector('#nm-pop').hidden`);
        await look('NMs, Filters open', '#nm-pop');
        await check('NMs, Filters away', '#nm-pop-close', `document.querySelector('#nm-pop').hidden`);
      }
      if (tab === 'me') for (const page of await js(`[...document.querySelectorAll('[data-me-page]')].filter((b) => b.checkVisibility()).map((b) => b.dataset.mePage)`)) {
        await check(`My stats, ${page}`, `[data-me-page=${page}]`, `!document.querySelector('[data-page=${page}]').hidden`);
        await look(`My stats, ${page}`);
      }
    }
  } catch (e) { problems.push(String(e.message || e)); }
  problems.push(...thrown.get(sessionId).map((t) => `an error in the page: ${t}`));
  return [size, [...new Set(problems)], looked];
}

try {
  console.log(JSON.stringify({ sizes: await Promise.all(sizes.map(run)) }));
} finally {
  await Promise.race([send('Browser.close').catch(() => {}), sleep(3000)]);
  browser.kill();
}
process.exit(0);
