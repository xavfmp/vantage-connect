// SPDX-License-Identifier: 0BSD
// Periods of the graphs page. Dates are 'YYYY-MM-DD' strings in the station's time zone.
import { localDate } from './time.js';

const DAY = 86400;
const asUtc = (date) => Date.parse(`${date}T00:00:00Z`) / 1000;
const fromUtc = (s) => new Date(s * 1000).toISOString().slice(0, 10);
const addDays = (date, n) => fromUtc(asUtc(date) + n * DAY);

// seconds between the station's local time and UTC at instant ts
function offset(ts, timeZone) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  }).formatToParts(new Date(ts * 1000)).map((p) => [p.type, p.value]));
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute,
    parts.second) / 1000 - ts;
}

export function midnight(date, timeZone) {
  const guess = asUtc(date) - offset(asUtc(date), timeZone);
  return asUtc(date) - offset(guess, timeZone);
}

// selection: { kind: day|week|month|year|custom, date, start (custom only) }
export function period({ kind, date, start }, timeZone, now) {
  const at = (d) => midnight(d, timeZone);
  const make = (from, to, step, rainStep = step) => ({ from, to, step, rainStep });
  const [year, month] = date.split('-').map(Number);
  if (kind === 'day') {
    return date === localDate(now, timeZone)
      ? make(now - DAY, now, 'raw') : make(at(date), at(addDays(date, 1)), 'raw');
  }
  if (kind === 'week') return make(at(addDays(date, -6)), at(addDays(date, 1)), '30m');
  if (kind === 'month') {
    const next = fromUtc(Date.UTC(year, month, 1) / 1000);
    return make(at(`${date.slice(0, 7)}-01`), at(next), '1h', '1d');
  }
  if (kind === 'year') return make(at(`${year}-01-01`), at(`${year + 1}-01-01`), '1d');
  const days = (asUtc(date) - asUtc(start)) / DAY + 1;
  const step = days <= 2 ? 'raw' : days <= 14 ? '30m' : days <= 92 ? '1h' : '1d';
  return make(at(start), at(addDays(date, 1)), step);
}

export function shift(kind, date, n) {
  if (kind === 'day') return addDays(date, n);
  if (kind === 'week') return addDays(date, 7 * n);
  const [year, month] = date.split('-').map(Number);
  if (kind === 'month') return fromUtc(Date.UTC(year, month - 1 + n, 1) / 1000);
  return `${year + n}-01-01`;
}

export function yearBefore(date) {
  const [year, rest] = [Number(date.slice(0, 4)), date.slice(4)];
  return `${year - 1}${rest === '-02-29' ? '-02-28' : rest}`;
}
