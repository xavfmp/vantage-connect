<!-- translated-from: docs/architecture.md e86160668ec7398446d0312a01144053242caf6e -->
# Architecture

Un processus Python 3.12 (FastAPI et asyncio), plus l'[interface web](webgui.md) dans son propre
conteneur. Les parties du collecteur :

```
 station ──TCP 22222── Collector ──► LiveState (dernière valeur + diffusion SSE) ──► /api/current, /api/stream
                           │
                           ├──► table archive SQLite (WAL) ──► /api/archive*
                           └──► écriture de realtime.txt (facultative)
```

- **Collector** (`collector.py`) est le seul à parler à la station (un seul client possible). Il se
  reconnecte avec un délai croissant, lit la période d'archive, rattrape l'archive puis boucle sur
  les mesures en direct. Une erreur inattendue est journalisée et la session redémarre.
- **Client Davis** (`davis/client.py`) : le protocole ; `davis/frames.py` décode les paquets ;
  `davis/crc.py` est le CRC-CCITT.
- **LiveState** (`state.py`) garde la dernière mesure et l'état, et diffuse aux abonnés SSE.
- **Base** (`db.py`, `schema.py`) : SQLite en mode WAL, via SQLAlchemy asynchrone.

## Protocole

- Réveil : `\n` auquel répond `\n\r`. Direct : `LPS 3 n` renvoie en alternance des paquets LOOP et
  LOOP2 (99 octets, CRC-CCITT polynôme 0x1021, valeur initiale 0).
- Archive : `DMPAFT` avec une date, puis un en-tête (nombre de pages, premier relevé) et des pages de
  267 octets (1 numéro, 5 relevés de 52 octets, 4 inutilisés, 2 CRC), acquittées par `0x06`,
  `NAK 0x21` pour recommencer, `ESC` pour arrêter. Une mesure en direct est lue entre les blocs.
- La console renvoie 2 h avant la date demandée ; seuls les `ts > dernier enregistré` sont gardés.
- Si cette demande n'apporte rien de nouveau (une console qui ne trouve pas la date envoie toute sa
  mémoire), le collecteur redemande à partir du dernier relevé enregistré.
- Les dates d'archive sont en heure locale sans fuseau. L'heure ambiguë de fin d'heure d'été est
  résolue avec la date précédente.
- La console garde environ 2560 relevés : une coupure plus longue perd les plus anciens.
- Horloge : `GETTIME` / `SETTIME` (6 octets et CRC).

## Modèle de données

Table `archive`, clé `ts` (epoch UTC en secondes, fin de l'intervalle). Colonnes : `interval_min`,
`temp_out_c`, `temp_in_c`, `hum_out`, `hum_in`, `pressure_hpa`, `wind_speed_ms`, `wind_gust_ms`,
`wind_dir_deg`, `rain_mm`, `rain_rate_mmh`, `uv_index`, `solar_wm2`, `et_mm`. Les insertions peuvent
être rejouées (`INSERT OR IGNORE`). Les colonnes ajoutées par une nouvelle version sont créées au
démarrage. Les valeurs calculées (rosée, indice de chaleur, refroidissement) ne sont pas stockées.

## Pourquoi SQLite

Une station, un seul écrivain, quelques centaines de milliers de lignes en cinq ans : SQLite en mode
WAL est plus simple à exploiter et à sauvegarder qu'un serveur de base de données, et largement assez
rapide. Gardez le fichier sur un disque local.

---
Licence : 0BSD, comme le code (voir [LICENSE](../../LICENSE)).
