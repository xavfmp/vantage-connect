// SPDX-License-Identifier: 0BSD
// Relative URLs: the page and the API share an origin (nginx or the Vite dev server relays /api/).
export async function getJson(path, params) {
  const query = params ? `?${new URLSearchParams(params)}` : '';
  const response = await fetch(`api/${path}${query}`);
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

// Live observations; EventSource reconnects on its own. Returns a function that stops it.
export function subscribe(onObservation) {
  const source = new EventSource('api/stream');
  source.addEventListener('observation', (e) => onObservation(JSON.parse(e.data)));
  return () => source.close();
}
