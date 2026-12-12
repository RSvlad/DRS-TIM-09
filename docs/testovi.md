# Testovi engine-a (pytest)

Testovi su u `engine/tests/` i rade na **posebnoj** PostgreSQL bazi `<DB_NAME>_test` (npr. `ribolov_test`).
Prava baza se nikad ne dira: `conftest.py` odbija svako ime baze koje se ne zavrsava na `_test`.
Test baza se pravi sama, a sema se na svakom pokretanju pravi iz modela. Redis testovima ne treba.

## Pokretanje (Docker)

Baza nema port izlozen ka hostu, pa se testovi pokrecu u privremenom kontejneru engine-a,
sa lokalnim kodom montiranim preko onog iz image-a:

```powershell
docker compose up -d db
docker compose run --rm --no-deps -u root -v "${PWD}/engine:/app" engine sh -c "pip install -q pytest && python -m pytest -q"
```

## Automatsko pokretanje (CI)

Workflow `.github/workflows/engine-tests.yml` pokrece iste testove na svakom pull request-u
(Postgres kao servisni kontejner, zavisnosti tacno po `Pipfile.lock`). Moze se pokrenuti i rucno iz kartice Actions.

## Test migracija

`engine/tests/test_migrations.py` radi na posebnoj praznoj bazi `<DB_NAME>_migracije_test`:
`upgrade` mora dati istu semu kao modeli (zamenjuje rucni `flask db check`), a `downgrade` do pocetka mora ukloniti sve tabele.
Ako ovaj test padne posle izmene modela, nedostaje migracija (ili se ne poklapa sa modelom).

## Pisanje testova

- `client`: Flask test klijent; `make_user(Role.AUTOR)`: novi korisnik; `auth(user)`: zaglavlje sa tokenom.
- Svaki test pocinje sa praznim tabelama (sifarnik vrsta riba ostaje).
