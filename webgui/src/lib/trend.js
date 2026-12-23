// SPDX-License-Identifier: 0BSD
const WINDOW_S = 3 * 3600;

// 'up', 'down' or 'steady' from the archive rows of the last three hours, null when unknown.
export function pressureTrend(rows) {
  const valid = rows.filter((r) => r.pressure_hpa != null);
  if (valid.length < 2) return null;
  const last = valid[valid.length - 1];
  const first = valid.find((r) => r.ts >= last.ts - WINDOW_S);
  if (first === last) return null;
  const change = last.pressure_hpa - first.pressure_hpa;
  return Math.abs(change) < 1 ? 'steady' : change > 0 ? 'up' : 'down';
}
