"""Redis kes popularnih lokacija i top autora (#24): poredak, kes, TTL, invalidacija i nedostupan Redis."""
import io
import itertools

import pytest

from app.config import ConfigError, load_config
from app.extensions import db
from app.models import FishSpecies, Location, LocationFavorite, LocationRating, Role
from app.modules.locations import cache
from fakes import BrokenRedis

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
_counter = itertools.count(1)
RATING, FAVORITES, AUTHORS = "/locations/popular", "/locations/popular?by=favorites", "/authors/top"


def payload(**changes):
    data = {
        "name": "Lokacija {}".format(next(_counter)), "latitude": 44.8, "longitude": 20.4, "water_type": "reka",
        "season": "leto", "time_of_day": "dan", "trip_duration_hours": 4, "difficulty": "srednji",
        "recommended_anglers": 2, "equipment": "Oprema", "technique": "Tehnika",
    }
    data.update(changes)
    return data


def make_location(author):
    location = Location(author_id=author.id, **payload())
    location.species = FishSpecies.query.filter_by(name="som").all()
    db.session.add(location)
    db.session.commit()
    return location


def rate(location, user, value):
    """Direktno u bazu, dakle BEZ invalidacije."""
    db.session.add(LocationRating(location_id=location.id, user_id=user.id, value=value))
    db.session.commit()


def favorite(location, user):
    db.session.add(LocationFavorite(location_id=location.id, user_id=user.id))
    db.session.commit()


def get(client, url):
    resp = client.get(url)
    assert resp.status_code == 200
    return [item["id"] for item in resp.get_json()["items"]], resp.headers["X-Cache"]


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


@pytest.fixture
def fisher(make_user):
    return make_user()


# --- Sadrzaj i poredak ---

def test_prazne_liste(client, author):
    make_location(author)  # bez ocena i omiljenih ne ulazi ni u jednu listu
    for url in (RATING, FAVORITES, AUTHORS):
        assert get(client, url)[0] == []


def test_popularne_po_oceni_pa_po_broju_ocena(client, author, make_user):
    a, b = make_user(), make_user()
    losa, jedna_petica, dve_petice = (make_location(author) for _ in range(3))
    rate(losa, a, 2)
    rate(jedna_petica, a, 5)
    rate(dve_petice, a, 5)
    rate(dve_petice, b, 5)
    assert get(client, RATING)[0] == [dve_petice.id, jedna_petica.id, losa.id]


def test_popularne_po_broju_omiljenih_i_oblik_stavke(client, author, make_user):
    a, b = make_user(), make_user()
    jedna, dve = make_location(author), make_location(author)
    favorite(jedna, a)
    favorite(dve, a)
    favorite(dve, b)
    assert get(client, FAVORITES)[0] == [dve.id, jedna.id]
    items = client.get(FAVORITES).get_json()["items"]  # iz kesa
    lista = {item["id"]: item for item in client.get("/locations").get_json()["items"]}
    assert items == [lista[dve.id], lista[jedna.id]]


def test_top_autori_imaju_samo_javne_podatke(client, make_user, fisher):
    losiji, bolji = make_user(Role.AUTOR), make_user(Role.AUTOR)
    rate(make_location(losiji), fisher, 3)
    rate(make_location(bolji), fisher, 5)
    assert get(client, AUTHORS)[0] == [bolji.id, losiji.id]
    assert client.get(AUTHORS).get_json()["items"][0] == {
        "id": bolji.id, "first_name": "Test", "last_name": bolji.last_name, "image_url": None,
        "average_rating": 5.0, "rating_count": 1, "location_count": 1,
    }


def test_limit_sece_kesiranu_listu(client, author, fisher):
    for _ in range(3):
        rate(make_location(author), fisher, 4)
    ids, status = get(client, RATING + "?limit=1")
    assert (len(ids), status) == (1, "MISS")
    ids, status = get(client, RATING + "?limit=3")
    assert (len(ids), status) == (3, "HIT")


@pytest.mark.parametrize("url", [
    "/locations/popular?by=naziv", "/locations/popular?limit=0", "/locations/popular?limit=21", "/authors/top?limit=x",
])
def test_neispravni_parametri(client, url):
    assert client.get(url).status_code == 422


# --- Kes i TTL ---

@pytest.mark.parametrize("url", [RATING, FAVORITES, AUTHORS])
def test_drugi_poziv_je_iz_kesa(client, author, fisher, make_user, url):
    prva = make_location(author)
    rate(prva, fisher, 4)
    favorite(prva, fisher)
    before, status = get(client, url)
    assert status == "MISS" and len(before) == 1

    drugi_autor = make_user(Role.AUTOR)
    druga = make_location(drugi_autor)
    rate(druga, fisher, 5)
    favorite(druga, fisher)
    assert get(client, url) == (before, "HIT")  # baza je promenjena mimo ruta, pa se vidi kesirana lista


def test_svi_kljucevi_imaju_ttl_i_isticu(app, client, list_redis):
    for url in (RATING, FAVORITES, AUTHORS):
        get(client, url)
    version = list_redis.get(cache.VERSION_KEY)
    locations_ttl = app.config["POPULAR_LOCATIONS_CACHE_TTL_SECONDS"]
    authors_ttl = app.config["TOP_AUTHORS_CACHE_TTL_SECONDS"]
    prefix = cache.PREFIX + version
    assert {key: list_redis.ttl(key) for key in list_redis.data} == {
        cache.VERSION_KEY: cache.VERSION_TTL_SECONDS,
        prefix + ":popular:rating": locations_ttl,
        prefix + ":popular:favorites": locations_ttl,
        prefix + ":authors:top": authors_ttl,
    }
    list_redis.advance(max(locations_ttl, authors_ttl))
    for url in (RATING, FAVORITES, AUTHORS):
        assert get(client, url)[1] == "MISS"


def test_ttl_van_opsega_zaustavlja_start():
    env = {"SECRET_KEY": "a", "JWT_SECRET_KEY": "b", "DB_NAME": "c", "DB_USER": "d", "DB_PASSWORD": "e"}
    for name in ("POPULAR_LOCATIONS_CACHE_TTL_SECONDS", "TOP_AUTHORS_CACHE_TTL_SECONDS"):
        assert load_config({**env, name: "45"})[name] == 45
        with pytest.raises(ConfigError):
            load_config({**env, name: "0"})


def test_neispravan_sadrzaj_kljuca_se_preskace(client, list_redis):
    get(client, RATING)
    key = next(k for k in list_redis.data if k.endswith(":popular:rating"))
    for raw in ("{nije json", '{"nije": "lista"}'):
        list_redis.set(key, raw)
        assert get(client, RATING) == ([], "MISS")


# --- Invalidacija kroz prave rute ---

def _actions(client, auth, author, fisher, location):
    species = [s.id for s in location.species]
    base = "/locations/{}".format(location.id)
    reader, owner = auth(fisher), auth(author)
    body = payload(species_ids=species)
    return [
        ("nova ocena", lambda: client.put(base + "/rating", json={"value": 5}, headers=reader)),
        ("izmena ocene", lambda: client.put(base + "/rating", json={"value": 2}, headers=reader)),
        ("brisanje ocene", lambda: client.delete(base + "/rating", headers=reader)),
        ("omiljena", lambda: client.put(base + "/favorite", headers=reader)),
        ("uklanjanje omiljene", lambda: client.delete(base + "/favorite", headers=reader)),
        ("nova lokacija", lambda: client.post("/locations", json=body, headers=owner)),
        ("izmena lokacije", lambda: client.put(base, json=body, headers=owner)),
        ("brisanje lokacije", lambda: client.delete(base, headers=owner)),
    ]


def test_svaka_izmena_ponistava_sve_liste(client, auth, author, fisher):
    location = make_location(author)
    urls = (RATING, FAVORITES, AUTHORS)
    for name, action in _actions(client, auth, author, fisher, location):
        for url in urls:
            get(client, url)
            assert get(client, url)[1] == "HIT", name
        assert action().status_code in (200, 201, 204), name
        assert [get(client, url)[1] for url in urls] == ["MISS"] * 3, name


def test_nova_ocena_menja_poredak(client, auth, author, fisher, make_user):
    prva, druga = make_location(author), make_location(author)
    rate(prva, fisher, 4)
    rate(druga, fisher, 3)
    assert get(client, RATING)[0] == [prva.id, druga.id]
    client.put("/locations/{}/rating".format(prva.id), json={"value": 1}, headers=auth(fisher))
    assert get(client, RATING) == ([druga.id, prva.id], "MISS")


def test_brisanje_naloga_autora_uklanja_ga_iz_lista(client, auth, author, fisher, make_user):
    rate(make_location(author), fisher, 5)
    assert get(client, AUTHORS)[0] == [author.id]
    admin = make_user(Role.ADMINISTRATOR)
    assert client.delete("/admin/users/{}".format(author.id), headers=auth(admin)).status_code == 204
    assert get(client, AUTHORS)[0] == []
    assert get(client, RATING)[0] == []


def _profile(user, **changes):
    data = {"first_name": user.first_name, "last_name": user.last_name, "email": user.email,
            "birth_date": "1990-01-01", "gender": "muski", "country": "Srbija", "street": "Ulica", "street_number": "1"}
    data.update(changes)
    return data


def test_izmena_imena_autora_se_odmah_vidi(client, auth, author, fisher):
    rate(make_location(author), fisher, 5)
    get(client, AUTHORS), get(client, RATING)
    resp = client.put("/users/me", json=_profile(author, first_name="Novo"), headers=auth(author))
    assert resp.status_code == 200
    assert client.get(AUTHORS).get_json()["items"][0]["first_name"] == "Novo"
    assert client.get(RATING).get_json()["items"][0]["author"]["first_name"] == "Novo"


def _upload(client, url, headers):
    return client.put(url, data={"file": (io.BytesIO(PNG), "a.png")}, headers=headers)


def test_slika_autora_se_odmah_vidi_u_top_listi(client, auth, author, fisher):
    rate(make_location(author), fisher, 5)
    get(client, AUTHORS)
    resp = _upload(client, "/users/me/image", auth(author))
    assert resp.status_code == 200
    image_url = client.get(AUTHORS).get_json()["items"][0]["image_url"]
    assert image_url is not None and image_url == resp.get_json()["user"]["image_url"]

    assert client.delete("/users/me/image", headers=auth(author)).status_code == 200
    assert client.get(AUTHORS).get_json()["items"][0]["image_url"] is None


def test_slika_lokacije_se_odmah_vidi_u_popularnim(client, auth, author, fisher):
    location = make_location(author)
    rate(location, fisher, 5)
    get(client, RATING)
    resp = _upload(client, "/locations/{}/image".format(location.id), auth(author))
    assert resp.status_code == 200
    image_url = client.get(RATING).get_json()["items"][0]["image_url"]
    assert image_url is not None and image_url == resp.get_json()["location"]["image_url"]


def test_seed_ponistava_kes(app, client):
    get(client, RATING)
    assert get(client, RATING)[1] == "HIT"
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0, result.output
    assert get(client, RATING)[1] == "MISS"


def test_izmene_koje_ne_uticu_na_liste_ne_ponistavaju_kes(client, auth, author, fisher):
    location = make_location(author)
    rate(location, fisher, 4)
    get(client, AUTHORS)
    actions = [
        ("ime ribolovca", lambda: client.put("/users/me", json=_profile(fisher, first_name="Novo"), headers=auth(fisher))),
        ("adresa autora", lambda: client.put("/users/me", json=_profile(author, street="Nova"), headers=auth(author))),
        ("brisanje slike koje nema", lambda: client.delete("/users/me/image", headers=auth(author))),
        ("ista ocena", lambda: client.put(
            "/locations/{}/rating".format(location.id), json={"value": 4}, headers=auth(fisher))),
    ]
    for name, action in actions:
        assert action().status_code == 200, name
        assert get(client, AUTHORS)[1] == "HIT", name


def test_x_cache_je_vidljiv_javascriptu_klijenta(app, client):
    resp = client.get(RATING, headers={"Origin": app.config["CLIENT_URL"]})
    assert "X-Cache" in resp.headers["Access-Control-Expose-Headers"]


def test_izmena_tokom_racunanja_ne_ostavlja_staru_listu(list_redis):
    """Trka: lista je procitana iz baze, pa je stigla izmena, pa tek onda upis u kes."""
    def load_dok_stize_izmena():
        cache.invalidate_location_caches()
        return [{"id": "staro"}]

    assert cache.cached_list("popular:rating", 60, load_dok_stize_izmena) == ([{"id": "staro"}], False)
    assert cache.cached_list("popular:rating", 60, lambda: [{"id": "novo"}]) == ([{"id": "novo"}], False)


# --- Redis nije dostupan ---

def test_bez_redisa_liste_i_izmene_rade(client, auth, author, fisher, monkeypatch):
    monkeypatch.setattr(cache, "get_redis", lambda: BrokenRedis())
    location = make_location(author)
    resp = client.put("/locations/{}/rating".format(location.id), json={"value": 5}, headers=auth(fisher))
    assert resp.status_code == 200
    assert get(client, RATING) == ([location.id], "MISS")
    assert get(client, AUTHORS) == ([author.id], "MISS")
