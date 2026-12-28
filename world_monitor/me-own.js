// What the My stats tab has of its own (me.js is shared: core_files.json): its first tiles, its words, and where the
// Character, Maps and Teleports pages get their data.
import { drawCharacter } from './character.js';
import { drawMaps, refreshMaps } from './magic-maps.js';
import { drawMagic, refreshMagic } from './magic.js';
import { drawTeleports } from './teleports.js';
import { $, esc, fmt, hours, tile, when } from './me-format.js';

export const KILL_LEVELS = true;        // the kill log knows each monster's level: a column in both its tables
export const NO_CHARACTER = 'No character of yours in the game database yet.';
export const NO_SKILLS = 'Restart the monitor to see your skills: it is older than this page';
export const MAGIC_UNKNOWN = {};       // the database always says what you have
export const HERE = ' on this server';  // after "No missions" and "No quests"
export const MORE_PAGES = [];          // pages only one program has: none here
export function setupPages() {}

// ------------------------------------------------------------------ the head
export function chips(c) {
  const cap = c.genkai ? `<span class="me-chip" title="The level cap your limit breaks allow">Cap ${c.genkai}</span>` : '';
  const rank = c.rank ? `<span class="me-chip" title="Your nation's mission rank">${esc(c.nation)} rank ${c.rank}</span>` : `<span class="me-chip">${esc(c.nation)}</span>`;
  return cap + rank;
}
export const headNote = (d) => (d.char.created ? ` &middot; started ${when(d.char.created, false)}` : '');

// ------------------------------------------------------------------ the overview (the game keeps counts of its own: history)
export function tiles(d) {
  const h = d.char.history || {};
  const k = d.kills;
  return [
    tile('Monsters defeated', fmt(h.enemies_defeated ?? (k ? k.total : 0)),
      k ? `${fmt(k.total)} in the kill log, ${fmt(k.kinds)} kinds` : 'the game\'s own count',
      "The game's own count of the monsters you defeated with your claim; the kill log also counts your party's"),
    tile('NMs beaten', fmt(d.nms.length), `${fmt(d.nms.reduce((n, r) => n + r.count, 0))} kills`),
    tile('Knockouts', fmt(h.times_knocked_out ?? d.deaths.length), `${fmt(d.deaths.length)} in the travel log`),
    tile('Online', hours(d.time.online), `${fmt(h.battles_fought || 0)} battles`, 'Total time logged in (the game keeps it)'),
  ];
}
export function areasNote(d) {
  const walked = d.char.history?.distance_travelled;
  return walked ? `${fmt(walked)} yalms walked` : '';
}
export const noKills = (d) => (d.kill_log.on
  ? 'The kill log is installed; restart the game server once so the map server loads it. Each monster your party defeats is listed from then on.'
  : 'The kill log comes with the World monitor\'s server add-on (kill_log.lua): it is installed when the monitor starts; restart the game server once to load it.');
export function deathsCount(d) {
  const n = d.char.history?.times_knocked_out;
  return n != null ? `${fmt(n)} in all` : '';
}
export function drawMissionsHint(d) {
  $('#me-missions-hint').textContent = d.expansions_off?.length
    ? `the three nations and the expansions on your server; off: ${d.expansions_off.join(', ')}` : 'the three nations and every expansion';
}

// ------------------------------------------------------------------ the other pages
// the Character and Teleports pages, asked for on their own like the maps: the overview does not wait for them
let character = null;   // the last answer
let characterAsk = 0;   // the newest request: an older answer (another character's) never draws over a newer one
function drawMine(char) {
  if (!character || character.char !== char.id) return;
  drawCharacter(character, char.job, char.sub);
  drawTeleports(character, char.zone);
}
async function refreshCharacter(char) {
  const { id } = char;
  const n = ++characterAsk;
  const say = (text) => { for (const sel of ['#ch-note', '#tp-note']) { $(sel).textContent = text; $(sel).hidden = !text; } };
  try {
    const res = await fetch(`/api/me/character?char=${id}`, { signal: AbortSignal.timeout(30000) });
    const body = await res.json();
    if (n !== characterAsk) return;
    if (res.status === 404) throw new Error('restart the monitor, it is older than this page');
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);
    character = body;
    say('');
    drawMine(char);
  } catch (e) {
    if (n === characterAsk && character?.char !== id) say(`Could not read your character: ${e.message || e}`);
  }
}

// draws them again from the last answers, and asks for newer ones
export function drawPages(d) {
  drawMaps();
  drawMagic();
  drawMine(d.char);
}
export function askPages(d) {
  refreshMaps(d.char.id, d.char.zone);
  refreshMagic(d.char);
  refreshCharacter(d.char);
}
