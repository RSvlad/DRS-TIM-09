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

Client (nakon sto je zadatak #6 zavrsen):

```
cd client
npm install
npm run dev
```

Ceo sistem jednom komandom (nakon sto je zadatak #8 zavrsen):

```
docker compose up --build
```

Ovaj odeljak se dopunjuje kako zadaci #2, #6 i #8 budu zavrseni.

## Saradnja

Konvencija grana i PR-ova je u [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).
