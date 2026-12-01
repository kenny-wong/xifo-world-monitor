// "Party chat" feed of the World monitor page: every line the squad said in party chat or on the linkshell, marked
// AI (the chat helper's model wrote it) or built-in, and what you said to them (/api/party, from the server's
// log/squad_chat_feed.log). Plain DOM.
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => Number(n || 0).toLocaleString();

const KINDS = {
  ai: { label: 'AI', cls: 'pk-ai', title: 'Written by the squad chat AI (Ollama)' },
  line: { label: 'built-in', cls: 'pk-line', title: 'A built-in line of the server (no AI)' },
  call: { label: 'call', cls: 'pk-call', title: 'A built-in pull or skillchain call (no AI)' },
  you: { label: 'you', cls: 'pk-you', title: 'What you said to the squad' },
};
const FILTERS = [['', 'All'], ['ai', 'AI'], ['built', 'Built-in'], ['you', 'You']];
const LINKSHELL = 5;

const state = {
  filter: localStorage.getItem('xifo:wm:partyFilter:v1') || '',
  hidden: localStorage.getItem('xifo:wm:partyHidden:v1') === '1',
  data: null,
};

function store(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage blocked: keep it for this visit only */ }
}

export function keep(line, filter) {
  if (!filter) return true;
  if (filter === 'built') return line.kind === 'line' || line.kind === 'call';
  return line.kind === filter;
}

function drawAll() {
  $('#party-body').hidden = state.hidden;
  $('#party-toggle').textContent = state.hidden ? 'Show' : 'Hide';
  $('#party').classList.toggle('collapsed', state.hidden);
  $('#party-filter').innerHTML = FILTERS.map(([key, label]) =>
    `<button data-filter="${key}" class="${state.filter === key ? 'on' : ''}">${esc(label)}</button>`).join('');
  const d = state.data;
  if (!d) return;
  const c = d.counts;
  $('#party-counts').textContent = `last hour: ${fmt(c.ai)} AI, ${fmt(c.line + c.call)} built-in, ${fmt(c.you)} from you`;
  if (state.hidden) return;
  const lines = d.lines.filter((l) => keep(l, state.filter));
  const day = new Date().toDateString();
  $('#party-feed').innerHTML = lines.map((l) => {
    const k = KINDS[l.kind] || KINDS.line;
    const when = new Date(l.t * 1000);
    const time = when.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const date = when.toDateString() === day ? '' : `${when.toLocaleDateString([], { month: 'short', day: 'numeric' })} `;
    return `<li class="${l.kind === 'you' ? 'me' : ''}"><time>${esc(date + time)}</time>
      <span class="ptag ${k.cls}" title="${esc(k.title)}">${esc(k.label)}</span>${l.channel === LINKSHELL ? '<span class="ptag pk-ls" title="On the linkshell">LS</span>' : ''}
      <b>${esc(l.name)}</b> <span class="ptext">${esc(l.text)}</span></li>`;
  }).join('') || `<li class="empty">${d.exists ? 'Nothing matches' : 'No squad chat yet: the feed starts with the next server start (squad.lua writes it)'}</li>`;
}

export async function refreshParty() {
  if (state.hidden) { drawAll(); return; }
  try {
    const res = await fetch('/api/party');
    if (!res.ok) throw new Error();
    state.data = await res.json();
  } catch {
    return;
  }
  drawAll();
}

export function setupParty() {
  $('#party-filter').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-filter]');
    if (!b) return;
    state.filter = b.dataset.filter;
    store('xifo:wm:partyFilter:v1', state.filter);
    drawAll();
  });
  $('#party-toggle').addEventListener('click', () => {
    state.hidden = !state.hidden;
    store('xifo:wm:partyHidden:v1', state.hidden ? '1' : '0');
    refreshParty();
  });
  drawAll();
}
