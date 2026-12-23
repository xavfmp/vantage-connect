// SPDX-License-Identifier: 0BSD
// Summaries of the daily statistics returned by /api/stats?interval=day.
const RAINY_DAY_MM = 0.2;
const round = (v) => Math.round(v * 1000) / 1000;

export function summarize(days) {
  const values = (field, key) => days.map((d) => d.stats[field]?.[key]).filter((v) => v != null);
  const temps = days.map((d) => d.stats.temp_out_c).filter((s) => s?.avg != null);
  const weight = temps.reduce((n, s) => n + s.count, 0);
  const rain = values('rain_mm', 'sum');
  const best = (list, pick) => (list.length ? pick(...list) : null);
  return {
    avg: weight ? round(temps.reduce((sum, s) => sum + s.avg * s.count, 0) / weight) : null,
    min: best(values('temp_out_c', 'min'), Math.min),
    max: best(values('temp_out_c', 'max'), Math.max),
    rain: rain.length ? round(rain.reduce((a, b) => a + b, 0)) : null,
    rainDays: rain.length ? rain.filter((v) => v >= RAINY_DAY_MM - 1e-6).length : null,
    gust: best(values('wind_gust_ms', 'max'), Math.max),
  };
}

export function byMonth(days) {
  const months = new Map();
  for (const d of days) {
    const key = d.date.slice(0, 7);
    if (!months.has(key)) months.set(key, []);
    months.get(key).push(d);
  }
  return [...months].map(([month, list]) => ({ month, days: list, ...summarize(list) }));
}

export function wettest(days) {
  let found = null;
  for (const d of days) {
    const rain = d.stats.rain_mm?.sum;
    if (rain > (found?.rain ?? 0)) found = { date: d.date, rain };
  }
  return found;
}
