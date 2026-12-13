# Deployment na besplatne servise (opciono, #11)

Ogranicenja su proverena 12.12.2026. i menjaju se, pa ih pred deployment proveriti ponovo.

| Deo | Servis | Besplatni plan |
| --- | --- | --- |
| engine | [Render](https://render.com/docs/free) | 750 sati mesecno po workspace-u; gasi se posle 15 min bez saobracaja (budjenje oko 1 min); nema besplatnih background worker-a; blokirani SMTP portovi 25, 465 i 587 |
| baza | [Neon](https://neon.com/docs/introduction/plans) | 1 GB po projektu (ukljucujuci slike), 100 CU-sati mesecno; gasi se posle 5 min neaktivnosti |
| Redis | [Upstash](https://upstash.com/pricing/redis) | jedna baza, 256 MB, 500.000 komandi i 10 GB saobracaja mesecno |
| client | [Vercel](https://vercel.com/docs/plans/hobby) | Hobby plan samo za licne, nekomercijalne projekte; 100 GB saobracaja mesecno |
| slike | [Cloudinary](https://cloudinary.com/pricing) | 25 kredita mesecno (1 kredit = 1 GB prostora ili saobracaja, ili 1000 transformacija) |

## Engine

Docker slika `docker/engine.Dockerfile` pokrece migracije pa gunicorn sa gevent worker-om (`engine/gunicorn.conf.py`).
Port se uzima iz `PORT`, pa iz `ENGINE_PORT`. Healthcheck u `docker-compose.yml` cita samo `ENGINE_PORT`, pa `PORT`
ne treba zadavati u compose-u. `CLIENT_URL` mora biti tacna adresa klijenta (CORS i WebSocket
prihvataju samo nju). Tajne (`SECRET_KEY`, `JWT_SECRET_KEY`, `DB_PASSWORD`, `REDIS_PASSWORD`) zadaju se kao
environment promenljive na servisu.

## Sta jos nedostaje za ovakav deployment

- Mail i report worker ne mogu na besplatan Render: treba placeni worker ili drugi host.
- Redis klijent nema TLS podesavanje, a Upstash ga zahteva.
- Klijentu na Vercel-u treba rewrite svih putanja na `index.html`.
- Slike se cuvaju u bazi; Cloudinary nije povezan.
