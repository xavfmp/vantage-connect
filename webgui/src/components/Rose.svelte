<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { BarChart } from 'echarts/charts';
  import { LegendComponent, PolarComponent, TooltipComponent } from 'echarts/components';
  import { init, use } from 'echarts/core';
  import { CanvasRenderer } from 'echarts/renderers';
  import { onMount } from 'svelte';
  import { convert, unitOf } from '../lib/units.js';

  use([BarChart, LegendComponent, PolarComponent, TooltipComponent, CanvasRenderer]);

  // rose: the answer of /api/windrose; points: the eight compass names
  let { rose, points, units } = $props();
  let element;
  let chart = $state.raw(null);
  let theme = $state(0);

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
    theme;
    const css = getComputedStyle(element);
    const color = (name) => css.getPropertyValue(name).trim();
    const speed = (ms) => Math.round(convert(ms, 'wind', units).value);
    const bounds = rose.bounds.map(speed);
    const unit = unitOf('wind', units);
    const names = [`< ${bounds[0]} ${unit}`,
      ...bounds.slice(1).map((b, i) => `${bounds[i]}–${b}`), `≥ ${bounds.at(-1)}`];
    chart.setOption({
      animation: false,
      polar: { radius: '62%', center: ['50%', '44%'] },
      legend: { bottom: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: color('--soft') } },
      tooltip: { valueFormatter: (v) => `${v} %` },
      angleAxis: {
        type: 'category', startAngle: 101.25, // first sector (north) centred at the top
        data: Array.from({ length: 16 }, (_, i) => (i % 2 ? ' '.repeat(i) : points[i / 2])),
        axisLabel: { color: color('--soft') }, axisLine: { lineStyle: { color: color('--line') } },
      },
      radiusAxis: { axisLabel: { show: false }, axisTick: { show: false },
        axisLine: { show: false }, splitLine: { lineStyle: { color: color('--line') } } },
      series: names.map((name, i) => ({
        name, type: 'bar', stack: 'wind', coordinateSystem: 'polar',
        color: color('--accent'), itemStyle: { opacity: 0.25 + (0.75 * i) / (names.length - 1) },
        data: rose.sectors.map((s) =>
          rose.total ? Math.round((1000 * s[i]) / rose.total) / 10 : 0),
      })),
    }, true);
  });
</script>

<div class="plot" bind:this={element}></div>
