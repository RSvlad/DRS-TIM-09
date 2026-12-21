# DRS-TIM-09

Platforma za ribolovce: ribolovne lokacije, ocene i komentari, dnevnik ulova, obavestenja pratiocima i prognoza povoljnosti ribolova.

## Struktura

| Folder    | Sadrzaj                                   |
|-----------|-------------------------------------------|
| `engine/` | Backend (Flask, Pipenv)                   |
| `client/` | Frontend (React + Vite)                   |
| `docker/` | Dockerfile-ovi i pomocni fajlovi          |
| `docs/`   | Dokumentacija (konvencije, uputstva)      |

## Preduslovi

- Python 3.9 i [Pipenv](https://pipenv.pypa.io/)
- Node.js (LTS) i npm
- Docker i Docker Compose (za pokretanje celog sistema)

## Konfiguracija

Sva konfiguracija ide kroz environment promenljive. Nikakve tajne se ne upisuju u kod.

```
cp .env.example .env
```

Popuniti vrednosti u `.env`. Fajl `.env` je u `.gitignore` i ne ulazi u repozitorijum.

## Pokretanje

Engine (potrebni su PostgreSQL i Redis; podaci za konekciju su u `.env`):

```
cd engine
pipenv install --dev
pipenv run flask --app wsgi db upgrade   # kreira tabele
pipenv run flask --app wsgi run          # http://localhost:5000, provera: GET /health
```

Nova tabela: dodati model u `engine/app/models/` (i import u `models/__init__.py`), pa
`pipenv run flask --app wsgi db migrate -m "opis"` i `db upgrade`. Novi modul: paket u
`engine/app/modules/<ime>/` i registracija u `modules/__init__.py`. Greske se bacaju kao
`ApiError` (`app/errors.py`), a ulaz se proverava sa `validate_request` (`app/validation.py`).

Slike: koristi se `app/modules/uploads/service.py` (uputstvo je u njegovom docstring-u). Slika se
cuva u bazi (tabela `images`), entitet cuva `image_id`, klijent prikazuje `<API>/uploads/<id>`.
Dozvoljeni su JPEG, PNG, GIF i WebP do `MAX_IMAGE_MB` (podrazumevano 5). Samostalni upload:
`POST /uploads` (multipart polje `file`, zahteva prijavu) vraca `{"image": {"id", "url"}}`.

Profil prijavljenog korisnika (modul `app/modules/users`, stranica `/profil` u klijentu):
`GET /users/me` vraca sve podatke profila; `PUT /users/me` menja ceo profil (ista pravila kao registracija,
zauzet imejl je 409), a lozinku samo uz `current_password` i `new_password`; `PUT /users/me/image`
(multipart polje `file`) dodaje ili menja sliku profila, `DELETE /users/me/image` je uklanja. Svi vracaju `{"user": {...}}`.
`image_url` (putanja `/uploads/<id>` ili `null`) stize i uz prijavu.

Zahtev za ulogu autora (modul `app/modules/role_requests`, kartica na `/profil` za ribolovca): `POST /role-requests`
salje zahtev (201; samo ribolovac, autor dobija 409 `already_author`, administrator 403). Korisnik moze imati
najvise jedan zahtev na cekanju (409 `request_pending`, garantuje i parcijalni unikatni indeks u bazi); posle
odbijanja moze da posalje novi. `GET /role-requests/me` vraca poslednji zahtev ili `null`. Oba vracaju
`{"request": {"id", "status", "rejection_reason", "created_at", "decided_at"}}`; status je `pending`,
`approved` ili `rejected`.

Odluka administratora (isti modul, stranica `/admin/zahtevi` u klijentu; sve rute samo za administratora, inace 403):
`GET /role-requests?status=&page=&per_page=` vraca `{"requests": [...], "page", "per_page", "total", "pages"}`;
svaki zahtev ima i `user` (podnosilac) i `decided_by` (administrator, `null` dok se ne odluci ili ako mu je nalog
obrisan). Zahtevi na cekanju idu od najstarijeg, ostali od najnovijeg. `POST /role-requests/<id>/approve` dodeljuje
korisniku ulogu autora; `POST /role-requests/<id>/reject` sa `{"reason": "..."}` (obavezno, do 1000 karaktera, inace
422) odbija zahtev. Oba vracaju `{"request": {...}, "email_queued": true|false}`: podnosilac o odluci (uz razlog
odbijanja) dobija imejl preko mail worker-a, a `false` znaci da Redis nije bio dostupan pa imejl nije poslat (odluka
je ipak sacuvana). Nepostojeci zahtev je 404 `request_not_found`, vec odlucen 409 `already_decided` (red se
zakljucava, pa dva administratora ne mogu istovremeno da odluce o istom zahtevu).

Real-time (WebSocket, `app/realtime.py`, #17): Flask-SocketIO na istom portu kao REST. Klijent se povezuje posle
prijave i salje token (`auth: {token}`); server ga proverava kao REST rute (istek, crna lista, postojanje naloga)
i odbija konekciju sa istim kodom greske. Svaka konekcija je u sobi `user:<id>`, administratori i u `admins`.
Konekcija se zatvara kada token istekne, posle odjave i posle brisanja naloga. Administratori dobijaju
`role_request_created` (nov zahtev) i `role_request_decided` (odluka drugog administratora), oba sa
`{"request": {...}}` kao u `GET /role-requests`, pa se stranica `/admin/zahtevi` azurira bez osvezavanja.
Slanje iz novih modula (npr. obavestenja o ulovu, #30): `realtime.emit_to_user(user_id, dogadjaj, podaci)` ili
`realtime.emit_to_admins(...)`, posle `db.session.commit()`; u klijentu `useSocketEvent(dogadjaj, handler)`.

Novi ulov (#30) salje `catch_created` pratiocima njegove lokacije preko njihovih `user:<id>` soba.
Korisnik koji je uneo ulov ne dobija obavestenje. Dogadjaj sadrzi `catch_id`, `user`, `species` i `location`.
Klijent prikazuje toast na bilo kojoj stranici dok je korisnik prijavljen. Obavestenja se ne cuvaju za kasniju isporuku.

Dnevnik ulova (#27, `app/modules/catches`): ribolovac i autor mogu da dodaju ulov bilo kojoj postojecoj lokaciji
(`POST /catches` sa `species_id`, `location_id`, `weight_kg`, `length_cm`, `caught_at` u formatu `GGGG-MM-DD`),
vide paginiranu listu svojih ulova (`GET /catches?page=1&per_page=20`), menjaju (`PUT /catches/<id>`) i brisu (`DELETE /catches/<id>`) samo
svoje zapise. Vrsta i lokacija moraju postojati; tezina i duzina su pozitivne vrednosti, a datum ne moze biti u
buducnosti po lokalnom vremenu (backend tolerise jedan dan razlike zbog UTC offseta). Opcionu sliku dodati/ukloniti preko `PUT`/`DELETE /catches/<id>/image` (multipart polje `file`).
Klijent: `/ulovi`. Administratorski PDF izvestaj prikazuje najcescu vrstu i ukupan broj ulova.

Ulovi lokacije (#28) su javni. `GET /locations/<id>/catches?page=1&per_page=20` vraca
`{items, page, per_page, total}`, od najnovijeg datuma ulova. `GET /locations/<id>/catches/record` vraca
`{record: <ulov> | null}`. Rekord je najveci po tezini, a pri istoj tezini bira se raniji datum ulova,
zatim manji ID. Nepostojeca lokacija vraca 404. `GET /authors/<id>/catches/record` vraca najveci ulov koji je
autor licno zabelezio. Isti podatak je dostupan kao `biggest_catch` na profilu autora.
Javni ulov sadrzi `id`, `location_id`, `user`, `species`, `weight_kg`, `length_cm`, `caught_on`,
`image_url` i `created_at`. Klijent na stranici lokacije prikazuje rekord, paginiranu listu i formu za unos
za ribolovce i autore.

Profil autora (#25, `app/modules/authors`): javno, bez prijave, `GET /authors/<id>` vraca `{"author": {"id", "first_name",
"last_name", "image_url", "joined_at", "location_count", "average_rating", "rating_count", "biggest_catch"}}`. Prosek je
prosek svih ocena svih autorovih lokacija na jednu decimalu (`null` dok nema ocena), a `biggest_catch` je najtezi ulov koji je
autor licno zabelezio (kao `GET /catches`; `null` bez ulova; pri jednakoj tezini raniji datum). Korisnik koji ne postoji ili
nije autor dobija 404; imejl, datum rodjenja i adresa se nikad ne vracaju. Lokacije autora daje `GET /locations?author_id=<id>`.
Pomocna funkcija `record_catch(location_id=None, user_id=None)` u `app/modules/catches/records.py` vraca najtezi ulov
(za jednu lokaciju, jednog korisnika ili oba). Klijent: `/autori/<id>`, sa vezom sa kartice i stranice lokacije.

Popularne lokacije i top autori (#24): javno, iz Redis kesa. `GET /locations/popular?by=rating|favorites&limit=10` vraca
`{"items": [...], "by"}` (stavke kao u `GET /locations`), a `GET /authors/top?limit=10` vraca `{"items": [{"id", "first_name",
"last_name", "image_url", "average_rating", "rating_count", "location_count"}]}`. `limit` je 1-20. Zaglavlje `X-Cache` kaze da
li je odgovor iz kesa (`HIT`) ili iz baze (`MISS`). TTL i strategija invalidacije: [docs/redis-kes.md](docs/redis-kes.md).

Imejl: `send_email_async(to, subject, body)` iz `app/mail` stavlja poruku u red u Redis-u, a salje je zaseban
worker proces (`pipenv run flask --app wsgi mail-worker` u drugom terminalu; u Docker-u servis `mailer`).
Bez `SMTP_HOST` poruke se samo ispisuju u log worker-a. Uputstvo i SMTP podesavanja: [docs/imejl.md](docs/imejl.md).

Administratorski pregled i PDF izvestaj (`app/reports`, ruta `app/modules/admin/report_routes.py`, stranica
`/admin/pregled` u klijentu, #18; sve rute samo za administratora, inace 403): `GET /admin/stats` vraca
`{"users": {"ribolovac", "autor", "administrator", "total"}, "locations": {"total"}}`, gde je `users.total` broj
autora i ribolovaca. `POST /admin/reports` stavlja izvestaj u red u Redis-u i odmah vraca 202
`{"report": {"id", "status", "created_at", "finished_at", "error"}}` (Redis nedostupan: 503). PDF pravi zaseban
worker proces (`pipenv run flask --app wsgi report-worker`; u Docker-u servis `reporter`): cita bazu, pravi PDF
(reportlab) i ostavlja ga u Redis-u. `GET /admin/reports/<id>` vraca stanje (`queued`, `running`, `done`,
`failed`), a `GET /admin/reports/<id>/pdf` gotov PDF (409 `report_not_ready` dok nije gotov, 404 `report_not_found`
za nepostojeci ili istekao). Posao i PDF isticu posle sat vremena. Izvestaj sadrzi broj korisnika i lokacija, top
pet autora po prosecnoj oceni lokacija, najcesce ulovljenu vrstu ribe i ukupan broj ulova; podaci o lokacijama,
ocenama i ulovima se popunjavaju u `app/reports/stats.py` kada ti modeli postoje (#19, #21, #27), a do tada
pregled i PDF pisu da jos nisu dostupni (`null` u odgovoru).

Vremenska prognoza: `fetch_location_forecast(location)` iz `app/weather` preuzima trenutne uslove i prognozu za
3-5 dana sa Open-Meteo API-ja (samo engine zove API). Svaki poziv ima timeout, a circuit breaker sa stanjem u
Redis-u prestaje da zove API posle niza gresaka; tada se baca `WeatherUnavailable` (503). Aplikacija koristi
`get_location_forecast(location)`: prognoza se kesira u Redis-u (TTL), a kada API nije dostupan vraca se poslednji
podatak iz kesa sa `stale: true` ili, ako ga nema, `available: false` i poruka (bez greske). Provera iz terminala:
`flask --app wsgi weather forecast 44.8 20.4` i `flask --app wsgi weather status`. Detalji i podesavanja:
[docs/vremenski-api.md](docs/vremenski-api.md).

Javna ruta `GET /locations/<id>/forecast` (#34) vraca trenutno stanje, dnevnu prognozu i rezultat zasebnog
`fishing-scorer` worker-a (#33). Dok se ocena racuna, `score_status` je `queued` ili `running`; po zavrsetku
odgovor sadrzi ocene po datumima. Neispravna/nepostojeca lokacija vraca 404, a nedostupna prognoza ili ocena
vraca urednu poruku bez uticaja na ostatak detalja lokacije. Klijent prikazuje vremenske uslove, ocenu i preporuku.

Dnevne ocene povoljnosti ribolova racuna zaseban `fishing-scorer` worker (#33). Formula,
tezine i provera opisani su u [docs/ocena-ribolova.md](docs/ocena-ribolova.md).

Client (nakon sto je zadatak #6 zavrsen):

```
cd client
npm install
npm run dev
```

Ceo sistem jednom komandom (client, engine, mail worker, report worker, PostgreSQL i Redis, svaki u svom kontejneru):

```
cp .env.example .env        # jednom; popuniti SECRET_KEY, JWT_SECRET_KEY i DB_PASSWORD
docker compose up --build
```

- Client: http://localhost:5173, engine: http://localhost:5000 (provera: `GET /health`).
- Engine pri svakom startu sam pokrece migracije (`flask db upgrade`).
- Podaci (baza, a time i slike) i Redis cuvaju se u Docker volume-ima `db_data` i `redis_data` i
  prezive `docker compose down`. Potpuno brisanje podataka: `docker compose down -v`.
- Isti `.env` radi za lokalni razvoj i za Docker; compose sam postavlja `DB_HOST=db` i `REDIS_HOST=redis`
  (osim ako su zadati `DOCKER_DB_HOST`/`DOCKER_REDIS_HOST`).
  Portovi se menjaju preko `ENGINE_PORT` i `CLIENT_PORT` (ako se promene, uskladiti `CLIENT_URL`,
  `VITE_API_URL` i `VITE_WS_URL`). `DB_PORT` i `REDIS_PORT` su portovi na kojima baza i Redis slusaju u kontejneru.
  Opciona `REDIS_PASSWORD` stavlja lozinku na Redis (i u kontejneru i u engine-u); prazna znaci bez lozinke.
- `VITE_API_URL`, `VITE_WS_URL` i `VITE_WS_ENABLED` se ugradjuju u client pri build-u, pa posle izmene treba
  `docker compose up --build`. `VITE_WS_ENABLED=false` iskljucuje WebSocket u klijentu (podrazumevano ukljucen).
- Baza nije izlozena na host; za pristup: `docker compose exec db psql -p <DB_PORT> -U <DB_USER> <DB_NAME>`.
- Podela na vise racunara (podaci / engine / client): [docs/vise-racunara.md](docs/vise-racunara.md).
- Deployment na besplatne servise i njihova ogranicenja: [docs/deployment.md](docs/deployment.md).
- Test podaci i nalozi (`docker compose exec engine flask --app wsgi seed`): [docs/test-nalozi.md](docs/test-nalozi.md).

Ovaj odeljak se dopunjuje kako zadaci budu zavrseni.

## Saradnja

Konvencija grana i PR-ova je u [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).
