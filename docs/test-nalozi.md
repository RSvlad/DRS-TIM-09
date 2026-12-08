# Test nalozi i test podaci

Skripta `engine/app/seed.py` puni bazu test podacima. Moze se pokretati vise puta: vec postojeci zapisi se
preskacu i ne menjaju (nalog kome je promenjena lozinka ostaje takav; za cist pocetak: `docker compose down -v`).

## Pokretanje

Docker (sistem je podignut sa `docker compose up --build`):

```
docker compose exec engine flask --app wsgi seed
```

Na vise racunara se komanda pokrece na racunaru na kom radi engine.

Lokalno (engine bez Docker-a, tabele vec napravljene sa `flask --app wsgi db upgrade`):

```
cd engine
pipenv run flask --app wsgi seed
```

Ispis je po entitetu, npr. `korisnici: napravljeno 6, vec postoji 0`.

## Nalozi

Lozinka za sve naloge: `Ribolov123`. Domen `.test` ne postoji, pa imejl obavestenja ne stizu pravim ljudima.

| Uloga | Imejl | Ime |
| --- | --- | --- |
| administrator | `admin@ribolov.test` | Admin Adminovic |
| autor | `autor1@ribolov.test` | Petar Petrovic |
| autor | `autor2@ribolov.test` | Jelena Jovanovic |
| ribolovac | `ribolovac1@ribolov.test` | Marko Markovic |
| ribolovac | `ribolovac2@ribolov.test` | Ana Anic |
| ribolovac | `ribolovac3@ribolov.test` | Sasa Savic |

Samo za razvoj i odbranu: ne pokretati na sistemu sa pravim korisnicima, jer su lozinke javne.

## Sta je trenutno u skripti

Samo korisnici. Lokacije, ocene, komentari i ulovi se dodaju kada njihovi modeli stignu (#19-#28): za svaki entitet
funkcija u `seed.py` i stavka u `SEEDERS`, a ovde dopuniti spisak.
