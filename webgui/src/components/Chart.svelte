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
  let theme = $state(0); // bumped when the device switches between light and dark

  onMount(() => {
    chart = init(element);
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    const scheme = window.matchMedia('(prefers-color-scheme: dark)');
    const repaint = () => theme++;
    scheme.addEventListener('change', repaint);
    return () => {
      scheme.removeEventListener('change', repaint);
      observer.disconnect();
      chart.dispose();
    };
  });

  $effect(() => {
    if (!chart) return;
    theme; // redraw with the colors of the new theme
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
