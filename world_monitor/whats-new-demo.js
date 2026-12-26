// whats-new.html: the popup of whats-new.js as three people from older versions get it, all on one page. Nothing is kept
// and nothing is asked of the program but its version.
import { FEATURES } from './features.js';
import { buildPopup, headFor, pending } from './whats-new.js';

const CASES = ['2.90.0', '2.95.1', '2.110.0']; // (real releases, with fewer and fewer features to introduce)
const newest = FEATURES.at(-1).since;
const program = await fetch('/api/program').then((r) => r.json()).catch(() => null);
const files = program?.files?.version || program?.version || newest;
const listFor = (from) => pending(FEATURES, { version: files, from, seen: [] });

document.querySelector('#now').textContent = files;
document.querySelector('#table thead tr').insertAdjacentHTML('beforeend', FEATURES.map((f) => `<th>${f.name}</th>`).join(''));
document.querySelector('#table tbody').innerHTML = [...CASES, newest].map((from) => {
  const due = listFor(from).map((f) => f.id);
  return `<tr><td>${from}${from === newest ? ' or newer' : ''}</td>${FEATURES.map((f) => (due.includes(f.id) ? '<td class="yes">Introduced</td>' : '<td class="no">Had it already</td>')).join('')}</tr>`;
}).join('');

for (const from of CASES) {
  const items = listFor(from).map((f) => ({ f, d: {} }));
  const section = document.createElement('section');
  section.innerHTML = `<h2>${from} to ${files}</h2><p>${items.length === 1 ? '1 new feature' : `${items.length} new features`}: ${items.map(({ f }) => f.name).join(', ')}</p><div></div>`;
  const place = section.querySelector('div');
  const show = () => {
    const box = buildPopup(items, {
      head: headFor(from),
      onClose: () => over('Closed. None of these is introduced again.'),
      onGo(f, looked) {
        const left = items.filter((it) => !looked.includes(it.f.id)).map((it) => it.f.name);
        over(`${f.go.tab ? `This opens the ${f.go.label.replace(/^Open (the )?/, '')} tab.` : 'This opens the Other devices panel in the top bar.'} ${left.length ? `Still to introduce the next time the page opens: ${left.join(', ')}.` : 'All of these are introduced now.'}`);
      },
    });
    box.setAttribute('open', '');
    place.replaceChildren(box);
  };
  const over = (text) => {
    place.innerHTML = `<div class="again"><p>${text}</p><button type="button" class="btn">Show it again</button></div>`;
    place.querySelector('button').addEventListener('click', show);
  };
  show();
  document.querySelector('#cases').append(section);
}
