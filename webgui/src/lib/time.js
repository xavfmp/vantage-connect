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
