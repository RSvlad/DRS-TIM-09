"""Profil autora (#25): javni podaci, prosek, broj lokacija, najveci ulov i `record_catch`."""
import itertools
from datetime import date

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import Catch, FishSpecies, Image, Location, LocationRating, Role
from app.modules.catches.records import record_catch

_counter = itertools.count(1)


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


def make_location(author, **fields):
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
    db.session.add(LocationRating(location_id=location.id, user_id=user.id, value=value))
    db.session.commit()


def make_catch(user, location, weight, caught_at=date(2026, 6, 1), species="som"):
    catch = Catch(
        user_id=user.id, location_id=location.id, species_id=FishSpecies.query.filter_by(name=species).one().id,
        weight_kg=weight, length_cm=50.0, caught_at=caught_at,
    )
    db.session.add(catch)
    db.session.commit()
    return catch


def get_profile(client, user_id):
    return client.get("/authors/{}".format(user_id))


# --- Osnovni podaci i ovlascenja ---

def test_profil_je_javan_i_ima_osnovne_podatke(client, author):
    resp = get_profile(client, author.id)  # bez tokena
    assert resp.status_code == 200
    body = resp.get_json()["author"]
    assert body["id"] == author.id
    assert body["first_name"] == author.first_name and body["last_name"] == author.last_name
    assert body["joined_at"] == author.created_at.isoformat()
    assert body["image_url"] is None


def test_profil_ne_sadrzi_privatne_podatke(client, author):
    body = get_profile(client, author.id).get_json()["author"]
    assert set(body) == {
        "id", "first_name", "last_name", "image_url", "joined_at", "location_count", "average_rating",
        "rating_count", "biggest_catch",
    }
    text = get_profile(client, author.id).get_data(as_text=True)
    assert author.email not in text and "password" not in text


def test_slika_profila_je_putanja(client, author):
    image = Image(owner_id=author.id, content_type="image/png", data=b"x", size=1)
    db.session.add(image)
    db.session.commit()
    author.image_id = image.id
    db.session.commit()
    assert get_profile(client, author.id).get_json()["author"]["image_url"] == "/uploads/{}".format(image.id)


def test_nepostojeci_korisnik_je_404(client):
    assert get_profile(client, 99999).status_code == 404


@pytest.mark.parametrize("role", [Role.RIBOLOVAC, Role.ADMINISTRATOR])
def test_korisnik_koji_nije_autor_je_404(client, make_user, role):
    assert get_profile(client, make_user(role).id).status_code == 404


def test_id_koji_nije_broj_je_404(client):
    assert client.get("/authors/abc").status_code == 404


# --- Broj lokacija i prosek ---

def test_autor_bez_lokacija(client, author):
    body = get_profile(client, author.id).get_json()["author"]
    assert body["location_count"] == 0
    assert body["average_rating"] is None and body["rating_count"] == 0
    assert body["biggest_catch"] is None


def test_broj_lokacija_ukljucuje_neocenjene_i_ne_tudje(client, author, make_user):
    rated, _unrated = make_location(author), make_location(author)
    make_location(make_user(Role.AUTOR))  # tudja lokacija
    rate(rated, make_user(Role.RIBOLOVAC), 5)
    body = get_profile(client, author.id).get_json()["author"]
    assert body["location_count"] == 2
    assert body["rating_count"] == 1


def test_prosek_je_prosek_svih_ocena_svih_lokacija(client, author, make_user):
    first, second = make_location(author), make_location(author)
    fishers = [make_user(Role.RIBOLOVAC) for _ in range(3)]
    rate(first, fishers[0], 5)           # lokacija 1: prosek 5
    rate(second, fishers[0], 3)          # lokacija 2: ocene 3 i 2, prosek 2.5
    rate(second, fishers[1], 2)
    rate(second, fishers[2], 2)
    body = get_profile(client, author.id).get_json()["author"]
    # Prosek svih 4 ocena = 3.0; prosek proseka lokacija bio bi 3.75
    assert body["rating_count"] == 4
    assert body["average_rating"] == 3.0


def test_prosek_je_na_jednu_decimalu(client, author, make_user):
    location = make_location(author)
    for value in (5, 4, 4):
        rate(location, make_user(Role.RIBOLOVAC), value)
    assert get_profile(client, author.id).get_json()["author"]["average_rating"] == 4.3


def test_ocene_tudjih_lokacija_se_ne_racunaju(client, author, make_user):
    other = make_user(Role.AUTOR)
    rate(make_location(other), make_user(Role.RIBOLOVAC), 1)
    body = get_profile(client, author.id).get_json()["author"]
    assert body["average_rating"] is None and body["rating_count"] == 0


# --- Najveci ulov ---

def test_najveci_ulov_je_najtezi_koji_je_autor_licno_zabelezio(client, author, make_user):
    location = make_location(author)
    make_catch(author, location, 2.5)
    heaviest = make_catch(author, location, 7.25, species="stuka")
    make_catch(author, location, 4.0)
    body = get_profile(client, author.id).get_json()["author"]["biggest_catch"]
    assert body["id"] == heaviest.id
    assert body["weight_kg"] == 7.25
    assert body["species"]["name"] == "stuka"
    assert body["location"] == {"id": location.id, "name": location.name}


def test_ulovi_drugih_na_autorovim_lokacijama_se_ne_racunaju(client, author, make_user):
    location = make_location(author)
    make_catch(make_user(Role.RIBOLOVAC), location, 20.0)
    assert get_profile(client, author.id).get_json()["author"]["biggest_catch"] is None


def test_autorov_ulov_na_tudjoj_lokaciji_se_racuna(client, author, make_user):
    foreign = make_location(make_user(Role.AUTOR))
    catch = make_catch(author, foreign, 3.0)
    assert get_profile(client, author.id).get_json()["author"]["biggest_catch"]["id"] == catch.id


def test_jednaka_tezina_pobedjuje_raniji_datum_pa_manji_id(author):
    location = make_location(author)
    make_catch(author, location, 5.0, caught_at=date(2026, 7, 1))
    earliest = make_catch(author, location, 5.0, caught_at=date(2026, 5, 1))
    make_catch(author, location, 5.0, caught_at=date(2026, 5, 1))  # isti datum, veci id
    assert record_catch(user_id=author.id).id == earliest.id


def test_record_catch_filtrira_po_lokaciji_i_korisniku(author, make_user):
    one, two = make_location(author), make_location(author)
    fisher = make_user(Role.RIBOLOVAC)
    make_catch(author, one, 9.0)
    on_two = make_catch(fisher, two, 3.0)
    assert record_catch(location_id=two.id).id == on_two.id
    assert record_catch(location_id=two.id, user_id=author.id) is None
    assert record_catch(location_id=one.id, user_id=fisher.id) is None
    assert record_catch(user_id=author.id).weight_kg == 9.0


def test_record_catch_bez_ulova_je_none(author):
    assert record_catch(user_id=author.id) is None


# --- Upiti ---

def test_profil_koristi_malo_upita_bez_obzira_na_broj_ulova(client, author):
    location = make_location(author)
    for weight in range(1, 15):
        make_catch(author, location, float(weight))
    statements = []

    def capture(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", capture)
    try:
        assert get_profile(client, author.id).status_code == 200
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
    assert len(statements) <= 5, statements


# --- Lista lokacija autora (postojeci filter koristi stranica profila) ---

def test_lista_lokacija_autora_preko_author_id(client, author, make_user):
    mine = [make_location(author), make_location(author)]
    make_location(make_user(Role.AUTOR))
    resp = client.get("/locations?author_id={}".format(author.id))
    assert resp.status_code == 200
    assert {item["id"] for item in resp.get_json()["items"]} == {m.id for m in mine}
