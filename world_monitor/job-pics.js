// A job's picture for the Bots tab: the icons of the player's own XIUI add-on when this PC has it (the set picked on the
// Live Players tab), else the plain symbols of the World map.
const SETTINGS = 'xifo:wm:players:v1'; // (the Live Players page's own settings: atlas/public/js/players.js)
const JOBS = ['WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH'];
const EMPTY = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
let set = null;
const symbols = {};

export const jobPic = (job) => (!JOBS.includes(job) ? EMPTY : set ? `/api/online/job?set=${set}&job=${job}` : symbols[job] || EMPTY);

export async function loadJobPics() {
  try {
    const { icons = [] } = await (await fetch('/api/online')).json();
    let asked = null;
    try { asked = JSON.parse(localStorage.getItem(SETTINGS))?.icons; } catch { /* storage blocked: the first set */ }
    set = icons.includes(asked) ? asked : asked === 'simple' ? null : icons[0] || null;
  } catch { /* the plain symbols */ }
  if (set) return;
  try {
    const sheet = await (await fetch('/atlas/img/jobs.svg')).text();
    for (const job of JOBS) {
      const inner = new RegExp(`<symbol id="j-${job}"[^>]*>(.*?)</symbol>`, 's').exec(sheet)?.[1];
      if (inner) symbols[job] = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -12 24 24" width="64" height="64" color="#aab2c2">${inner}</svg>`)}`;
    }
  } catch { /* no pictures: the names still show */ }
}
