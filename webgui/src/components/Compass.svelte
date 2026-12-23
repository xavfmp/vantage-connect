<!-- SPDX-License-Identifier: 0BSD -->
<script>
  let { direction = null, points } = $props();
  // direction is where the wind comes from, clockwise from north
</script>

<svg width="84" height="84" viewBox="0 0 84 84" role="img"
  aria-label={direction == null ? '—' : `${Math.round(direction)}°`}>
  <circle cx="42" cy="42" r="34" fill="none" stroke="var(--line)" stroke-width="2" />
  <g font-size="11" fill="var(--soft)" text-anchor="middle">
    <text x="42" y="19">{points[0]}</text><text x="69" y="46">{points[2]}</text>
    <text x="42" y="73">{points[4]}</text><text x="15" y="46">{points[6]}</text>
  </g>
  {#if direction != null}
    <path d="M42 20 L48 46 L42 41 L36 46 Z" fill="var(--accent)"
      transform="rotate({direction} 42 42)" />
  {/if}
</svg>
