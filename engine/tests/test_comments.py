"""Komentari na lokacije (#23): objava, lista, slika ulova, imejl autoru, ovlascenja i kaskadno brisanje."""
import io
import itertools

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import event

from app import mail
from app.extensions import db
from app.models import FishSpecies, Image, Location, LocationComment, Role, User
from app.modules.locations import comment_routes

# Najmanji "PNG": upload servis proverava samo potpis (prve bajtove).
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
VALID = {"title": "Dobar ulov", "text": "Jutros sam upecao dva mala amura."}

_counter = itertools.count(1)


@pytest.fixture
def emails(monkeypatch):
    """Umesto reda u Redis-u, imejlovi se skupljaju u listu `(primalac, naslov, telo)`."""
    sent = []

    def fake(to, subject, body):
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(comment_routes, "send_email_async", fake)
    return sent


@pytest.fixture
def author(make_user):
    return make_user(Role.AUTOR)


@pytest.fixture
def fisher(make_user):
    return make_user(Role.RIBOLOVAC)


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


def make_comment(location, user, **fields):
    """Upisuje komentar direktno u bazu."""
    data = {"title": "Naslov", "text": "Tekst"}
    data.update(fields)
    comment = LocationComment(location_id=location.id, user_id=user.id, **data)
    db.session.add(comment)
    db.session.commit()
    return comment


def post(client, auth, location, user, body=None):
    return client.post("/locations/{}/comments".format(location.id), json=VALID if body is None else body,
                       headers=auth(user))


def put_image(client, auth, comment, user, data=PNG, location_id=None, comment_id=None):
    url = "/locations/{}/comments/{}/image".format(location_id or comment.location_id, comment_id or comment.id)
    return client.put(url, data={"file": (io.BytesIO(data), "ulov.png")}, headers=auth(user))


@pytest.fixture
def location(author):
    return make_location(author)


# --- Objava komentara ---

def test_ribolovac_ostavlja_komentar(client, auth, location, fisher, emails):
    resp = post(client, auth, location, fisher)
    assert resp.status_code == 201
    comment = resp.get_json()["comment"]
    assert comment["title"] == "Dobar ulov"
    assert comment["text"] == "Jutros sam upecao dva mala amura."
    assert comment["location_id"] == location.id
    assert comment["image_url"] is None
    assert comment["user"] == {"id": fisher.id, "first_name": fisher.first_name, "last_name": fisher.last_name}
    assert "email" not in comment["user"]
    assert LocationComment.query.one().user_id == fisher.id


def test_drugi_autor_i_autor_lokacije_mogu_da_komentarisu(client, auth, location, author, make_user, emails):
    assert post(client, auth, location, make_user(Role.AUTOR)).status_code == 201
    assert post(client, auth, location, author).status_code == 201
    assert LocationComment.query.count() == 2


def test_naslov_i_tekst_se_ociste_od_razmaka(client, auth, location, fisher, emails):
    resp = post(client, auth, location, fisher, {"title": "  Naslov  ", "text": "  Tekst\n"})
    assert resp.get_json()["comment"]["title"] == "Naslov"
    assert resp.get_json()["comment"]["text"] == "Tekst"


@pytest.mark.parametrize("body", [
    {}, [], {"title": "Naslov"}, {"text": "Tekst"},
    {"title": "", "text": "Tekst"}, {"title": "Naslov", "text": ""},
    {"title": "   ", "text": "Tekst"}, {"title": "Naslov", "text": "   "},
    {"title": "x" * 151, "text": "Tekst"}, {"title": "Naslov", "text": "x" * 2001},
    {"title": 5, "text": "Tekst"}, {"title": "Naslov", "text": ["a"]}, {"title": None, "text": None},
    {"title": "Na\x00slov", "text": "Tekst"},
])
def test_neispravan_komentar_je_422(client, auth, location, fisher, emails, body):
    resp = post(client, auth, location, fisher, body)
    assert resp.status_code == 422
    assert LocationComment.query.count() == 0
    assert emails == []


def test_najduzi_dozvoljen_komentar_prolazi(client, auth, location, fisher, emails):
    resp = post(client, auth, location, fisher, {"title": "x" * 150, "text": "y" * 2000})
    assert resp.status_code == 201


def test_bez_prijave_nema_objave(client, location, emails):
    resp = client.post("/locations/{}/comments".format(location.id), json=VALID)
    assert resp.status_code == 401
    assert LocationComment.query.count() == 0


def test_komentar_na_nepostojecu_lokaciju_je_404(client, auth, fisher, emails):
    resp = client.post("/locations/9999/comments", json=VALID, headers=auth(fisher))
    assert resp.status_code == 404
    assert emails == []


def test_lokacija_obrisana_tokom_komentarisanja_je_404(client, auth, location, fisher, emails, monkeypatch):
    """Autor obrise lokaciju izmedju provere i upisa komentara: insert pada na spoljnom kljuc, a ne sme da bude 500."""
    stvarna = comment_routes._get_location
    pozivi = []

    def pa_obrisi(location_id):
        found = stvarna(location_id)
        if not pozivi:  # samo posle prve provere; naknadna provera u ruti vec ne nalazi lokaciju
            pozivi.append(location_id)
            with db.engine.begin() as conn:  # drugi zahtev, zasebna transakcija
                conn.execute(Location.__table__.delete().where(Location.id == location_id))
        return found

    monkeypatch.setattr(comment_routes, "_get_location", pa_obrisi)
    resp = post(client, auth, location, fisher)
    assert resp.status_code == 404
    assert LocationComment.query.count() == 0
    assert emails == []


# --- Imejl autoru ---

def test_autor_lokacije_dobija_imejl(client, auth, location, author, fisher, emails):
    post(client, auth, location, fisher)
    assert len(emails) == 1
    to, subject, body = emails[0]
    assert to == author.email
    assert subject == 'Novi komentar na lokaciji "{}"'.format(location.name)
    assert "{} {}".format(fisher.first_name, fisher.last_name) in body  # ko je komentarisao
    assert location.name in body  # na koju lokaciju
    assert "Dobar ulov" in body and "Jutros sam upecao dva mala amura." in body  # naslov i tekst
    assert "/locations/{}".format(location.id) in body  # veza ka stranici lokacije
    assert "Zdravo {},".format(author.first_name) in body


def test_autor_koji_komentarise_svoju_lokaciju_ne_dobija_imejl(client, auth, location, author, emails):
    assert post(client, auth, location, author).status_code == 201
    assert emails == []


def test_komentar_ne_poziva_imejl_kad_nije_sacuvan(client, auth, location, fisher, emails):
    post(client, auth, location, fisher, {"title": "Samo naslov"})
    assert emails == []


def test_komentar_je_sacuvan_i_kad_red_za_imejlove_ne_radi(client, auth, location, fisher, monkeypatch):
    """Redis nije dostupan: stvarni `send_email_async` vraca False, a komentar ostaje (201)."""
    def nedostupan():
        raise RedisConnectionError("Redis ne radi")

    monkeypatch.setattr(mail, "get_redis", nedostupan)  # `send_email_async` nije zamenjen, radi stvarni
    resp = post(client, auth, location, fisher)
    assert resp.status_code == 201
    assert LocationComment.query.count() == 1


def test_imejl_ide_u_stvarni_red(client, auth, location, author, fisher, monkeypatch):
    """Bez zamene `send_email_async`: poruka stize u red za imejlove (`mail:queue`) sa adresom autora."""
    class FakeRedis:
        def __init__(self):
            self.pushed = []

        def lpush(self, key, value):
            self.pushed.append((key, value))

    fake = FakeRedis()
    monkeypatch.setattr(mail, "get_redis", lambda: fake)
    assert post(client, auth, location, fisher).status_code == 201
    assert len(fake.pushed) == 1
    key, raw = fake.pushed[0]
    assert key == mail.QUEUE_KEY
    assert author.email in raw


# --- Lista ---

def test_lista_je_javna_i_prazna_dok_nema_komentara(client, location):
    resp = client.get("/locations/{}/comments".format(location.id))
    assert resp.status_code == 200
    assert resp.get_json() == {"items": [], "page": 1, "per_page": 20, "total": 0, "pages": 0}


def test_lista_vraca_najnoviji_prvi_i_samo_te_lokacije(client, location, author, fisher):
    druga = make_location(author)
    prvi = make_comment(location, fisher, title="Prvi")
    make_comment(druga, fisher, title="Tudj")
    drugi = make_comment(location, author, title="Drugi")
    resp = client.get("/locations/{}/comments".format(location.id))
    items = resp.get_json()["items"]
    assert [c["id"] for c in items] == [drugi.id, prvi.id]
    assert items[0]["user"]["id"] == author.id
    assert resp.get_json()["total"] == 2


def test_lista_sa_paginacijom(client, location, fisher):
    komentari = [make_comment(location, fisher, title="K{}".format(i)) for i in range(5)]
    url = "/locations/{}/comments".format(location.id)
    prva = client.get(url + "?per_page=2").get_json()
    assert [c["id"] for c in prva["items"]] == [komentari[4].id, komentari[3].id]
    assert (prva["page"], prva["per_page"], prva["total"], prva["pages"]) == (1, 2, 5, 3)
    zadnja = client.get(url + "?per_page=2&page=3").get_json()
    assert [c["id"] for c in zadnja["items"]] == [komentari[0].id]
    posle = client.get(url + "?per_page=2&page=4").get_json()
    assert posle["items"] == [] and posle["total"] == 5


@pytest.mark.parametrize("query", ["page=0", "page=abc", "per_page=0", "per_page=101", "page=1000001"])
def test_lista_sa_neispravnom_paginacijom_je_422(client, location, query):
    assert client.get("/locations/{}/comments?{}".format(location.id, query)).status_code == 422


def test_lista_nepostojece_lokacije_je_404(client):
    assert client.get("/locations/9999/comments").status_code == 404


def test_lista_ne_pravi_upit_po_korisniku(client, location, fisher, author, make_user):
    for user in (fisher, author, make_user()):
        for _ in range(3):
            make_comment(location, user)
    url = "/locations/{}/comments".format(location.id)
    upiti = []

    def broji(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            upiti.append(statement)

    event.listen(db.engine, "before_cursor_execute", broji)
    try:
        resp = client.get(url)
    finally:
        event.remove(db.engine, "before_cursor_execute", broji)
    assert len(resp.get_json()["items"]) == 9
    # Lokacija, broj komentara i komentari zajedno sa korisnicima. Bez joinedload-a bio bi jos po jedan upit po korisniku.
    assert len(upiti) <= 4


# --- Slika ulova ---

def test_komentator_dodaje_sliku_ulova(client, auth, location, fisher):
    comment = make_comment(location, fisher)
    resp = put_image(client, auth, comment, fisher)
    assert resp.status_code == 200
    image_url = resp.get_json()["comment"]["image_url"]
    assert image_url.startswith("/uploads/")
    assert client.get(image_url).status_code == 200
    assert Image.query.one().owner_id == fisher.id
    listed = client.get("/locations/{}/comments".format(location.id)).get_json()["items"][0]
    assert listed["image_url"] == image_url


def test_nova_slika_menja_staru(client, auth, location, fisher):
    comment = make_comment(location, fisher)
    put_image(client, auth, comment, fisher)
    put_image(client, auth, comment, fisher)
    assert Image.query.count() == 1


def test_neispravna_slika_je_422_i_komentar_ostaje_bez_slike(client, auth, location, fisher):
    comment = make_comment(location, fisher)
    resp = put_image(client, auth, comment, fisher, data=b"nije slika")
    assert resp.status_code == 422
    assert Image.query.count() == 0
    assert db.session.get(LocationComment, comment.id).image_id is None


def test_slika_bez_fajla_je_422(client, auth, location, fisher):
    comment = make_comment(location, fisher)
    url = "/locations/{}/comments/{}/image".format(location.id, comment.id)
    assert client.put(url, headers=auth(fisher)).status_code == 422


def test_tudj_komentar_ne_moze_da_dobije_sliku(client, auth, location, author, fisher, make_user):
    comment = make_comment(location, fisher)
    for user in (make_user(), author):  # ni drugi ribolovac, ni autor lokacije
        assert put_image(client, auth, comment, user).status_code == 403
    assert Image.query.count() == 0


def test_slika_bez_prijave_je_401(client, location, fisher):
    comment = make_comment(location, fisher)
    url = "/locations/{}/comments/{}/image".format(location.id, comment.id)
    assert client.put(url, data={"file": (io.BytesIO(PNG), "a.png")}).status_code == 401


def test_slika_za_nepostojeci_komentar_ili_pogresnu_lokaciju_je_404(client, auth, location, author, fisher):
    comment = make_comment(location, fisher)
    druga = make_location(author)
    assert put_image(client, auth, comment, fisher, location_id=druga.id).status_code == 404  # komentar nije na njoj
    assert put_image(client, auth, comment, fisher, location_id=9999).status_code == 404
    assert put_image(client, auth, comment, fisher, comment_id=9999).status_code == 404


# --- Kaskadno brisanje ---

def test_brisanje_lokacije_brise_komentare_i_njihove_slike(client, auth, location, author, fisher, make_user):
    drugi = make_user()
    comment = make_comment(location, fisher)
    put_image(client, auth, comment, fisher)
    put_image(client, auth, make_comment(location, drugi), drugi)
    druga_lokacija = make_location(author)
    ostaje = make_comment(druga_lokacija, fisher)
    put_image(client, auth, ostaje, fisher)
    assert Image.query.count() == 3

    assert client.delete("/locations/{}".format(location.id), headers=auth(author)).status_code == 204
    db.session.expire_all()  # zahtev je radio u drugoj sesiji
    assert [c.id for c in LocationComment.query.all()] == [ostaje.id]
    assert Image.query.count() == 1  # ostala je samo slika komentara na drugoj lokaciji
    assert db.session.get(LocationComment, ostaje.id).image_id is not None


def test_brisanje_lokacije_bez_komentara_radi_kao_pre(client, auth, location, author):
    assert client.delete("/locations/{}".format(location.id), headers=auth(author)).status_code == 204


def test_brisanje_naloga_brise_komentare_tog_korisnika(location, fisher, make_user):
    drugi = make_user()
    make_comment(location, fisher)
    ostaje = make_comment(location, drugi)
    db.session.execute(User.__table__.delete().where(User.id == fisher.id))  # kao admin: direktno u bazi
    db.session.commit()
    assert [c.id for c in LocationComment.query.all()] == [ostaje.id]
