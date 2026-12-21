"""Dnevnik ulova (#27): vlasnistvo, validacija, slike, lokacije i izvestaj."""
import io
from datetime import date

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import Catch, FishSpecies, Image, Location, LocationFollow, Role
from app import realtime
from app.modules.auth.tokens import issue_token
from app.modules.catches import routes as catch_routes
from app.reports.stats import catch_count, most_caught_species

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


@pytest.fixture
def fisherman(make_user):
    return make_user(Role.RIBOLOVAC)


@pytest.fixture
def location(author):
    species = FishSpecies.query.filter_by(name="som").one()
    location = Location(
        author_id=author.id, name="Dunav", latitude=44.8, longitude=20.4, water_type="reka",
        season="leto", time_of_day="dan", trip_duration_hours=4, difficulty="srednji",
        recommended_anglers=2, equipment="Stap", technique="Sa dna", species=[species],
    )
    db.session.add(location)
    db.session.commit()
    return location


def payload(location, **changes):
    data = {
        "species_id": FishSpecies.query.filter_by(name="som").one().id,
        "location_id": location.id,
        "weight_kg": 3.25,
        "length_cm": 72.5,
        "caught_at": date.today().isoformat(),
    }
    data.update(changes)
    return data


def make_catch(user, location, species="som", **changes):
    fish = FishSpecies.query.filter_by(name=species).one()
    data = payload(location, species_id=fish.id, **changes)
    catch = Catch(user_id=user.id, species_id=fish.id, **{
        "location_id": data["location_id"], "weight_kg": data["weight_kg"],
        "length_cm": data["length_cm"], "caught_at": date.fromisoformat(data["caught_at"]),
    })
    db.session.add(catch)
    db.session.commit()
    return catch


def test_javni_ulovi_i_rekord_lokacije(client, fisherman, author, location):
    location_id = location.id
    assert client.get(f"/locations/{location_id}/catches/record").get_json() == {"record": None}
    assert client.get(f"/locations/{location_id}/catches").get_json()["total"] == 0
    later = make_catch(fisherman, location, weight_kg=8, caught_at="2025-06-03")
    earlier = make_catch(author, location, weight_kg=8, caught_at="2025-06-01")
    make_catch(fisherman, location, weight_kg=2, caught_at="2025-06-04")

    response = client.get(f"/locations/{location_id}/catches?page=1&per_page=2")
    assert response.status_code == 200
    body = response.get_json()
    assert (body["page"], body["per_page"], body["total"]) == (1, 2, 3)
    assert body["items"][1]["id"] == later.id
    assert client.get(f"/locations/{location_id}/catches?page=2&per_page=2").get_json()["items"][0]["id"] == earlier.id
    record = client.get(f"/locations/{location_id}/catches/record").get_json()["record"]
    assert record["id"] == earlier.id
    assert record["location_id"] == location_id
    assert record["user"]["id"] == author.id
    assert record["caught_on"] == "2025-06-01"
    assert record["weight_kg"] == 8
    assert client.get("/locations/999999/catches").status_code == 404
    assert client.get("/locations/999999/catches/record").status_code == 404
    assert client.get(f"/locations/{location_id}/catches?page=0").status_code == 422


def test_rekord_autora_je_njegov_licni_ulov(client, author, fisherman, location):
    assert client.get(f"/authors/{author.id}/catches/record").get_json() == {"record": None}
    own = make_catch(author, location, weight_kg=3)
    make_catch(fisherman, location, weight_kg=20)
    record = client.get(f"/authors/{author.id}/catches/record").get_json()["record"]
    assert record["id"] == own.id
    assert client.get(f"/authors/{author.id}").get_json()["author"]["biggest_catch"]["id"] == own.id
    assert client.get(f"/authors/{fisherman.id}/catches/record").status_code == 404
    assert client.get("/authors/999999/catches/record").status_code == 404


def test_admin_ne_brise_autora_sa_tudjim_ulovima(client, auth, make_user, author, fisherman, location):
    admin = make_user(Role.ADMINISTRATOR)
    own_catch = make_catch(author, location)
    other_catch = make_catch(fisherman, location)
    author_id, location_id, own_id, other_id = author.id, location.id, own_catch.id, other_catch.id

    response = client.delete("/admin/users/{}".format(author_id), headers=auth(admin))

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "user_locations_have_catches"
    assert response.get_json()["error"]["details"]["catches"] == 1
    from app.models import User
    assert db.session.get(User, author_id) is not None
    assert db.session.get(Location, location_id) is not None
    assert db.session.get(Catch, own_id) is not None
    assert db.session.get(Catch, other_id) is not None


def test_admin_brise_autora_sa_samo_sopstvenim_ulovima(
    client, auth, make_user, author, location, monkeypatch,
):
    from app.models import User
    from app.modules.admin import routes as admin_routes

    monkeypatch.setattr(admin_routes.realtime, "disconnect_user", lambda _user_id: None)
    monkeypatch.setattr(admin_routes.login_attempts, "reset", lambda _email: None)
    admin = make_user(Role.ADMINISTRATOR)
    catch = make_catch(author, location)
    author_id, location_id, catch_id = author.id, location.id, catch.id

    response = client.delete("/admin/users/{}".format(author_id), headers=auth(admin))

    assert response.status_code == 204
    assert db.session.get(User, author_id) is None
    assert db.session.get(Location, location_id) is None
    assert db.session.get(Catch, catch_id) is None


def test_ribolovac_i_autor_mogu_da_zabeleze_ulov(client, auth, fisherman, author, location):
    for user in (fisherman, author):
        response = client.post("/catches", json=payload(location), headers=auth(user))
        assert response.status_code == 201
        assert response.get_json()["catch"]["location"]["id"] == location.id


def test_novi_ulov_obavestava_samo_druge_pratioce_te_lokacije(
    client, auth, make_user, fisherman, location, monkeypatch,
):
    follower, second_follower, unrelated = make_user(), make_user(), make_user()
    other_location = Location(
        author_id=location.author_id, name="Sava", latitude=44.7, longitude=20.3, water_type="reka",
        season="leto", time_of_day="dan", trip_duration_hours=3, difficulty="pocetnik",
        recommended_anglers=1, equipment="Stap", technique="Sa dna",
    )
    db.session.add(other_location)
    db.session.flush()
    db.session.add_all([
        LocationFollow(user_id=fisherman.id, location_id=location.id),
        LocationFollow(user_id=follower.id, location_id=location.id),
        LocationFollow(user_id=second_follower.id, location_id=location.id),
        LocationFollow(user_id=unrelated.id, location_id=other_location.id),
    ])
    db.session.commit()
    sent = []

    def capture(user_id, event_name, data):
        # Dogadjaj stize tek kada je ulov vec sacuvan.
        assert db.session.get(Catch, data["catch_id"]) is not None
        sent.append((user_id, event_name, data))

    monkeypatch.setattr(realtime, "emit_to_user", capture)
    response = client.post("/catches", json=payload(location), headers=auth(fisherman))
    assert response.status_code == 201
    assert {entry[0] for entry in sent} == {follower.id, second_follower.id}
    assert all(entry[1] == "catch_created" for entry in sent)
    data = sent[0][2]
    assert data["catch_id"] == response.get_json()["catch"]["id"]
    assert data["user"]["id"] == fisherman.id
    assert data["species"]["name"] == "som"
    assert data["location"] == {"id": location.id, "name": location.name}


def test_neispravan_ulov_ne_salje_obavestenje(client, auth, fisherman, location, monkeypatch):
    sent = []
    monkeypatch.setattr(realtime, "emit_to_user", lambda *args: sent.append(args))
    response = client.post("/catches", json=payload(location, weight_kg=0), headers=auth(fisherman))
    assert response.status_code == 422
    assert sent == []


def test_pratilac_prima_dogadjaj_preko_socketio(app, client, auth, make_user, fisherman, location, monkeypatch):
    follower = make_user()
    db.session.add(LocationFollow(user_id=follower.id, location_id=location.id))
    db.session.commit()
    monkeypatch.setattr(realtime, "_start_reaper", lambda: None)
    socket_client = realtime.socketio.test_client(app, auth={"token": issue_token(follower)})
    try:
        assert socket_client.is_connected()
        socket_client.get_received()  # prazni pocetne dogadjaje
        response = client.post("/catches", json=payload(location), headers=auth(fisherman))
        assert response.status_code == 201
        events = [event for event in socket_client.get_received() if event["name"] == "catch_created"]
        assert len(events) == 1
        assert events[0]["args"][0]["catch_id"] == response.get_json()["catch"]["id"]
    finally:
        socket_client.disconnect()


def test_lista_prikazuje_samo_ulove_prijavljenog_korisnika(client, auth, fisherman, make_user, location):
    other = make_user(Role.RIBOLOVAC)
    make_catch(fisherman, location)
    make_catch(other, location, species="saran")

    response = client.get("/catches", headers=auth(fisherman))
    assert response.status_code == 200
    assert len(response.get_json()["items"]) == 1
    assert response.get_json()["items"][0]["species"]["name"] == "som"


def test_lista_ulova_ima_paginaciju(client, auth, fisherman, location):
    for species in ("som", "saran", "smudj"):
        make_catch(fisherman, location, species=species)

    response = client.get("/catches?page=2&per_page=2", headers=auth(fisherman))
    body = response.get_json()
    assert response.status_code == 200
    assert len(body["items"]) == 1
    assert (body["page"], body["per_page"], body["total"], body["pages"]) == (2, 2, 3, 2)


def test_korisnik_ne_moze_da_cita_menja_ili_brise_tudji_ulov(client, auth, fisherman, make_user, location):
    owner = make_user(Role.RIBOLOVAC)
    catch = make_catch(owner, location)
    headers = auth(fisherman)

    assert client.get("/catches/{}".format(catch.id), headers=headers).status_code == 403
    assert client.put("/catches/{}".format(catch.id), json=payload(location), headers=headers).status_code == 403
    assert client.delete("/catches/{}".format(catch.id), headers=headers).status_code == 403
    assert db.session.get(Catch, catch.id) is not None


@pytest.mark.parametrize("field,value", [
    ("species_id", 99999),
    ("location_id", 99999),
    ("weight_kg", 0),
    ("length_cm", 0),
])
def test_neispravna_vrednost_ulova_vraca_422(client, auth, fisherman, location, field, value):
    response = client.post("/catches", json=payload(location, **{field: value}), headers=auth(fisherman))
    assert response.status_code == 422
    assert field in response.get_json()["error"]["details"]


def test_datum_ulova_tolerise_razliku_izmedju_utc_i_lokalnog_datuma(client, auth, fisherman, location, monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 17)

    monkeypatch.setattr(catch_routes, "date", FixedDate)
    accepted = client.post("/catches", json=payload(location, caught_at="2026-12-18"), headers=auth(fisherman))
    rejected = client.post("/catches", json=payload(location, caught_at="2026-12-19"), headers=auth(fisherman))
    assert accepted.status_code == 201
    assert rejected.status_code == 422


def test_brisanje_ulova_brise_i_njegovu_sliku(client, auth, fisherman, location):
    response = client.post("/catches", json=payload(location), headers=auth(fisherman))
    catch_id = response.get_json()["catch"]["id"]
    image_response = client.put(
        "/catches/{}/image".format(catch_id),
        data={"file": (io.BytesIO(PNG), "ulov.png")},
        headers=auth(fisherman),
    )
    assert image_response.status_code == 200
    assert Image.query.count() == 1

    assert client.delete("/catches/{}".format(catch_id), headers=auth(fisherman)).status_code == 204
    assert Catch.query.count() == 0
    assert Image.query.count() == 0


def test_lokacija_sa_ulovima_ne_moze_da_se_obrise(client, auth, author, fisherman, location):
    catch = make_catch(fisherman, location)
    image = Image(owner_id=fisherman.id, content_type="image/png", data=PNG, size=len(PNG))
    db.session.add(image)
    db.session.flush()
    catch.image_id = image.id
    db.session.commit()

    response = client.delete("/locations/{}".format(location.id), headers=auth(author))
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "location_has_catches"
    assert db.session.get(Location, location.id) is not None
    assert db.session.get(Catch, catch.id) is not None
    assert db.session.get(Image, image.id) is not None


def test_izvestaj_vraca_najcescu_vrstu_i_broj_ulova(fisherman, location):
    make_catch(fisherman, location, species="som")
    make_catch(fisherman, location, species="som")
    make_catch(fisherman, location, species="saran")

    assert most_caught_species() == {"species": "som", "count": 2}
    assert catch_count() == 3


def test_izvestaj_praznih_ulova_vraca_praznu_vrstu_i_nulu():
    assert most_caught_species() == {}
    assert catch_count() == 0


def test_lista_ulova_ucitava_lokaciju_i_vrstu_bez_n_plus_jedan_upita(client, auth, fisherman, location):
    for species in ("som", "saran", "smudj"):
        make_catch(fisherman, location, species=species)

    statements = []

    def capture_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.lower())

    event.listen(db.engine, "before_cursor_execute", capture_sql)
    try:
        response = client.get("/catches", headers=auth(fisherman))
    finally:
        event.remove(db.engine, "before_cursor_execute", capture_sql)

    assert response.status_code == 200
    assert len(response.get_json()["items"]) == 3
    # SQLAlchemy prelama SQL pre FROM i JOIN; broj upita ne treba da zavisi od razmaka.
    relationship_queries = [sql for sql in statements if "fish_species" in sql or "locations" in sql]
    assert len(relationship_queries) == 1, "\n".join(statements)
    query = relationship_queries[0]
    assert "catches" in query and "fish_species" in query and "locations" in query, query
    assert "join" in query, query
