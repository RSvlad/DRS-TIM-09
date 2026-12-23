# Vremenski API (Open-Meteo): timeout, circuit breaker i kes

Prognozu preuzima **iskljucivo engine** (`engine/app/weather/`), sa javnog API-ja
[Open-Meteo](https://open-meteo.com/en/docs) koji ne trazi kljuc. Klijent u pregledacu nikad ne zove API direktno.
Ocena povoljnosti se racuna u worker-u #33. Ruta i prikaz prognoze za lokaciju su u #34.

## Rezervni izvor: MET Norway

Ako Open-Meteo ne da prognozu (npr. HTTP 429 sa deljene Render adrese), engine pita
[MET Norway Locationforecast](https://api.met.no/weatherapi/locationforecast/2.0/documentation) (bez kljuca).
Oblik rezultata je isti, a `source` je `met-norway` i klijent ga prikazuje uz prognozu.

- Uslovi koriscenja traze `User-Agent` sa kontaktom (`metno.USER_AGENT`) i navodjenje izvora (CC BY 4.0).
- Dnevne vrednosti racuna engine iz satnih, po danima u `WEATHER_FALLBACK_TIMEZONE`; za danas ulaze samo
  preostali sati. `weather_code` je `null`.
- Rezerva ima svoj circuit breaker (`circuit:met-no:*`). Ako ne uspe ni ona, vazi fallback iz kesa.

## Upotreba

Aplikacija (ruta, ocena) koristi prognozu **kroz kes** (vidi [Kes i fallback](#kes-i-fallback)):

```python
from app.weather import get_location_forecast

result = get_location_forecast(location)   # nikad ne baca WeatherUnavailable
```

Direktan poziv API-ja, bez kesa (baca izuzetak kada API nije dostupan):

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

## Kes i fallback

`get_forecast(latitude, longitude)` / `get_location_forecast(location)` (`engine/app/weather/cache.py`):

1. Ako je u Redis-u svez podatak za koordinate, vraca se odmah; API se ne zove.
2. Inace se zove API (timeout + circuit breaker), a uspesan odgovor se upisuje u kes.
3. Ako API nije dostupan (bilo koji razlog, i otvoren krug), vraca se **poslednji podatak** iz kesa uz napomenu
   da mozda nije aktuelan; ako ga nema, poruka da prognoza trenutno nije dostupna.

Rezultat je uvek obican recnik (nikad 503), pa ruta odgovara sa 200 i ostatak stranice radi normalno:

| Slucaj                      | `available` | `stale` | `from_cache` | `message`                         | `forecast` |
|-----------------------------|-------------|---------|--------------|-----------------------------------|------------|
| svez podatak sa API-ja      | `true`      | `false` | `false`      | `null`                            | prognoza   |
| svez podatak iz kesa        | `true`      | `false` | `true`       | `null`                            | prognoza   |
| API nedostupan, ima u kesu  | `true`      | `true`  | `true`       | podatak mozda nije aktuelan       | prognoza   |
| API nedostupan, nema u kesu | `false`     | `false` | `false`      | prognoza trenutno nije dostupna   | `null`     |

`forecast` je oblika opisanog gore; `forecast.fetched_at` (UTC) kaze kada je podatak preuzet, pa klijent uz
`stale: true` moze da prikaze npr. "podatak od 13.12. u 11:30". Kod starog podatka neki dani u `daily` mogu biti prosli.

Kljucevi u Redis-u (koordinate zaokruzene na 4 decimale, oko 11 m; `-0.0` se pise kao `0.0000`):

| Kljuc                           | TTL                           | Namena                                         |
|---------------------------------|-------------------------------|------------------------------------------------|
| `weather:forecast:<lat>:<lon>`  | `WEATHER_CACHE_TTL_SECONDS`   | svez podatak; dok postoji, API se ne zove      |
| `weather:last:<lat>:<lon>`      | `WEATHER_CACHE_STALE_SECONDS` | poslednji uspesan odgovor, samo za fallback    |

Oba kljuca se upisuju zajedno (pipeline) posle svakog uspesnog poziva, pa `last` uvek ima najnoviji podatak.

**Strategija invalidacije:** prognoza zavisi samo od koordinata, a one su deo kljuca. Kada autor promeni koordinate
lokacije, sledeci zahtev koristi novi kljuc, a stari sam istekne (TTL). Rucna invalidacija zato nije potrebna;
starost podatka ogranicava TTL (podrazumevano 30 min za svez, 3 dana za poslednji podatak). Za rucno brisanje postoji
`flask weather clear-cache`.

Ako Redis nije dostupan, kes se preskace: prognoza se uzima direktno sa API-ja (a ako ni on ne radi, `available: false`).
Neispravan sadrzaj kljuca se ignorise kao da ga nema.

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
| `WEATHER_FALLBACK_URL`         | MET Norway `compact`                     | `off` iskljucuje |
| `WEATHER_FALLBACK_TIMEZONE`    | `Europe/Belgrade`                        |           |
| `WEATHER_TIMEOUT_SECONDS`      | `5`                                      | 0.5 - 60  |
| `WEATHER_FORECAST_DAYS`        | `5`                                      | 3 - 5     |
| `WEATHER_CB_FAILURE_THRESHOLD` | `3`                                      | 1 - 100   |
| `WEATHER_CB_RECOVERY_SECONDS`  | `60`                                     | 1 - 86400 |
| `WEATHER_CACHE_TTL_SECONDS`    | `1800` (30 min)                          | 60 - 86400 |
| `WEATHER_CACHE_STALE_SECONDS`  | `259200` (3 dana)                        | TTL svezeg - 2592000 (30 dana) |

Vrednost van opsega zaustavlja start engine-a sa jasnom porukom.

## Provera iz terminala

```powershell
docker compose exec engine flask --app wsgi weather forecast 44.8 20.4            # kroz kes, kao aplikacija
docker compose exec engine flask --app wsgi weather forecast --direct 44.8 20.4   # direktno API, bez kesa
docker compose exec engine flask --app wsgi weather status                        # stanje breaker-a
docker compose exec engine flask --app wsgi weather reset                         # rucno zatvara krug
docker compose exec engine flask --app wsgi weather clear-cache                   # brise kes prognoze
```

Negativne koordinate idu posle `--`, npr. `weather forecast -- -33.9 18.4`.

## Prognoza na stranici lokacije (#34)

Javni endpoint `GET /locations/<id>/forecast` uzima prognozu preko `get_location_forecast`, pa koristi
postojeci svezi kes ili fallback na poslednji podatak. Nepostojeca lokacija vraca 404.

Odgovor sa prognozom sadrzi:

```json
{
  "available": true,
  "stale": false,
  "message": null,
  "forecast": {"current": {}, "daily": []},
  "score_status": "queued",
  "scores": null,
  "score_message": null
}
```

`score_status` moze biti `queued`, `running`, `done`, `failed` ili `unavailable`.
Kad je `done`, `scores` je niz rezultata iz #33, po datumu prognoze. Klijent ponavlja GET dok worker
ne zavrsi obradu. Ako vremenski API nema podatak, HTTP odgovor ostaje 200 sa `available: false`,
`forecast: null` i porukom iz kesa. Za fallback sa starim podatkom `stale: true` i `message` objasnjavaju
da podatak mozda nije aktuelan. Greska Redis reda za ocene ne skriva dostupnu prognozu.

Komponenta `WeatherForecast` na stranici lokacije prikazuje trenutnu temperaturu, vetar i pritisak,
prognozu za svaki dan, dnevnu ocenu i preporuku. Neuspesno ucitavanje ostaje unutar kartice prognoze.

Demonstracija otvaranja kruga: podesiti `WEATHER_API_URL` na adresu koja ne odgovara (npr. `http://10.255.255.1/`)
i `WEATHER_TIMEOUT_SECONDS=1`, pa pozvati `weather forecast` tri puta: posle treceg timeout-a krug je `open`,
a sledeci poziv odmah vraca `circuit_open` bez cekanja (ovde koristiti `--direct`, inace odgovor dolazi iz kesa).

Demonstracija fallback-a: sa ispravnim URL-om pozvati `weather forecast 44.8 20.4` (podatak ulazi u kes), obrisati
svez kljuc (`docker compose exec redis redis-cli DEL weather:forecast:44.8000:20.4000`) ili sacekati TTL, pa sa
pokvarenim URL-om ponovo pozvati `weather forecast 44.8 20.4`: odgovor ima `"stale": true` i poslednji podatak.
Za koordinate kojih nema u kesu odgovor je `"available": false` sa porukom da prognoza nije dostupna.
