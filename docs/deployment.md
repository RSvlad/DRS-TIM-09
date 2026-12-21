# Deployment na besplatne servise (opciono, #11)

Ogranicenja su proverena 12.12.2026. i menjaju se, pa ih pred deployment proveriti ponovo.

| Deo | Servis | Besplatni plan |
| --- | --- | --- |
| engine | [Render](https://render.com/docs/free) | 750 sati mesecno po workspace-u; gasi se posle 15 min bez saobracaja (budjenje oko 1 min); nema besplatnih background worker-a; blokirani SMTP portovi 25, 465 i 587 |
| baza | [Neon](https://neon.com/docs/introduction/plans) | 1 GB po projektu (ukljucujuci slike), 100 CU-sati mesecno; gasi se posle 5 min neaktivnosti |
| Redis | [Upstash](https://upstash.com/pricing/redis) | jedna baza, 256 MB, 500.000 komandi i 10 GB saobracaja mesecno |
| client | [Vercel](https://vercel.com/docs/plans/hobby) | Hobby plan samo za licne, nekomercijalne projekte; 100 GB saobracaja mesecno |
| slike | [Cloudinary](https://cloudinary.com/pricing) | 25 kredita mesecno (1 kredit = 1 GB prostora ili saobracaja, ili 1000 transformacija) |

## Kako se deploy sinhronizuje sa main granom

Svaki merge PR-a u `main` sam pokrece novi deploy. Druge grane se ne deploy-uju.

- Render cita `render.yaml` (engine i Redis): `branch: main`, `autoDeployTrigger: commit`.
- Vercel cita `client/vercel.json`: deploy samo za `main`, i sve putanje vode na `index.html`.
- Migracije baze se izvrsavaju pri svakom startu engine-a.

## Prvo podesavanje (jednom)

Konfiguracija mora vec biti na `main` grani.

1. **Neon**: napraviti projekat u regiji Frankfurt i zapisati host, ime baze, korisnika i lozinku.
2. **Imejl (opciono)**: servis koji prima na portu 2525 (npr. Brevo). Bez njega se imejlovi samo ispisuju u log.
3. **Render**: New > Blueprint, izabrati repozitorijum i granu `main`. Uneti vrednosti koje trazi
   (`DB_*`; `SMTP_*` i `MAIL_FROM` ostaviti prazno ako se imejlovi ne salju). Za `CLIENT_URL` za sada uneti `http://localhost:5173`.
4. **Vercel**: Add New > Project, isti repozitorijum, Root Directory `client`. Dodati `VITE_API_URL` sa adresom
   engine-a sa Render-a (bez `/` na kraju). U Settings > Environments proveriti da je Production Branch `main`.
5. **Render**: postaviti `CLIENT_URL` na adresu klijenta sa Vercel-a (bez `/` na kraju).
6. Administrator i test podaci (`flask seed`, vidi `docs/test-nalozi.md`): Render Shell nije dostupan na
   besplatnom planu, pa komandu pokrenuti lokalno sa `DB_*` vrednostima Neon baze. Test nalozi imaju lozinke
   koje su javne u repozitorijumu, pa ih na javnoj bazi ne ostavljati.

## Engine

`render.yaml` gradi `docker/engine.Dockerfile` i pokrece `engine/start-render.sh`: migracije, tri worker procesa
(mail, report, ocena ribolova) i gunicorn sa gevent worker-om, sve u jednom besplatnom web servisu.
Tajne se unose u Render dashboard, a `SECRET_KEY` i `JWT_SECRET_KEY` Render sam generise.

## Ogranicenja

- Posle 15 minuta bez saobracaja servis se gasi, pa prvi zahtev traje oko minut. Dok spava, ni worker-i ne rade.
- Besplatan Render Key Value (25 MB) ne cuva podatke posle restarta: gube se poslovi u redu i crna lista tokena,
  pa odjavljeni token ponovo vazi do isteka.
- Koristi se Render Key Value umesto Upstash-a jer na privatnoj mrezi ne trazi TLS.
- Slike se cuvaju u bazi; Cloudinary nije potreban.
