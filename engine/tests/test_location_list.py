"""Lista lokacija (#20): paginacija, pretraga po nazivu i filteri."""
import itertools

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import FishSpecies, Location, Role

_counter = itertools.count(1)


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


def make_location(author, name=None, species=("som",), **fields):
    """Upisuje lokaciju direktno u bazu (brze od API-ja); `fields` menja pojedina polja."""
    data = {
        "name": name or "Lokacija {}".format(next(_counter)), "latitude": 44.8, "longitude": 20.4,
        "water_type": "reka", "season": "leto", "time_of_day": "dan", "trip_duration_hours": 4,
        "difficulty": "srednji", "recommended_anglers": 2, "equipment": "Oprema", "technique": "Tehnika",
    }
    data.update(fields)
    location = Location(author_id=author.id, **data)
    location.species = FishSpecies.query.filter(FishSpecies.name.in_(species)).all()
    db.session.add(location)
    db.session.commit()
    return location


def species_id(name):
    return FishSpecies.query.filter_by(name=name).one().id


def names(resp):
    assert resp.status_code == 200
    return [item["name"] for item in resp.get_json()["items"]]


# --- Osnovno ponasanje ---

def test_prazna_lista(client):
    resp = client.get("/locations")
    assert resp.status_code == 200
    assert resp.get_json() == {"items": [], "page": 1, "per_page": 20, "total": 0, "pages": 0}


def test_lista_je_javna_i_najnovije_ide_prvo(client, author):
    for name in ("Prva", "Druga", "Treca"):
        make_location(author, name)
    assert names(client.get("/locations")) == ["Treca", "Druga", "Prva"]  # bez prijave


def test_stavka_liste_je_laksi_oblik_bez_opreme_i_tehnike(client, author):
    make_location(author, "Dunav", species=("som", "smudj"), is_free=True)
    item = client.get("/locations").get_json()["items"][0]
    assert "equipment" not in item and "technique" not in item
    assert item["name"] == "Dunav" and item["is_free"] is True and item["image_url"] is None
    assert {s["name"] for s in item["species"]} == {"som", "smudj"}
    assert item["author"] == {"id": author.id, "first_name": "Test", "last_name": author.last_name}


# --- Paginacija ---

def test_paginacija(client, author):
    for i in range(1, 6):
        make_location(author, "L{}".format(i))

    page1 = client.get("/locations?per_page=2").get_json()
    assert [i["name"] for i in page1["items"]] == ["L5", "L4"]
    assert (page1["page"], page1["per_page"], page1["total"], page1["pages"]) == (1, 2, 5, 3)

    assert names(client.get("/locations?per_page=2&page=3")) == ["L1"]
    assert names(client.get("/locations?per_page=2&page=4")) == []  # posle poslednje: prazna lista, ne greska


@pytest.mark.parametrize("query", [
    "page=0", "page=abc", "per_page=0", "per_page=101", "per_page=2.5",
    "page=1000001",  # gornja granica
    "page=999999999999999999999&per_page=100",  # OFFSET ne staje u bigint: bila je 500
])
def test_nevalidna_paginacija_je_422(client, query):
    assert client.get("/locations?" + query).status_code == 422


def test_poslednja_dozvoljena_strana_je_prazna_lista(client, author):
    make_location(author, "Dunav")
    assert names(client.get("/locations?page=1000000&per_page=100")) == []


# --- Pretraga po nazivu ---

def test_pretraga_po_nazivu_ne_razlikuje_velika_i_mala_slova(client, author):
    make_location(author, "Dunav kod Zemuna")
    make_location(author, "Sava kod Obrenovca")
    make_location(author, "Jezero Palic")
    assert names(client.get("/locations?q=KOD")) == ["Sava kod Obrenovca", "Dunav kod Zemuna"]
    assert names(client.get("/locations?q=palic")) == ["Jezero Palic"]
    assert names(client.get("/locations?q=nema")) == []


def test_pretraga_specijalni_znaci_se_traze_doslovno(client, author):
    make_location(author, "Akumulacija 100% voda")
    make_location(author, "Reka_Mlava")
    make_location(author, "Obicna reka")
    assert names(client.get("/locations?q=%25")) == ["Akumulacija 100% voda"]  # %25 je "%"
    assert names(client.get("/locations?q=_")) == ["Reka_Mlava"]
    assert names(client.get("/locations?q=" + "\\")) == []  # obrnuta kosa crta ne sme da pokvari upit


def test_prazna_pretraga_ne_filtrira(client, author):
    make_location(author, "Dunav")
    assert names(client.get("/locations?q=")) == ["Dunav"]


@pytest.mark.parametrize("q", ["%20", "%20%20%20", "+", "%09"])
def test_pretraga_samo_od_razmaka_je_prazna_pretraga(client, author, q):
    # Korisnik koji u polje za pretragu ukuca razmak ne sme da dobije gresku (bila je 422).
    make_location(author, "Dunav")
    make_location(author, "Sava")
    assert names(client.get("/locations?q=" + q)) == ["Sava", "Dunav"]


def test_razmaci_oko_pretrage_se_skidaju(client, author):
    make_location(author, "Dunav")
    make_location(author, "Sava")
    assert names(client.get("/locations?q=%20dunav%20")) == ["Dunav"]


def test_nul_znak_u_pretrazi_je_422_a_ne_500(client):
    # PostgreSQL ne prihvata NUL u tekstu; String ga odbija pre upita.
    resp = client.get("/locations?q=du%00nav")
    assert resp.status_code == 422
    assert "q" in resp.get_json()["error"]["details"]


# --- Filteri ---

def test_filter_tip_vode_i_tezina(client, author):
    make_location(author, "Reka lako", water_type="reka", difficulty="pocetnik")
    make_location(author, "Reka tesko", water_type="reka", difficulty="napredni")
    make_location(author, "Jezero lako", water_type="jezero", difficulty="pocetnik")
    assert names(client.get("/locations?water_type=jezero")) == ["Jezero lako"]
    assert names(client.get("/locations?difficulty=napredni")) == ["Reka tesko"]
    assert names(client.get("/locations?water_type=reka&difficulty=pocetnik")) == ["Reka lako"]


def test_filter_vrsta_ribe_bilo_koja_od_izabranih(client, author):
    make_location(author, "Som", species=("som",))
    make_location(author, "Smudj", species=("smudj",))
    make_location(author, "Saran", species=("saran",))
    make_location(author, "Som i saran", species=("som", "saran"))

    assert names(client.get("/locations?species_id={}".format(species_id("som")))) == ["Som i saran", "Som"]
    both = "{},{}".format(species_id("som"), species_id("smudj"))
    assert names(client.get("/locations?species_id=" + both)) == ["Som i saran", "Smudj", "Som"]  # bez duplikata
    assert names(client.get("/locations?species_id=9999")) == []


def test_filter_vrsta_ribe_ponovljen_parametar_je_isto_sto_i_lista(client, author):
    make_location(author, "Som", species=("som",))
    make_location(author, "Smudj", species=("smudj",))
    make_location(author, "Saran", species=("saran",))
    som, smudj = species_id("som"), species_id("smudj")

    ponovljen = names(client.get("/locations?species_id={}&species_id={}".format(som, smudj)))
    assert ponovljen == ["Smudj", "Som"]  # ne samo prva vrsta
    assert ponovljen == names(client.get("/locations?species_id={},{}".format(som, smudj)))
    assert names(client.get("/locations?species_id={}&species_id={}".format(som, som))) == ["Som"]  # bez duplikata


def test_ponovljen_species_id_prelazi_ogranicenje_broja_vrsta(client):
    query = "&".join("species_id={}".format(n) for n in range(1, 12))  # 11 > 10
    resp = client.get("/locations?" + query)
    assert resp.status_code == 422
    assert "species_id" in resp.get_json()["error"]["details"]


@pytest.mark.parametrize("query", ["author_id=" + "9" * 30, "species_id=" + "9" * 30])
def test_ogroman_id_nije_greska_servera(client, author, query):
    make_location(author, "Dunav")
    assert client.get("/locations?" + query).status_code < 500


def test_filter_oznake_true_false_i_izostavljeno(client, author):
    make_location(author, "Besplatno", is_free=True)
    make_location(author, "Placeno", is_free=False)
    make_location(author, "Besplatno nocu", is_free=True, is_night_fishing=True)

    assert names(client.get("/locations?is_free=true")) == ["Besplatno nocu", "Besplatno"]
    assert names(client.get("/locations?is_free=FALSE")) == ["Placeno"]
    assert len(names(client.get("/locations"))) == 3  # bez parametra se oznaka ne filtrira


def test_vise_oznaka_se_kombinuje_sa_i(client, author):
    make_location(author, "Samo besplatno", is_free=True)
    make_location(author, "Besplatno i nocu", is_free=True, is_night_fishing=True)
    make_location(author, "Deca", kid_friendly=True, is_free=True, is_night_fishing=True)
    assert names(client.get("/locations?is_free=true&is_night_fishing=true")) == ["Deca", "Besplatno i nocu"]
    assert names(client.get("/locations?is_free=true&is_night_fishing=true&kid_friendly=true")) == ["Deca"]
    assert names(client.get("/locations?permit_required=true")) == []


def test_filter_autor(client, author, make_user):
    drugi = make_user(Role.AUTOR)
    make_location(author, "Moja")
    make_location(drugi, "Tudja")
    assert names(client.get("/locations?author_id={}".format(drugi.id))) == ["Tudja"]
    assert names(client.get("/locations?author_id=9999")) == []


def test_filteri_zajedno_sa_pretragom_i_paginacijom(client, author):
    for i in range(1, 5):
        make_location(author, "Dunav {}".format(i), water_type="reka", is_free=True)
    make_location(author, "Dunav jezero", water_type="jezero", is_free=True)
    make_location(author, "Sava", water_type="reka", is_free=True)
    make_location(author, "Dunav placeno", water_type="reka", is_free=False)

    resp = client.get("/locations?q=dunav&water_type=reka&is_free=true&per_page=3")
    body = resp.get_json()
    assert [i["name"] for i in body["items"]] == ["Dunav 4", "Dunav 3", "Dunav 2"]
    assert (body["total"], body["pages"]) == (4, 2)  # total i pages vaze za filtrirani skup


@pytest.mark.parametrize("query, field", [
    ("water_type=okean", "water_type"),
    ("difficulty=lako", "difficulty"),
    ("species_id=abc", "species_id"),
    ("species_id=1,,2", "species_id"),
    ("species_id=0", "species_id"),
    ("species_id=" + ",".join(str(n) for n in range(1, 12)), "species_id"),  # vise od 10
    ("author_id=0", "author_id"),
    ("author_id=x", "author_id"),
    ("author_id=%D9%A3", "author_id"),  # arapska cifra 3
    ("species_id=1_0", "species_id"),
    ("species_id=%2B3", "species_id"),  # +3
    ("q=%00", "q"),
    ("is_free=da", "is_free"),
    ("is_free=1", "is_free"),
    ("q=" + "a" * 101, "q"),
])
def test_nevalidni_filteri_su_422(client, query, field):
    resp = client.get("/locations?" + query)
    assert resp.status_code == 422
    assert field in resp.get_json()["error"]["details"]


# --- Broj upita ---

def _count_queries(client, url):
    statements = []

    def on_execute(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    db.session.remove()  # prazna sesija: bez kesiranih objekata iz pripreme podataka
    event.listen(db.engine, "before_cursor_execute", on_execute)
    try:
        assert client.get(url).status_code == 200
    finally:
        event.remove(db.engine, "before_cursor_execute", on_execute)
    return len(statements)


def test_broj_upita_ne_zavisi_od_broja_lokacija(client, make_user):
    prvi = make_user(Role.AUTOR)
    make_location(prvi, species=("som", "smudj"))
    za_jednu = _count_queries(client, "/locations")

    for _ in range(5):
        make_location(make_user(Role.AUTOR), species=("saran", "som", "klen"))
    za_vise = _count_queries(client, "/locations")

    assert za_vise == za_jednu  # nema N+1 upita za autora i vrste
