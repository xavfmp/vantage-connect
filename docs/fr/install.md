<!-- translated-from: docs/install.md 3b86a52864bf5514e6cf1fd29fb21795a547589e -->
# Installation à partir des images publiées

Il faut Docker avec l'extension Compose, sur un PC (amd64) ou un Raspberry Pi 64 bits (arm64), et un
accès réseau à l'enregistreur WeatherLinkIP. Ni code source, ni compilation.

> **L'enregistreur n'accepte qu'un client TCP à la fois.** Arrêtez d'abord WeeWX (ou tout autre
> logiciel qui interroge la station).

## 1. Récupérer les deux fichiers

```bash
mkdir vantage-connect && cd vantage-connect
curl -fLO https://raw.githubusercontent.com/xavfmp/vantage-connect/main/examples/compose.yml
curl -fL -o .env https://raw.githubusercontent.com/xavfmp/vantage-connect/main/.env.example
```

## 2. Décrire votre station

Modifiez `.env` : au minimum `STATION_HOST`, `STATION_TZ`, `ELEVATION_M` et `RAIN_CLICK_MM`. Utiles
pour l'interface : `STATION_NAME`, `WEB_LANGUAGE` (`fr`), `WEB_UNITS`, `STATION_LATITUDE` et
`STATION_LONGITUDE`. Tous les réglages sont dans le [README](../../README.fr.md#configuration).

## 3. Démarrer

```bash
docker compose up -d
docker compose logs -f app
```

- Interface web : `http://HOTE:8080`
- API : `http://HOTE:8000` (documentation sur `/docs`, état sur `/api/health`)

Le premier démarrage télécharge les archives de la console (environ 9 jours), ce qui prend quelques
minutes ; le direct s'affiche pendant ce temps. La base est `./data/vantage.db`.

Il n'y a pas d'authentification : n'exposez pas ces ports tels quels sur internet. Placez un proxy
inverse devant (voir [webgui.md](webgui.md)).

## Mettre à jour

```bash
docker compose pull && docker compose up -d
```

Pour rester sur une version donnée, mettez `VANTAGE_VERSION=0.1.0` dans `.env`. Sauvegardez d'abord
la base : copiez `data/` pendant que le collecteur est arrêté.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
