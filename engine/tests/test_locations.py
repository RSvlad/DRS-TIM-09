"""Lokacije (#19): kreiranje, prikaz, izmena, brisanje, slika i ovlascenja."""
import io

import pytest
from sqlalchemy import delete

from app.extensions import db
from app.models import FishSpecies, Image, Location, Role, User

# Najmanji "PNG": upload servis proverava samo potpis (prve bajtove).
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def species_id(name):
    return FishSpecies.query.filter_by(name=name).one().id


def payload(**changes):
    """Ispravni podaci za lokaciju; `changes` menja pojedina polja."""
    data = {
        "name": "Dunav kod Zemuna", "latitude": 44.8486, "longitude": 20.4111,
        "water_type": "reka", "season": "leto", "time_of_day": "vece",
        "trip_duration_hours": 6, "difficulty": "srednji", "recommended_anglers": 2,
        "equipment": "Stap i masinica", "technique": "Pecanje sa dna",
        "species_ids": [species_id("som"), species_id("smudj")],
        "is_night_fishing": True, "is_free": True,
    }
    data.update(changes)
    return data


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


@pytest.fixture
def location(client, author, auth):
    """Lokacija koju je napravio `author` (preko API-ja)."""
    resp = client.post("/locations", json=payload(), headers=auth(author))
    assert resp.status_code == 201
    return resp.get_json()["location"]


# --- Sifarnik vrsta riba ---

def test_sifarnik_vrsta_riba_je_javan(client):
    resp = client.get("/locations/species")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.get_json()["items"]]
    assert "som" in names and names == sorted(names)


# --- Kreiranje ---

def test_autor_pravi_lokaciju(client, author, auth):
    resp = client.post("/locations", json=payload(), headers=auth(author))
    assert resp.status_code == 201
    loc = resp.get_json()["location"]
    assert loc["name"] == "Dunav kod Zemuna"
    assert loc["latitude"] == 44.8486
    assert {s["name"] for s in loc["species"]} == {"som", "smudj"}
    assert loc["is_night_fishing"] is True and loc["is_free"] is True
    assert loc["kid_friendly"] is False and loc["permit_required"] is False  # neposlate oznake
    assert loc["author"] == {"id": author.id, "first_name": "Test", "last_name": author.last_name}
    assert loc["image_url"] is None


def test_ribolovac_ne_moze_da_pravi_lokaciju(client, make_user, auth):
    resp = client.post("/locations", json=payload(), headers=auth(make_user(Role.RIBOLOVAC)))
    assert resp.status_code == 403


def test_administrator_ne_moze_da_pravi_lokaciju(client, make_user, auth):
    resp = client.post("/locations", json=payload(), headers=auth(make_user(Role.ADMINISTRATOR)))
    assert resp.status_code == 403


def test_bez_prijave_nema_kreiranja(client):
    assert client.post("/locations", json=payload()).status_code == 401


@pytest.mark.parametrize("field, value", [
    ("latitude", 90.5),
    ("longitude", -181),
    ("name", ""),
    ("water_type", "okean"),
    ("trip_duration_hours", 0),
    ("recommended_anglers", 21),
    ("species_ids", []),
    ("is_free", "da"),
])
def test_neispravna_polja_vracaju_422(client, author, auth, field, value):
    resp = client.post("/locations", json=payload(**{field: value}), headers=auth(author))
    assert resp.status_code == 422
    assert field in resp.get_json()["error"]["details"]


def test_nepostojeca_vrsta_ribe_vraca_422(client, author, auth):
    resp = client.post("/locations", json=payload(species_ids=[99999]), headers=auth(author))
    assert resp.status_code == 422
    assert "species_ids" in resp.get_json()["error"]["details"]
    assert Location.query.count() == 0


# --- Prikaz ---

def test_detalj_lokacije_je_javan(client, location):
    resp = client.get("/locations/{}".format(location["id"]))
    assert resp.status_code == 200
    assert resp.get_json()["location"]["name"] == location["name"]


def test_nepostojeca_lokacija_vraca_404(client):
    assert client.get("/locations/99999").status_code == 404


# --- Izmena ---

def test_autor_menja_svoju_lokaciju(client, author, auth, location):
    new = payload(name="Dunav kod Novog Sada", species_ids=[species_id("saran")], is_free=False)
    resp = client.put("/locations/{}".format(location["id"]), json=new, headers=auth(author))
    assert resp.status_code == 200
    loc = resp.get_json()["location"]
    assert loc["name"] == "Dunav kod Novog Sada"
    assert [s["name"] for s in loc["species"]] == ["saran"]  # stare vrste su zamenjene
    assert loc["is_free"] is False


def test_drugi_autor_ne_moze_da_menja_tudju_lokaciju(client, make_user, auth, location):
    other = make_user(Role.AUTOR)
    resp = client.put("/locations/{}".format(location["id"]), json=payload(name="Tudja"), headers=auth(other))
    assert resp.status_code == 403
    assert db.session.get(Location, location["id"]).name == "Dunav kod Zemuna"


def test_izmena_nepostojece_lokacije_vraca_404(client, author, auth):
    assert client.put("/locations/99999", json=payload(), headers=auth(author)).status_code == 404


# --- Brisanje ---

def test_autor_brise_svoju_lokaciju(client, author, auth, location):
    resp = client.delete("/locations/{}".format(location["id"]), headers=auth(author))
    assert resp.status_code == 204
    assert client.get("/locations/{}".format(location["id"])).status_code == 404


def test_drugi_korisnik_ne_moze_da_brise_tudju_lokaciju(client, make_user, auth, location):
    other = make_user(Role.AUTOR)
    resp = client.delete("/locations/{}".format(location["id"]), headers=auth(other))
    assert resp.status_code == 403
    assert db.session.get(Location, location["id"]) is not None


def test_bez_prijave_nema_brisanja(client, location):
    assert client.delete("/locations/{}".format(location["id"])).status_code == 401


def test_brisanje_lokacije_brise_i_sliku(client, author, auth, location):
    url = "/locations/{}".format(location["id"])
    client.put(url + "/image", data={"file": (io.BytesIO(PNG), "a.png")}, headers=auth(author))
    assert Image.query.count() == 1
    client.delete(url, headers=auth(author))
    assert Image.query.count() == 0


def test_brisanje_naloga_brise_njegove_lokacije(author, location):
    # Administrator brise nalog direktno u bazi; lokacija mora da nestane sa njim (ON DELETE CASCADE).
    db.session.execute(delete(User).where(User.id == author.id))
    db.session.commit()
    assert Location.query.count() == 0


# --- Slika ---

def test_autor_postavlja_sliku_lokacije(client, author, auth, location):
    url = "/locations/{}/image".format(location["id"])
    resp = client.put(url, data={"file": (io.BytesIO(PNG), "a.png")}, headers=auth(author))
    assert resp.status_code == 200
    image_url = resp.get_json()["location"]["image_url"]
    assert image_url.startswith("/uploads/")
    assert client.get(image_url).status_code == 200


def test_nova_slika_menja_staru(client, author, auth, location):
    url = "/locations/{}/image".format(location["id"])
    client.put(url, data={"file": (io.BytesIO(PNG), "a.png")}, headers=auth(author))
    client.put(url, data={"file": (io.BytesIO(PNG), "b.png")}, headers=auth(author))
    assert Image.query.count() == 1  # stara slika je obrisana


def test_fajl_koji_nije_slika_vraca_422(client, author, auth, location):
    url = "/locations/{}/image".format(location["id"])
    resp = client.put(url, data={"file": (io.BytesIO(b"nije slika"), "a.txt")}, headers=auth(author))
    assert resp.status_code == 422


def test_drugi_korisnik_ne_moze_da_menja_sliku(client, make_user, auth, location):
    url = "/locations/{}/image".format(location["id"])
    resp = client.put(url, data={"file": (io.BytesIO(PNG), "a.png")}, headers=auth(make_user(Role.AUTOR)))
    assert resp.status_code == 403
