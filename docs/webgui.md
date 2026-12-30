# Web interface

A separate container (`webgui/`, nginx) serving a Svelte application. It only uses the
[HTTP API](api.md): nginx relays `/api/` to the collector, so no CORS setting is needed.

```bash
docker compose up -d     # collector + web interface, then open http://HOST:8080
```

| Setting (`.env`) | Default | |
|---|---|---|
| `STATION_NAME` | empty | title of the page |
| `WEB_LANGUAGE` | `en` | `en` or `fr` |
| `WEB_UNITS` | `metric` | `metric` or `imperial` |
| `WEB_PORT` | `8080` | published port |
| `STATION_LATITUDE`, `STATION_LONGITUDE` | unset | needed for sunrise and sunset |

Four pages: the live conditions; records (today, month, year, all time) with a month-by-month
report of any year; the archive as a sortable table; and graphs (24 h, 7 days, month, year or chosen dates) with an
optional comparison to the year before and a wind rose. Reports and archive records can be downloaded
as CSV (semicolon and decimal comma in French).

![Live conditions: temperature, wind, rain, pressure, humidity, sun and the last 24 hours](screenshots/live.en.webp)

![Graphs over 24 hours: temperature, rain, wind and wind rose](screenshots/graphs.en.webp)

![All-time records and month-by-month report of the year](screenshots/records.en.webp)

The page shows times in the station's time zone, follows the device's light or dark theme (a button
forces day or night, remembered by the browser), and
works behind a reverse proxy, including under a sub-path. For a proxy of your own, disable response
buffering on `/api/stream`. Anyone who can reach the port sees the data, including the station's
position returned by `/api/station`: there is no authentication.

## Widgets

The **Widgets** page shows each widget with the line to paste into another site:

```html
<iframe src="https://example.org/vantage/#/widget/compact" width="320" height="130"
        style="border:0" loading="lazy" title="Weather"></iframe>
```

![Widgets page: each widget with the line to paste into a site](screenshots/widgets.en.webp)

| Widget | Content |
|--------|---------|
| `compact` | temperature, wind, rain today, time of the observation |
| `full` | all the current measurements |
| `chart` | the last 24 hours of one measurement |

Settings go in the address: `theme=auto|day|night`, `lang=en|fr`, `units=metric|imperial` and,
for `chart`, `field=temp|wind|rain|pressure`. Unknown values fall back to the station's settings.
The embedding site must be able to reach the interface, over HTTPS if the site uses HTTPS, and
no proxy in between may forbid framing (`X-Frame-Options`, `frame-ancestors`).

## Development

```bash
cd webgui
npm install
npm test
VANTAGE_URL=http://127.0.0.1:8000 npm run dev   # against a running collector
```
