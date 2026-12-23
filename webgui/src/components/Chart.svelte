<!-- SPDX-License-Identifier: 0BSD -->
<script>
  import { BarChart, LineChart } from 'echarts/charts';
  import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
  import { init, use } from 'echarts/core';
  import { CanvasRenderer } from 'echarts/renderers';
  import { onMount } from 'svelte';
  import { label } from '../lib/time.js';

  use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

  // series: [{ name, points: [[epoch seconds, value or null]], tone, dashed, bars }]
  // tone: 'main', 'second' or 'soft'; from and to fix the time axis (defaults: the data)
  let { series, unit, timeZone, language, from = null, to = null } = $props();
  const TONES = { main: '--accent', second: '--second', soft: '--soft' };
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
    const first = series[0]?.points;
    const span = ((to ?? first?.at(-1)?.[0] ?? 0) - (from ?? first?.[0]?.[0] ?? 0)) / 86400;
    const legend = series.length > 1;
    chart.setOption({
      animation: false,
      grid: { left: 48, right: 12, top: legend ? 36 : 16, bottom: 28 },
      legend: legend ? { top: 0, textStyle: { color: color('--soft') } } : undefined,
      tooltip: {
        trigger: 'axis',
        formatter: (items) => [label(items[0].value[0] / 1000, timeZone, language, span, true),
          ...items.map((p) => `${p.marker}${p.seriesName} <b>${p.value[1] ?? '—'}</b> ${unit}`),
        ].join('<br>'),
      },
      xAxis: {
        type: 'time',
        min: from == null ? undefined : from * 1000,
        max: to == null ? undefined : to * 1000,
        axisLabel: { color: color('--soft'), hideOverlap: true,
          formatter: (ms) => label(ms / 1000, timeZone, language, span) },
      },
      yAxis: {
        type: 'value', scale: !series.some((s) => s.bars), axisLabel: { color: color('--soft') },
        splitLine: { lineStyle: { color: color('--line') } },
      },
      series: series.map((s) => ({
        name: s.name,
        type: s.bars ? 'bar' : 'line',
        showSymbol: false,
        color: color(TONES[s.tone ?? 'main']),
        lineStyle: { width: s.dashed ? 1.5 : 2, type: s.dashed ? 'dashed' : 'solid' },
        itemStyle: s.dashed ? { opacity: 0.45 } : undefined,
        data: s.points.map(([ts, v]) => [ts * 1000, v]),
      })),
    }, true);
  });
</script>

<div class="plot" bind:this={element}></div>
