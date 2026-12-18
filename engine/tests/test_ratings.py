"""Ocene lokacija (#21): davanje, izmena, brisanje, prosek, ovlascenja, kaskadno brisanje i top autori."""
import itertools

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import FishSpecies, Location, LocationRating, Role, User
from app.modules.locations import rating_routes, routes
from app.reports import stats

_counter = itertools.count(1)


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


def make_location(author, **fields):
    """Upisuje lokaciju direktno u bazu."""
    data = {
        "name": "Lokacija {}".format(next(_counter)), "latitude": 44.8, "longitude": 20.4,
        "water_type": "reka", "season": "leto", "time_of_day": "dan", "trip_duration_hours": 4,
        "difficulty": "srednji", "recommended_anglers": 2, "equipment": "Oprema", "technique": "Tehnika",
    }
    data.update(fields)
    location = Location(author_id=author.id, **data)
    location.species = FishSpecies.query.filter_by(name="som").all()
    db.session.add(location)
    db.session.commit()
    return location


def rate(location, user, value):
    """Upisuje ocenu direktno u bazu."""
    db.session.add(LocationRating(location_id=location.id, user_id=user.id, value=value))
    db.session.commit()


def put(client, auth, location, user, body):
    return client.put("/locations/{}/rating".format(location.id), json=body, headers=auth(user))


@pytest.fixture
def location(author):
    return make_location(author)


@pytest.fixture
def fisher(make_user):
    return make_user(Role.RIBOLOVAC)


# --- Davanje i izmena ---

def test_ribolovac_daje_ocenu(client, auth, location, fisher):
    resp = put(client, auth, location, fisher, {"value": 4})
    assert resp.status_code == 200
    assert resp.get_json() == {"average_rating": 4.0, "rating_count": 1, "my_rating": 4}
    assert LocationRating.query.count() == 1


def test_drugi_autor_moze_da_oceni_tudju_lokaciju(client, auth, location, make_user):
    drugi_autor = make_user(Role.AUTOR)
    assert put(client, auth, location, drugi_autor, {"value": 5}).status_code == 200


def test_izmena_ocene_ne_pravi_novu(client, auth, location, fisher):
    put(client, auth, location, fisher, {"value": 2})
    resp = put(client, auth, location, fisher, {"value": 5})
    assert resp.status_code == 200
    assert resp.get_json() == {"average_rating": 5.0, "rating_count": 1, "my_rating": 5}
    assert LocationRating.query.count() == 1


def test_prosek_i_broj_ocena_vise_korisnika(client, auth, location, make_user):
    korisnici = [make_user() for _ in range(3)]
    for user, value in zip(korisnici, (5, 5, 4)):
        put(client, auth, location, user, {"value": value})
    resp = client.get("/locations/{}/rating".format(location.id), headers=auth(korisnici[2]))
    # 14 / 3 = 4.666..., zaokruzeno jednom, na 1 decimalu (klijent ga vec ne zaokruzuje ponovo);
    # my_rating je samo ocena prijavljenog korisnika
    assert resp.get_json() == {"average_rating": 4.7, "rating_count": 3, "my_rating": 4}


@pytest.mark.parametrize("body", [
    {"value": 0}, {"value": 6}, {"value": -1}, {"value": 4.5}, {"value": "4"}, {"value": True}, {"value": None},
    {}, [],
])
def test_nevalidna_ocena_je_422(client, auth, location, fisher, body):
    resp = put(client, auth, location, fisher, body)
    assert resp.status_code == 422
    assert LocationRating.query.count() == 0


def test_nevalidna_izmena_ne_menja_staru_ocenu(client, auth, location, fisher):
    put(client, auth, location, fisher, {"value": 3})
    assert put(client, auth, location, fisher, {"value": 9}).status_code == 422
    assert LocationRating.query.one().value == 3


def test_istovremena_ocena_istog_korisnika_samo_menja_vrednost(client, auth, location, fisher, monkeypatch):
    """Dupli klik: ocena vec postoji, a prva provera je ne vidi; ne sme da bude 500 ni dve ocene."""
    rate(location, fisher, 2)
    stvarna = rating_routes._find_rating
    pozivi = []

    def prva_ne_vidi(location_id, user_id):
        pozivi.append(1)
        return None if len(pozivi) == 1 else stvarna(location_id, user_id)

    monkeypatch.setattr(rating_routes, "_find_rating", prva_ne_vidi)
    resp = put(client, auth, location, fisher, {"value": 5})
    assert resp.status_code == 200
    assert resp.get_json()["my_rating"] == 5
    assert LocationRating.query.count() == 1


def test_ocena_se_upisuje_i_kad_ponovno_citanje_ne_vidi_red(client, auth, location, fisher, monkeypatch):
    """MySQL (REPEATABLE READ): snimak transakcije ne vidi ocenu koju je drugi zahtev upravo upisao.

    Zato se posle neuspelog insert-a vrednost menja UPDATE-om, a ne ponovnim citanjem.
    """
    rate(location, fisher, 2)
    monkeypatch.setattr(rating_routes, "_find_rating", lambda location_id, user_id: None)  # nikad ne vidi red
    resp = put(client, auth, location, fisher, {"value": 5})
    assert resp.status_code == 200
    monkeypatch.undo()
    assert LocationRating.query.one().value == 5


def test_lokacija_obrisana_tokom_ocenjivanja_je_404(client, auth, location, fisher, monkeypatch):
    """Autor obrise lokaciju izmedju provere i upisa ocene: insert pada na spoljnom kljucu, a ne sme da bude 200."""
    stvarna = rating_routes._get_rateable_location

    def pa_obrisi(location_id):
        found = stvarna(location_id)
        db.session.execute(Location.__table__.delete().where(Location.id == location_id))
        db.session.commit()
        return found

    monkeypatch.setattr(rating_routes, "_get_rateable_location", pa_obrisi)
    resp = put(client, auth, location, fisher, {"value": 4})
    assert resp.status_code == 404
    assert LocationRating.query.count() == 0


# --- Ovlascenja i nepostojeca lokacija ---

def test_autor_ne_ocenjuje_sopstvenu_lokaciju(client, auth, location, author):
    resp = put(client, auth, location, author, {"value": 5})
    assert resp.status_code == 403
    assert LocationRating.query.count() == 0


def test_bez_prijave_nema_ocena(client, location):
    url = "/locations/{}/rating".format(location.id)
    assert client.get(url).status_code == 401
    assert client.put(url, json={"value": 3}).status_code == 401
    assert client.delete(url).status_code == 401


def test_nepostojeca_lokacija_je_404(client, auth, fisher):
    for method, kwargs in (("get", {}), ("put", {"json": {"value": 3}}), ("delete", {})):
        resp = getattr(client, method)("/locations/9999/rating", headers=auth(fisher), **kwargs)
        assert resp.status_code == 404, method


def test_moja_ocena_je_null_dok_nisam_ocenio(client, auth, location, fisher, make_user):
    rate(location, make_user(), 5)
    resp = client.get("/locations/{}/rating".format(location.id), headers=auth(fisher))
    assert resp.get_json() == {"average_rating": 5.0, "rating_count": 1, "my_rating": None}


# --- Brisanje ocene ---

def test_brisanje_ocene_menja_prosek(client, auth, location, fisher, make_user):
    rate(location, make_user(), 2)
    put(client, auth, location, fisher, {"value": 5})

    resp = client.delete("/locations/{}/rating".format(location.id), headers=auth(fisher))
    assert resp.status_code == 204

    body = client.get("/locations/{}/rating".format(location.id), headers=auth(fisher)).get_json()
    assert body == {"average_rating": 2.0, "rating_count": 1, "my_rating": None}


def test_brisanje_dodirne_samo_moju_ocenu(client, auth, location, fisher, make_user):
    drugi = make_user()
    rate(location, drugi, 4)
    resp = client.delete("/locations/{}/rating".format(location.id), headers=auth(fisher))
    assert resp.status_code == 404  # fisher nema ocenu; tudja ostaje
    assert LocationRating.query.one().user_id == drugi.id


def test_dvostruko_brisanje_je_404(client, auth, location, fisher):
    rate(location, fisher, 3)
    url = "/locations/{}/rating".format(location.id)
    assert client.delete(url, headers=auth(fisher)).status_code == 204
    assert client.delete(url, headers=auth(fisher)).status_code == 404


def test_istovremeno_brisanje_iste_ocene_nije_500(client, auth, location, fisher, monkeypatch):
    """Drugi zahtev je obrisao ocenu izmedju ucitavanja lokacije i brisanja: 404, ne greska servera."""
    rate(location, fisher, 3)
    stvarna = rating_routes._get_location

    def pa_obrisi_ocenu(location_id):
        found = stvarna(location_id)
        db.session.execute(LocationRating.__table__.delete())
        db.session.commit()
        return found

    monkeypatch.setattr(rating_routes, "_get_location", pa_obrisi_ocenu)
    assert client.delete("/locations/{}/rating".format(location.id), headers=auth(fisher)).status_code == 404


def test_posle_brisanja_moze_ponovo_da_se_oceni(client, auth, location, fisher):
    put(client, auth, location, fisher, {"value": 1})
    client.delete("/locations/{}/rating".format(location.id), headers=auth(fisher))
    assert put(client, auth, location, fisher, {"value": 4}).get_json()["my_rating"] == 4


# --- Prosek u detalju i listi ---

def test_lokacija_bez_ocena_ima_null_prosek_i_nula_ocena(client, location):
    detail = client.get("/locations/{}".format(location.id)).get_json()["location"]
    assert detail["average_rating"] is None and detail["rating_count"] == 0
    item = client.get("/locations").get_json()["items"][0]
    assert item["average_rating"] is None and item["rating_count"] == 0


def test_detalj_i_lista_vracaju_prosek_i_broj_ocena(client, author, location, make_user):
    ocenjena_dva_puta = location
    ocenjena_jednom = make_location(author)
    neocenjena = make_location(author)
    a, b = make_user(), make_user()
    rate(ocenjena_dva_puta, a, 4)
    rate(ocenjena_dva_puta, b, 5)
    rate(ocenjena_jednom, a, 1)

    detail = client.get("/locations/{}".format(ocenjena_dva_puta.id)).get_json()["location"]
    assert (detail["average_rating"], detail["rating_count"]) == (4.5, 2)

    items = {i["id"]: i for i in client.get("/locations").get_json()["items"]}
    assert (items[ocenjena_dva_puta.id]["average_rating"], items[ocenjena_dva_puta.id]["rating_count"]) == (4.5, 2)
    assert (items[ocenjena_jednom.id]["average_rating"], items[ocenjena_jednom.id]["rating_count"]) == (1.0, 1)
    assert (items[neocenjena.id]["average_rating"], items[neocenjena.id]["rating_count"]) == (None, 0)


def test_broj_upita_liste_ne_zavisi_od_broja_ocena(client, author, make_user):
    def count_queries():
        statements = []

        def on_execute(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        db.session.remove()
        event.listen(db.engine, "before_cursor_execute", on_execute)
        try:
            assert client.get("/locations").status_code == 200
        finally:
            event.remove(db.engine, "before_cursor_execute", on_execute)
        return len(statements)

    rate(make_location(author), make_user(), 3)
    za_jednu = count_queries()
    for _ in range(5):
        lokacija = make_location(make_user(Role.AUTOR))
        rate(lokacija, make_user(), 5)
        rate(lokacija, make_user(), 4)
    assert count_queries() == za_jednu  # prosek za celu stranicu je jedan upit, ne upit po lokaciji


# --- Baza ---

def test_baza_odbija_ocenu_van_opsega(location, fisher):
    for value in (0, 6):
        db.session.add(LocationRating(location_id=location.id, user_id=fisher.id, value=value))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_baza_odbija_drugu_ocenu_istog_korisnika(location, fisher):
    rate(location, fisher, 3)
    db.session.add(LocationRating(location_id=location.id, user_id=fisher.id, value=4))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_brisanje_lokacije_brise_njene_ocene(client, auth, location, author, fisher):
    rate(location, fisher, 4)
    assert client.delete("/locations/{}".format(location.id), headers=auth(author)).status_code == 204
    assert LocationRating.query.count() == 0


def test_brisanje_naloga_brise_ocene_tog_korisnika(location, fisher, make_user):
    drugi = make_user()
    rate(location, fisher, 1)
    rate(location, drugi, 5)
    db.session.execute(User.__table__.delete().where(User.id == fisher.id))  # kao admin: direktno u bazi
    db.session.commit()
    assert [r.user_id for r in LocationRating.query.all()] == [drugi.id]


# --- Poziv invalidacije kesa (#24) ---

def test_izmene_ocena_i_lokacija_zovu_invalidaciju_kesa(client, auth, author, fisher, monkeypatch):
    pozivi = []
    monkeypatch.setattr(rating_routes, "invalidate_location_caches", lambda: pozivi.append("ocena"))
    monkeypatch.setattr(routes, "invalidate_location_caches", lambda: pozivi.append("lokacija"))
    location = make_location(author)

    put(client, auth, location, fisher, {"value": 3})
    put(client, auth, location, fisher, {"value": 4})
    client.delete("/locations/{}/rating".format(location.id), headers=auth(fisher))
    assert pozivi == ["ocena", "ocena", "ocena"]

    del pozivi[:]
    put(client, auth, location, author, {"value": 3})  # odbijeno (403), nista se nije promenilo
    put(client, auth, location, fisher, {"value": 9})  # nevalidno (422)
    assert pozivi == []


def test_promena_slike_zove_invalidaciju_kesa(client, auth, author, monkeypatch):
    pozivi = []
    monkeypatch.setattr(routes, "invalidate_location_caches", lambda: pozivi.append(1))
    monkeypatch.setattr(routes.uploads, "set_image", lambda *args, **kwargs: None)  # snimanje slike nije tema testa
    location = make_location(author)
    resp = client.put("/locations/{}/image".format(location.id), headers=auth(author))
    assert resp.status_code == 200
    assert pozivi == [1]


def test_brisanje_naloga_iz_admin_dela_zove_invalidaciju_kesa(client, auth, make_user, monkeypatch):
    from app.modules.admin import routes as admin_routes

    pozivi = []
    monkeypatch.setattr(admin_routes, "invalidate_location_caches", lambda: pozivi.append(1))
    autor = make_user(Role.AUTOR)
    make_location(autor)
    resp = client.delete("/admin/users/{}".format(autor.id), headers=auth(make_user(Role.ADMINISTRATOR)))
    assert resp.status_code == 204
    assert Location.query.count() == 0  # lokacije nestaju kaskadno, pa kes liste mora da se osvezi
    assert pozivi == [1]


def test_dodavanje_izmena_i_brisanje_lokacije_zovu_invalidaciju_kesa(client, auth, author, monkeypatch):
    def payload(**changes):
        data = {
            "name": "Dunav kod Zemuna", "latitude": 44.8486, "longitude": 20.4111, "water_type": "reka",
            "season": "leto", "time_of_day": "vece", "trip_duration_hours": 6, "difficulty": "srednji",
            "recommended_anglers": 2, "equipment": "Stap", "technique": "Sa dna",
            "species_ids": [FishSpecies.query.filter_by(name="som").one().id],
        }
        data.update(changes)
        return data

    pozivi = []
    monkeypatch.setattr(routes, "invalidate_location_caches", lambda: pozivi.append(1))

    created = client.post("/locations", json=payload(), headers=auth(author)).get_json()["location"]
    client.put("/locations/{}".format(created["id"]), json=payload(name="Nova"), headers=auth(author))
    client.delete("/locations/{}".format(created["id"]), headers=auth(author))
    assert len(pozivi) == 3


# --- Top autori i broj lokacija (admin pregled i PDF) ---

def test_broj_lokacija_za_izvestaj(author):
    assert stats.location_count() == 0
    make_location(author)
    make_location(author)
    assert stats.location_count() == 2


def test_top_autori_bez_ocena_je_prazna_lista(author):
    make_location(author)
    assert stats.top_authors() == []


def test_top_autori_poredak_i_polja(make_user):
    ocenjivaci = [make_user() for _ in range(3)]
    losiji, bolji, bez_ocena = (make_user(Role.AUTOR) for _ in range(3))
    l1, l2 = make_location(losiji), make_location(losiji)
    b1 = make_location(bolji)
    make_location(bez_ocena)  # autor bez ocena ne ulazi u listu
    rate(l1, ocenjivaci[0], 3)
    rate(l2, ocenjivaci[1], 4)
    rate(b1, ocenjivaci[0], 5)

    top = stats.top_authors()
    assert [a["id"] for a in top] == [bolji.id, losiji.id]
    assert top[0] == {
        "id": bolji.id, "first_name": "Test", "last_name": bolji.last_name, "email": bolji.email,
        "average_rating": 5.0, "rating_count": 1, "location_count": 1,
    }
    # prosek svih ocena autora (3 i 4 -> 3.5), broj ocena 2, a lokacija 2
    assert (top[1]["average_rating"], top[1]["rating_count"], top[1]["location_count"]) == (3.5, 2, 2)


def test_top_autori_prosek_je_nad_svim_ocenama_a_ne_nad_prosecima_lokacija(make_user):
    a, b, c = (make_user() for _ in range(3))
    autor = make_user(Role.AUTOR)
    sa_tri, sa_jednom = make_location(autor), make_location(autor)
    for user in (a, b, c):
        rate(sa_tri, user, 5)
    rate(sa_jednom, a, 1)
    # nad svim ocenama: (5 + 5 + 5 + 1) / 4 = 4.0; prosek proseka bi bio (5 + 1) / 2 = 3.0
    assert stats.top_authors()[0]["average_rating"] == 4.0


def test_top_autori_ista_ocena_odlucuje_broj_ocena_pa_id(make_user):
    ocenjivaci = [make_user() for _ in range(2)]
    manje, vise, isti_kao_vise = (make_user(Role.AUTOR) for _ in range(3))
    rate(make_location(manje), ocenjivaci[0], 4)
    for user in ocenjivaci:
        rate(make_location(vise), user, 4)
        rate(make_location(isti_kao_vise), user, 4)
    assert [a["id"] for a in stats.top_authors()] == [vise.id, isti_kao_vise.id, manje.id]


def test_top_autori_su_ograniceni_na_pet(make_user):
    ocenjivac = make_user()
    for _ in range(7):
        rate(make_location(make_user(Role.AUTOR)), ocenjivac, 4)
    assert len(stats.top_authors()) == 5
    assert len(stats.top_authors(limit=2)) == 2
