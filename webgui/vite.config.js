// SPDX-License-Identifier: 0BSD
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [svelte()],
  base: './', // works behind a reverse proxy under a sub-path
  server: { proxy: { '/api': process.env.VANTAGE_URL ?? 'http://127.0.0.1:8000' } },
  build: { chunkSizeWarningLimit: 700 },
});
