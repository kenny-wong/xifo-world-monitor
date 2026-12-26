// The graph of players over time and the records' times (monitor 2.120.0), free of the DOM so they can be tested.
// trend: the monitor's {t (the first hour, seconds), n: [most online in each hour], ever: [all who had shared, or null],
// days: the same with one a day, or null}.

// Both lines count players and share one scale. Once "ever" is this many times the most online, the online line would
// lie flat at the bottom, so each gets a strip of its own.
export const SPLIT_AT = 4;
export const RANGES = ["24h", "7d", "30d"];

// The hours' and days' starts, put right: the monitor works them out from its own clock, a second or two off.
export function tidy(trend) {
  if (!trend) return null;
  const at = (line, step) => line && { t: Math.round(line.t / step) * step, n: line.n, ever: line.ever };
  return { ...at(trend, 3600), days: at(trend.days, 86400) };
}

const localHour = (t) => new Date(t * 1000).getHours();

// The points one range shows: the last 24 hours and the last week by the hour, the last month by the day. The 24 hours
// also say what is usual at each of those hours (usual) and which hour of the day is the busiest (best), once known.
export function pick(trend, range, hourOf = localHour) {
  if (range === "30d" && trend?.days) return { ...trend.days, step: 86400 };
  if (!trend) return null;
  const from = range === "24h" ? Math.max(0, trend.n.length - 24) : 0;
  const line = { t: trend.t + from * 3600, n: trend.n.slice(from), ever: trend.ever.slice(from), step: 3600 };
  const busy = range === "24h" && busyHours(trend, hourOf);
  if (!busy || !busy.avg[busy.best]) return line;
  return { ...line, usual: line.n.map((n, i) => busy.avg[hourOf(line.t + i * 3600)]), best: busy.best };
}

// the next round number up, 5 at least: the top of a scale
export function niceTop(v) {
  if (v <= 5) return 5;
  const step = 10 ** Math.floor(Math.log10(v));
  return [1, 2, 2.5, 5, 10].map((k) => k * step).find((x) => x >= v);
}

export function trendShape(line) {
  const points = (line?.n || []).map((n, i) => ({ t: line.t + i * (line.step || 3600), n, ever: line.ever[i] ?? null, ...(line.usual && { usual: line.usual[i] }) }));
  const most = Math.max(0, ...points.map((p) => Math.max(p.n, p.usual || 0))), ever = Math.max(0, ...points.map((p) => p.ever || 0));
  const split = ever > SPLIT_AT * Math.max(1, most);
  return { points, split, top: niceTop(split ? most : Math.max(most, ever)), everTop: niceTop(ever) };
}

// The usual day: the average of the most online for each hour of it, on the clock hourOf reads. null until there is a
// day of hours. The hour going on is left out, it is not over.
export function busyHours(trend, hourOf = localHour) {
  const past = (trend?.n || []).slice(0, -1);
  if (past.length < 24) return null;
  const sum = Array(24).fill(0), count = Array(24).fill(0);
  past.forEach((n, i) => {
    const h = hourOf(trend.t + i * 3600);
    sum[h] += n;
    count[h]++;
  });
  const avg = sum.map((s, h) => (count[h] ? s / count[h] : 0));
  return { avg, best: avg.indexOf(Math.max(...avg)), days: Math.round(past.length / 24) };
}

// How many shared for the first time since a moment (this morning): all now, less all by the last hour that ended before
// it. null when that was not yet counted.
export function newSince(trend, ever, since) {
  if (ever == null || !trend) return null;
  const i = Math.min(Math.floor((since - trend.t) / 3600), trend.ever.length) - 1;
  const then = i >= 0 ? trend.ever[i] : null;
  return then == null ? null : Math.max(0, ever - then);
}

// Where point i of count stands across a picture 0..w wide: from edge to edge, or (mid) in the middle of its column.
export const xAt = (i, count, w, mid = false) => (mid ? ((i + 0.5) / count) * w : count < 2 ? w : (i / (count - 1)) * w);

// An SVG path of one line, 0..w wide and 0..h high; a gap where there is no value.
export function linePath(values, top, w, h, mid = false) {
  let d = "", pen = "M";
  values.forEach((v, i) => {
    if (v == null) {
      pen = "M";
      return;
    }
    d += `${pen}${+xAt(i, values.length, w, mid).toFixed(1)} ${+(h - (v / top) * h).toFixed(1)}`;
    pen = "L";
  });
  return d;
}

// How long, as a word key and its numbers: days and hours, hours and minutes, or minutes.
export function spanOf(s) {
  const m = Math.floor(s / 60), h = Math.floor(m / 60), d = Math.floor(h / 24);
  return d ? ["recDays", { d, h: h % 24 }] : h ? ["recHours", { h, m: m % 60 }] : ["recMins", { m }];
}
