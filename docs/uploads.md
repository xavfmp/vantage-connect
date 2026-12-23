# Uploads to weather networks

About a minute after each 5-minute boundary, the newest archive record is sent to every enabled
service. A record older than 20 minutes is never sent, an accepted record is not sent twice, and a
failed upload is logged and tried again at the next boundary (only the newest record: there is no
backlog). All services are disabled by default.

| Service | Settings | Where to find the credentials |
|---|---|---|
| PWSWeather | `PWSWEATHER_ENABLED`, `PWSWEATHER_STATION_ID`, `PWSWEATHER_PASSWORD` | your pwsweather.com account |
| Weather Underground | `WUNDERGROUND_ENABLED`, `WUNDERGROUND_STATION_ID`, `WUNDERGROUND_KEY` | wunderground.com, "My Devices" |
| Windy | `WINDY_ENABLED`, `WINDY_STATION_ID`, `WINDY_PASSWORD` | stations.windy.com, "My Stations" |

Sent: temperature, humidity, dew point, sea-level pressure, wind speed, gust and direction, rain
over the last hour, solar radiation and UV index; rain since local midnight too for PWSWeather and
Weather Underground. `CALIBRATION` corrections are already applied.

The services take credentials in the request URL; vantage-connect never writes those URLs to its
logs. Windy uses its API v2 (the previous one stops at the end of 2026). The PWSWeather and Weather
Underground requests follow the widely used `updateweatherstation` protocol.

These three uploads are covered by tests but have not yet been tried with real accounts.
