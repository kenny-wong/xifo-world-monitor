// What is known of the NMs now (parts.js livePart): which are up (moving where they stand, with their HP; the others can
// be hidden), their timers, the ones killed and by whom, and where to camp for your level. The words' rules and the sums
// are in nm-state.js; live-ui.js holds the cards' history and calls this every few seconds.
import { WORDS } from "./i18n.js";
import { nmKey, recentKill, shortTime, worldSpot } from "./live.js";
import { campsFrom, nmChip } from "./nm-state.js";

const $ = (id) => document.getElementById(id);

// the switches of its own in the Live box (liveShow_<key>), and its own saved choices
export const LIVE_SHOW = ["nms", "camps"];
export const liveOptions = (saved) => ({
  myLevel: saved.myLevel !== false,
  hideDown: saved.hideDown === true, // (1.27.0) only the NMs that are up keep their cards on the world map
});

export function setupNms(ctx) {
  const { viewer, byId, state, tr, esc, nameOf, api, live, opts, save, lib, killText } = ctx;
  let rows = new Map(); // nmKey -> the live row of an NM
  let at = 0; // when they were asked for
  // an NM's state in words (its card's tooltip and the pinned card)
  function stateWords(row, now) {
    const chip = nmChip(row, at, now);
    if (!chip) return "";
    if (chip.key === "nmUp") return row.hpp != null ? tr("nmUpHp", { hp: row.hpp }) : tr("nmUp");
    return tr(chip.key, { t: chip.left != null ? shortTime(chip.left, WORDS) : "" });
  }
  function killOf(key, row, now) {
    return row?.s === "up" ? null : recentKill(live.kills[key], live.lastEv[key], now);
  }
  const chipText = (chip, row) => {
    if (!chip) return "";
    // (1.31.0, the user chose option G) an NM that is up gets no chip: sonar rings at its spot and a live dot in its name
    if (chip.cls === "up") return "";
    if (chip.left != null && chip.left > 0) return shortTime(chip.left, WORDS);
    return tr(chip.key === "nmDue" ? "chipDue" : chip.key === "nmReady" ? "chipReady" : chip.key === "nmWaiting" || chip.key === "nmHours" ? "chipWait" : "chipDown");
  };
  function applyNms() {
    const L = lib();
    if (!L?.ok || !L.kpList) return;
    const now = Date.now() / 1000;
    for (const { p, el } of L.kpList()) {
      if (!L.isBig(p)) continue;
      const key = nmKey(p.zone, p.name), row = rows.get(key);
      const chip = nmChip(row, at, now);
      const killed = opts.show.kills ? killOf(key, row, now) : null;
      const up = !!chip && chip.cls === "up";
      el.classList.toggle("live-hide", opts.hideDown && !up);
      el.classList.toggle("live-up", up);
      el.classList.toggle("live-soon", chip?.cls === "soon");
      el.classList.toggle("live-killed", !!killed && !up);
      el.classList.toggle("live-quiet", !!chip && !["up", "soon", "ready"].includes(chip.cls)); // nothing to do there now
      let tag = el.querySelector(":scope > .kp-live");
      const text = chip && chip.cls !== "down" ? chipText(chip, row) : killed ? tr("chipKilled") : "";
      if (!text) tag?.remove();
      else {
        if (!tag) {
          tag = document.createElement("span");
          tag.className = "kp-live";
          el.append(tag);
        }
        tag.dataset.cls = killed && !up ? "killed" : chip.cls;
        tag.textContent = text;
      }
      const sonar = el.querySelector(":scope > .kp-sonar");
      if (up && !sonar) {
        const s = document.createElement("span");
        s.className = "kp-sonar";
        el.prepend(s);
      } else if (!up) sonar?.remove();
      // an NM up in an area fitted to the game stands where it is now
      const s = up && p.exact && row.x != null ? worldSpot(byId.get(p.zone), row.x, row.z, null) : null;
      if (s?.exact) {
        if (el.dataset.l0 == null) {
          el.dataset.l0 = el.style.left;
          el.dataset.t0 = el.style.top;
        }
        el.style.left = `${s.at[0]}px`;
        el.style.top = `${s.at[1]}px`;
      } else if (el.dataset.l0 != null) {
        el.style.left = el.dataset.l0;
        el.style.top = el.dataset.t0;
        delete el.dataset.l0;
        delete el.dataset.t0;
      }
    }
    L.edgeSoon?.();
  }
  // the other NMs that are up (not one of the big ones on the map): a red mark where each stands
  const nmLayer = document.createElement("div");
  nmLayer.className = "live-layer live-nms";
  viewer.markers.append(nmLayer);
  function drawOtherNms() {
    const L = lib();
    const big = new Set(L?.ok && L.kpList ? L.kpList().filter((k) => L.isBig(k.p)).map((k) => nmKey(k.p.zone, k.p.name)) : []);
    let html = "";
    if (opts.show.nms) {
      for (const r of live.data?.nms || []) {
        if (r.s !== "up" || r.x == null || big.has(nmKey(r.zone, r.name))) continue;
        const z = byId.get(r.zone);
        if (!z || !state.exps.has(z.exp)) continue;
        const s = worldSpot(z, r.x, r.z, ctx.extOf(r.zone));
        if (!s) continue;
        html += `<span class="live-nm${s.exact ? "" : " rough"}${s.marker ? " at-dot" : ""}" data-left="${s.at[0]}" data-top="${s.at[1]}" title="${esc(`${r.name} · ${nameOf(z)}${r.hpp != null ? ` · ${r.hpp}%` : ""}`)}"><i></i><b>${esc(r.name)}</b></span>`;
      }
    }
    nmLayer.innerHTML = html;
    for (const el of nmLayer.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  }
  // where the NMs that are up stand on an area's map
  function areaHtml(zone, map) {
    let html = "";
    for (const r of live.data?.nms || []) {
      if (r.s !== "up" || r.zone !== zone || r.map !== map || !r.c) continue;
      html += `<g class="ln-up" transform="translate(${r.c[0]} ${r.c[1]})"><circle class="ln-ring" r="1.6"/><path class="ln-dot" d="M0 -1.15L1.15 0 0 1.15-1.15 0Z"/><title>${esc(r.name)}${r.hpp != null ? ` · ${r.hpp}%` : ""}</title></g>`;
    }
    return html;
  }
  // (1.28.0) the countdown beside the NM's picture on its card, while a timer runs
  function nmTimer(row, now) {
    let t = $("nmTimer");
    if (!t) {
      const pic = document.querySelector("#nmCard .nm-pic-box");
      if (!pic) return;
      t = document.createElement("span");
      t.id = "nmTimer";
      t.className = "nm-timer";
      pic.append(t);
    }
    const chip = nmChip(row, at, now);
    const counting = !!chip && chip.left != null && chip.left > 0;
    t.hidden = !counting;
    if (!counting) return;
    t.textContent = shortTime(chip.left, WORDS);
    t.dataset.cls = chip.cls;
    t.title = tr(chip.key, { t: shortTime(chip.left, WORDS) });
  }
  setInterval(() => {
    applyNms();
    if (live.nm && !$("nmCard").hidden) {
      const row = rows.get(nmKey(live.nm.p.zone, live.nm.p.name)), now = Date.now() / 1000;
      const st = $("nmLive")?.querySelector(".nm-live-st");
      if (st) st.textContent = stateWords(row, now) || tr("nmUnknown");
      nmTimer(row, now);
    }
  }, 1000);

  // ======== where to camp for your level (the hunting ranks at your level, how far each is, the way there) ========
  const campLayer = document.createElement("div");
  campLayer.className = "live-layer live-camps";
  viewer.markers.append(campLayer);
  let camps = [];
  function useMyLevel() {
    const L = lib();
    if (!opts.myLevel || !live.me?.lvl || !L?.ok || !L.setHuntLevel) return;
    L.setHuntLevel(live.me.lvl);
  }
  function renderCamps() {
    const L = lib();
    const box = $("liveCamps");
    if (!L?.ok || !L.huntTop) {
      box.innerHTML = "";
      campLayer.innerHTML = "";
      return;
    }
    const here = live.me?.zone;
    camps = campsFrom(L.huntTop(), here, ctx.route, 5);
    const lvl = state.hunt ? (state.hunt.lo === state.hunt.hi ? `${state.hunt.lo}` : `${state.hunt.lo}-${state.hunt.hi}`) : "";
    $("liveCampLv").textContent = tr("campFor", { lv: lvl });
    box.innerHTML = camps.map((c) => {
      const z = byId.get(c.zone);
      if (!z) return "";
      const away = c.zone === here ? tr("campHere") : c.hops === 1 ? tr("campAway1") : c.hops != null ? tr("campAway", { n: c.hops }) : tr("campNoWay");
      const prey = (c.prey || []).slice(0, 2).map((m) => m.name).join(", ");
      const canRoute = here != null && c.zone !== here && c.hops != null;
      return `<li><span class="camp-n">${c.n}</span><div><button type="button" class="link-btn" data-camp-go="${c.zone}">${esc(nameOf(z))}</button>
        <small>${esc([away, prey].filter(Boolean).join(" · "))}</small></div>
        ${canRoute ? `<button type="button" class="pt-f camp-route" data-camp-route="${c.zone}">${esc(tr("campRoute"))}</button>` : ""}</li>`;
    }).join("") || `<li class="empty">${esc(tr("huntNone"))}</li>`;
    let html = "";
    if (opts.show.camps) {
      for (const c of camps) {
        const z = byId.get(c.zone);
        if (!z?.at) continue;
        html += `<span class="live-camp" data-left="${z.at[0]}" data-top="${z.at[1]}" title="${esc(`${c.n}. ${nameOf(z)}`)}">${c.n}</span>`;
      }
    }
    campLayer.innerHTML = html;
    for (const el of campLayer.children) {
      el.style.left = `${el.dataset.left}px`;
      el.style.top = `${el.dataset.top}px`;
    }
  }
  api.campsChanged = () => renderCamps();
  $("liveCamps").addEventListener("click", (ev) => {
    const go = ev.target.closest("[data-camp-go]");
    if (go) {
      live.autoArea = false;
      ctx.select(Number(go.dataset.campGo));
      return;
    }
    const to = ev.target.closest("[data-camp-route]");
    if (to && live.me) {
      live.autoArea = false;
      ctx.select(live.me.zone, { fly: false });
      ctx.setRoute(live.me.zone, Number(to.dataset.campRoute));
    }
  });
  $("liveMyLevel").checked = opts.myLevel;
  $("liveMyLevel").addEventListener("change", (ev) => {
    opts.myLevel = ev.target.checked;
    save();
    useMyLevel();
    renderCamps();
  });
  $("liveHideDown").checked = opts.hideDown;
  $("liveHideDown").addEventListener("change", (ev) => {
    opts.hideDown = ev.target.checked;
    save();
    applyNms();
    lib()?.declutterSoon?.();
  });

  const now = () => Date.now() / 1000;
  const keyOf = (p) => nmKey(p.zone, p.name);
  return {
    apply: applyNms,
    areaHtml,
    tipLines(p) {
      const key = keyOf(p), row = rows.get(key);
      return [stateWords(row, now()), killText(killOf(key, row, now()) || live.kills[key])];
    },
    // the pinned card: its state now, how it comes up and its last kill; pop: the line of what it takes to pop it
    stateHtml(p, h, pop) {
      const key = keyOf(p), row = rows.get(key);
      const chip = nmChip(row, at, now());
      const kill = killText(killOf(key, row, now()) || live.kills[key]);
      // (1.28.0) how it comes up with this server's rules, beside its state while it is not up
      const how = h?.how && chip?.cls !== "up" ? `<small class="nm-live-how">${esc(tr("nmHow", { x: h.how }))}</small>` : "";
      return `<p class="nm-live-state" data-cls="${esc(chip?.cls || "none")}"><span class="nm-live-row"><span class="nm-live-st">${esc(stateWords(row, now()) || tr("nmUnknown"))}</span>${how}</span>${pop}${kill ? `<small>${esc(kill)}</small>` : ""}</p>`;
    },
    cardFilled: (p) => nmTimer(rows.get(keyOf(p)), now()),
    stopped: (d) => (d.server_up === false ? tr("liveStopped") : ""),
    recordText(d) {
      const f = d.features?.player_trail;
      if (f && !f.on) return tr("liveNoTrail");
      return d.addon?.pending ? tr("livePending") : "";
    },
    take(d) {
      at = now();
      rows = new Map((d.nms || []).map((r) => [nmKey(r.zone, r.name), r]));
    },
    drawn(before) {
      drawOtherNms();
      applyNms();
      if (live.me?.lvl !== before?.lvl || live.me?.zone !== before?.zone || !camps.length) {
        useMyLevel();
        renderCamps();
      }
    },
    shown() {
      drawOtherNms();
      applyNms();
      renderCamps();
    },
  };
}
