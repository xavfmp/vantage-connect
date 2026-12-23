<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { getJson } from './lib/api.js';
  import { download, toCsv } from './lib/csv.js';
  import { translator } from './lib/i18n.js';
  import { midnight } from './lib/periods.js';
  import { byMonth, summarize, wettest } from './lib/report.js';
  import { localDate } from './lib/time.js';
  import { convert, format, number, unitOf } from './lib/units.js';

  let { station } = $props();

  const today = localDate(Date.now() / 1000, station.timezone);
  const thisYear = Number(today.slice(0, 4));
  const SCOPES = [['day', 'today', today], ['month', 'thisMonth', `${today.slice(0, 7)}-01`],
    ['year', 'thisYear', `${thisYear}-01-01`], ['all', 'allTime', null]];
  // field of /api/stats, which extreme, label, unit kind (null: fixed unit)
  const EXTREMES = [
    ['temp_out_c', 'max', 'tempMax', 'temp'], ['temp_out_c', 'min', 'tempMin', 'temp'],
    ['wind_gust_ms', 'max', 'gustMax', 'wind'], ['rain_rate_mmh', 'max', 'rateMax', 'rain'],
    ['pressure_hpa', 'max', 'pressureMax', 'pressure'],
    ['pressure_hpa', 'min', 'pressureMin', 'pressure'], ['uv_index', 'max', 'uvMax', null],
    ['solar_wm2', 'max', 'solarMax', null],
  ];

  let scope = $state('all');
  let year = $state(thisYear);
  let openMonth = $state(null);
  let records = $state.raw(null);
  let days = $state.raw(null); // the chosen year, day by day
  let firstYear = $state(thisYear);
  let failed = $state(false);

  const t = $derived(translator(station.language));
  const at = (date) => Math.round(midnight(date, station.timezone));
  const show = (v, kind) => format(v, kind, station.units, station.language);
  const day = (date, options = { day: 'numeric', month: 'long', year: 'numeric' }) =>
    new Intl.DateTimeFormat(station.language, { timeZone: 'UTC', ...options })
      .format(new Date(`${date}T12:00:00Z`));

  async function loadRecords(chosen) {
    const from = SCOPES.find((s) => s[0] === chosen)[2];
    const range = from ? { from: at(from) } : {};
    const [all, daily] = await Promise.all([
      getJson('stats', { ...range, interval: 'all',
        fields: [...new Set(EXTREMES.map((e) => e[0]))].join(',') }),
      getJson('stats', { ...range, interval: 'day', fields: 'rain_mm' }),
    ]);
    return { stats: all.periods[0]?.stats ?? {}, wettest: wettest(daily.periods) };
  }

  let recordRequest = 0;
  $effect(() => {
    const id = ++recordRequest;
    loadRecords(scope).then((r) => { if (id === recordRequest) records = r; },
      () => (failed = true));
  });

  let yearRequest = 0;
  $effect(() => {
    const id = ++yearRequest;
    openMonth = null;
    getJson('stats', { from: at(`${year}-01-01`), to: at(`${year + 1}-01-01`), interval: 'day',
      fields: 'temp_out_c,rain_mm,wind_gust_ms' })
      .then((r) => { if (id === yearRequest) days = r.periods; }, () => (failed = true));
  });

  // the first year of the archive bounds the navigation
  getJson('archive/records', { sort: 'ts', dir: 'asc', limit: 1, fields: 'temp_out_c' })
    .then((r) => {
      if (r.rows.length) firstYear = Number(localDate(r.rows[0].ts, station.timezone).slice(0, 4));
    })
    .catch(() => {});

  const months = $derived(days ? byMonth(days) : []);
  const total = $derived(days ? summarize(days) : null);
  const cards = $derived.by(() => {
    if (!records) return [];
    const list = EXTREMES.flatMap(([field, key, name, kind]) => {
      const s = records.stats[field];
      if (s?.[key] == null) return []; // missing sensor or nothing recorded
      const value = kind ? show(s[key], kind) : number(s[key], field === 'uv_index' ? 1 : 0,
        station.language);
      const unit = kind ? unitOf(kind, station.units) + (field === 'rain_rate_mmh' ? '/h' : '')
        : field === 'solar_wm2' ? 'W/m²' : '';
      const when = new Intl.DateTimeFormat(station.language, { timeZone: station.timezone,
        day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })
        .format(new Date(s[`${key}_ts`] * 1000));
      return [{ name: t(name), value, unit, when }];
    });
    if (records.wettest) {
      list.splice(4, 0, { name: t('wettestDay'), value: show(records.wettest.rain, 'rain'),
        unit: unitOf('rain', station.units), when: day(records.wettest.date) });
    }
    return list;
  });

  const cells = (s) => [show(s.avg, 'temp'), show(s.min, 'temp'), show(s.max, 'temp'),
    show(s.rain, 'rain'), number(s.rainDays, 0, station.language), show(s.gust, 'wind')];

  function exportYear() {
    const v = (value, kind) => {
      const converted = convert(value, kind, station.units).value;
      return converted == null ? null : Math.round(converted * 100) / 100;
    };
    const unit = (kind) => unitOf(kind, station.units);
    const header = [t('date'), `${t('average')} ${unit('temp')}`, `${t('min')} ${unit('temp')}`,
      `${t('max')} ${unit('temp')}`, `${t('rainShort')} ${unit('rain')}`,
      `${t('gust')} ${unit('wind')}`];
    const rows = days.map((d) => {
      const s = summarize([d]);
      return [d.date, v(s.avg, 'temp'), v(s.min, 'temp'), v(s.max, 'temp'), v(s.rain, 'rain'),
        v(s.gust, 'wind')];
    });
    download(`${year}.csv`, toCsv(header, rows, station.language));
  }
</script>

{#if failed}<p class="status off">{t('failed')}</p>{/if}

<div class="tabs">
  {#each SCOPES as [key, name]}
    <button aria-pressed={scope === key} onclick={() => (scope = key)}>{t(name)}</button>
  {/each}
</div>

<div class="tiles">
  {#each cards as c (c.name)}
    <section class="card">
      <div class="label">{c.name}</div>
      <div class="value">{c.value}<small> {c.unit}</small></div>
      <div class="detail">{c.when}</div>
    </section>
  {:else}
    <p class="detail">{records ? t('noData') : `${t('loading')}…`}</p>
  {/each}
</div>

<section class="card chart">
  <div class="between">
    <div class="tabs">
      <button aria-label={t('previous')} disabled={year <= firstYear} onclick={() => year--}>‹</button>
      <strong>{t('report')} {year}</strong>
      <button aria-label={t('next')} disabled={year >= thisYear} onclick={() => year++}>›</button>
    </div>
    <div class="tabs">
      <button disabled={!days?.length} onclick={exportYear}>CSV</button>
    </div>
  </div>
  {#if months.length}
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>{t('monthTab')}</th>
            <th>{t('average')} {unitOf('temp', station.units)}</th><th>{t('min')}</th>
            <th>{t('max')}</th><th>{t('rainShort')} {unitOf('rain', station.units)}</th>
            <th>{t('rainDays')}</th><th>{t('gust')} {unitOf('wind', station.units)}</th>
          </tr>
        </thead>
        <tbody>
          {#each months as m (m.month)}
            <tr>
              <td>
                <button class="link" aria-expanded={openMonth === m.month}
                  onclick={() => (openMonth = openMonth === m.month ? null : m.month)}>
                  {day(`${m.month}-01`, { month: 'long' })}
                </button>
              </td>
              {#each cells(m) as c}<td>{c}</td>{/each}
            </tr>
            {#if openMonth === m.month}
              {#each m.days as d (d.date)}
                <tr class="sub">
                  <td>{day(d.date, { day: 'numeric', month: 'short' })}</td>
                  {#each cells(summarize([d])) as c, i}<td>{i === 4 ? '' : c}</td>{/each}
                </tr>
              {/each}
            {/if}
          {/each}
          <tr class="total">
            <td>{t('year')}</td>
            {#each cells(total) as c}<td>{c}</td>{/each}
          </tr>
        </tbody>
      </table>
    </div>
  {:else}
    <p class="detail">{days ? t('noData') : `${t('loading')}…`}</p>
  {/if}
</section>
