# Ocena povoljnosti ribolova

Ocena iz #33 je heuristicka procena vremenskih uslova, od 0 do 100. Ne predvidja ulov i ne
uzima u obzir vrstu ribe, lokalna pravila ili bezbednost izlaska na vodu.

## Formula

Za svaki dan koristi se sredina minimalne i maksimalne temperature, maksimalna brzina vetra
i dnevni srednji pritisak sveden na nivo mora. Jedinice su °C, km/h i hPa.

Svaka komponenta daje 0–100 poena. U idealnom opsegu daje 100, a izmedju idealnih i spoljasnjih
granica vrednost se menja linearno.

| Komponenta | Spoljasnje granice | Idealni opseg |
| --- | --- | --- |
| Temperatura | 0–40 °C | 15–24 °C |
| Vetar | 0–40 km/h | 0–8 km/h |
| Pritisak | 980–1050 hPa | 1010–1025 hPa |
| Promena pritiska | 0–10 hPa | 0–2 hPa |

Promena je apsolutna razlika srednjeg pritiska u odnosu na prethodni uzastopni dan.
Kad prethodni dan ili njegov pritisak nisu dostupni, trend dobija neutralnih 60 poena.
Ukupna ocena je zaokruzen zbir komponenti sa tezinama 40% temperatura, 35% vetar,
17,5% pritisak i 7,5% trend. Koristi se Python `round`.

Kategorije su nepovoljni (0–39), umereni (40–69) i povoljni (70–100). Svaki dan dobija
kratku preporuku. Ako nedostaje temperatura, vetar ili pritisak, ocena i kategorija su
`null`, uz poruku da nema dovoljno podataka.

## Worker i upotreba

`app.fishing_score.enqueue_scores(forecast)` zakazuje dnevne ocene iz prognoze weather modula.
Vraca `id`, `status` i `scores`. `get_score_job(id)` cita stanje iz Redis-a.
Worker racuna ocene u zasebnom procesu. Isti ulaz i verzija formule koriste isti posao.
Posao na cekanju istice posle 5 minuta, a rezultat posle jednog sata. Ako posao istekne,
moze se ponovo zakazati. Nedostupan Redis pri zakazivanju vraca gresku 503.

Preuzimanje posla i upis roka obrade od 30 sekundi obavljaju se atomarno u Redis-u.
Worker vraca poslove kojima je rok istekao u red. Rezultat moze da upise samo worker
koji ima vazecu oznaku preuzimanja tog posla. Posle prekida veze ili gasenja procesa
drugi worker moze da preuzme posao po isteku roka.

Docker Compose pokrece servis `fishing-scorer`. Rucna provera iz PowerShell-a

```powershell
docker compose up -d --build
docker compose exec engine flask --app wsgi fishing-score submit 44.8 20.4
docker compose exec engine flask --app wsgi fishing-score status <id>
```

Poslednju komandu pokrenuti sa vracenim ID-jem kad worker zavrsi. Za lokalno pokretanje
van Docker-a koristiti `flask --app wsgi fishing-score-worker` u posebnom terminalu.
REST ruta i prikaz prognoze pripadaju zadatku #34.
