// The parts of the World map page only this monitor has, plugged into the shared ones (site.js: the DOM-free half).
export { setupHunt as libraryPart } from "./hunt-ui.js"; // library.js: where to hunt, how monsters check for you
export { LIVE_SHOW, liveOptions, setupNms as livePart } from "./live-nms.js"; // live-ui.js: NMs up, timers, camps
