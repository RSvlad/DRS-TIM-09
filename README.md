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

Engine (nakon sto je zadatak #2 zavrsen):

```
cd engine
pipenv install --dev
pipenv run flask run
```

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
