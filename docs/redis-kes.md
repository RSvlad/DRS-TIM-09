# Redis kes: popularne lokacije i top autori (#24)

Liste se citaju cesto, a racunaju spajanjem i agregacijom svih ocena ili omiljenih, pa se rezultat cuva u Redis-u.
Kod: `engine/app/modules/locations/cache.py` (kes i invalidacija), `locations/popular_routes.py`, `authors/routes.py`.

| Ruta (javna)                        | Redosled                                                            |
|-------------------------------------|---------------------------------------------------------------------|
| `GET /locations/popular?by=rating`    | prosecna ocena, pa broj ocena; samo ocenjene lokacije               |
| `GET /locations/popular?by=favorites` | broj omiljenih; samo lokacije koje su nekome omiljene               |
| `GET /authors/top`                  | prosek svih ocena svih autorovih lokacija, pa broj ocena            |

Sve primaju `limit` (1-20, podrazumevano 10). Uvek se kesira 20 stavki, a `limit` samo sece listu, pa nema kljuca po
limitu. Zaglavlje odgovora `X-Cache: HIT` znaci da je lista iz kesa, a `MISS` da je izracunata iz baze.

## Kljucevi i TTL

| Kljuc                                     | TTL                                                      | Sadrzaj                  |
|-------------------------------------------|----------------------------------------------------------|--------------------------|
| `cache:lists:version`                     | 24 h                                                     | oznaka tekuce verzije    |
| `cache:lists:<verzija>:popular:rating`    | `POPULAR_LOCATIONS_CACHE_TTL_SECONDS` (300 s, 5 min)     | lokacije po oceni (JSON) |
| `cache:lists:<verzija>:popular:favorites` | `POPULAR_LOCATIONS_CACHE_TTL_SECONDS` (300 s, 5 min)     | lokacije po omiljenim    |
| `cache:lists:<verzija>:authors:top`       | `TOP_AUTHORS_CACHE_TTL_SECONDS` (600 s, 10 min)          | top autori (JSON)        |

TTL se podesava u `.env` (10 - 86400 s). Tacnost obezbedjuje invalidacija, a TTL je osiguranje: ogranicava starost liste
ako invalidacija ne uspe ili se baza promeni mimo aplikacije, i cisti stare verzije. Omiljene i ocene se menjaju cesto,
pa lokacije imaju kraci TTL; poredak autora se menja sporije.

## Invalidacija

`invalidate_location_caches()` se zove **posle commit-a** i upisuje novu nasumicnu verziju. Kljucevi stare verzije se
vise ne citaju, a brise ih njihov TTL. Jedan poziv ponistava sve tri liste, jer ista izmena utice na vise njih (npr.
brisanje lokacije menja sve tri).

| Dogadjaj                                        | Gde se zove                            |
|-------------------------------------------------|----------------------------------------|
| dodavanje, izmena, brisanje i slika lokacije    | `locations/routes.py`                  |
| nova, izmenjena (druga vrednost) i obrisana ocena | `locations/rating_routes.py`           |
| dodavanje u omiljene i uklanjanje               | `locations/favorite_routes.py`         |
| brisanje naloga (kaskadno nestaju lokacije, ocene i omiljene) | `admin/routes.py`        |
| izmena imena ili slike autora (ostala polja profila nisu u listama) | `users/routes.py`        |
| `flask seed`                                    | `app/seed.py`                          |

### Zasto verzija, a ne `DEL` kljuceva

Sa brisanjem postoji trka: (1) zahtev A procita staru listu iz baze, (2) zahtev B sacuva ocenu i obrise kljuc,
(3) A upise staru listu u kes i ona vazi do isteka TTL-a. Ovde A cita verziju **pre** baze, pa staru listu upisuje pod
starom verzijom koju posle koraka 2 niko ne cita. Verzija je nasumicna, a ne brojac, da se posle gubitka kljuca ne bi
ponovila neka ranija vrednost i "ozivela" staru listu.

## Kada Redis nije dostupan

Liste se racunaju iz baze (`MISS`), a problem se upisuje u log. Ni izmena podataka ne pada zbog invalidacije; ako je
Redis pao bas tada, stara lista moze da se vidi najduze do isteka njenog TTL-a.

Koliko tada traje zahtev zavisi od toga kako je Redis nedostupan (izmereno, po zahtevu za listu):

- ugasen Redis kontejner: oko 4 s. Toliko Docker-ov DNS trazi ime `redis` koje vise ne postoji; `socket_connect_timeout`
  iz `redis_client.py` ne ogranicava pretragu imena, samo povezivanje;
- adresa koja ne odgovara (npr. ugasen drugi racunar): oko 2 s, sto je `socket_connect_timeout=2`.

Ceka se samo jednom: ako citanje kesa ne uspe, upis se ne pokusava.

## Razlika u odnosu na PDF izvestaj

PDF izvestaj administratora ne koristi kes: top pet autora uvek racuna iz baze (isti upit, `reports/stats.py`). Prosek
u PDF-u je na **2** decimale, a u `GET /authors/top` na **1**, kao na profilu autora i kod ocena lokacija (npr. 4.67 i
4.7). Poredak je isti, jer se sortira po nezaokruzenom proseku.

## Demonstracija

```powershell
curl.exe -i "http://localhost:5000/locations/popular?by=rating"
```

Prvi poziv ima `X-Cache: MISS`, sledeci `HIT`. Posle nove ocene (ili druge izmene iz tabele) sledeci poziv je opet
`MISS` i ima nov poredak. Kljucevi i preostali TTL:

```powershell
docker compose exec redis redis-cli --scan --pattern "cache:lists:*"
```

```powershell
docker compose exec redis redis-cli TTL cache:lists:version
```
