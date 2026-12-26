// The Live Players tab's graph and records (monitor 2.120.0): drawn from the monitor's /api/online "trend", "ever" and
// "records". The sums are in trend.js. ctx: { tr, date(t), esc, iconHtml(job), nameOf(row), areaOf({zone}), you }.
import { linePath, spanOf, trendShape, xAt } from "./trend.js";

const W = 300, H = 100; // the pictures are stretched to the card; the lines keep their width (players.css)

export function drawTrend(el, trend, ever, ctx) {
  const shape = trendShape(trend), { hours } = shape;
  el.hidden = hours.length < 2;
  if (el.hidden) return;
  const series = [
    { key: "ever", values: hours.map((h) => h.ever), top: shape.split ? shape.everTop : shape.top },
    { key: "on", values: hours.map((h) => h.n), top: shape.top }, // (last: drawn over the grey one)
  ];
  const strip = (list, small) => `<div class="strip${small ? " small" : ""}"><span class="ymax">${list[0].top}</span>
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="grid" d="M0 0H${W}M0 ${H / 2}H${W}"/><path class="axis" d="M0 ${H}H${W}"/>${list.map((s) => `<path class="line ${s.key}" d="${linePath(s.values, s.top, W, H)}"/>`).join("")}</svg>
    ${list.map((s) => `<i class="pt ${s.key}" hidden></i>`).join("")}</div>`;
  el.innerHTML = `<figcaption><span><i class="key on"></i>${ctx.esc(ctx.tr("trendOn"))}</span>${ever != null ? `<span><i class="key ever"></i>${ctx.esc(ctx.tr("trendEver"))} <b>${ever}</b></span>` : ""}</figcaption>
    <div class="plot" tabindex="0" role="img" aria-label="${ctx.esc(ctx.tr("trendAria"))}">${shape.split ? strip([series[0]], true) + strip([series[1]]) : strip(series)}<i class="cross" hidden></i><p class="read" hidden></p></div>
    <p class="xaxis"><span>${ctx.esc(ctx.date(hours[0].t))}</span><span>${ctx.esc(ctx.tr("trendNow"))}</span></p>`;
  const plot = el.querySelector(".plot"), cross = el.querySelector(".cross"), read = el.querySelector(".read");
  let at = hours.length - 1;
  function show(i) {
    at = Math.max(0, Math.min(hours.length - 1, i));
    const h = hours[at], x = xAt(at, hours.length, 100);
    cross.hidden = read.hidden = false;
    cross.style.left = `${x}%`;
    for (const s of series) {
      const pt = plot.querySelector(`.pt.${s.key}`), v = s.values[at];
      pt.hidden = v == null;
      pt.style.left = `${x}%`;
      pt.style.top = `${100 - ((v || 0) / s.top) * 100}%`;
    }
    const when = `${ctx.date(h.t)} ${new Date(h.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
    read.textContent = `${when} · ${ctx.tr("trendAt", { n: h.n })}${h.ever != null ? ` · ${ctx.tr("trendEverAt", { n: h.ever })}` : ""}`;
  }
  function hide() {
    cross.hidden = read.hidden = true;
    for (const pt of plot.querySelectorAll(".pt")) pt.hidden = true;
  }
  plot.addEventListener("pointermove", (ev) => {
    const box = plot.getBoundingClientRect();
    show(Math.round(((ev.clientX - box.left) / box.width) * (hours.length - 1)));
  });
  plot.addEventListener("pointerleave", hide);
  plot.addEventListener("blur", hide);
  plot.addEventListener("focus", () => show(at));
  plot.addEventListener("keydown", (ev) => {
    const step = { ArrowLeft: -1, ArrowRight: 1, Home: -hours.length, End: hours.length }[ev.key];
    if (!step) return;
    ev.preventDefault();
    show(at + step);
  });
}

export function drawRecords(el, body, r, ctx) {
  el.hidden = !r;
  if (!r) return;
  const span = (s) => ctx.tr(...spanOf(s));
  const ranks = (rows) => `<ol class="ranks">${rows.map((p, i) => `<li${p.id === ctx.you ? ' class="mine"' : ""}><span class="rank">${i + 1}</span>${ctx.iconHtml(p.job)}<span class="who">${ctx.esc(ctx.nameOf(p))}${p.id === ctx.you ? ` <span class="you">${ctx.esc(ctx.tr("plYou"))}</span>` : ""} <small>${p.job}${p.lvl}</small></span><b>${ctx.esc(span(p.s))}</b></li>`).join("")}</ol>`;
  const bars = (rows, label) => `<div class="favs">${rows.map(([key, s]) => `<div><span class="what">${label(key)}</span><b>${ctx.esc(span(s))}</b><span class="bar"><i data-w="${Math.round((s / Math.max(1, rows[0][1])) * 100)}"></i></span></div>`).join("")}</div>`;
  const part = (key, html, tip) => `<h3${tip ? ` title="${ctx.esc(ctx.tr(tip))}"` : ""}>${ctx.esc(ctx.tr(key))}</h3>${html}`;
  const any = r.total.length || r.areas.length;
  body.innerHTML = `<p class="note">${ctx.esc(ctx.tr("recSince", { d: ctx.date(r.since) }))}</p>${any ? [
    r.played ? `<p class="total"><b>${Math.floor(r.played / 3600).toLocaleString("en-GB")}</b> <span>${ctx.esc(ctx.tr("recPlayed"))}</span></p>` : "",
    r.total.length ? part("recTotal", ranks(r.total), "tip_recTotal") : "",
    r.stay.length ? part("recStay", ranks(r.stay), "tip_recStay") : "",
    r.areas.length ? part("recAreas", bars(r.areas, (z) => ctx.esc(ctx.areaOf({ zone: z }))), "tip_recAreas") : "",
    r.jobs.length ? part("recJobs", bars(r.jobs, (j) => `${ctx.iconHtml(j)}${ctx.esc(j)}`), "tip_recAreas") : "",
  ].join("") : `<p class="note">${ctx.esc(ctx.tr("recNone"))}</p>`}`;
  for (const i of body.querySelectorAll("[data-w]")) i.style.width = `${i.dataset.w}%`;
}
