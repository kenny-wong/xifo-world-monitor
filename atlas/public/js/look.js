// How the world map looks (user, 2026-12-24: the route's line was lost on the sand-coloured map, "make user feel more
// comfortable with looking at the whole world map"): the background's look (Original, Soft, Night), fading what is not
// on the way while a route is shown, and the hint that a right click suggests a route. The drawing is all in style.css
// (#map[data-look], #map.route-focus); this keeps the choices and puts the classes on.
export const LOOKS = ["original", "soft", "night"];
export const LOOK = "soft"; // until another is chosen
const KEY = "vanadiel-map:look:v1";

// What was kept, with anything missing or odd replaced by the usual: { look, fade, hint }.
export function lookSettings(saved) {
  const s = saved && typeof saved === "object" ? saved : {};
  return { look: LOOKS.includes(s.look) ? s.look : LOOK, fade: s.fade !== false, hint: s.hint !== false };
}

// The areas a suggested route goes through (travel.js planRoutes legs), with where it starts and ends.
export function wayZones(legs, from, to) {
  const ids = [from, to];
  for (const leg of legs || []) {
    ids.push(leg.from?.zone, leg.to?.zone, leg.point?.zone);
    for (const h of leg.hops || []) ids.push(h.from, h.to);
  }
  return new Set(ids.filter((id) => id != null));
}

function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}

// ctx: mapEl, elsOf(area id) -> its drawn shapes, marker and name. Returns { way(who, ids), fade, setFade }.
export function setupLook({ mapEl, elsOf }) {
  const $ = (id) => document.getElementById(id);
  const s = lookSettings(load());
  const ways = new Map(); // the areas on the way, by who shows a route: "area" (the info card's), "trip" (suggested)
  const save = () => {
    try {
      localStorage.setItem(KEY, JSON.stringify(s));
    } catch { /* storage blocked: this visit only */ }
  };
  function paint() {
    mapEl.dataset.look = s.look;
    $("minimap").dataset.look = s.look;
    for (const b of document.querySelectorAll("[data-look-set]")) b.setAttribute("aria-pressed", String(b.dataset.lookSet === s.look));
    $("routeFade").checked = s.fade;
    mapEl.classList.toggle("route-focus", s.fade && ways.size > 0);
    $("mapHint").hidden = !s.hint || ways.size > 0;
  }
  function setFade(on) {
    s.fade = on;
    save();
    paint();
  }
  for (const b of document.querySelectorAll("[data-look-set]")) {
    b.addEventListener("click", () => {
      s.look = b.dataset.lookSet;
      save();
      paint();
    });
  }
  $("routeFade").addEventListener("change", (ev) => setFade(ev.target.checked));
  $("mapHintClose").addEventListener("click", () => {
    s.hint = false;
    save();
    paint();
  });
  paint();
  return {
    get fade() { return s.fade; },
    setFade,
    // who shows a route through these areas (null: none now)
    way(who, ids) {
      if (ids) ways.set(who, new Set(ids));
      else ways.delete(who);
      for (const el of mapEl.querySelectorAll(".on-way")) el.classList.remove("on-way");
      for (const set of ways.values()) for (const id of set) for (const el of elsOf(id)) el.classList.add("on-way");
      paint();
    },
  };
}
