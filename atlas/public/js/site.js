// What this World map page has of its own where the shared modules ask for it (../../../core_files.json lists the shared
// ones). Its own words are in words.js, its own parts of the page in parts.js. Free of the DOM.
import { HUNT_COLORS } from "./hunt.js";

// The language choice, shared with the World monitor's pages (the same key as its lang.js).
export const LANG_KEY = "xifo:wm:lang:v1";
// the page strings that are game terms: the game's own check messages
export const TERM_KEYS = new Set(["con_tw", "con_ep", "con_dc", "con_em", "con_t", "con_vt", "con_it"]);

// Groupings of the areas only this page has (groups.js). "hunt" colours by how good an area is to hunt in: the monster
// library sets zone.hunt to "hb0" ... "hb4" (hunt-ui.js).
export const EXTRA_GROUPS = {
  hunt: {
    keys: ["hb4", "hb3", "hb2", "hb1", "hb0"],
    keyOf: (zone) => zone.hunt || "hb0",
    colorOf: (key) => HUNT_COLORS[Number(String(key).slice(2)) || 0],
  },
};

// The word that says where monster levels and drop chances come from, shown in their hover boxes (null: not shown).
export const SOURCE_NOTE = null;

// Whether an area's map shows the shops and townspeople of every expansion, or only of those switched on ("World as of").
export const ALL_PEOPLE = false;

// ---- suggested routes (travel-ui.js); info: what the live layer last gave it, { me, away, marks, can } ----
// The teleports you have unlocked, with their places (world_monitor_travel.py), and what the panel notes about them.
export const travelPoints = (info) => info?.can?.points || [];
export const travelNotes = (info, tr) => (info?.can ? [] : [tr("tripNoData")]);
// One character's part of the live answer's "travel".
export const travelOf = (all, name) => all?.[name] || null;
