// What the Teleports page has of its own (teleports.js is shared: core_files.json): the kinds of point and their names.

export const KINDS = { all: 'All', home: 'Home Points', guide: 'Survival Guides', outpost: 'Outposts', crag: 'Crags', runic: 'Runic Portals', maw: 'Maws', waypoint: 'Waypoints' };

// a point's name in its hover text, and as short as it can be beside its area: "Home Point #2" -> "HP #2"
export const fullName = (p) => (p.kind === 'runic' ? `Runic Portal: ${p.name}` : p.name);
export const shortName = (p) => ({ home: p.name.replace(/^Home Point/, 'HP'), guide: 'Guide', runic: `Portal: ${p.name}`, maw: 'Maw' }[p.kind] || p.name);

// what to say before the numbers
export const sumNote = (data) => (data.lands.length ? '' : 'No teleports found in the game server\'s scripts: is its folder right?');
