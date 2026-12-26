// The graph of players over time and the records' times (monitor 2.120.0), free of the DOM so they can be tested.
// trend: the monitor's {t (the first hour, seconds), n: [most online in each hour], ever: [all who had shared, or null]}.

// Both lines count players and share one scale. Once "ever" is this many times the most online, the online line would
// lie flat at the bottom, so each gets a strip of its own.
export const SPLIT_AT = 4;

// the next round number up, 5 at least: the top of a scale
export function niceTop(v) {
  if (v <= 5) return 5;
  const step = 10 ** Math.floor(Math.log10(v));
  return [1, 2, 2.5, 5, 10].map((k) => k * step).find((x) => x >= v);
}

export function trendShape(trend) {
  const hours = (trend?.n || []).map((n, i) => ({ t: trend.t + i * 3600, n, ever: trend.ever[i] ?? null }));
  const most = Math.max(0, ...hours.map((h) => h.n)), ever = Math.max(0, ...hours.map((h) => h.ever || 0));
  const split = ever > SPLIT_AT * Math.max(1, most);
  return { hours, split, top: niceTop(split ? most : Math.max(most, ever)), everTop: niceTop(ever) };
}

// Where hour i of count stands across a picture 0..w wide.
export const xAt = (i, count, w) => (count < 2 ? w : (i / (count - 1)) * w);

// An SVG path of one line, 0..w wide and 0..h high; a gap where there is no value.
export function linePath(values, top, w, h) {
  let d = "", pen = "M";
  values.forEach((v, i) => {
    if (v == null) {
      pen = "M";
      return;
    }
    d += `${pen}${+xAt(i, values.length, w).toFixed(1)} ${+(h - (v / top) * h).toFixed(1)}`;
    pen = "L";
  });
  return d;
}

// How long, as a word key and its numbers: days and hours, hours and minutes, or minutes.
export function spanOf(s) {
  const m = Math.floor(s / 60), h = Math.floor(m / 60), d = Math.floor(h / 24);
  return d ? ["recDays", { d, h: h % 24 }] : h ? ["recHours", { h, m: m % 60 }] : ["recMins", { m }];
}
