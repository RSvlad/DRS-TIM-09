"""Omiljene lokacije (#22): dodavanje, uklanjanje, lista, broj omiljenih, kaskadno brisanje i invalidacija kesa."""
import itertools

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import FishSpecies, Location, LocationFavorite, Role, User
from app.modules.locations import favorite_routes, routes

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


def favorite(location, user):
    """Upisuje omiljenu direktno u bazu."""
    row = LocationFavorite(location_id=location.id, user_id=user.id)
    db.session.add(row)
    db.session.commit()
    return row


def url(location, suffix="favorite"):
    return "/locations/{}/{}".format(location.id, suffix)


@pytest.fixture
def location(author):
    return make_location(author)


@pytest.fixture
def fisher(make_user):
    return make_user(Role.RIBOLOVAC)


# --- Dodavanje i uklanjanje ---

def test_dodavanje_u_omiljene(client, auth, location, fisher):
    resp = client.put(url(location), headers=auth(fisher))
    assert resp.status_code == 200
    assert resp.get_json() == {"is_favorite": True, "favorites_count": 1}
    assert LocationFavorite.query.count() == 1


def test_dodavanje_je_idempotentno(client, auth, location, fisher):
    client.put(url(location), headers=auth(fisher))
    resp = client.put(url(location), headers=auth(fisher))
    assert resp.status_code == 200
    assert resp.get_json() == {"is_favorite": True, "favorites_count": 1}
    assert LocationFavorite.query.count() == 1


def test_autor_moze_da_doda_sopstvenu_lokaciju(client, auth, location, author):
    resp = client.put(url(location), headers=auth(author))
    assert resp.status_code == 200
    assert resp.get_json()["is_favorite"] is True


def test_uklanjanje_iz_omiljenih(client, auth, location, fisher):
    favorite(location, fisher)
    assert client.delete(url(location), headers=auth(fisher)).status_code == 204
    assert LocationFavorite.query.count() == 0
    assert client.get(url(location), headers=auth(fisher)).get_json() == {"is_favorite": False, "favorites_count": 0}


def test_uklanjanje_nije_omiljene_je_204(client, auth, location, fisher):
    assert client.delete(url(location), headers=auth(fisher)).status_code == 204
    assert client.delete(url(location), headers=auth(fisher)).status_code == 204


def test_uklanjanje_dodirne_samo_moju_omiljenu(client, auth, location, fisher, make_user):
    drugi = make_user()
    favorite(location, drugi)
    assert client.delete(url(location), headers=auth(fisher)).status_code == 204
    assert LocationFavorite.query.one().user_id == drugi.id


def test_posle_uklanjanja_moze_ponovo_da_se_doda(client, auth, location, fisher):
    client.put(url(location), headers=auth(fisher))
    client.delete(url(location), headers=auth(fisher))
    assert client.put(url(location), headers=auth(fisher)).get_json() == {"is_favorite": True, "favorites_count": 1}


def test_stanje_omiljene(client, auth, location, fisher, make_user):
    favorite(location, make_user())
    assert client.get(url(location), headers=auth(fisher)).get_json() == {"is_favorite": False, "favorites_count": 1}
    client.put(url(location), headers=auth(fisher))
    assert client.get(url(location), headers=auth(fisher)).get_json() == {"is_favorite": True, "favorites_count": 2}


def test_istovremeno_dodavanje_iste_omiljene_nije_greska(client, auth, location, fisher, monkeypatch):
    """Dupli klik: omiljena vec postoji, a prva provera je ne vidi; ne sme da bude 500 ni dva reda."""
    favorite(location, fisher)
    stvarna = favorite_routes._is_favorite
    pozivi = []

    def prva_ne_vidi(location_id, user_id):
        pozivi.append(1)
        return False if len(pozivi) == 1 else stvarna(location_id, user_id)

    monkeypatch.setattr(favorite_routes, "_is_favorite", prva_ne_vidi)
    resp = client.put(url(location), headers=auth(fisher))
    assert resp.status_code == 200
    assert resp.get_json() == {"is_favorite": True, "favorites_count": 1}
    assert LocationFavorite.query.count() == 1


def test_lokacija_obrisana_tokom_dodavanja_je_404(client, auth, location, fisher, monkeypatch):
    """Autor obrise lokaciju izmedju provere i upisa: insert pada na spoljnom kljucu, a ne sme da bude 200."""
    stvarna = favorite_routes._get_location

    def pa_obrisi(location_id):
        found = stvarna(location_id)
        db.session.execute(Location.__table__.delete().where(Location.id == location_id))
        db.session.commit()
        return found

    monkeypatch.setattr(favorite_routes, "_get_location", pa_obrisi)
    assert client.put(url(location), headers=auth(fisher)).status_code == 404
    assert LocationFavorite.query.count() == 0


# --- Ovlascenja i nepostojeca lokacija ---

def test_bez_prijave_nema_omiljenih(client, location):
    assert client.get(url(location)).status_code == 401
    assert client.put(url(location)).status_code == 401
    assert client.delete(url(location)).status_code == 401
    assert client.get("/locations/favorites").status_code == 401
    assert client.get("/locations/favorites/ids").status_code == 401


def test_nepostojeca_lokacija_je_404(client, auth, fisher):
    for method in ("get", "put", "delete"):
        resp = getattr(client, method)("/locations/9999/favorite", headers=auth(fisher))
        assert resp.status_code == 404, method


# --- Lista mojih omiljenih ---

def test_lista_ima_samo_moje_omiljene_najskorije_prva(client, auth, author, fisher, make_user):
    prva, druga, treca, tudja = (make_location(author) for _ in range(4))
    favorite(prva, fisher)
    favorite(druga, fisher)
    favorite(treca, fisher)
    favorite(tudja, make_user())

    body = client.get("/locations/favorites", headers=auth(fisher)).get_json()
    assert [i["id"] for i in body["items"]] == [treca.id, druga.id, prva.id]
    assert (body["page"], body["per_page"], body["total"], body["pages"]) == (1, 20, 3, 1)


def test_lista_ima_oblik_liste_lokacija(client, auth, location, fisher, make_user):
    favorite(location, fisher)
    favorite(location, make_user())
    item = client.get("/locations/favorites", headers=auth(fisher)).get_json()["items"][0]
    assert item["name"] == location.name
    assert item["favorites_count"] == 2
    assert {"average_rating", "rating_count", "species", "author", "image_url"} <= set(item)
    assert "equipment" not in item and "technique" not in item  # kao u `GET /locations`


def test_prazna_lista_omiljenih(client, auth, fisher):
    body = client.get("/locations/favorites", headers=auth(fisher)).get_json()
    assert body == {"items": [], "page": 1, "per_page": 20, "total": 0, "pages": 0}


def test_paginacija_liste_omiljenih(client, auth, author, fisher):
    lokacije = [make_location(author) for _ in range(5)]
    for lokacija in lokacije:
        favorite(lokacija, fisher)

    prva = client.get("/locations/favorites?per_page=2", headers=auth(fisher)).get_json()
    assert [i["id"] for i in prva["items"]] == [lokacije[4].id, lokacije[3].id]
    assert (prva["total"], prva["pages"]) == (5, 3)
    treca = client.get("/locations/favorites?per_page=2&page=3", headers=auth(fisher)).get_json()
    assert [i["id"] for i in treca["items"]] == [lokacije[0].id]
    posle = client.get("/locations/favorites?per_page=2&page=9", headers=auth(fisher)).get_json()
    assert posle["items"] == []


@pytest.mark.parametrize("query", ["page=0", "page=x", "per_page=0", "per_page=101", "page=99999999999999999999"])
def test_nevalidna_paginacija_je_422(client, auth, fisher, query):
    assert client.get("/locations/favorites?" + query, headers=auth(fisher)).status_code == 422


def test_lista_id_jevi(client, auth, author, fisher, make_user):
    prva, druga, tudja = (make_location(author) for _ in range(3))
    favorite(prva, fisher)
    favorite(druga, fisher)
    favorite(tudja, make_user())
    assert client.get("/locations/favorites/ids", headers=auth(fisher)).get_json() == {"ids": [druga.id, prva.id]}


def test_broj_upita_liste_omiljenih_ne_zavisi_od_broja_lokacija(client, auth, author, fisher, make_user):
    headers = auth(fisher)  # token se pravi odmah, dok je korisnik jos vezan za sesiju (remove() ga odvaja)

    def count_queries():
        statements = []

        def on_execute(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        db.session.remove()
        event.listen(db.engine, "before_cursor_execute", on_execute)
        try:
            assert client.get("/locations/favorites", headers=headers).status_code == 200
        finally:
            event.remove(db.engine, "before_cursor_execute", on_execute)
        return len(statements)

    favorite(make_location(author), fisher)
    za_jednu = count_queries()
    for _ in range(5):
        lokacija = make_location(make_user(Role.AUTOR))
        favorite(lokacija, make_user())
        favorite(lokacija, make_user())
    assert count_queries() == za_jednu


# --- Broj omiljenih u detalju i listi lokacija ---

def test_lokacija_bez_omiljenih_ima_nulu(client, location):
    assert client.get("/locations/{}".format(location.id)).get_json()["location"]["favorites_count"] == 0
    assert client.get("/locations").get_json()["items"][0]["favorites_count"] == 0


def test_detalj_i_lista_vracaju_broj_omiljenih(client, author, make_user):
    popularna, jedna, nijedna = (make_location(author) for _ in range(3))
    a, b = make_user(), make_user()
    favorite(popularna, a)
    favorite(popularna, b)
    favorite(jedna, a)

    detail = client.get("/locations/{}".format(popularna.id)).get_json()["location"]
    assert detail["favorites_count"] == 2
    items = {i["id"]: i["favorites_count"] for i in client.get("/locations").get_json()["items"]}
    assert items == {popularna.id: 2, jedna.id: 1, nijedna.id: 0}


def test_broj_upita_liste_lokacija_ne_zavisi_od_broja_omiljenih(client, author, make_user):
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

    favorite(make_location(author), make_user())
    za_jednu = count_queries()
    for _ in range(5):
        lokacija = make_location(make_user(Role.AUTOR))
        favorite(lokacija, make_user())
        favorite(lokacija, make_user())
    assert count_queries() == za_jednu


# --- Baza ---

def test_baza_odbija_drugu_omiljenu_istog_korisnika(location, fisher):
    favorite(location, fisher)
    db.session.add(LocationFavorite(location_id=location.id, user_id=fisher.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_brisanje_lokacije_brise_njene_omiljene(client, auth, location, author, fisher):
    favorite(location, fisher)
    assert client.delete("/locations/{}".format(location.id), headers=auth(author)).status_code == 204
    assert LocationFavorite.query.count() == 0


def test_brisanje_naloga_brise_omiljene_tog_korisnika(location, fisher, make_user):
    drugi = make_user()
    favorite(location, fisher)
    favorite(location, drugi)
    db.session.execute(User.__table__.delete().where(User.id == fisher.id))  # kao admin: direktno u bazi
    db.session.commit()
    assert [f.user_id for f in LocationFavorite.query.all()] == [drugi.id]


# --- Poziv invalidacije kesa (#24) ---

def test_promena_omiljenih_zove_invalidaciju_kesa(client, auth, location, fisher, monkeypatch):
    pozivi = []
    monkeypatch.setattr(favorite_routes, "invalidate_location_caches", lambda: pozivi.append(1))

    client.put(url(location), headers=auth(fisher))
    client.delete(url(location), headers=auth(fisher))
    assert pozivi == [1, 1]


def test_bez_promene_nema_invalidacije_kesa(client, auth, location, fisher, monkeypatch):
    pozivi = []
    monkeypatch.setattr(favorite_routes, "invalidate_location_caches", lambda: pozivi.append(1))

    client.delete(url(location), headers=auth(fisher))  # nije omiljena, nista se ne menja
    client.put(url(location), headers=auth(fisher))
    del pozivi[:]
    client.put(url(location), headers=auth(fisher))  # vec omiljena, nista se ne menja
    client.get(url(location), headers=auth(fisher))
    client.get("/locations/favorites", headers=auth(fisher))
    assert pozivi == []


def test_brisanje_lokacije_i_dalje_zove_invalidaciju_kesa(client, auth, location, author, monkeypatch):
    pozivi = []
    monkeypatch.setattr(routes, "invalidate_location_caches", lambda: pozivi.append(1))
    client.delete("/locations/{}".format(location.id), headers=auth(author))
    assert pozivi == [1]
