<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { onMount } from 'svelte';
  import Graphs from './Graphs.svelte';
  import Home from './Home.svelte';
  import { translator } from './lib/i18n.js';
  import { getJson } from './lib/api.js';

  let station = $state(null);
  let page = $state(location.hash);
  const t = $derived(translator(station?.language));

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

<svelte:window onhashchange={() => (page = location.hash)} />

<main>
  {#if station}
    <header>
      <h1>{station.name || 'vantage-connect'}</h1>
      <nav>
        <a href="#/" aria-current={page === '#/graphs' ? undefined : 'page'}>{t('home')}</a>
        <a href="#/graphs" aria-current={page === '#/graphs' ? 'page' : undefined}>{t('graphs')}</a>
      </nav>
    </header>
    {#if page === '#/graphs'}<Graphs {station} />{:else}<Home {station} />{/if}
  {:else}
    <p class="detail">…</p>
  {/if}
</main>
