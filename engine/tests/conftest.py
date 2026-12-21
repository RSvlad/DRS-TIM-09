"""Zajednicke pytest postavke za engine.

Testovi rade na POSEBNOJ PostgreSQL bazi `<DB_NAME>_test` (ili TEST_DB_NAME), nikad na pravoj.
Baza se pravi sama ako ne postoji, a na pocetku svakog pokretanja sema se pravi iz modela.
Posle svakog testa tabele se prazne (sifarnik vrsta riba ostaje).

Pokretanje (vidi docs/testovi.md):  python -m pytest
"""
from __future__ import annotations

import itertools
import os
from datetime import date

import psycopg2
import pytest
from dotenv import find_dotenv, load_dotenv
from sqlalchemy import text

load_dotenv(find_dotenv(usecwd=True))

# Pre create_app(): aplikacija mora da vidi test bazu, a ne pravu.
TEST_DB = os.environ.get("TEST_DB_NAME") or "{}_test".format(os.environ.get("DB_NAME", "ribolov"))
if not TEST_DB.endswith("_test"):
    raise RuntimeError("Test baza mora imati ime koje se zavrsava na _test (sada: {}).".format(TEST_DB))
os.environ["DB_NAME"] = TEST_DB

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import FishSpecies, Role, User  # noqa: E402
from app.models.location import FISH_SPECIES  # noqa: E402
from app.modules.auth import token_blocklist  # noqa: E402
from app.modules.auth.tokens import issue_token  # noqa: E402
from app.modules.locations import cache as list_cache  # noqa: E402
from fakes import FakeRedis  # noqa: E402


def _create_test_database(name: str = TEST_DB) -> None:
    """Pravi test bazu ako ne postoji (povezuje se na sistemsku bazu `postgres`)."""
    if not name.endswith("_test"):
        raise RuntimeError("Test baza mora imati ime koje se zavrsava na _test (sada: {}).".format(name))
    conn = psycopg2.connect(
        dbname="postgres", user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT") or 5432),
    )
    conn.autocommit = True  # CREATE DATABASE ne moze u transakciji
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
        if cur.fetchone() is None:
            cur.execute('CREATE DATABASE "{}"'.format(name))
    conn.close()


@pytest.fixture(scope="session")
def app():
    _create_test_database()
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        # Cista sema na pocetku pokretanja, pa tabele iz modela i sifarnik vrsta riba.
        db.session.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        db.session.commit()
        db.create_all()
        db.session.add_all([FishSpecies(name=name) for name in FISH_SPECIES])
        db.session.commit()
        db.session.remove()
    return app


@pytest.fixture(autouse=True)
def app_ctx(app, monkeypatch):
    """Svaki test dobija svoj app context; posle testa tabele se prazne."""
    # Crna lista tokena je u Redis-u; testovima Redis ne treba.
    monkeypatch.setattr(token_blocklist, "is_revoked", lambda jti: False)
    with app.app_context():
        yield
        db.session.rollback()
        tables = ", ".join('"{}"'.format(name) for name in db.metadata.tables if name != "fish_species")
        db.session.execute(text("TRUNCATE {} RESTART IDENTITY CASCADE".format(tables)))
        db.session.commit()
        db.session.remove()


@pytest.fixture(autouse=True)
def list_redis(monkeypatch):
    """Redis za kes lista (#24) je u svakom testu prazan i u memoriji, pa rute ne traze pravi Redis."""
    fake = FakeRedis()
    monkeypatch.setattr(list_cache, "get_redis", lambda: fake)
    return fake


@pytest.fixture
def migration_app(monkeypatch):
    """App na POSEBNOJ praznoj bazi (`<DB_NAME>_migracije_test`) za testove migracija.

    Glavna test baza se pravi iz modela (`create_all`), pa se na njoj migracije ne mogu proveriti;
    zato ova baza pocinje prazna, a test sam poziva `upgrade`/`downgrade`.
    """
    name = "{}_migracije_test".format(TEST_DB[:-len("_test")])
    _create_test_database(name)
    monkeypatch.setenv("DB_NAME", name)
    app = create_app()
    with app.app_context():
        db.session.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        db.session.commit()
        db.session.remove()
        yield app
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user():
    """Pravi korisnika sa zadatom ulogom: `make_user(Role.AUTOR)`."""
    counter = itertools.count(1)

    def _make(role: Role = Role.RIBOLOVAC) -> User:
        n = next(counter)
        user = User(
            first_name="Test", last_name="Korisnik{}".format(n), email="korisnik{}@ribolov.test".format(n),
            password_hash="nije-vazno", birth_date=date(1990, 1, 1), gender="muski", country="Srbija",
            street="Ulica", street_number="1", role=role,
        )
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture
def auth():
    """Zaglavlje sa JWT tokenom za datog korisnika: `headers=auth(user)`."""
    return lambda user: {"Authorization": "Bearer " + issue_token(user)}
