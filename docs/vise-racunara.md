# Pokretanje na vise racunara

Komponente se mogu podeliti na tri racunara: **podaci** (baza + Redis), **engine** i **client**. Na svakom racunaru
je isti repozitorijum, isti `docker-compose.yml` i isti `.env`; uloga racunara zavisi samo od komande.

Primer: podaci na `192.168.0.10`, engine na `192.168.0.11`, client na `192.168.0.12`.

## 1. Priprema (na sva tri racunara)

1. Instalirati Docker i Docker Compose, klonirati repozitorijum.
2. Kopirati `.env.example` u `.env` i popuniti. **Tajne (`SECRET_KEY`, `JWT_SECRET_KEY`, `DB_PASSWORD`) moraju biti
   iste na svim racunarima koji ih koriste.** Compose cita ceo `.env` na svakom racunaru, pa su sve obavezne
   promenljive potrebne svuda.
3. U `.env` postaviti adrese (iste vrednosti na sva tri racunara):

   | Promenljiva | Vrednost | Znacenje |
   | --- | --- | --- |
   | `DOCKER_DB_HOST` | `192.168.0.10` | gde engine trazi bazu |
   | `DOCKER_REDIS_HOST` | `192.168.0.10` | gde engine trazi Redis |
   | `DB_PORT`, `REDIS_PORT` | npr. `5432`, `6379` | port na kom baza/Redis slusaju (isti na serveru i kod engine-a) |
   | `REDIS_PASSWORD` | npr. dugacak nasumican niz | lozinka Redis-a; mora biti ista na racunaru sa podacima i na engine-u |
   | `CLIENT_URL` | `http://192.168.0.12:5173` | origin klijenta; jedino on je dozvoljen u CORS-u engine-a |
   | `VITE_API_URL` | `http://192.168.0.11:5000` | adresa engine-a kako je vidi pregledac |
   | `VITE_WS_URL` | `http://192.168.0.11:5000` | adresa za WebSocket (isti engine) |
   | `ENGINE_PORT`, `CLIENT_PORT` | npr. `5000`, `5173` | portovi engine-a i klijenta |

   `VITE_API_URL` i `VITE_WS_URL` se ugradjuju u klijent pri build-u, pa se posle promene klijent ponovo gradi (`--build`).

## 2. Redosled pokretanja

**Racunar sa podacima** (`192.168.0.10`). Drugi `-f` fajl objavljuje portove baze i Redis-a na mrezi:

```
docker compose -f docker-compose.yml -f docker-compose.network.yml up -d --wait db redis
```

**Racunar sa engine-om** (`192.168.0.11`), zajedno sa mail worker-om (`mailer`) i worker-om za PDF izvestaje (`reporter`). `--no-deps` ne podize lokalnu bazu i Redis:

```
docker compose up -d --build --no-deps --wait engine mailer reporter fishing-scorer
```

Engine pri startu sam izvrsi migracije nad udaljenom bazom. Ako podaci jos nisu dostupni, kontejner se restartuje
dok se ne povezu. Mail worker koristi isti Redis (red poruka), pa moze i na zaseban racunar istom komandom (`... --wait mailer`).

**Racunar sa klijentom** (`192.168.0.12`):

```
docker compose up -d --build --no-deps --wait client
```

Aplikacija je na `http://192.168.0.12:5173`.

## 3. Mreza i zastita

- Otvoriti ulazne portove u firewall-u: na racunaru sa podacima `DB_PORT` i `REDIS_PORT` (samo za engine), na
  engine-u `ENGINE_PORT`, na klijentu `CLIENT_PORT`.
- Podesiti `REDIS_PASSWORD` u `.env` (isto na racunaru sa podacima i na engine-u): Redis tada odbija veze bez
  lozinke. Posle dodavanja lozinke ponovo pokrenuti Redis (`up -d --force-recreate redis`); podaci u volume-u ostaju.
  Port Redis-a i dalje treba ograniciti firewall-om na racunar sa engine-om, a racunar sa podacima drzati u
  poverljivoj mrezi (veza nije sifrovana).

## 4. Provera

- `http://192.168.0.11:5000/health` vraca `{"database":"ok","redis":"ok","status":"ok"}` kada engine vidi bazu i Redis.
- U pregledacu otvoriti `http://192.168.0.12:5173`, registrovati se i prijaviti. Zahtevi idu na adresu iz
  `VITE_API_URL`; CORS prolazi samo za `CLIENT_URL`.
- Zaustavljanje: `docker compose down` na svakom racunaru (`-v` brise i podatke na racunaru sa podacima).

## Resavanje problema

- **Engine ostaje u restartu:** proveriti da racunar sa podacima odgovara na `DB_PORT` i `REDIS_PORT`
  (firewall, ispravan `DOCKER_DB_HOST`/`DOCKER_REDIS_HOST`).
- **`/health` javlja `"redis":"unavailable"` iako Redis radi:** `REDIS_PASSWORD` na engine-u mora biti isti kao na
  racunaru sa podacima (posle promene ponovo pokrenuti i Redis i engine).
- **Pregledac javlja CORS gresku:** `CLIENT_URL` na engine-u mora tacno da odgovara adresi iz pregledaca
  (sema, adresa i port); posle promene ponovo pokrenuti engine.
- **Klijent salje zahteve na staru adresu:** `VITE_API_URL` se ugradjuje pri build-u; pokrenuti klijent sa `--build`.
