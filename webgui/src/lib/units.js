// SPDX-License-Identifier: 0BSD
// The API always sends °C, m/s, mm and hPa; conversion happens here, for display only.
const KINDS = {
  temp: { metric: ['°C', (v) => v, 1], imperial: ['°F', (v) => (v * 9) / 5 + 32, 1] },
  wind: { metric: ['km/h', (v) => v * 3.6, 0], imperial: ['mph', (v) => v / 0.44704, 0] },
  rain: { metric: ['mm', (v) => v, 1], imperial: ['in', (v) => v / 25.4, 2] },
  pressure: { metric: ['hPa', (v) => v, 0], imperial: ['inHg', (v) => v / 33.8638866667, 2] },
};

export function convert(value, kind, system) {
  const [unit, apply] = KINDS[kind][system] ?? KINDS[kind].metric;
  return { value: value == null ? null : apply(value), unit };
}

export const unitOf = (kind, system) => convert(null, kind, system).unit;

export function number(value, digits, language) {
  if (value == null) return '—';
  return new Intl.NumberFormat(language, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  }).format(value);
}

export function format(value, kind, system, language) {
  const digits = (KINDS[kind][system] ?? KINDS[kind].metric)[2];
  return number(convert(value, kind, system).value, digits, language);
}
