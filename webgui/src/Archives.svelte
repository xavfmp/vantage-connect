<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { getJson } from './lib/api.js';
  import { download, toCsv } from './lib/csv.js';
  import { translator } from './lib/i18n.js';
  import { midnight, shift } from './lib/periods.js';
  import { localDate } from './lib/time.js';
  import { convert, number, unitOf } from './lib/units.js';

  let { station } = $props();

  const PAGE = 25;
  const EXPORT_LIMIT = 120_000; // a little over one year of 5-minute records
  const COLUMNS = [
    ['temp_out_c', 'tempShort', 'temp', 1], ['hum_out', 'humidity', null, 0],
    ['pressure_hpa', 'pressureShort', 'pressure', null], ['wind_speed_ms', 'windShort', 'wind', 0],
    ['wind_gust_ms', 'gust', 'wind', 0], ['wind_dir_deg', 'direction', null, 0],
    ['rain_mm', 'rainShort', 'rain', null], ['uv_index', 'uv', null, 1],
    ['solar_wm2', 'solar', null, 0],
  ];
  const FIELDS = COLUMNS.map((c) => c[0]).join(',');

  const today = localDate(Date.now() / 1000, station.timezone);
  let from = $state(shift('day', today, -6));
  let to = $state(today);
  let sort = $state('ts');
  let dir = $state('desc');
  let page = $state(0);
  let result = $state.raw(null);
  let exporting = $state(false);
  let message = $state('');

  const t = $derived(translator(station.language));
  const points = $derived(t('compass').split(','));
  const valid = $derived(!!from && !!to && from <= to);
  const range = () => ({ from: Math.round(midnight(from, station.timezone)),
    to: Math.round(midnight(shift('day', to, 1), station.timezone)) });

  let request = 0;
  $effect(() => {
    if (!valid) return;
    const id = ++request;
    getJson('archive/records', { ...range(), fields: FIELDS, sort, dir, offset: page * PAGE,
      limit: PAGE }).then(
      (r) => { if (id === request) { result = r; message = ''; } },
      () => { if (id === request) message = t('failed'); });
  });

  function order(field) {
    dir = sort === field && dir === 'desc' ? 'asc' : 'desc';
    sort = field;
    page = 0;
  }

  const unit = ([field, , kind]) => (kind ? unitOf(kind, station.units)
    : { hum_out: '%', solar_wm2: 'W/m²', wind_dir_deg: '°' }[field] ?? '');
  const converted = (row, [field, , kind]) => {
    const value = kind ? convert(row[field], kind, station.units).value : row[field];
    return value == null ? null : Math.round(value * 100) / 100;
  };
  const cell = (row, column) => {
    const [field, , kind, digits] = column;
    if (field === 'wind_dir_deg') {
      return row[field] == null ? '—' : points[Math.round(row[field] / 45) % 8];
    }
    const precision = digits ?? (kind === 'rain' ? (station.units === 'imperial' ? 2 : 1)
      : station.units === 'imperial' ? 2 : 0);
    return number(converted(row, column), precision, station.language);
  };
  const when = (ts) => new Intl.DateTimeFormat(station.language, { timeZone: station.timezone,
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
    .format(new Date(ts * 1000));

  async function exportCsv() {
    exporting = true;
    message = '';
    try {
      const rows = [];
      let total = 1;
      while (rows.length < total) {
        const r = await getJson('archive/records', { ...range(), fields: FIELDS, sort: 'ts',
          dir: 'asc', offset: rows.length, limit: 1000 });
        total = r.filtered;
        if (total > EXPORT_LIMIT) { message = t('tooMany'); return; }
        if (!r.rows.length) break;
        rows.push(...r.rows);
      }
      const header = [t('date'), ...COLUMNS.map((c) => `${t(c[1])} ${unit(c)}`.trim())];
      download(`archive_${from}_${to}.csv`, toCsv(header,
        rows.map((row) => [when(row.ts), ...COLUMNS.map((c) => converted(row, c))]),
        station.language));
    } catch {
      message = t('failed');
    } finally {
      exporting = false;
    }
  }
</script>

<div class="between">
  <div>
    {t('from')} <input type="date" bind:value={from} max={to} onchange={() => (page = 0)} />
    {t('to')} <input type="date" bind:value={to} min={from} max={today}
      onchange={() => (page = 0)} />
  </div>
  <div class="tabs">
    <button disabled={exporting || !valid || !result?.filtered} onclick={exportCsv}>
      {exporting ? `${t('loading')}…` : 'CSV'}
    </button>
  </div>
</div>
{#if message}<p class="status off">{message}</p>{/if}

<section class="card chart">
  {#if result?.rows.length}
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th><button class="link" onclick={() => order('ts')}>{t('date')}
              {sort === 'ts' ? (dir === 'asc' ? '↑' : '↓') : ''}</button></th>
            {#each COLUMNS as c}
              <th><button class="link" onclick={() => order(c[0])}>{t(c[1])} {unit(c)}
                {sort === c[0] ? (dir === 'asc' ? '↑' : '↓') : ''}</button></th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each result.rows as row (row.ts)}
            <tr>
              <td>{when(row.ts)}</td>
              {#each COLUMNS as c}<td>{cell(row, c)}</td>{/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <div class="between">
      <span class="detail">{result.filtered} {t('records')}</span>
      <div class="tabs">
        <button aria-label={t('previous')} disabled={page === 0} onclick={() => page--}>‹</button>
        <strong>{page + 1} / {Math.ceil(result.filtered / PAGE)}</strong>
        <button aria-label={t('next')} disabled={(page + 1) * PAGE >= result.filtered}
          onclick={() => page++}>›</button>
      </div>
    </div>
  {:else}
    <p class="detail">{result ? t('noData') : `${t('loading')}…`}</p>
  {/if}
</section>
