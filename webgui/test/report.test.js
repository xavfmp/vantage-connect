// SPDX-License-Identifier: 0BSD
import { describe, expect, it } from 'vitest';
import { byMonth, summarize, wettest } from '../src/lib/report.js';
import { toCsv } from '../src/lib/csv.js';

const day = (date, temp, rain, gust) => ({
  date,
  stats: {
    temp_out_c: temp ? { avg: temp[0], min: temp[1], max: temp[2], count: temp[3] }
      : { avg: null, min: null, max: null, count: 0 },
    rain_mm: { sum: rain, count: rain == null ? 0 : 288 },
    wind_gust_ms: { max: gust, count: gust == null ? 0 : 288 },
  },
});

const days = [
  day('2026-01-01', [10, 5, 15, 100], 0, 10),
  day('2026-01-02', [4, -2, 8, 300], 12.4, 30),
  day('2026-02-01', null, 0.2, null),
];

describe('reports', () => {
  it('summarizes days, weighting the average by the number of records', () => {
    expect(summarize(days.slice(0, 2))).toEqual(
      { avg: 5.5, min: -2, max: 15, rain: 12.4, rainDays: 1, gust: 30 });
  });
  it('keeps unknown values unknown', () => {
    expect(summarize([day('2026-03-01', null, null, null)])).toEqual(
      { avg: null, min: null, max: null, rain: null, rainDays: null, gust: null });
  });
  it('groups by month and counts a day with 0.2 mm as rainy', () => {
    const months = byMonth(days);
    expect(months.map((m) => m.month)).toEqual(['2026-01', '2026-02']);
    expect(months[1]).toMatchObject({ rain: 0.2, rainDays: 1, avg: null });
  });
  it('finds the rainiest day, if it ever rained', () => {
    expect(wettest(days)).toEqual({ date: '2026-01-02', rain: 12.4 });
    expect(wettest([days[0]])).toBeNull();
  });
});

describe('CSV', () => {
  const rows = [['a;b', 'say "hi"'], [1.5, null]];
  it('uses the comma and the dot in English', () => {
    expect(toCsv(['x', 'y'], rows, 'en')).toBe('x,y\r\na;b,"say ""hi"""\r\n1.5,\r\n');
  });
  it('uses the semicolon and the decimal comma in French', () => {
    expect(toCsv(['x', 'y'], rows, 'fr')).toBe('x;y\r\n"a;b";"say ""hi"""\r\n1,5;\r\n');
  });
});
