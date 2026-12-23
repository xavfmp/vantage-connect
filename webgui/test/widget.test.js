// SPDX-License-Identifier: 0BSD
import { describe, expect, it } from 'vitest';
import { embedCode, parseWidget, widgetHash } from '../src/lib/widget.js';

describe('widget address', () => {
  it('is not a widget on the ordinary pages', () => {
    expect(parseWidget('#/')).toBeNull();
    expect(parseWidget('#/widgets')).toBeNull();
  });
  it('defaults to the station settings and the device theme', () => {
    expect(parseWidget('#/widget/compact')).toEqual(
      { name: 'compact', theme: 'auto', lang: null, units: null, field: 'temp' });
  });
  it('reads theme, language, units and measurement', () => {
    expect(parseWidget('#/widget/chart?theme=night&lang=en&units=imperial&field=wind')).toEqual(
      { name: 'chart', theme: 'night', lang: 'en', units: 'imperial', field: 'wind' });
  });
  it('ignores unknown values', () => {
    expect(parseWidget('#/widget/huge?theme=pink&lang=xx&units=si&field=uv')).toEqual(
      { name: 'compact', theme: 'auto', lang: null, units: null, field: 'temp' });
  });
  it('writes only the settings that differ from the defaults', () => {
    expect(widgetHash({ name: 'full', theme: 'auto', lang: null, units: null }))
      .toBe('#/widget/full');
    expect(widgetHash({ name: 'chart', theme: 'day', lang: 'fr', units: null, field: 'rain' }))
      .toBe('#/widget/chart?theme=day&lang=fr&field=rain');
  });
  it('gives an iframe line sized for the widget', () => {
    const code = embedCode('https://example.org/vantage/', { name: 'compact', theme: 'night' });
    expect(code).toBe('<iframe src="https://example.org/vantage/#/widget/compact?theme=night"'
      + ' width="320" height="130" style="border:0" loading="lazy" title="Weather"></iframe>');
  });
});
