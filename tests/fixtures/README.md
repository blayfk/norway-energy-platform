| File | Source | Request | Fetched |
|---|---|---|---|
| hvakosterstrommen/NO2_2026-12-01.json | hvakosterstrommen.no | day-ahead prices, NO2, one day | 2026-12-10 |
| entsoe/error_io_timeout.xml | ENTSO-E | A44 request that returned a backend I/O timeout (HTTP 400, code 999) | 2026-12-10 |
| entsoe/error_connect_timeout.xml | ENTSO-E | A44 request that returned a connect timeout (HTTP 400, code 999) | 2026-12-10 |
| met/locationforecast_utsira.json | MET locationforecast 2.0 compact | lat 59.3065, lon 4.8723, altitude 55 | 2026-12-12 |
| ENTSO-E's own timeout messages, so a 599 | ENTSO-E | So the 599 is a transient cold-start failure on ENTSO-E's side, and the retry logic now rides it out. Each run may take 30 seconds to a couple of minutes per day, as the waits grow. | 2026-12-23 |