"""Pracenje lokacija (#29): stanje, izmene, lista i brisanje veza."""
import pytest
from sqlalchemy import delete

from app.extensions import db
from app.models import Location, LocationFollow, Role, User


@pytest.fixture
def make_location(make_user):
    author = make_user(Role.AUTOR)

    def _make(name="Dunav"):
        location = Location(
            author_id=author.id, name=name, latitude=44.8, longitude=20.4,
            water_type="reka", season="leto", time_of_day="jutro", trip_duration_hours=4,
            difficulty="pocetnik", recommended_anglers=2, equipment="Stap", technique="Sa dna",
        )
        db.session.add(location)
        db.session.commit()
        return location

    return _make


def test_pracenje_i_otpracivanje_je_ponovljivo(client, make_user, make_location, auth):
    user = make_user()
    location = make_location()
    url = "/locations/{}/follow".format(location.id)
    headers = auth(user)

    assert client.get(url, headers=headers).get_json() == {"following": False}
    for _ in range(2):
        response = client.post(url, headers=headers)
        assert response.status_code == 200
        assert response.get_json() == {"following": True}
    assert LocationFollow.query.count() == 1
    assert client.get(url, headers=headers).get_json() == {"following": True}

    for _ in range(2):
        response = client.delete(url, headers=headers)
        assert response.status_code == 200
        assert response.get_json() == {"following": False}
    assert LocationFollow.query.count() == 0


def test_lista_pracenih_pripada_korisniku_i_paginira_se(client, make_user, make_location, auth):
    first, second = make_user(), make_user()
    locations = [make_location(name) for name in ("Dunav", "Sava", "Tisa")]
    for location in locations[:2]:
        assert client.post("/locations/{}/follow".format(location.id), headers=auth(first)).status_code == 200
    assert client.post("/locations/{}/follow".format(locations[2].id), headers=auth(second)).status_code == 200

    response = client.get("/locations/following?per_page=1&page=1", headers=auth(first))
    assert response.status_code == 200
    data = response.get_json()
    assert data["total"] == 2 and data["pages"] == 2 and len(data["items"]) == 1
    next_page = client.get("/locations/following?per_page=1&page=2", headers=auth(first)).get_json()
    assert {data["items"][0]["id"], next_page["items"][0]["id"]} == {loc.id for loc in locations[:2]}
    assert client.get("/locations/following", headers=auth(second)).get_json()["items"][0]["id"] == locations[2].id
    assert client.get("/locations/{}/follow".format(locations[0].id), headers=auth(second)).get_json() == {"following": False}


@pytest.mark.parametrize("method", ["get", "post", "delete"])
def test_pracenje_zahteva_prijavu_i_postojecu_lokaciju(client, make_user, make_location, auth, method):
    location = make_location()
    request = getattr(client, method)
    assert request("/locations/{}/follow".format(location.id)).status_code == 401
    assert request("/locations/999999/follow", headers=auth(make_user())).status_code == 404
    assert client.get("/locations/following").status_code == 401


def test_brisanje_lokacije_brise_pracenje(client, make_user, make_location, auth):
    user, location = make_user(), make_location()
    assert client.post("/locations/{}/follow".format(location.id), headers=auth(user)).status_code == 200
    db.session.execute(delete(Location).where(Location.id == location.id))
    db.session.commit()
    assert LocationFollow.query.count() == 0


def test_brisanje_korisnika_brise_pracenje(client, make_user, make_location, auth):
    user, location = make_user(), make_location()
    assert client.post("/locations/{}/follow".format(location.id), headers=auth(user)).status_code == 200
    db.session.execute(delete(User).where(User.id == user.id))
    db.session.commit()
    assert LocationFollow.query.count() == 0
