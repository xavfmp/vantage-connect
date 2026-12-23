// SPDX-License-Identifier: 0BSD
// Everything is shown in the station's time zone, whatever the visitor's.
export function localDate(ts, timeZone) {
  return new Intl.DateTimeFormat('sv-SE', { timeZone }).format(new Date(ts * 1000));
}

export function localTime(ts, timeZone, language) {
  if (ts == null) return '—';
  return new Intl.DateTimeFormat(language, {
    timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).format(new Date(ts * 1000));
}

// Axis and tooltip label of an instant, according to the length of the period shown.
export function label(ts, timeZone, language, spanDays, full = false) {
  const day = spanDays > 92 ? { month: 'short', year: full ? 'numeric' : undefined,
    day: full ? 'numeric' : undefined } : { day: 'numeric', month: 'short' };
  const time = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };
  const options = spanDays <= 2 ? (full ? { ...day, ...time } : time)
    : full && spanDays <= 92 ? { ...day, ...time } : day;
  return new Intl.DateTimeFormat(language, { timeZone, ...options }).format(new Date(ts * 1000));
}
