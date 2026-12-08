"""Test podaci (seed) za razvoj i odbranu. Pokretanje: `flask --app wsgi seed` (vidi docs/test-nalozi.md).

Skripta se moze pokretati vise puta: vec postojeci zapisi se preskacu i ne menjaju.

Novi entitet: napisati funkciju `seed_<ime>() -> (napravljeno, preskoceno)` i dodati je u `SEEDERS`
posle entiteta od kojih zavisi (npr. ocene posle lokacija). Spisak naloga dopuniti u docs/test-nalozi.md.
"""
from __future__ import annotations

from datetime import date
from typing import Tuple

import click
from flask import Flask
from werkzeug.security import generate_password_hash

from .extensions import db
from .models import Role, User

# Ista lozinka za sve test naloge; ispunjava pravila jacine iz validation.Password.
TEST_PASSWORD = "Ribolov123"

# (ime, prezime, imejl, uloga, datum rodjenja, pol, drzava, ulica, broj)
# Domen `.test` je rezervisan i ne postoji, pa imejl obavestenja ne idu pravim ljudima.
TEST_USERS = (
    ("Admin", "Adminovic", "admin@ribolov.test", Role.ADMINISTRATOR, date(1985, 3, 14), "muski", "Srbija", "Bulevar oslobodjenja", "1"),
    ("Petar", "Petrovic", "autor1@ribolov.test", Role.AUTOR, date(1980, 7, 2), "muski", "Srbija", "Dunavska", "12"),
    ("Jelena", "Jovanovic", "autor2@ribolov.test", Role.AUTOR, date(1990, 11, 23), "zenski", "Srbija", "Savska", "7a"),
    ("Marko", "Markovic", "ribolovac1@ribolov.test", Role.RIBOLOVAC, date(1995, 5, 9), "muski", "Srbija", "Tiski kej", "3"),
    ("Ana", "Anic", "ribolovac2@ribolov.test", Role.RIBOLOVAC, date(1998, 1, 30), "zenski", "Srbija", "Zmaj Jovina", "21"),
    ("Sasa", "Savic", "ribolovac3@ribolov.test", Role.RIBOLOVAC, date(1988, 9, 17), "muski", "Hrvatska", "Ilica", "45"),
)


def seed_users() -> Tuple[int, int]:
    """Administrator, dva autora i tri ribolovca. Postojeci imejl se preskace."""
    emails = [row[2] for row in TEST_USERS]
    existing = {email for (email,) in db.session.query(User.email).filter(User.email.in_(emails))}
    password_hash = generate_password_hash(TEST_PASSWORD)

    created = 0
    for first_name, last_name, email, role, birth_date, gender, country, street, street_number in TEST_USERS:
        if email in existing:
            continue
        db.session.add(User(
            first_name=first_name, last_name=last_name, email=email, password_hash=password_hash,
            birth_date=birth_date, gender=gender, country=country, street=street,
            street_number=street_number, role=role,
        ))
        created += 1
    db.session.commit()
    return created, len(TEST_USERS) - created


# Redosled je bitan: entitet ide posle onih na koje se poziva.
SEEDERS = (
    ("korisnici", seed_users),
)


def register_seed_command(app: Flask) -> None:
    @app.cli.command("seed")
    def seed() -> None:
        """Puni bazu test podacima (bezbedno za ponovno pokretanje)."""
        for name, seeder in SEEDERS:
            created, skipped = seeder()
            click.echo("{}: napravljeno {}, vec postoji {}".format(name, created, skipped))
        click.echo("Test nalozi: docs/test-nalozi.md (lozinka za sve: {})".format(TEST_PASSWORD))
