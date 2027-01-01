// (2.119.0) The features a popup introduces after an update (whats-new.js): once, and only to someone who comes from a
// version older than the feature. Oldest first. To introduce a new one, add it at the end with the version that brings it:
//   id       never change it: it is what "already introduced" is kept under
//   since    the version it came with
//   name     two or three words, for the list of steps
//   title, lead, how (the steps), note (optional; may hold <b>)
//   example  a page under /atlas/ that shows it moving, with made-up data (js/example.js plays its steps)
//   go       the button that opens it: a tab of the page, or press: what to click
//   ask      optional: an address whose answer d goes to skip(d) (true: nothing to introduce here) and to texts that
//            are functions of d
// whats-new.html shows them all as someone from three older versions gets them.
export const FEATURES = [
  {
    id: 'live-players', since: '2.92.0', name: 'Live Players',
    title: 'Live Players: see who else is playing',
    lead: "Other people who play XI: Forever Offline show up on a map, with their job, level, area and what they are doing. Everyone stays in their own world: you can see each other, but you can't meet or trade.",
    howTitle: (d) => (d?.share ? 'Where to find it' : 'How to turn it on'),
    how: (d) => (d?.share ? ['Open the <b>Live Players</b> tab, the first one at the top. You are sharing already.']
      : ['Open the <b>Live Players</b> tab, the first one at the top.', 'Choose <b>On, show me</b>.', 'Log in to the game. Your character and everyone else who shares appear on the map.']),
    note: (d) => `${d?.share ? '' : '<b>It is off until you turn it on.</b> '}Only people who share can see each other. They see your name (or Anonymous), job, level, area, rough position and what you are doing. After you log out, your last place stays on their map in grey for up to a day. You can turn it off at any time, here or in the top bar: then you are taken off at once.`,
    example: '/atlas/players.html?example',
    go: { label: 'Open Live Players', tab: 'players' },
    ask: '/api/online', skip: (d) => !d.here || d.state === 'none' || Boolean(d.chosen), // (chosen: turned on or off before)
  },
  {
    id: 'route', since: '2.98.0', name: 'Suggest route',
    title: 'Suggest route: the quickest way there',
    lead: 'Pick any place on the World map and it finds the way from where you are. It knows the home points, survival guides, crags, outposts and spells your character has, and compares them with ships, airships and walking.',
    how: ['Open the <b>World map</b> tab.', '<b>Right-click</b> the place you want to go to.', 'Choose <b>Suggest route</b>. The quickest way is drawn on the map.', 'Click another way in the list to see that one.'],
    note: 'Want to start somewhere else? Right-click that place and choose <b>Start from here</b>.',
    example: '/atlas/example-route.html',
    go: { label: 'Open the World map', tab: 'map' },
  },
  {
    id: 'other-pcs', since: '2.118.0', name: 'Other devices',
    title: 'Other devices: open this page on your phone, tablet or another PC',
    lead: 'Keep the World monitor open on a phone, tablet, laptop or second PC while you play on this one. It is the same live page.',
    how: ['Click <b>Other devices</b> in the top bar.', 'Turn on <b>Let other devices on my network view it</b>.', 'On your phone, tablet or other PC, open the address it shows in the browser. It must be on the same home network (Wi-Fi).'],
    note: '<b>It is off until you turn it on.</b> Other devices can look, but not change anything. There is no password: anyone on your network can open it, so turn it off on a public network.',
    example: '/atlas/example-pcs.html',
    go: { label: 'Show me the button', press: '.lan-btn' },
  },
  {
    id: 'watch-bots', since: '2.135.0', name: 'Watch the bots',
    title: 'Watch the bots: a camera on the living world',
    lead: 'The Bots tab now opens on a camera that goes to the liveliest place by itself: a hard fight, a level up, a catch. Around it you see every party and what it fights, a map of where the bots are, their stories, and what they fish and make.',
    how: ['Open the <b>Bots</b> tab while you are in the game.', 'Click a party, a region or a bot to look at it, or <b>Next scene</b>. <b>Stay here</b> keeps the camera there.', 'Click the star of a bot to add it to your favourites and follow its life.', 'On the <b>NMs</b> tab, <b>Your team</b> lists the bots of your parties and the NMs you beat together.'],
    note: 'The list with filters is still there: click <b>List</b> at the top right. The monster of each fight shows after the game server has restarted once.',
    example: '/atlas/example-bots.html',
    go: { label: 'Open the Bots tab', tab: 'world' },
  },
];
