# Vremenski API (Open-Meteo): timeout i circuit breaker

Prognozu preuzima **iskljucivo engine** (`engine/app/weather/`), sa javnog API-ja
[Open-Meteo](https://open-meteo.com/en/docs) koji ne trazi kljuc. Klijent u pregledacu nikad ne zove API direktno.
Kesiranje i prikaz poslednjeg podatka kada API nije dostupan su zadatak #32, ocena povoljnosti #33, REST ruta #34.

## Upotreba

```python
from app.weather import WeatherUnavailable, fetch_location_forecast

try:
    forecast = fetch_location_forecast(location)   # koordinate lokacije
except WeatherUnavailable as exc:
    exc.reason  # timeout | connection | http_error | invalid_response | rejected | circuit_open
```

`WeatherUnavailable` je `ApiError` (503, `weather_unavailable`), pa ruta koja je ne uhvati vraca uredan JSON odgovor.

Rezultat (spreman za JSON i kes):

```json
{
  "source": "open-meteo",
  "fetched_at": "2026-12-13T11:30:00+00:00",
  "latitude": 44.82, "longitude": 20.46, "timezone": "Europe/Belgrade",
  "units": {"temperature": "°C", "wind_speed": "km/h", "wind_direction": "°", "pressure": "hPa", "precipitation": "mm"},
  "current": {"time": "2026-12-13T12:30", "temperature": 7.8, "wind_speed": 14.4,
              "wind_direction": 220, "pressure": 1019.9, "weather_code": 0},
  "daily": [{"date": "2026-12-13", "weather_code": 3, "temperature_min": 1.2, "temperature_max": 8.4,
             "precipitation": 0.0, "wind_speed_max": 16.6, "wind_direction": 213, "pressure": 1019.6}]
}
```

- `daily` ima `WEATHER_FORECAST_DAYS` dana (3-5), pocevsi od danasnjeg; pojedinacne dnevne vrednosti mogu biti `null`.
- `wind_direction` je smer **odakle** duva vetar (0 = sever, 90 = istok). `pressure` je pritisak sveden na
  nivo mora (`pressure_msl`, kao u vremenskim izvestajima); dnevni je prosek za dan. `weather_code` je WMO kod.
- Vremena u `current.time` i `daily.date` su u lokalnoj vremenskoj zoni lokacije; `fetched_at` je UTC.

## Timeout

Svaki poziv ima `WEATHER_TIMEOUT_SECONDS` (podrazumevano 5 s) za uspostavljanje veze i za svako citanje odgovora.
Prekoracenje se broji kao greska servisa.

## Circuit breaker

Stanje je u Redis-u, pa ga dele svi engine procesi i svi racunari:

| Stanje      | Kada                                                    | Poziv ka API-ju                            |
|-------------|---------------------------------------------------------|--------------------------------------------|
| `closed`    | normalan rad                                            | ide; uzastopne greske se broje             |
| `open`      | posle `WEATHER_CB_FAILURE_THRESHOLD` uzastopnih gresaka | ne ide, odmah `WeatherUnavailable`         |
| `half_open` | proslo je `WEATHER_CB_RECOVERY_SECONDS` od otvaranja    | ide samo **jedan** probni poziv            |

Uspeh probe zatvara krug (brojac gresaka se brise), a greska ga ponovo otvara na isto vreme oporavka.
Dok proba traje, ostali zahtevi dobijaju `circuit_open`. Svaki uspesan poziv u `closed` stanju nulira brojac.

Kao greska servisa racunaju se timeout, greska konekcije, HTTP 5xx i 429 i neispravan odgovor (nije JSON,
nedostaju polja). Ostali 4xx odgovori znace da API radi, a da je nas zahtev los: ne otvaraju krug (vide se u logu).

Kljucevi u Redis-u:

| Kljuc                         | Znacenje                                               |
|-------------------------------|--------------------------------------------------------|
| `circuit:open-meteo:failures` | broj uzastopnih gresaka                                |
| `circuit:open-meteo:open`     | postoji dok je krug otvoren; TTL = vreme oporavka      |
| `circuit:open-meteo:probe`    | brava probnog poziva u `half_open` (kratki TTL)        |

Vreme meri Redis (TTL), pa razliciti satovi na racunarima ne uticu na prelaze. Ako Redis nije dostupan,
breaker ne blokira prognozu: poziv ide ka API-ju (uz timeout), a problem se upisuje u log.

## Podesavanja (`.env`)

| Promenljiva                    | Podrazumevano                            | Opseg     |
|--------------------------------|------------------------------------------|-----------|
| `WEATHER_API_URL`              | `https://api.open-meteo.com/v1/forecast` |           |
| `WEATHER_TIMEOUT_SECONDS`      | `5`                                      | 0.5 - 60  |
| `WEATHER_FORECAST_DAYS`        | `5`                                      | 3 - 5     |
| `WEATHER_CB_FAILURE_THRESHOLD` | `3`                                      | 1 - 100   |
| `WEATHER_CB_RECOVERY_SECONDS`  | `60`                                     | 1 - 86400 |

Vrednost van opsega zaustavlja start engine-a sa jasnom porukom.

## Provera iz terminala

```powershell
docker compose exec engine flask --app wsgi weather forecast 44.8 20.4   # prognoza + stanje breaker-a
docker compose exec engine flask --app wsgi weather status               # samo stanje
docker compose exec engine flask --app wsgi weather reset                # rucno zatvara krug
```

Negativne koordinate idu posle `--`, npr. `weather forecast -- -33.9 18.4`.

Demonstracija otvaranja kruga: podesiti `WEATHER_API_URL` na adresu koja ne odgovara (npr. `http://10.255.255.1/`)
i `WEATHER_TIMEOUT_SECONDS=1`, pa pozvati `weather forecast` tri puta: posle treceg timeout-a krug je `open`,
a sledeci poziv odmah vraca `circuit_open` bez cekanja.
