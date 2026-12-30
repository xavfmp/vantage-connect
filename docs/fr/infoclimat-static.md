<!-- translated-from: docs/infoclimat-static.md a92e07271e6ab7261d29d2c814ddc8aafeb8218a -->
# Publication « StatIC » vers Infoclimat

vantage-connect peut alimenter le [réseau StatIC](https://www.infoclimat.fr/stations/static.php) de
l'association Infoclimat : toutes les `STATIC_INTERVAL_S` secondes (calées sur l'horloge, une minute
après l'échéance pour inclure le dernier relevé), il construit un fichier texte `cle=valeur` à partir
de l'archive, l'écrit dans `STATIC_PATH` et l'envoie par FTP sous le nom `static.txt`.

## Mise en place

```ini
STATIC_ENABLED=true
STATIC_STATION_ID=votre-identifiant
STATIC_PATH=/data/StatIC.txt
STATIC_FTP_USER=votre-utilisateur-ftp
STATIC_FTP_PASSWORD=votre-mot-de-passe-ftp
```

Laissez `STATIC_FTP_USER` vide pour produire le fichier sans l'envoyer (pratique pour le vérifier).
Désactivez la publication sur toute instance de test.

## Fonctionnement

- L'heure de référence est celle du dernier relevé. Des données de plus de 20 minutes sont écrites
  mais pas envoyées.
- Dates et heures en **UTC**. Unités : °C, hPa, km/h, mm, mm/h.
- « Aujourd'hui » et « cette année » commencent à minuit, heure locale (`STATION_TZ`).
- Vent sur 10 minutes : vitesse moyenne, rafale maximale, moyenne vectorielle de la direction (vide
  sans vent). Cumuls de pluie sur la dernière heure, le jour et l'année ; températures minimale et
  maximale du jour et intensité de pluie maximale, avec leurs heures.
- Une valeur manquante reste vide. Un envoi en échec est journalisé et retenté à l'échéance suivante ;
  il ne perturbe jamais la collecte.
- Le FTP n'est pas chiffré : c'est ce que propose le réseau StatIC.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
