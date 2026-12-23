// SPDX-License-Identifier: 0BSD
import { mount } from 'svelte';
import App from './App.svelte';
import './app.css';
import { applyMode, readMode } from './lib/theme.js';

applyMode(readMode(globalThis.localStorage));
mount(App, { target: document.getElementById('app') });
