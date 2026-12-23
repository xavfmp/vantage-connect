// SPDX-License-Identifier: 0BSD
import { describe, expect, it } from 'vitest';
import { midnight, period, shift, yearBefore } from '../src/lib/periods.js';

const TZ = 'Europe/Paris';
const utc = (...a) => Date.UTC(...a) / 1000;
const now = utc(2026, 11, 23, 14, 0); // 23 December 2026, 15:00 in Paris

describe('station midnight', () => {
  it('follows the time zone and daylight saving time', () => {
    expect(midnight('2026-12-23', TZ)).toBe(utc(2026, 11, 22, 23));
    expect(midnight('2026-07-01', TZ)).toBe(utc(2026, 5, 30, 22));
    expect(midnight('2026-03-30', TZ) - midnight('2026-03-29', TZ)).toBe(23 * 3600);
  });
});

describe('periods', () => {
  const of = (kind, extra) => period({ kind, date: '2026-12-23', ...extra }, TZ, now);
  it('shows the last 24 hours for today and the calendar day otherwise', () => {
    expect(of('day')).toEqual({ from: now - 86400, to: now, step: 'raw', rainStep: 'raw' });
    expect(of('day', { date: '2026-12-20' })).toMatchObject(
      { from: midnight('2026-12-20', TZ), to: midnight('2026-12-21', TZ) });
  });
  it('covers seven days, a month or a year with a suitable step', () => {
    expect(of('week')).toEqual({ from: midnight('2026-12-17', TZ),
      to: midnight('2026-12-24', TZ), step: '30m', rainStep: '30m' });
    expect(of('month')).toEqual({ from: midnight('2026-12-01', TZ),
      to: midnight('2027-01-01', TZ), step: '1h', rainStep: '1d' });
    expect(of('year')).toEqual({ from: midnight('2026-01-01', TZ),
      to: midnight('2027-01-01', TZ), step: '1d', rainStep: '1d' });
  });
  it('picks the step of chosen dates from their span', () => {
    const custom = (start, end) => of('custom', { start, date: end }).step;
    expect(custom('2026-12-01', '2026-12-02')).toBe('raw');
    expect(custom('2026-12-01', '2026-12-10')).toBe('30m');
    expect(custom('2026-10-01', '2026-12-10')).toBe('1h');
    expect(custom('2024-01-01', '2026-12-10')).toBe('1d');
  });
});

describe('navigation', () => {
  it('moves by one period', () => {
    expect(shift('day', '2026-03-01', -1)).toBe('2026-02-28');
    expect(shift('week', '2026-12-23', -1)).toBe('2026-12-16');
    expect(shift('month', '2026-01-31', 1)).toBe('2026-02-01');
    expect(shift('year', '2026-12-23', -1)).toBe('2025-01-01');
  });
  it('finds the same dates a year before, leap day included', () => {
    expect(yearBefore('2026-12-23')).toBe('2025-12-23');
    expect(yearBefore('2028-02-29')).toBe('2027-02-28');
  });
});
