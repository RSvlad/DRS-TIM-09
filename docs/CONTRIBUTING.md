# Konvencija grana i PR-ova

## Grane

- `main` - stabilna verzija, spremna za odbranu. Direktno se ne commit-uje; menja se samo preko PR-a.
- `dev` - integraciona grana. Ovde se spaja zavrsen rad.
- `feature/<ime>-<tema>` - radna grana, kreira se iz `dev` (npr. `feature/pedja-ocene-lokacija`).

## Pull request

1. PR iz `feature/...` ide u `dev`; PR iz `dev` u `main` ide kada je stanje spremno.
2. Najmanje jedan clan tima pregleda PR pre merge-a. Autor ne spaja sopstveni PR bez pregleda.
3. Opis PR-a upucuje na issue (`Closes #N`).
4. Pre otvaranja PR-a: projekat se builduje i izmenjeni tok je proveden u aplikaciji.

## Commit poruke

Kratke, u imperativu, sa brojem issue-a, npr. `Dodaj ocenjivanje lokacija (#21)`.

## Modeli koji pripadaju korisniku

Administrator moze da obrise korisnicki nalog, pa svaki spoljni kljuc na `users.id` mora imati `ondelete`:
`"CASCADE"` za podatke koji pripadaju korisniku (lokacije, ulovi, komentari, ocene...), `"SET NULL"` (uz
`nullable=True`) za kolone koje samo pamte ko je nesto uradio. Bez toga brisanje naloga pada. Detalji i
primeri su u `engine/app/models/__init__.py`.

## Tajne

Lozinke, kljucevi i tokeni se nikada ne commit-uju. Konfiguracija ide u `.env` (vidi `.env.example`).
