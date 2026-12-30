<!-- translated-from: README.md 10b546da721d8b192abaddb25ea77b0e2ff37293 -->
# vantage-connect

[English](README.md) · **Français**

Un collecteur léger, dans l'esprit de WeeWX, pour la **Davis Vantage Pro2 avec l'enregistreur
Ethernet (WeatherLinkIP)**. Il tourne sous Docker (un collecteur et une interface web facultative)
et fournit :

- les mesures en direct (LOOP/LOOP2) par HTTP et Server-Sent Events ;
- les archives de la console (DMPAFT), stockées dans SQLite et interrogeables par HTTP ;
- la mise à l'heure automatique de la console ;
- l'import d'un historique WeeWX MySQL ;
- une interface web : direct, graphiques, records, bilans et widgets à intégrer sur d'autres sites ;
- des envois facultatifs vers PWSWeather, Weather Underground, Windy et Infoclimat ;
- un `realtime.txt` facultatif au format Cumulus, compatible avec l'extension WeeWX `user.crt`.

Une seule famille de matériel est prise en charge (Vantage Pro2 / Vue avec WeatherLinkIP, port TCP
22222) et le projet reste volontairement petit : ni greffons, ni thèmes.

> **L'enregistreur n'accepte qu'un client TCP à la fois.** Arrêtez WeeWX (ou tout autre logiciel
> qui interroge la station) avant de démarrer vantage-connect, et inversement.

## Démarrage rapide

Avec les images publiées (détails dans [docs/fr/install.md](docs/fr/install.md)) :

```bash
mkdir vantage-connect && cd vantage-connect
curl -fLO https://raw.githubusercontent.com/xavfmp/vantage-connect/main/examples/compose.yml
curl -fL -o .env https://raw.githubusercontent.com/xavfmp/vantage-connect/main/.env.example
# modifiez .env : STATION_HOST, STATION_TZ, ELEVATION_M, RAIN_CLICK_MM
docker compose up -d
curl localhost:8000/api/health
```

Depuis les sources :

```bash
cp .env.example .env        # puis modifiez-le
docker compose up -d --build
```

La base SQLite est dans `./data/vantage.db` (sur un disque local, pas en NFS). Gardez l'horloge de
la machine synchronisée (NTP) : la console est réglée d'après elle.

Au premier démarrage, le collecteur télécharge les archives de la console (jusqu'à environ
2560 relevés, soit 9 jours à 5 minutes). L'enregistreur débite environ 500 octets/s : comptez
**quelques minutes**. Le direct reste disponible pendant ce temps (voir `catching_up` dans
`/api/health`).

## Configuration

Les réglages sont des variables d'environnement (ou un fichier `.env`). Voir
[`.env.example`](.env.example).

| Variable | Défaut | Rôle |
|---|---|---|
| `STATION_HOST` | obligatoire | Adresse de l'enregistreur |
| `STATION_PORT` | `22222` | Port TCP de l'enregistreur |
| `STATION_TZ` | obligatoire | Fuseau de l'horloge de la console (nom IANA) |
| `ELEVATION_M` | obligatoire | Altitude de la station en mètres |
| `DB_PATH` | `/data/vantage.db` | Fichier SQLite |
| `RAIN_CLICK_MM` | `0.2` | Pluviomètre : `0.2` mm ou `0.254` mm (0,01 in) par basculement |
| `LOOP_INTERVAL_S` | `2` | Secondes entre deux mesures en direct |
| `CLOCK_SYNC` | `true` | Mise à l'heure de la console |
| `CLOCK_CHECK_INTERVAL` | `14400` | Secondes entre deux contrôles de l'heure |
| `CLOCK_MAX_DRIFT` | `5` | Écart (s) qui déclenche une correction |
| `CORS_ORIGINS` | `[]` | Liste JSON des origines autorisées |
| `STATION_LATITUDE`, `STATION_LONGITUDE` | vides | Nécessaires à `realtime.txt` |
| `REALTIME_TXT_ENABLED` | `false` | Écrire `realtime.txt` |
| `REALTIME_TXT_PATH` | vide | Chemin du fichier dans le conteneur |
| `REALTIME_TXT_NONE` | `NULL` | Texte des valeurs manquantes |
| `REALTIME_TXT_VERSION` | `5.2.0` | Valeur du champ 39 |

La mise à l'heure n'a jamais lieu pendant un rattrapage d'archives ni à moins de 30 s d'une limite
d'intervalle. Un écart de plus d'une heure n'est pas corrigé automatiquement : il est signalé par
`clock_warning` dans `/api/health`.

### Ajustements

`CALIBRATION=wind*0.80, temp_out_c-0.3` corrige les mesures à leur arrivée : chaque entrée est une
mesure suivie d'un facteur, d'un décalage ou des deux (`pressure_hpa*1.01+0.5`). Mesures : `wind`
(toutes les vitesses de vent), `wind_speed_ms`, `wind_gust_ms`, `wind_avg_10min_ms`, `temp_out_c`,
`temp_in_c`, `hum_out`, `hum_in`, `pressure_hpa`, `uv_index`, `solar_wm2`. Ce sont les valeurs
corrigées qui sont enregistrées et publiées ; les données déjà en base ne changent pas, pas plus
que l'affichage de la console. La pluie ne peut pas être corrigée.

## Interface web

Disponible sur le port 8080 (`WEB_PORT`) : conditions en direct, 24 dernières heures, graphiques par
jour, semaine, mois ou année avec rose des vents, records, bilans annuels, archives avec export CSV,
bouton jour/nuit et [widgets](docs/fr/webgui.md#widgets). Voir [docs/fr/webgui.md](docs/fr/webgui.md).

![Interface web : conditions en direct et dernières 24 heures](docs/screenshots/live.fr.webp)

## API HTTP

La documentation interactive est servie sur `/docs` (OpenAPI). Détails dans
[docs/fr/api.md](docs/fr/api.md).

```bash
curl localhost:8000/api/current          # dernière mesure et valeurs calculées
curl -N localhost:8000/api/stream        # Server-Sent Events, un événement par mesure
curl 'localhost:8000/api/archive?from=2026-07-01&to=2026-07-02&fields=temp_out_c,rain_mm&interval=1h'
curl localhost:8000/api/archive/latest
curl localhost:8000/api/health
```

Les unités sont fixes : °C, hPa, m/s, mm, W/m².

## Importer un historique WeeWX

```bash
# 1. sauvegardez la base WeeWX, 2. essai à blanc, 3. import (accès en lecture seule)
docker compose run --rm app vantage-connect import-weewx --host DB_HOST --user USER --database weewx --dry-run
docker compose run --rm app vantage-connect import-weewx --host DB_HOST --user USER --database weewx
```

Le mot de passe vient de `--password` ou de `WEEWX_DB_PASSWORD`. L'import peut être relancé sans
risque et convertit les unités selon `usUnits`. Guide complet, bascule comprise :
[docs/fr/migrating-from-weewx.md](docs/fr/migrating-from-weewx.md).

## Documentation

- [Installation à partir des images](docs/fr/install.md)
- [Interface web et widgets](docs/fr/webgui.md)
- [API HTTP](docs/fr/api.md)
- [Envois vers les réseaux météo](docs/fr/uploads.md)
- [Publication Infoclimat](docs/fr/infoclimat-static.md)
- [`realtime.txt`](docs/fr/realtime-txt.md)
- [Migration depuis WeeWX](docs/fr/migrating-from-weewx.md)
- [Architecture](docs/fr/architecture.md)

## Développement

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
.venv/bin/python -m tests.fake_station --port 22222   # faux enregistreur, sans station
.venv/bin/python scripts/capture.py HOST              # capture de trames réelles (station libre)
```

Sauvegarde : `sqlite3 data/vantage.db "VACUUM INTO 'backup.db'"`.

## Limites

- Vantage Pro2 / Vue avec WeatherLinkIP uniquement : ni port série, ni USB.
- Envois limités à PWSWeather, Weather Underground, Windy et Infoclimat.
- Pas d'authentification : placez un proxy inverse devant avant toute exposition sur internet.
- `lost_sensor_contact` n'est pas disponible ; `realtime.txt` indique 0.

## Licence

[BSD Zero Clause License (0BSD)](LICENSE) : utilisez, copiez, modifiez et distribuez librement,
**sans même devoir citer l'auteur**. La documentation suit les mêmes conditions. Chaque fichier
source porte l'en-tête `SPDX-License-Identifier: 0BSD`.

L'écriture de `realtime.txt` reproduit le format de l'extension WeeWX Cumulus RealTime mais il
s'agit d'une implémentation indépendante, sans code de WeeWX.
