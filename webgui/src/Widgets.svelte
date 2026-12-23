<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { translator } from './lib/i18n.js';
  import { CHOICES, WIDGETS, embedCode, widgetHash } from './lib/widget.js';

  let { station } = $props();

  const base = `${location.origin}${location.pathname}`;
  let theme = $state('auto');
  let field = $state('temp');
  let copied = $state(null);
  const t = $derived(translator(station.language));
  const LABELS = {
    auto: 'themeAuto', day: 'themeDay', night: 'themeNight',
    temp: 'tempShort', wind: 'windShort', rain: 'rainShort', pressure: 'pressureShort',
  };
  const names = { compact: 'compact', full: 'fullWidget', chart: 'last24' };

  async function copy(name, code) {
    try {
      await navigator.clipboard.writeText(code);
      copied = name;
    } catch {
      copied = null; // no clipboard over plain HTTP: the code can still be selected
    }
  }
</script>

<div class="tabs">
  {#each CHOICES.theme as choice}
    <button aria-pressed={theme === choice} onclick={() => (theme = choice)}>
      {t(LABELS[choice])}
    </button>
  {/each}
</div>
<p class="detail">{t('widgetHelp')}</p>

{#each Object.keys(WIDGETS) as name}
  {@const widget = { name, theme, field }}
  {@const code = embedCode(base, widget)}
  <section class="card chart">
    <div class="between">
      <strong>{t(names[name])}</strong>
      <button class="theme" onclick={() => copy(name, code)}>
        {copied === name ? t('copied') : t('copy')}
      </button>
    </div>
    {#if name === 'chart'}
      <div class="tabs">
        {#each CHOICES.field as choice}
          <button aria-pressed={field === choice} onclick={() => (field = choice)}>
            {t(LABELS[choice])}
          </button>
        {/each}
      </div>
    {/if}
    {#key widgetHash(widget)}
      <iframe src={`${base}${widgetHash(widget)}`} width={WIDGETS[name].width}
        height={WIDGETS[name].height} title={t(names[name])}></iframe>
    {/key}
    <pre class="code">{code}</pre>
  </section>
{/each}
