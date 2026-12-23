<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { BarChart, LineChart } from 'echarts/charts';
  import { GridComponent, TooltipComponent } from 'echarts/components';
  import { init, use } from 'echarts/core';
  import { CanvasRenderer } from 'echarts/renderers';
  import { onMount } from 'svelte';
  import { localTime } from '../lib/time.js';

  use([BarChart, LineChart, GridComponent, TooltipComponent, CanvasRenderer]);

  // points: [[epoch seconds, value or null], ...]
  let { points, unit, timeZone, language, bars = false } = $props();
  let element;
  let chart = $state.raw(null);

  onMount(() => {
    chart = init(element);
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => { observer.disconnect(); chart.dispose(); };
  });

  $effect(() => {
    if (!chart) return;
    const css = getComputedStyle(element);
    const color = (name) => css.getPropertyValue(name).trim();
    const time = (ms) => localTime(ms / 1000, timeZone, language);
    chart.setOption({
      animation: false,
      grid: { left: 48, right: 12, top: 16, bottom: 28 },
      tooltip: {
        trigger: 'axis',
        formatter: ([p]) => `${time(p.value[0])}<br><b>${p.value[1] ?? '—'}</b> ${unit}`,
      },
      xAxis: { type: 'time', axisLabel: { color: color('--soft'), formatter: time } },
      yAxis: {
        type: 'value', scale: !bars, axisLabel: { color: color('--soft') },
        splitLine: { lineStyle: { color: color('--line') } },
      },
      series: [{
        type: bars ? 'bar' : 'line', showSymbol: false, color: color('--accent'),
        data: points.map(([ts, v]) => [ts * 1000, v]),
      }],
    }, true);
  });
</script>

<div class="plot" bind:this={element}></div>
