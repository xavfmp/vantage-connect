<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { onMount } from 'svelte';
  import Chart from './components/Chart.svelte';
  import Compass from './components/Compass.svelte';
  import { getJson, subscribe } from './lib/api.js';
  import { translator } from './lib/i18n.js';
  import { localDate, localTime } from './lib/time.js';
  import { pressureTrend } from './lib/trend.js';
  import { convert, format, number, unitOf } from './lib/units.js';

  // view: the whole page, or one of the widgets ('compact', 'full' for the tiles, 'chart')
  let { station, view = 'page', field = 'temp' } = $props();

  const SERIES = [
    { key: 'temp_out_c', label: 'tempShort', kind: 'temp' },
    { key: 'wind_speed_ms', label: 'windShort', kind: 'wind' },
    { key: 'rain_mm', label: 'rainShort', kind: 'rain', bars: true },
    { key: 'pressure_hpa', label: 'pressureShort', kind: 'pressure' },
  ];

  let live = $state(null); // { ts, values }
  let now = $state(Date.now() / 1000);
  let rows = $state([]);
  let today = $state(null);
  let month = $state(null);
  let selected = $state.raw(SERIES.find((s) => s.kind === field) ?? SERIES[0]); // raw: compared by identity

  const t = $derived(translator(station.language));
  const v = $derived(live?.values ?? {});
  const online = $derived(live != null && now - live.ts <= 60);
  const show = (value, kind) => format(value, kind, station.units, station.language);
  const unit = (kind) => unitOf(kind, station.units);
  const feelsLike = $derived(v.wind_chill_c ?? v.heat_index_c ?? v.temp_out_c);
  const points = $derived(t('compass').split(','));
  const direction = $derived(
    v.wind_dir_deg == null ? null : points[Math.round(v.wind_dir_deg / 45) % 8]);
  const trend = $derived(pressureTrend(rows));
  const series = $derived(rows.map((r) => {
    const value = convert(r[selected.key], selected.kind, station.units).value;
    return [r.ts, value == null ? null : Math.round(value * 100) / 100];
  }));
  // a tile is hidden when the station has no such sensor
  const hasSun = $derived(v.solar_wm2 != null || v.uv_index != null || station.sunset != null);

  async function refresh() {
    const date = localDate(Date.now() / 1000, station.timezone);
    const fields = SERIES.map((s) => s.key).join(',');
    const [archive, day, months] = await Promise.all([
      getJson('archive', { fields }),
      getJson('stats', { interval: 'day', fields: 'temp_out_c', from: date }),
      getJson('stats', { interval: 'month', fields: 'rain_mm', from: `${date.slice(0, 7)}-01` }),
    ]);
    rows = archive.rows;
    today = day.periods.at(-1)?.stats.temp_out_c ?? null;
    month = months.periods.at(-1)?.stats.rain_mm ?? null;
  }

  onMount(() => {
    // each widget only asks for what it shows
    const update = () => view !== 'compact' && refresh().catch(() => {});
    update();
    let stop = () => {};
    if (view !== 'chart') {
      getJson('current').then((obs) => (live ??= obs)).catch(() => {});
      stop = subscribe((obs) => (live = obs));
    }
    const clock = setInterval(() => (now = Date.now() / 1000), 5000);
    const archive = setInterval(update, 60_000);
    return () => { stop(); clearInterval(clock); clearInterval(archive); };
  });
</script>

{#if view === 'compact'}
  <section class="card row">
    <Compass direction={v.wind_dir_deg} {points} />
    <div>
      <div class="label">{station.name || 'vantage-connect'}</div>
      <div class="value">{show(v.temp_out_c, 'temp')}<small> {unit('temp')}</small></div>
      <div class="detail">
        {t('wind')} {show(v.wind_speed_ms, 'wind')} {unit('wind')}
        {v.wind_speed_ms === 0 ? '' : (direction ?? '')} ·
        {t('rainShort')} {show(v.rain_day_mm, 'rain')} {unit('rain')}
      </div>
      <div class="status" class:off={!online}>
        ● {live ? localTime(live.ts, station.timezone, station.language) : t('offline')}
      </div>
    </div>
  </section>
{/if}

{#if view === 'page' || view === 'full'}
  <div class="between">
    <span></span>
    <span class="status" class:off={!online}>● {online ? t('live') : t('offline')}</span>
  </div>

  <div class="tiles">
    <section class="card wide">
      <div class="label">{t('temperature')}</div>
      <div class="value big">{show(v.temp_out_c, 'temp')}<small> {unit('temp')}</small></div>
      <div class="detail">
        {t('feelsLike')} {show(feelsLike, 'temp')}° · {t('min')} {show(today?.min, 'temp')}° ·
        {t('max')} {show(today?.max, 'temp')}°
      </div>
    </section>

    <section class="card wide row">
      <Compass direction={v.wind_dir_deg} {points} />
      <div>
        <div class="label">{t('wind')}</div>
        <div class="value">{show(v.wind_speed_ms, 'wind')}<small> {unit('wind')}</small></div>
        <div class="detail">
          {v.wind_speed_ms === 0 ? t('calm') : (direction ?? '—')} ·
          {t('gust')} {show(v.wind_gust_ms, 'wind')}
        </div>
      </div>
    </section>

    <section class="card">
      <div class="label">{t('rain')}</div>
      <div class="value">{show(v.rain_day_mm, 'rain')}<small> {unit('rain')}</small></div>
      <div class="detail">
        {t('rate')} {show(v.rain_rate_mmh, 'rain')} {unit('rain')}/h · {t('month')}
        {show(month?.sum, 'rain')}
      </div>
    </section>

    <section class="card">
      <div class="label">{t('pressure')}</div>
      <div class="value">{show(v.pressure_hpa, 'pressure')}<small> {unit('pressure')}</small></div>
      <div class="detail">{trend ? t(trend) : '—'}</div>
    </section>

    <section class="card">
      <div class="label">{t('humidity')}</div>
      <div class="value">{number(v.hum_out, 0, station.language)}<small> %</small></div>
      <div class="detail">{t('dewPoint')} {show(v.dew_point_c, 'temp')}°</div>
    </section>

    {#if hasSun}
      <section class="card">
        <div class="label">{t('sun')}</div>
        <div class="value">{number(v.solar_wm2, 0, station.language)}<small> W/m²</small></div>
        <div class="detail">
          {#if v.uv_index != null}{t('uv')} {number(v.uv_index, 1, station.language)} · {/if}
          {t('sunrise')} {localTime(station.sunrise, station.timezone, station.language)} ·
          {t('sunset')} {localTime(station.sunset, station.timezone, station.language)}
        </div>
      </section>
    {/if}
  </div>
{/if}

{#if view === 'page' || view === 'chart'}
  <section class="card chart">
    <div class="label">
      {t('last24')}{view === 'chart' ? ` · ${t(selected.label)} (${unit(selected.kind)})` : ''}
    </div>
    {#if view === 'page'}
      <div class="tabs">
        {#each SERIES as s}
          <button aria-pressed={selected === s} onclick={() => (selected = s)}>{t(s.label)}</button>
        {/each}
      </div>
    {/if}
    {#if rows.length}
      <Chart series={[{ name: t(selected.label), points: series, bars: selected.bars }]}
        unit={unit(selected.kind)} timeZone={station.timezone} language={station.language} />
    {:else}
      <p class="detail">{t('noData')}</p>
    {/if}
  </section>
{/if}
