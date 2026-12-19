"""Migracije: `upgrade` na praznoj bazi mora dati istu semu kao modeli, a `downgrade` je mora u potpunosti ukloniti.

Ostali testovi prave semu preko `db.create_all()`, pa bi neusaglasenost modela i migracije prosla neprimeceno.
Ovaj test radi na posebnoj praznoj bazi (fixture `migration_app`) i zamenjuje rucno `flask db check`.
"""
import os

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from app.models.location import FISH_SPECIES


def _migrations_dir(app) -> str:
    # engine/migrations, bez obzira iz kog foldera se pokrece pytest
    return os.path.join(os.path.dirname(app.root_path), "migrations")


def test_upgrade_daje_semu_iz_modela(migration_app):
    upgrade(directory=_migrations_dir(migration_app))

    with db.engine.connect() as conn:
        razlike = compare_metadata(MigrationContext.configure(conn), db.metadata)
        vrste = {row[0] for row in conn.execute(text("SELECT name FROM fish_species"))}

    assert razlike == [], "Migracije se razlikuju od modela: {}".format(razlike)
    # Spisak vrsta u migraciji je prepisan (ne uvozi aplikaciju); ovde se proverava da se nije razisao sa modelom.
    assert vrste == set(FISH_SPECIES)


def test_downgrade_do_pocetka_brise_sve_tabele(migration_app):
    directory = _migrations_dir(migration_app)
    upgrade(directory=directory)
    downgrade(directory=directory, revision="base")

    preostalo = set(inspect(db.engine).get_table_names()) - {"alembic_version"}
    assert preostalo == set()


@pytest.mark.parametrize("existing_revision", ["c8e5a1d3f740", "f4a90c31de27", "9b52e7a14c60", "8d41b7c26e90"])
def test_spajanje_migracija_sa_bilo_koje_grane(migration_app, existing_revision):
    directory = _migrations_dir(migration_app)
    upgrade(directory=directory, revision=existing_revision)
    upgrade(directory=directory, revision="head")

    with db.engine.connect() as conn:
        differences = compare_metadata(MigrationContext.configure(conn), db.metadata)

    assert differences == []
