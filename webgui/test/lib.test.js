// SPDX-License-Identifier: 0BSD
import { describe, expect, it } from 'vitest';
import { convert, format } from '../src/lib/units.js';
import { dictionaries, translator } from '../src/lib/i18n.js';
import { pressureTrend } from '../src/lib/trend.js';
import { localDate, localTime } from '../src/lib/time.js';

describe('units', () => {
  it('converts from the API units', () => {
    expect(convert(10, 'temp', 'metric')).toEqual({ value: 10, unit: '°C' });
    expect(convert(10, 'temp', 'imperial')).toEqual({ value: 50, unit: '°F' });
    expect(convert(10, 'wind', 'metric')).toEqual({ value: 36, unit: 'km/h' });
    expect(convert(10, 'wind', 'imperial').value).toBeCloseTo(22.37, 2);
    expect(convert(25.4, 'rain', 'imperial')).toEqual({ value: 1, unit: 'in' });
    expect(convert(1013.25, 'pressure', 'imperial').value).toBeCloseTo(29.92, 2);
  });
  it('keeps missing values missing', () => {
    expect(convert(null, 'temp', 'imperial').value).toBeNull();
    expect(format(undefined, 'wind', 'metric', 'fr')).toBe('—');
  });
  it('formats with the precision and separator of the language', () => {
    expect(format(14.24, 'temp', 'metric', 'fr')).toBe('14,2');
    expect(format(6.4, 'wind', 'metric', 'en')).toBe('23');
    expect(format(1013.25, 'pressure', 'imperial', 'en')).toBe('29.92');
  });
});

describe('languages', () => {
  it('all have the same keys', () => {
    expect(Object.keys(dictionaries.fr).sort()).toEqual(Object.keys(dictionaries.en).sort());
  });
  it('fall back to English for an unknown language', () => {
    expect(translator('de')('wind')).toBe('Wind');
    expect(translator('fr')('wind')).toBe('Vent');
  });
});

describe('pressure trend over three hours', () => {
  const rows = (...values) => values.map((p, i) => ({ ts: i * 3600, pressure_hpa: p }));
  it('needs a change of at least 1 hPa', () => {
    expect(pressureTrend(rows(1010, 1011, 1012, 1012.5))).toBe('up');
    expect(pressureTrend(rows(1012, 1011, 1011, 1010.5))).toBe('down');
    expect(pressureTrend(rows(1012, 1012, 1012, 1012.4))).toBe('steady');
  });
  it('ignores older records and is unknown without enough data', () => {
    expect(pressureTrend(rows(900, 1012, 1012, 1012, 1012))).toBe('steady');
    expect(pressureTrend(rows(1012))).toBeNull();
    expect(pressureTrend([])).toBeNull();
  });
});

describe('station time', () => {
  const ts = Date.UTC(2026, 11, 31, 23, 30) / 1000;
  it('uses the station time zone', () => {
    expect(localDate(ts, 'Europe/Paris')).toBe('2027-01-01');
    expect(localTime(ts, 'Europe/Paris', 'fr')).toBe('00:30');
  });
});
