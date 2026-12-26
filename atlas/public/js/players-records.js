// The Live Players tab's graph, best time to play and records (monitor 2.120.0): drawn from the monitor's /api/online
// "trend", "ever" and "records". The sums are in trend.js. ctx: { tr, date(t), clock(t), hourName(h), esc, iconHtml(job),
// nameOf(row), areaOf({zone}), you, online (the ids playing now, yours among them), range, setRange(r) }.
import { DOING } from "./online.js";
import { RANGES, busyHours, linePath, pick, spanOf, trendShape, xAt } from "./trend.js";

const W = 300, H = 100; // the pictures are stretched to the card; the lines keep their width (players.css)

export function drawTrend(el, trend, ever, ctx) {
  const range = RANGES.includes(ctx.range) ? ctx.range : "7d", line = pick(trend, range);
  el.hidden = !line || trend.n.length < 2;
  if (el.hidden) return;
  const shape = trendShape(line), { points } = shape, byDay = line.step > 3600;
  const series = [
    { key: "ever", values: points.map((p) => p.ever), top: shape.split ? shape.everTop : shape.top },
    { key: "on", values: points.map((p) => p.n), top: shape.top }, // (last: drawn over the grey one)
  ];
  // one point so far (the first day of the month view): a dot, as a line needs two
  const path = (s) => (points.length < 2 ? "" : `<path class="line ${s.key}" d="${linePath(s.values, s.top, W, H)}"/>`);
  const strip = (list, small) => `<div class="strip${small ? " small" : ""}"><span class="ymax">${list[0].top}</span>
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="grid" d="M0 0H${W}M0 ${H / 2}H${W}"/><path class="axis" d="M0 ${H}H${W}"/>${list.map(path).join("")}</svg>
    ${list.map((s) => `<i class="pt ${s.key}" hidden></i>`).join("")}</div>`;
  const when = (t) => (byDay ? ctx.date(t) : `${ctx.date(t)} ${ctx.clock(t)}`);
  const held = el.contains(document.activeElement) ? document.activeElement.dataset.range : null;
  el.innerHTML = `<div class="seg small ranges" role="group">${RANGES.map((r) => `<button type="button" data-range="${r}" aria-pressed="${r === range}">${ctx.esc(ctx.tr(`trend${r}`))}</button>`).join("")}</div>
    <figcaption><span><i class="key on"></i>${ctx.esc(ctx.tr(byDay ? "trendEachDay" : "trendOn"))}</span>${ever != null ? `<span><i class="key ever"></i>${ctx.esc(ctx.tr("trendEver"))} <b>${ever}</b></span>` : ""}</figcaption>
    <div class="plot" tabindex="0" role="img" aria-label="${ctx.esc(ctx.tr("trendAria"))}">${shape.split ? strip([series[0]], true) + strip([series[1]]) : strip(series)}<i class="cross" hidden></i><p class="read" hidden></p></div>
    <p class="xaxis"><span>${ctx.esc(range === "24h" ? when(points[0].t) : ctx.date(points[0].t))}</span><span>${ctx.esc(ctx.tr("trendNow"))}</span></p>`;
  for (const b of el.querySelectorAll("[data-range]")) b.addEventListener("click", () => ctx.setRange(b.dataset.range));
  if (held) el.querySelector(`[data-range="${held}"]`)?.focus({ preventScroll: true });
  const plot = el.querySelector(".plot"), cross = el.querySelector(".cross"), read = el.querySelector(".read");
  let at = points.length - 1;
  function show(i) {
    at = Math.max(0, Math.min(points.length - 1, i));
    const p = points[at], x = xAt(at, points.length, 100);
    cross.hidden = read.hidden = false;
    cross.style.left = `${x}%`;
    for (const s of series) {
      const pt = plot.querySelector(`.pt.${s.key}`), v = s.values[at];
      pt.hidden = v == null;
      pt.style.left = `${x}%`;
      pt.style.top = `${100 - ((v || 0) / s.top) * 100}%`;
    }
    read.textContent = `${when(p.t)} · ${ctx.tr("trendAt", { n: p.n })}${p.ever != null ? ` · ${ctx.tr("trendEverAt", { n: p.ever })}` : ""}`;
  }
  function hide() {
    cross.hidden = read.hidden = true;
    for (const pt of plot.querySelectorAll(".pt")) pt.hidden = true;
  }
  plot.addEventListener("pointermove", (ev) => {
    const box = plot.getBoundingClientRect();
    show(Math.round(((ev.clientX - box.left) / box.width) * (points.length - 1)));
  });
  plot.addEventListener("pointerleave", hide);
  plot.addEventListener("blur", hide);
  plot.addEventListener("focus", () => show(at));
  plot.addEventListener("keydown", (ev) => {
    const step = { ArrowLeft: -1, ArrowRight: 1, Home: -points.length, End: points.length }[ev.key];
    if (!step) return;
    ev.preventDefault();
    show(at + step);
  });
}

// When to play: a column for each hour of the day on this PC's clock, the busiest and this hour marked.
export function drawBest(el, trend, ctx, nowHour = new Date().getHours()) {
  const b = busyHours(trend);
  el.hidden = !b || !b.avg[b.best];
  if (el.hidden) return;
  const most = b.avg[b.best], said = (h) => `${ctx.hourName(h)}: ${ctx.tr("bestAt", { n: +b.avg[h].toFixed(1) })}`;
  el.innerHTML = `<h3 title="${ctx.esc(ctx.tr("tip_best", { d: b.days }))}">${ctx.esc(ctx.tr("bestH"))}</h3>
    <p class="bestline">${ctx.esc(ctx.tr("bestLine", { h: ctx.hourName(b.best) }))}</p>
    <div class="hours">${b.avg.map((v, h) => `<span class="${h === b.best ? "best" : ""}${h === nowHour ? " here" : ""}" title="${ctx.esc(said(h))}"><i data-h="${Math.round((v / most) * 100)}"></i></span>`).join("")}</div>
    <p class="xaxis">${[0, 6, 12, 18].map((h) => `<span>${ctx.esc(ctx.hourName(h))}</span>`).join("")}<span></span></p>
    <p class="note">${ctx.esc(ctx.tr("bestNote"))}</p>`;
  for (const i of el.querySelectorAll("[data-h]")) i.style.height = `${i.dataset.h}%`;
}

export function drawRecords(el, body, r, ctx) {
  el.hidden = !r;
  if (!r) return;
  const span = (s) => ctx.tr(...spanOf(s));
  // who is playing now has a mark beside the name, and a click finds them on the map
  const row = (p, i) => {
    const mine = p.id === ctx.you, on = ctx.online.has(p.id);
    const inner = `<span class="rank">${i + 1}</span>${ctx.iconHtml(p.job)}<span class="who"><span class="nm">${ctx.esc(ctx.nameOf(p))}</span> <small>${p.job}${p.lvl}</small>${mine ? ` <span class="you">${ctx.esc(ctx.tr("plYou"))}</span>` : on ? ` <span class="live">${ctx.esc(ctx.tr("recOnline"))}</span>` : ""}</span><b>${ctx.esc(span(p.s))}</b>`;
    return `<li${mine ? ' class="mine"' : ""}>${on ? `<button type="button" data-find="${ctx.esc(p.id)}" title="${ctx.esc(ctx.tr("tip_recFind"))}">${inner}</button>` : `<div>${inner}</div>`}</li>`;
  };
  const ranks = (rows) => `<ol class="ranks">${rows.map(row).join("")}</ol>`;
  const bars = (rows, label) => `<div class="favs">${rows.map(([key, s]) => `<div><span class="what">${label(key)}</span><b>${ctx.esc(span(s))}</b><span class="bar"><i data-w="${Math.round((s / Math.max(1, rows[0][1])) * 100)}"></i></span></div>`).join("")}</div>`;
  // what people do: the parts of one whole, in the colours of the dots on the map, in the legend's order
  const shares = (rows) => {
    const by = new Map(rows), all = rows.reduce((n, x) => n + x[1], 0) || 1, there = DOING.filter((k) => by.get(k) > 0);
    const pct = (k) => `${Math.round((by.get(k) / all) * 100) || "<1"}%`;
    return `<div class="share">${there.map((k) => `<i data-do="${k}" data-f="${by.get(k)}" title="${ctx.esc(`${ctx.tr(`act_${k}`)} ${pct(k)}`)}"></i>`).join("")}</div>
      <ul class="sharekey">${there.map((k) => `<li><i class="dot" data-do="${k}"></i><span>${ctx.esc(ctx.tr(`act_${k}`))}</span><b>${ctx.esc(pct(k))}</b></li>`).join("")}</ul>`;
  };
  const part = (key, html, tip) => `<h3${tip ? ` title="${ctx.esc(ctx.tr(tip))}"` : ""}>${ctx.esc(ctx.tr(key))}</h3>${html}`;
  const any = r.total.length || r.areas.length || r.doing?.length;
  const held = body.contains(document.activeElement) ? document.activeElement.dataset.find : null;
  body.innerHTML = `<p class="note">${ctx.esc(ctx.tr("recSince", { d: ctx.date(r.since) }))}</p>${any ? [
    r.played ? `<p class="total"><b>${Math.floor(r.played / 3600).toLocaleString("en-GB")}</b> <span>${ctx.esc(ctx.tr("recPlayed"))}</span></p>` : "",
    r.total.length ? part("recTotal", ranks(r.total), "tip_recTotal") : "",
    r.stay.length ? part("recStay", ranks(r.stay), "tip_recStay") : "",
    r.doing?.length ? part("recDoing", shares(r.doing), "tip_recDoing") : "",
    r.areas.length ? part("recAreas", bars(r.areas, (z) => ctx.esc(ctx.areaOf({ zone: z }))), "tip_recAreas") : "",
    r.jobs.length ? part("recJobs", bars(r.jobs, (j) => `${ctx.iconHtml(j)}${ctx.esc(j)}`), "tip_recAreas") : "",
  ].join("") : `<p class="note">${ctx.esc(ctx.tr("recNone"))}</p>`}`;
  for (const i of body.querySelectorAll("[data-w]")) i.style.width = `${i.dataset.w}%`;
  for (const i of body.querySelectorAll("[data-f]")) i.style.flexGrow = i.dataset.f;
  if (held) body.querySelector(`[data-find="${held}"]`)?.focus({ preventScroll: true });
}
