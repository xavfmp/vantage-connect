<!-- translated-from: docs/migrating-from-weewx.md cfa54fc1b404633c25eb3f2ecfd68b2ba309511f -->
# Migrer depuis WeeWX

vantage-connect a son propre schéma et ne lit pas la base WeeWX en fonctionnement. La migration est
un import unique suivi d'une bascule.

## 1. Importer l'historique

L'outil lit la table `archive` de WeeWX dans MySQL/MariaDB (en lecture seule) et écrit la base
SQLite. Sauvegardez d'abord les deux bases.

```bash
docker compose run --rm app vantage-connect import-weewx \
    --host DB_HOST --user USER --database weewx --dry-run      # rien n'est écrit
docker compose run --rm app vantage-connect import-weewx \
    --host DB_HOST --user USER --database weewx
```

Options : `--port` (3306), `--table` (`archive`), `--db-path`, `--password` (ou `WEEWX_DB_PASSWORD`).
Il affiche les nombres `read / converted / inserted / skipped` et les dates du premier et du dernier
relevé. On peut le relancer sans risque : les relevés existants sont conservés. Les unités sont
converties selon le `usUnits` de chaque ligne (1 = US, 16 = METRIC avec km/h, cm et mbar,
17 = METRICWX). Les lignes au `usUnits` inconnu sont ignorées et comptées.

### Facultatif : nettoyer l'historique importé

L'import copie fidèlement vos données, défauts compris. Si le pluviomètre a été en panne, WeeWX a pu
enregistrer des zéros : l'API annoncerait « pas de pluie » au lieu de « pas de donnée ».
`scripts/clean_history.py` remplace des valeurs par NULL (aucune ligne n'est supprimée) :

```bash
python scripts/clean_history.py /data/vantage.db \
    --rain-valid-from 2024-01-01T00:00 --max-rain-rate 500            # essai : comptage seul
python scripts/clean_history.py /data/vantage.db \
    --rain-valid-from 2024-01-01T00:00 --max-rain-rate 500 --apply    # écriture
```

Choisissez la date d'après vos données. `--max-rain-rate` supprime les parasites du pluviomètre (une
intensité sans pluie dans le même relevé). Sauvegardez la base auparavant.

## 2. Basculer

L'enregistreur n'accepte qu'un client : les deux logiciels ne peuvent pas tourner ensemble.

1. Arrêtez WeeWX : `systemctl disable --now weewx`.
2. Démarrez vantage-connect : `docker compose up -d`. Il récupère ce que la console a en mémoire
   (environ 9 jours) et comble le trou depuis le dernier relevé importé.
3. Comparez `/api/current` avec l'écran de la console.

Retour arrière : `docker compose down`, puis redémarrez WeeWX (il récupère le trou dans la console).

## Ce qui n'est pas remplacé

Les envois autres que ceux de [uploads.md](uploads.md) et d'[Infoclimat](infoclimat-static.md)
(StationRegistry, CWOP…) et les thèmes WeeWX : l'[interface web](webgui.md) les remplace. Le
`realtime.txt` de Cumulus est pris en charge, voir [realtime-txt.md](realtime-txt.md).

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
