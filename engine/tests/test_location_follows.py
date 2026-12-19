"""Pracenje lokacija (#29): stanje, izmene, lista i brisanje veza."""
import pytest
from sqlalchemy import delete, event

from app.extensions import db
from app.models import Location, LocationFollow, LocationRating, Role, User
from app.modules.location_follows import routes as follow_routes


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


def test_lista_pracenih_ucitava_ocene_jednim_upitom(client, make_user, make_location, auth):
    follower, reviewer = make_user(), make_user()
    locations = [make_location(name) for name in ("Dunav", "Sava", "Tisa")]
    for location in locations:
        db.session.add(LocationRating(location_id=location.id, user_id=reviewer.id, value=4))
    db.session.commit()
    for location in locations:
        assert client.post("/locations/{}/follow".format(location.id), headers=auth(follower)).status_code == 200

    queries = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        if "location_ratings" in statement.lower():
            queries.append(statement)

    event.listen(db.engine, "before_cursor_execute", capture)
    try:
        response = client.get("/locations/following?per_page=100", headers=auth(follower))
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
    assert response.status_code == 200
    assert len(response.get_json()["items"]) == 3
    assert all(item["average_rating"] == 4 and item["rating_count"] == 1 for item in response.get_json()["items"])
    assert len(queries) == 1


def test_brisanje_lokacije_tokom_pracenja_vraca_404(client, make_user, make_location, auth, monkeypatch):
    follower, location = make_user(), make_location()
    location_id = location.id
    require_location = follow_routes._require_location
    calls = 0

    def delete_after_check(current_id):
        nonlocal calls
        require_location(current_id)
        calls += 1
        if calls == 1:
            db.session.execute(delete(Location).where(Location.id == current_id))
            db.session.commit()

    monkeypatch.setattr(follow_routes, "_require_location", delete_after_check)
    response = client.post("/locations/{}/follow".format(location_id), headers=auth(follower))
    assert response.status_code == 404
    assert LocationFollow.query.count() == 0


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
