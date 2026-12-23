// SPDX-License-Identifier: 0BSD
// Day / night display. "auto" follows the device; "day" and "night" force a theme
// through the data-theme attribute of the document (see app.css).
const MODES = ['auto', 'day', 'night'];
const KEY = 'theme';
const EVENT = 'themechange';

export const nextMode = (mode) => MODES[(MODES.indexOf(mode) + 1) % MODES.length];

export function readMode(storage) {
  try {
    const mode = storage.getItem(KEY);
    return MODES.includes(mode) ? mode : 'auto';
  } catch {
    return 'auto'; // private browsing may refuse storage
  }
}

export function applyMode(mode) {
  const root = document.documentElement;
  if (mode === 'auto') delete root.dataset.theme;
  else root.dataset.theme = mode;
  window.dispatchEvent(new Event(EVENT));
}

export function saveMode(mode) {
  try {
    localStorage.setItem(KEY, mode);
  } catch {
    // the choice then only lasts until the page is closed
  }
  applyMode(mode);
}

// Calls repaint when the colors change, for canvases that read them once.
export function onThemeChange(repaint) {
  const scheme = window.matchMedia('(prefers-color-scheme: dark)');
  scheme.addEventListener('change', repaint);
  window.addEventListener(EVENT, repaint);
  return () => {
    scheme.removeEventListener('change', repaint);
    window.removeEventListener(EVENT, repaint);
  };
}
