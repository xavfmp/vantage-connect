<!-- translated-from: docs/api.md aa51ec923014c0d844986723be3fa3d5cf3f8bf0 -->
# API HTTP

Adresse de base : `http://HOTE:8000`. Toutes les routes sont en `GET` et renvoient du JSON, sauf
`/api/stream`. La documentation OpenAPI est sur `/docs`. CORS est ouvert aux origines de
`CORS_ORIGINS`.

Unités fixes : températures en °C, pression en hPa, vent en m/s, pluie en mm, rayonnement en W/m².

## `GET /api/station`

Identité de la station et préférences d'affichage, pour les interfaces.

```json
{"name": "Harbour", "language": "en", "units": "metric", "timezone": "Europe/Paris",
 "latitude": 45.0, "longitude": 3.0, "sunrise": 1798014000, "sunset": 1798045000}
```

Réglés par `STATION_NAME`, `WEB_LANGUAGE` (`en`, `fr`) et `WEB_UNITS` (`metric`, `imperial`) : ce
sont des indications pour l'interface, l'API garde les unités ci-dessus. `sunrise` et `sunset` sont
ceux du jour, et valent `null` sans `STATION_LATITUDE` / `STATION_LONGITUDE`.

## `GET /api/current`

Dernière mesure (LOOP et LOOP2 réunis) avec les valeurs calculées.

```json
{"ts": 1766395384, "age_s": 0.9, "values": {
  "temp_out_c": 8.2, "temp_in_c": 21.3, "hum_out": 85, "hum_in": 40,
  "pressure_hpa": 1005.6, "wind_speed_ms": 8.5, "wind_dir_deg": 329.0,
  "wind_avg_10min_ms": 6.1, "wind_gust_ms": 12.1,
  "rain_rate_mmh": 0.0, "rain_day_mm": 0.6, "uv_index": 0.0, "solar_wm2": 74,
  "console_dew_point_c": 6.1, "console_heat_index_c": 8.3, "console_wind_chill_c": 3.3,
  "dew_point_c": 5.8, "heat_index_c": null, "wind_chill_c": 3.0}}
```

`age_s` est l'âge de la mesure. Un capteur absent vaut `null`. Les valeurs `console_*` sont celles
calculées par la console (°F entiers convertis) ; `dew_point_c`, `heat_index_c` et `wind_chill_c`
sont calculées par vantage-connect. Renvoie `503` tant qu'aucune mesure n'est arrivée.

## `GET /api/stream`

Server-Sent Events : un événement `observation` par mesure, avec `data` =
`{"ts": ..., "values": {...}}` (mêmes `values` que `/api/current`). Un client lent perd ses plus
anciens événements ; il ne ralentit jamais la collecte.

```js
new EventSource("/api/stream").addEventListener("observation", e => console.log(JSON.parse(e.data)));
```

## `GET /api/archive`

| Paramètre | Défaut | Rôle |
|---|---|---|
| `from`, `to` | 24 dernières heures | ISO 8601 (fuseau de la station sans décalage indiqué) ou epoch en secondes |
| `fields` | tous | Colonnes séparées par des virgules : `temp_out_c, temp_in_c, hum_out, hum_in, pressure_hpa, wind_speed_ms, wind_gust_ms, wind_dir_deg, rain_mm, rain_rate_mmh, uv_index, solar_wm2, et_mm`, et les calculées `dew_point_c` et `apparent_temp_c` |
| `interval` | `raw` | `raw` (relevés), `5m`, `30m`, `1h` ou `1d` (jours à partir de minuit, heure de la station) |

Agrégation : la pluie est additionnée, les rafales et l'intensité prennent le maximum, la direction
du vent est une moyenne vectorielle, le reste est moyenné. Limites : 3660 jours en `1d`, 366 jours
pour les autres pas (`400` au-delà). Avec une agrégation, les champs calculés le sont à partir des
moyennes de chaque période.

```json
{"fields": ["temp_out_c", "rain_mm"], "rows": [{"ts": 1782900000, "temp_out_c": 17.4, "rain_mm": 0.0}]}
```

`ts` est un epoch UTC ; pour un relevé brut, il marque la fin de l'intervalle.

## `GET /api/stats`

Extrêmes (avec leur date), moyenne et somme par période du calendrier.

| Paramètre | Défaut | Rôle |
|---|---|---|
| `interval` | `all` | `day`, `month`, `year` ou `all` (records absolus) |
| `fields` | tous | Colonnes d'archive, enregistrées ou calculées |
| `from`, `to` | toute l'archive | Relevés tels que `from < ts <= to` |

```bash
curl 'localhost:8000/api/stats?interval=year&fields=temp_out_c,rain_mm'
```

```json
{"interval": "year", "fields": ["temp_out_c", "rain_mm"], "periods": [
  {"start": 1735686000, "date": "2025-01-01", "stats": {
    "temp_out_c": {"min": -3.2, "min_ts": 1736745000, "max": 34.1, "max_ts": 1751371200,
                   "avg": 12.3, "sum": 1290000.0, "count": 104898},
    "rain_mm": {"min": 0.0, "min_ts": 1735686300, "max": 7.2, "max_ts": 1749851400,
                "avg": 0.004, "sum": 448.6, "count": 104870}}}]}
```

- Les périodes suivent le fuseau de la station (heure d'été comprise). Un relevé est daté de la fin
  de son intervalle : celui de minuit appartient à la veille.
- Les périodes sans relevé sont omises ; un champ sans valeur a `count: 0` et des statistiques
  `null`.
- `min_ts`/`max_ts` indiquent la première fois que la valeur a été atteinte. `wind_dir_deg` n'a que
  `avg` (moyenne vectorielle) et `count`.
- `sum` a un sens pour `rain_mm` et `et_mm`.
- Les résultats sont mis en cache jusqu'au relevé suivant.

## `GET /api/archive/records`

Une page de relevés pour un tableau : `{"total", "filtered", "rows"}`.

| Paramètre | Défaut | Rôle |
|---|---|---|
| `offset`, `limit` | `0`, `10` | Position et taille de la page (1000 au plus) |
| `sort`, `dir` | `ts`, `desc` | Une colonne enregistrée ou `ts` ; `asc` ou `desc`. Valeurs manquantes en dernier |
| `fields` | tous | Colonnes d'archive, enregistrées ou calculées |
| `from`, `to` | toute l'archive | Relevés tels que `from < ts <= to` |

## `GET /api/windrose`

Fréquence des directions du vent entre `from` et `to` (par défaut les 24 dernières heures).

```json
{"from": 1782856800, "to": 1782943200, "total": 288, "calm": 12, "bounds": [3, 6, 10, 15],
 "sectors": [[4, 9, 1, 0, 0], "... 16 entrées, nord en premier, sens horaire"]}
```

Chaque secteur compte les relevés par classe de vitesse : sous `bounds[0]` m/s, ..., à partir de la
dernière borne. `calm` compte les relevés sous 0,5 m/s ; `total` les inclut.

## `GET /api/archive/latest`

Le dernier relevé avec toutes ses colonnes (`404` si l'archive est vide).

## `GET /api/health`

```json
{"connected": true, "last_error": null, "catching_up": false, "clock_drift_s": 0.4,
 "last_clock_sync": null, "clock_warning": null, "last_frame_age_s": 1.1,
 "db_ok": true, "last_archive_ts": 1766395200}
```

À utiliser pour la surveillance et les contrôles de santé des conteneurs.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
