<!-- translated-from: docs/realtime-txt.md cc0714f61fdd1532129926fdbf876a26bf536716 -->
# realtime.txt

Avec `REALTIME_TXT_ENABLED=true`, vantage-connect réécrit un `realtime.txt` au format Cumulus après
chaque mesure. Le format et les valeurs calculées suivent l'extension WeeWX **Cumulus RealTime**
(`user.crt`, v0.23) : les sites qui lisent ce fichier continuent de fonctionner. Le code est une
réécriture indépendante, sans code de WeeWX.

## Mise en place

1. Renseignez `STATION_LATITUDE`, `STATION_LONGITUDE` et `ELEVATION_M` (la même altitude que dans
   WeeWX donne des bases de nuages et des rayonnements identiques).
2. Montez dans `docker-compose.yml` le **dossier** qui recevra le fichier (pas le fichier : il est
   remplacé par renommage, ce qui échoue sur un fichier monté seul).
3. Mettez `REALTIME_TXT_ENABLED=true` et `REALTIME_TXT_PATH=/realtime/realtime.txt`.

Le fichier n'est écrit qu'après le rattrapage des archives. Une erreur d'écriture est journalisée
(une fois par minute au plus) et n'interrompt jamais la collecte.

## Format

58 champs séparés par des espaces, unités fixes : km/h, °C, mb, mm, m. Une valeur manquante s'écrit
`REALTIME_TXT_NONE` (`NULL`). La date est en `jj/mm/aa`, l'heure est celle de la station.

| # | Champ | # | Champ |
|---|---|---|---|
| 1-2 | date, heure | 30 | heure de la température minimale |
| 3 | température extérieure | 31-32 | vent maximal du jour (moyen) et heure |
| 4 | humidité extérieure | 33-34 | rafale maximale du jour et heure |
| 5 | point de rosée (console) | 35-36 | pression maximale et heure |
| 6 | vent moyen sur 10 min | 37-38 | pression minimale et heure |
| 7 | vitesse du vent | 39 | chaîne de version |
| 8 | direction du vent (0 → 360) | 40 | toujours `0` |
| 9 | intensité de pluie | 41 | rafale maximale sur 10 min |
| 10 | pluie du jour | 42 | indice de chaleur (console) |
| 11 | pression | 43 | humidex |
| 12 | direction en point cardinal | 44 | indice UV |
| 13 | force Beaufort | 45 | évapotranspiration du jour (voir plus bas) |
| 14-17 | unités : vent, température, pression, pluie | 46 | rayonnement solaire |
| 18 | parcours du vent du jour (km) | 47 | direction moyenne sur 10 min |
| 19 | tendance de pression (3 h) | 48 | pluie de la dernière heure |
| 20-22 | pluie du mois, de l'année, d'hier | 49 | code de prévision (toujours `0`) |
| 23-24 | température et humidité intérieures | 50 | jour ou nuit (`1`/`0`) |
| 25 | refroidissement éolien (console) | 51 | contact capteur perdu (toujours `0`) |
| 26 | tendance de température (3 h) | 52 | point cardinal du champ 47 |
| 27-28 | température maximale du jour et heure | 53-54 | base des nuages et unité (`m`) |
| 29 | température minimale du jour | 55 | température apparente |
| | | 56 | heures depuis le lever (comme `user.crt` ; pas l'ensoleillement réel) |
| | | 57 | rayonnement maximal théorique (Ryan-Stolzenbach, transmission 0,8) |
| | | 58 | ensoleillé (rayonnement > 0,75 × champ 57) |

Remarques :

- Extrêmes du jour, cumuls de pluie, tendances et valeurs sur 10 minutes viennent des relevés
  d'archive (pas de 5 minutes), comme dans `user.crt`.
- Les champs 5, 25 et 42 reprennent les valeurs de la console en °F entiers converties en °C ; à
  défaut, ils sont calculés (rosée de Magnus, refroidissement NWS, indice de Rothfusz).
- Le champ 45 reproduit `user.crt`, qui additionne la colonne ET brute d'une base WeeWX métrique
  (en centimètres) en l'annonçant en mm : la valeur écrite est `sum(et_mm) / 10`.
- Le soleil est calculé par un modèle astronomique simplifié ; le champ 57 peut différer de pyephem
  d'environ 0,1 W/m².

## Comparer avec un vrai fichier WeeWX

```bash
python scripts/compare_realtime.py /data/vantage.db "<une ligne de votre realtime.txt WeeWX>" \
    --lat LAT --lon LON --alt ALTITUDE_M
```

Le script reconstruit la ligne au même instant depuis l'archive importée et affiche les champs côte à
côte. La base doit couvrir la période de la ligne de référence.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
