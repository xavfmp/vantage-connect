// SPDX-License-Identifier: 0BSD
// Embeddable widgets: "#/widget/<name>?theme=night&lang=en&units=imperial&field=wind".
export const WIDGETS = {
  compact: { width: '320', height: 130 },
  full: { width: '100%', height: 560 },
  chart: { width: '100%', height: 300 },
};
export const CHOICES = {
  theme: ['auto', 'day', 'night'],
  lang: ['en', 'fr'],
  units: ['metric', 'imperial'],
  field: ['temp', 'wind', 'rain', 'pressure'],
};
const DEFAULTS = { theme: 'auto', lang: null, units: null, field: 'temp' };

export function parseWidget(hash) {
  const match = /^#\/widget\/([^?]*)(?:\?(.*))?$/.exec(hash);
  if (!match) return null;
  const query = new URLSearchParams(match[2] ?? '');
  const widget = { name: Object.hasOwn(WIDGETS, match[1]) ? match[1] : 'compact' };
  for (const [key, allowed] of Object.entries(CHOICES)) {
    const value = query.get(key);
    widget[key] = allowed.includes(value) ? value : DEFAULTS[key];
  }
  return widget;
}

export function widgetHash({ name, ...options }) {
  const query = new URLSearchParams();
  for (const key of Object.keys(CHOICES)) {
    if (key === 'field' && name !== 'chart') continue;
    if (options[key] && options[key] !== DEFAULTS[key]) query.set(key, options[key]);
  }
  return `#/widget/${name}${query.size ? `?${query}` : ''}`;
}

// base is the address of the web interface, ending with "/".
export function embedCode(base, widget) {
  const { width, height } = WIDGETS[widget.name];
  return `<iframe src="${base}${widgetHash(widget)}" width="${width}" height="${height}"`
    + ' style="border:0" loading="lazy" title="Weather"></iframe>';
}
