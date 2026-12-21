# Slanje imejlova (mail worker)

Imejl obavestenja (odluka o zahtevu za ulogu autora, novi komentar na lokaciji) salje **zaseban worker proces**,
a ne Flask proces koji obradjuje HTTP zahtev. Ruta samo stavi poruku u red u Redis-u i odmah vrati odgovor.

```
ruta ──send_email_async()──► Redis: mail:queue ──BRPOP──► mail worker ──SMTP──► Brevo / Mailtrap / Gmail
                                     ▲                         │
                                     └── mail:retry ◄──────────┘ privremena greska (ponovni pokusaj)
                                         mail:failed ◄─────────  trajna greska ili 5 neuspelih pokusaja
```

## Upotreba u kodu

```python
from app.mail import send_email_async

db.session.commit()   # prvo sacuvati promenu, pa tek onda obavestiti
send_email_async(user.email, "Zahtev za ulogu autora", "Vas zahtev je odbijen. Razlog: ...")
```

- `to` je jedna adresa ili lista adresa, `body` je obican tekst (UTF-8, dozvoljena su nasa slova).
- Vraca `True` kada je poruka u redu. Ako Redis nije dostupan, greska ide u log i vraca se `False`; izuzetak
  se ne baca, jer neposlato obavestenje ne sme da obori zahtev koji je vec uspeo.
- Bez primaoca ili naslova, ili sa novim redom u adresi, baca `ValueError` (greska u kodu, ne u podacima
  korisnika). Novi red u naslovu se menja razmakom.
- Poziv traje koliko i jedan `LPUSH` u Redis, bez obzira na to da li je SMTP server spor ili nedostupan.

## Pokretanje worker-a

Docker: servis `mailer` u `docker-compose.yml` (isti image kao engine, komanda `flask --app wsgi mail-worker`)
podize se zajedno sa ostalima uz `docker compose up --build`. Log: `docker compose logs -f mailer`.

Lokalno, u drugom terminalu pored engine-a:

```
cd engine
pipenv run flask --app wsgi mail-worker
```

Bez pokrenutog worker-a poruke ostaju u redu (u Redis-u) i salju se kada se worker pokrene.

Pomocne komande:

| Komanda | Sta radi |
| --- | --- |
| `flask --app wsgi mail-test adresa@primer.com` | stavlja probnu poruku u red |
| `flask --app wsgi mail-status --failed 10` | broj poruka u redu / na ponovnom pokusaju / neposlatih, i poslednjih 10 neposlatih sa razlogom |

U Docker-u: `docker compose exec engine flask --app wsgi mail-test adresa@primer.com`.

## Podesavanje (SMTP)

U `.env` (vidi `.env.example`):

| Promenljiva | Znacenje |
| --- | --- |
| `SMTP_HOST` | SMTP server. **Prazno = imejlovi se ne salju, nego ispisuju u log worker-a** (lokalni razvoj). |
| `SMTP_PORT` | `587` (STARTTLS, podrazumevano) ili `465` (SSL od pocetka) |
| `SMTP_USER`, `SMTP_PASSWORD` | prijava na server; bez `SMTP_USER` nema prijave |
| `MAIL_FROM` | adresa posiljaoca; prazno = `SMTP_USER` |

Primeri:

- **Mailtrap** (sandbox, poruke ne stizu pravim ljudima, idealno za testiranje i odbranu):
  `SMTP_HOST=sandbox.smtp.mailtrap.io`, `SMTP_PORT=587`, korisnik i lozinka iz Mailtrap inbox-a.
- **Brevo**: `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=587`, SMTP login i SMTP kljuc iz Brevo podesavanja;
  `MAIL_FROM` mora biti verifikovan posiljalac.
- **Gmail**: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587` (ili `465`), `SMTP_USER` = Gmail adresa,
  `SMTP_PASSWORD` = *app password* (Google nalog → Security → App passwords; potrebna je dvofaktorska prijava).

Ako je `SMTP_HOST` zadat, a nema `MAIL_FROM`/`SMTP_USER` ili `SMTP_PASSWORD`, worker odbija da se pokrene sa
jasnom porukom. Test nalozi iz seed-a imaju domen `.test`, koji ne postoji, pa njihove poruke zavrse u `mail:failed`
(ili u Mailtrap inbox-u, koji prima sve).

## Greske i ponovni pokusaji

| Greska | Primer | Postupak |
| --- | --- | --- |
| privremena | server nedostupan, timeout, prekinuta veza, odgovor `4xx` (i kada su svi primaoci odbijeni sa `4xx`, npr. greylisting `451`) | ponovni pokusaj posle 30 s, 60 s, 120 s, 240 s (ukupno 5 pokusaja) |
| trajna | odbijen primalac (`5xx`), pogresna lozinka (`535`), drugi odgovor `5xx`, server bez STARTTLS-a a podesen je `SMTP_USER` (lozinka se ne salje u otvorenom tekstu), neocekivana greska pri slanju | odmah u `mail:failed` |
| Redis nedostupan (u ruti) | | `send_email_async` vraca `False`, zapis u logu engine-a |
| Redis nedostupan (u worker-u) | | worker ceka 5 s i pokusava ponovo, ne gasi se |

- Poruke za ponovni pokusaj cekaju u sorted set-u `mail:retry` (score = vreme sledeceg pokusaja). Worker na svakih
  ~2 s Lua skriptom atomarno vraca dospele poruke u red, pa moze da radi i vise worker-a bez duplog slanja.
- `mail:failed` cuva poslednjih 1000 neposlatih poruka sa razlogom (`mail-status --failed N`).
- Worker se gasi uredno na `SIGTERM` (`docker compose stop`) i `Ctrl+C`: zavrsi poruku koju trenutno salje.
- Poruka koja se salje u trenutku kada worker proces bude nasilno ubijen (npr. `kill -9`) se gubi; sve ostale
  su u Redis-u, koji ih cuva i posle restarta (`appendonly`).

## Zasto ovaj mehanizam

Specifikacija trazi da slanje imejla bude u zasebnom procesu i da ne blokira HTTP zahtev. Razmatrane opcije:

- **`multiprocessing` iz engine-a**: proces bi nastajao unutar Flask procesa, pa bi se gubile poruke pri restartu,
  dupliralo bi se pokretanje sa Flask reloader-om i CLI komandama, a vise engine instanci ne bi delilo red.
- **RQ / Celery**: rade isto (red u Redis-u + worker), ali dodaju zavisnost, a RQ worker ne radi na Windows-u
  (koristi `fork`), na kom tim razvija.
- **Izabrano: red u Redis-u + sopstveni worker proces.** Redis je vec deo sistema, pa nema novih zavisnosti ni
  servisa; poruke prezive restart engine-a i worker-a; worker je obican proces koji radi isto na Windows-u,
  Linux-u i u Docker-u; i radi na podeli na vise racunara jer engine i worker dele samo Redis.

Kod: `engine/app/mail/` (`__init__.py` - API i red, `sender.py` - SMTP, `worker.py` - worker i komande).
