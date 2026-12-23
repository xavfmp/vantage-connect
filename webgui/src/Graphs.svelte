<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import Chart from './components/Chart.svelte';
  import Rose from './components/Rose.svelte';
  import { getJson } from './lib/api.js';
  import { translator } from './lib/i18n.js';
  import { period, shift, yearBefore } from './lib/periods.js';
  import { label, localDate } from './lib/time.js';
  import { convert, number, unitOf } from './lib/units.js';

  let { station } = $props();

  const KINDS = [['day', 'day'], ['week', 'week'], ['month', 'monthTab'], ['year', 'year'],
    ['custom', 'custom']];
  const FIELDS = 'temp_out_c,dew_point_c,hum_out,pressure_hpa,wind_speed_ms,wind_gust_ms,'
    + 'rain_mm,solar_wm2,uv_index';

  const today = localDate(Date.now() / 1000, station.timezone);
  let kind = $state('day');
  let date = $state(today);
  let start = $state(`${today.slice(0, 7)}-01`);
  let compare = $state(false);
  let data = $state.raw(null);
  let failed = $state(false);

  const t = $derived(translator(station.language));
  const points = $derived(t('compass').split(','));

  async function fetchPeriod(range, extremes) {
    // A record is stamped at the end of its interval: the one at `from` belongs to the period
    // before, the one at `to` to this one. Buckets are keyed by timestamp, so they stop just
    // before `to` rather than opening one more for that single record.
    const from = Math.round(range.from);
    const to = Math.round(range.to);
    const archive = (step) => ({ from: from + 1, to: step === 'raw' ? to : to - 1, interval: step });
    const [main, rain, stats] = await Promise.all([
      getJson('archive', { ...archive(range.step), fields: FIELDS }),
      range.rainStep === range.step ? null
        : getJson('archive', { ...archive(range.rainStep), fields: 'rain_mm' }),
      extremes ? getJson('stats', { from, to, interval: 'day', fields: 'temp_out_c' }) : null,
    ]);
    return { rows: main.rows, rain: (rain ?? main).rows, days: stats?.periods ?? [] };
  }

  async function load(selection, comparing) {
    const now = Math.round(Date.now() / 1000);
    const range = period(selection, station.timezone, now);
    let before = null;
    if (comparing) {
      const rolling = selection.kind === 'day' && range.to === now;
      before = rolling ? { ...range, from: range.from - 365 * 86400, to: range.to - 365 * 86400 }
        : period({ ...selection, date: yearBefore(selection.date),
          start: yearBefore(selection.start) }, station.timezone, now);
    }
    const [current, previous, rose] = await Promise.all([
      fetchPeriod(range, selection.kind === 'year'),
      before && fetchPeriod(before, false),
      getJson('windrose', { from: Math.round(range.from), to: Math.round(range.to) }),
    ]);
    return { range, current, previous, rose, shift: before ? range.from - before.from : 0 };
  }

  let request = 0;
  $effect(() => {
    if (kind === 'custom' && !(start && date && start <= date)) return;
    if (!date) return;
    const id = ++request;
    failed = false;
    load({ kind, date, start }, compare).then(
      (result) => { if (id === request) data = result; },
      () => { if (id === request) failed = true; });
  });

  function choose(next) {
    kind = next;
    date = today;
  }

  const values = (rows, field, unitKind) => rows.map((r) => {
    let value = r[field];
    if (unitKind) value = convert(value, unitKind, station.units).value;
    return [r.ts, value == null ? null : Math.round(value * 100) / 100];
  });
  const known = (series) => series.map((p) => p[1]).filter((v) => v != null);
  const year = (offset) => (data ? label(data.range.from - offset, station.timezone,
    station.language, 366, true).slice(-4) : '');

  // one line (or bar) per field, plus the same dates a year before, dashed
  function build(fields, unitKind, { bars = false, rain = false } = {}) {
    const source = rain ? 'rain' : 'rows';
    const result = fields.map(([field, name, tone]) => ({
      name, tone, bars, points: values(data.current[source], field, unitKind),
    }));
    if (data.previous) {
      for (const [field, name] of fields.slice(0, 1)) {
        result.push({
          name: `${name} ${year(data.shift)}`, tone: 'soft', dashed: true, bars,
          points: values(data.previous[source], field, unitKind)
            .map(([ts, v]) => [ts + data.shift, v]),
        });
      }
    }
    return result;
  }

  const charts = $derived.by(() => {
    if (!data) return null;
    const temp = build([['temp_out_c', t('tempShort')]], 'temp');
    for (const [key, name, tone] of [['max', 'dailyMax', 'second'], ['min', 'dailyMin', 'second']]) {
      if (data.current.days.length) {
        temp.push({ name: t(name), tone, points: data.current.days.map((d) => [d.start,
          convert(d.stats.temp_out_c[key], 'temp', station.units).value])
          .map(([ts, v]) => [ts, v == null ? null : Math.round(v * 10) / 10]) });
      }
    }
    const rain = build([['rain_mm', t('rainShort')]], 'rain', { bars: true, rain: true });
    const wind = build([['wind_speed_ms', t('windShort')], ['wind_gust_ms', t('gust'), 'second']],
      'wind');
    const sensors = [
      { title: t('pressureShort'), unit: unitOf('pressure', station.units),
        series: build([['pressure_hpa', t('pressureShort')]], 'pressure') },
      { title: t('humidity'), unit: '%',
        series: build([['hum_out', t('humidity')]], null) },
      { title: t('dewPoint'), unit: unitOf('temp', station.units),
        series: build([['dew_point_c', t('dewPoint')]], 'temp') },
      { title: t('solar'), unit: 'W/m²', series: build([['solar_wm2', t('solar')]], null) },
      { title: t('uv'), unit: '', series: build([['uv_index', t('uv')]], null) },
    ].filter((c) => known(c.series[0].points).length); // no chart for a missing sensor
    return { temp, rain, wind, sensors };
  });

  const show = (v, digits = 1) => number(v, digits, station.language);
  const summary = $derived.by(() => {
    if (!charts) return null;
    const temps = known(charts.temp[0].points);
    const days = charts.temp.filter((s) => s.tone === 'second');
    const highs = days[0] ? known(days[0].points) : temps;
    const lows = days[1] ? known(days[1].points) : temps;
    const rain = known(charts.rain[0].points);
    const gusts = known(charts.wind[1].points);
    return {
      average: temps.length ? temps.reduce((a, b) => a + b, 0) / temps.length : null,
      min: lows.length ? Math.min(...lows) : null,
      max: highs.length ? Math.max(...highs) : null,
      total: rain.length ? rain.reduce((a, b) => a + b, 0) : null,
      gust: gusts.length ? Math.max(...gusts) : null,
    };
  });
  const title = $derived.by(() => {
    if (!data) return '';
    const format = (options) => new Intl.DateTimeFormat(station.language,
      { timeZone: 'UTC', ...options }).format(new Date(`${date}T12:00:00Z`));
    if (kind === 'month') return format({ month: 'long', year: 'numeric' });
    if (kind === 'year') return format({ year: 'numeric' });
    if (kind === 'day' && date === today) return t('day');
    return format({ day: 'numeric', month: 'long', year: 'numeric' });
  });
</script>

<div class="between">
  <div class="tabs">
    {#each KINDS as [key, name]}
      <button aria-pressed={kind === key} onclick={() => choose(key)}>{t(name)}</button>
    {/each}
  </div>
  {#if kind === 'custom'}
    <div>
      {t('from')} <input type="date" bind:value={start} max={date} />
      {t('to')} <input type="date" bind:value={date} min={start} max={today} />
    </div>
  {:else}
    <div class="tabs">
      <button aria-label={t('previous')} onclick={() => (date = shift(kind, date, -1))}>‹</button>
      <strong>{title}</strong>
      <button aria-label={t('next')} disabled={shift(kind, date, 1) > today}
        onclick={() => (date = shift(kind, date, 1))}>›</button>
    </div>
  {/if}
</div>
<div class="tabs">
  <button aria-pressed={compare} onclick={() => (compare = !compare)}>
    {compare ? '✓ ' : ''}{t('compare')}
  </button>
</div>

{#if failed}<p class="status off">{t('failed')}</p>{/if}
{#if !charts}
  <p class="detail">{t('loading')}…</p>
{:else}
  {@const axis = { timeZone: station.timezone, language: station.language,
    from: data.range.from, to: data.range.to }}
  <section class="card chart">
    <div class="between">
      <span class="label">{t('temperature')} ({unitOf('temp', station.units)})</span>
      <span class="detail">{t('average')} {show(summary.average)} · {t('min')} {show(summary.min)}
        · {t('max')} {show(summary.max)}</span>
    </div>
    <Chart series={charts.temp} unit={unitOf('temp', station.units)} {...axis} />
  </section>

  <section class="card chart">
    <div class="between">
      <span class="label">{t('rainShort')} ({unitOf('rain', station.units)})</span>
      <span class="detail">{t('total')} {show(summary.total)}</span>
    </div>
    <Chart series={charts.rain} unit={unitOf('rain', station.units)} {...axis} />
  </section>

  <div class="pair">
    <section class="card chart">
      <div class="between">
        <span class="label">{t('wind')} ({unitOf('wind', station.units)})</span>
        <span class="detail">{t('maxGust')} {show(summary.gust, 0)}</span>
      </div>
      <Chart series={charts.wind} unit={unitOf('wind', station.units)} {...axis} />
    </section>
    <section class="card chart">
      <div class="between">
        <span class="label">{t('windRose')}</span>
        <span class="detail">{t('calmShare')}
          {show(data.rose.total ? (100 * data.rose.calm) / data.rose.total : null, 0)} %</span>
      </div>
      <Rose rose={data.rose} {points} units={station.units} />
    </section>
  </div>

  {#each charts.sensors as c (c.title)}
    <section class="card chart">
      <span class="label">{c.title}{c.unit ? ` (${c.unit})` : ''}</span>
      <Chart series={c.series} unit={c.unit} {...axis} />
    </section>
  {/each}
{/if}
