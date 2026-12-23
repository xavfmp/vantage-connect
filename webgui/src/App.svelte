<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { onMount } from 'svelte';
  import Home from './Home.svelte';
  import { getJson } from './lib/api.js';

  let station = $state(null);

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

<main>
  {#if station}<Home {station} />{:else}<p class="detail">…</p>{/if}
</main>
