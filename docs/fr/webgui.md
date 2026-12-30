<!-- translated-from: docs/webgui.md 689cee045bbf5856f35e4cf8543e006df0bf65df -->
# Interface web

Un conteneur séparé (`webgui/`, nginx) sert une application Svelte. Elle n'utilise que
l'[API HTTP](api.md) : nginx relaie `/api/` vers le collecteur, aucun réglage CORS n'est nécessaire.

```bash
docker compose up -d     # collecteur et interface, puis ouvrez http://HOTE:8080
```

| Réglage (`.env`) | Défaut | |
|---|---|---|
| `STATION_NAME` | vide | titre de la page |
| `WEB_LANGUAGE` | `en` | `en` ou `fr` |
| `WEB_UNITS` | `metric` | `metric` ou `imperial` |
| `WEB_PORT` | `8080` | port publié |
| `STATION_LATITUDE`, `STATION_LONGITUDE` | vides | pour le lever et le coucher du soleil |

Quatre pages de données : les conditions en direct ; les records (jour, mois, année, depuis le
début) avec le bilan mois par mois d'une année ; les archives en tableau triable ; les graphiques
(24 h, 7 jours, mois, année ou dates choisies) avec comparaison à l'année précédente et rose des
vents. Les bilans et les archives se téléchargent en CSV (point-virgule et virgule décimale en
français).

![Conditions en direct : température, vent, pluie, pression, humidité, soleil et dernières 24 heures](../screenshots/live.fr.webp)

![Graphiques sur 24 heures : température, pluie, vent et rose des vents](../screenshots/graphs.fr.webp)

![Records depuis le début et bilan mois par mois de l'année](../screenshots/records.fr.webp)

Les heures sont celles du fuseau de la station. La page suit le thème clair ou sombre de l'appareil
(un bouton force le jour ou la nuit, mémorisé par le navigateur) et fonctionne derrière un proxy
inverse, y compris dans un sous-chemin. Avec votre propre proxy, désactivez la mise en tampon sur
`/api/stream`. Toute personne qui atteint le port voit les données, y compris la position renvoyée
par `/api/station` : il n'y a pas d'authentification.

## Widgets

La page **Widgets** montre chaque widget avec la ligne à coller dans un autre site :

```html
<iframe src="https://example.org/vantage/#/widget/compact" width="320" height="130"
        style="border:0" loading="lazy" title="Weather"></iframe>
```

![Page Widgets : chaque widget avec la ligne à coller dans un site](../screenshots/widgets.fr.webp)

| Widget | Contenu |
|--------|---------|
| `compact` | température, vent, pluie du jour, heure du relevé |
| `full` | toutes les mesures actuelles |
| `chart` | les 24 dernières heures d'une mesure |

Les réglages se mettent dans l'adresse : `theme=auto|day|night`, `lang=en|fr`,
`units=metric|imperial` et, pour `chart`, `field=temp|wind|rain|pressure`. Une valeur inconnue
revient au réglage de la station. Le site hôte doit pouvoir atteindre l'interface, en HTTPS s'il est
lui-même en HTTPS, et aucun proxy ne doit interdire l'intégration (`X-Frame-Options`,
`frame-ancestors`).

## Développement

```bash
cd webgui
npm install
npm test
VANTAGE_URL=http://127.0.0.1:8000 npm run dev   # avec un collecteur démarré
```

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
