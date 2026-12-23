<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { onMount } from 'svelte';
  import Archives from './Archives.svelte';
  import Graphs from './Graphs.svelte';
  import Home from './Home.svelte';
  import Records from './Records.svelte';
  import Widgets from './Widgets.svelte';
  import { translator } from './lib/i18n.js';
  import { getJson } from './lib/api.js';
  import { applyMode, nextMode, readMode, saveMode } from './lib/theme.js';
  import { parseWidget } from './lib/widget.js';

  let station = $state(null);
  let hash = $state(location.hash);
  let mode = $state(readMode(globalThis.localStorage));
  const ICONS = { auto: '◐', day: '☀', night: '☾' };
  const toggle = () => {
    mode = nextMode(mode);
    saveMode(mode);
  };
  const PAGES = [
    { hash: '#/', name: 'home', view: Home },
    { hash: '#/graphs', name: 'graphs', view: Graphs },
    { hash: '#/records', name: 'recordsTab', view: Records },
    { hash: '#/archives', name: 'archives', view: Archives },
    { hash: '#/widgets', name: 'widgets', view: Widgets },
  ];
  const current = $derived(PAGES.find((p) => p.hash === hash) ?? PAGES[0]);
  const widget = $derived(parseWidget(hash));
  // an embedded widget takes its settings from the address, not from the visitor's choice
  const shown = $derived(station && widget
    ? { ...station, language: widget.lang ?? station.language,
      units: widget.units ?? station.units }
    : station);
  const t = $derived(translator(station?.language));

  $effect(() => {
    applyMode(widget ? widget.theme : mode);
    document.body.classList.toggle('widget', widget != null);
  });

  onMount(() => {
    let timer;
    const load = async () => {
      try {
        station = await getJson('station');
        document.documentElement.lang = station.language;
        if (station.name) document.title = station.name;
      } catch {
        // the collector may still be starting
      }
      timer = setTimeout(load, station ? 3600_000 : 3000);
    };
    load();
    return () => clearTimeout(timer);
  });
</script>

<svelte:window onhashchange={() => (hash = location.hash)} />

<main>
  {#if shown && widget}
    {#key hash}
      <Home station={shown} view={widget.name} field={widget.field} />
    {/key}
  {:else if station}
    <header>
      <h1>{station.name || 'vantage-connect'}</h1>
      <nav>
        {#each PAGES as p (p.hash)}
          <a href={p.hash} aria-current={p === current ? 'page' : undefined}>{t(p.name)}</a>
        {/each}
      </nav>
      <button class="theme" onclick={toggle} title={t('theme')}>
        {ICONS[mode]} {t({ auto: 'themeAuto', day: 'themeDay', night: 'themeNight' }[mode])}
      </button>
    </header>
    <current.view {station} />
  {:else}
    <p class="detail">…</p>
  {/if}
</main>
