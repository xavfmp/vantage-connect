<!-- translated-from: docs/uploads.md 3f77219e856955ae1c44b52088c7cdcc126f4c25 -->
# Envois vers les réseaux météo

Environ une minute après chaque multiple de 5 minutes, le dernier relevé est envoyé à chaque service
activé. Un relevé de plus de 20 minutes n'est jamais envoyé, un relevé accepté n'est pas renvoyé, et
un échec est journalisé puis retenté à l'échéance suivante (seul le dernier relevé : pas de
rattrapage). Tous les services sont désactivés par défaut.

| Service | Réglages | Où trouver les identifiants |
|---|---|---|
| PWSWeather | `PWSWEATHER_ENABLED`, `PWSWEATHER_STATION_ID`, `PWSWEATHER_PASSWORD` | votre compte pwsweather.com |
| Weather Underground | `WUNDERGROUND_ENABLED`, `WUNDERGROUND_STATION_ID`, `WUNDERGROUND_KEY` | wunderground.com, « My Devices » |
| Windy | `WINDY_ENABLED`, `WINDY_STATION_ID`, `WINDY_PASSWORD` | stations.windy.com, « My Stations » |

Données envoyées : température, humidité, point de rosée, pression au niveau de la mer, vitesse,
rafale et direction du vent, pluie de la dernière heure, rayonnement et UV ; s'ajoute la pluie depuis
minuit pour PWSWeather et Weather Underground. Les ajustements `CALIBRATION` sont déjà appliqués.

Ces services reçoivent les identifiants dans l'adresse de la requête ; vantage-connect n'écrit jamais
ces adresses dans ses journaux. Windy utilise son API v2 (la précédente s'arrête fin 2026). PWSWeather
et Weather Underground suivent le protocole répandu `updateweatherstation`.

Ces trois envois sont couverts par des tests mais n'ont pas encore été essayés avec de vrais comptes.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
