"""Test podaci (seed) za razvoj i odbranu. Pokretanje: `flask --app wsgi seed` (vidi docs/test-nalozi.md).

Skripta se moze pokretati vise puta: vec postojeci zapisi se preskacu i ne menjaju.

Novi entitet: napisati funkciju `seed_<ime>() -> (napravljeno, preskoceno)` i dodati je u `SEEDERS`
posle entiteta od kojih zavisi (npr. ocene posle lokacija). Spisak naloga dopuniti u docs/test-nalozi.md.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, Tuple

import click
from flask import Flask
from werkzeug.security import generate_password_hash

from .extensions import db
from .models import Catch, FishSpecies, Location, LocationComment, LocationRating, Role, User
from .modules.locations.cache import invalidate_location_caches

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


# (imejl autora, naziv, lat, lon, tip vode, sezona, doba dana, sati, tezina, broj ribolovaca, vrste, oznake)
TEST_LOCATIONS = (
    ("autor1@ribolov.test", "Dunav kod Zemuna", 44.8486, 20.4111, "reka", "leto", "vece", 6, "srednji", 2,
     ("som", "smudj", "deverika"), {"is_night_fishing": True, "is_free": True}),
    ("autor1@ribolov.test", "Savsko jezero", 44.7866, 20.4011, "jezero", "cela_godina", "jutro", 4, "pocetnik", 3,
     ("saran", "babuska", "klen"), {"is_free": True, "kid_friendly": True}),
    ("autor2@ribolov.test", "Tisa kod Titela", 45.2050, 20.2950, "reka", "jesen", "dan", 8, "napredni", 2,
     ("stuka", "smudj", "mrena"), {"permit_required": True}),
    ("autor2@ribolov.test", "Uvac", 43.3800, 19.9800, "akumulacija", "prolece", "ceo_dan", 24, "napredni", 4,
     ("pastrmka", "klen"), {"permit_required": True, "is_night_fishing": True}),
)


def seed_locations() -> Tuple[int, int]:
    """Po dve lokacije za autor1 i autor2. Lokacija sa istim nazivom kod istog autora se preskace."""
    authors = {u.email: u for u in User.query.filter(User.email.in_([row[0] for row in TEST_LOCATIONS]))}
    species = {s.name: s for s in FishSpecies.query.all()}

    created = 0
    for (email, name, lat, lon, water, season, time_of_day, hours, difficulty, anglers,
         fish, tags) in TEST_LOCATIONS:
        author = authors.get(email)
        if author is None or Location.query.filter_by(author_id=author.id, name=name).first():
            continue
        db.session.add(Location(
            author_id=author.id, name=name, latitude=lat, longitude=lon, water_type=water, season=season,
            time_of_day=time_of_day, trip_duration_hours=hours, difficulty=difficulty,
            recommended_anglers=anglers, equipment="Stap, masinica, najlon 0.30, mamci po izboru.",
            technique="Doci ranije, primamiti mesto i pecati sa dna.",
            species=[species[f] for f in fish], **tags,
        ))
        created += 1
    db.session.commit()
    return created, len(TEST_LOCATIONS) - created


# (imejl ocenjivaca, naziv lokacije, ocena). Autori ne ocenjuju svoje lokacije (#21).
TEST_RATINGS = (
    ("ribolovac1@ribolov.test", "Dunav kod Zemuna", 4),
    ("ribolovac2@ribolov.test", "Dunav kod Zemuna", 3),
    ("autor2@ribolov.test", "Dunav kod Zemuna", 4),
    ("ribolovac1@ribolov.test", "Savsko jezero", 3),
    ("ribolovac3@ribolov.test", "Savsko jezero", 4),
    ("ribolovac2@ribolov.test", "Tisa kod Titela", 5),
    ("ribolovac3@ribolov.test", "Tisa kod Titela", 4),
    ("ribolovac1@ribolov.test", "Uvac", 5),
    ("ribolovac2@ribolov.test", "Uvac", 5),
    ("autor1@ribolov.test", "Uvac", 4),
)


def _test_users() -> Dict[str, User]:
    """Test nalozi iz baze, po imejlu."""
    return {u.email: u for u in User.query.filter(User.email.in_([row[2] for row in TEST_USERS]))}


def _test_locations() -> Dict[str, Location]:
    """Test lokacije iz baze, po nazivu. Proverava se i autor, da se ne dira tudja lokacija istog naziva."""
    authors = {row[1]: row[0] for row in TEST_LOCATIONS}
    return {
        location.name: location
        for location in Location.query.filter(Location.name.in_(list(authors)))
        if location.author.email == authors[location.name]
    }


def seed_ratings() -> Tuple[int, int]:
    """Ocene test lokacija. Postojeca ocena se ne menja; bez korisnika ili lokacije ocena se preskace."""
    users, locations = _test_users(), _test_locations()

    created = 0
    for email, name, value in TEST_RATINGS:
        user, location = users.get(email), locations.get(name)
        if user is None or location is None:
            continue
        if LocationRating.query.filter_by(location_id=location.id, user_id=user.id).first():
            continue
        db.session.add(LocationRating(location_id=location.id, user_id=user.id, value=value))
        created += 1
    db.session.commit()
    return created, len(TEST_RATINGS) - created


# (imejl, naziv lokacije, naslov, tekst)
TEST_COMMENTS = (
    ("ribolovac1@ribolov.test", "Dunav kod Zemuna", "Smudj uvece",
     "Od sumraka je krenuo smudj. Na obali ima dovoljno mesta za dvoje."),
    ("ribolovac2@ribolov.test", "Dunav kod Zemuna", "Jaka struja",
     "Posle kise je struja jaka, ponesite teze olovo."),
    ("ribolovac3@ribolov.test", "Savsko jezero", "Dobro za pocetnike",
     "Prilaz je lak, a babuska radi ceo dan."),
    ("autor1@ribolov.test", "Savsko jezero", "Guzva vikendom",
     "Vikendom dodjite rano, posle devet nema slobodnih mesta."),
    ("ribolovac2@ribolov.test", "Tisa kod Titela", "Odlicna stuka",
     "Na varalicu je bilo nekoliko lepih udaraca uz trsku."),
    ("ribolovac1@ribolov.test", "Uvac", "Ponesite toplu odecu",
     "Nocu je i u prolece hladno, ali je pastrmka vredna truda."),
)


def seed_comments() -> Tuple[int, int]:
    """Komentari na test lokacijama. Isti naslov istog korisnika na istoj lokaciji se preskace.

    Upis ide direktno u bazu, pa autori lokacija ne dobijaju imejl.
    """
    users, locations = _test_users(), _test_locations()

    created = 0
    for email, name, title, text in TEST_COMMENTS:
        user, location = users.get(email), locations.get(name)
        if user is None or location is None:
            continue
        if LocationComment.query.filter_by(location_id=location.id, user_id=user.id, title=title).first():
            continue
        db.session.add(LocationComment(location_id=location.id, user_id=user.id, title=title, text=text))
        created += 1
    db.session.commit()
    return created, len(TEST_COMMENTS) - created


# (imejl, naziv lokacije, vrsta, tezina kg, duzina cm, datum ulova)
# Administrator ne vodi dnevnik ulova (#27). Savsko jezero je namerno bez ulova: vidi se prazno stanje
# i lokacija moze da se obrise (lokacija sa ulovima ne moze).
TEST_CATCHES = (
    ("ribolovac1@ribolov.test", "Dunav kod Zemuna", "smudj", 2.4, 58, date(2026, 8, 15)),
    ("ribolovac2@ribolov.test", "Dunav kod Zemuna", "som", 11.8, 118, date(2026, 8, 29)),
    ("ribolovac1@ribolov.test", "Dunav kod Zemuna", "deverika", 1.1, 39, date(2026, 9, 6)),
    ("ribolovac2@ribolov.test", "Tisa kod Titela", "stuka", 4.6, 82, date(2026, 10, 3)),
    ("ribolovac3@ribolov.test", "Tisa kod Titela", "smudj", 1.9, 52, date(2026, 10, 17)),
    ("autor1@ribolov.test", "Tisa kod Titela", "mrena", 2.1, 55, date(2026, 11, 7)),
    ("ribolovac1@ribolov.test", "Uvac", "pastrmka", 1.7, 49, date(2026, 5, 16)),
    ("autor2@ribolov.test", "Uvac", "klen", 1.3, 43, date(2026, 5, 23)),
)


def seed_catches() -> Tuple[int, int]:
    """Ulovi na test lokacijama. Ulov istog korisnika, lokacije, vrste i datuma se preskace.

    Upis ide direktno u bazu, pa se ne salju obavestenja o ulovu.
    """
    users, locations = _test_users(), _test_locations()
    species = {s.name: s for s in FishSpecies.query.all()}

    created = 0
    for email, name, fish, weight_kg, length_cm, caught_at in TEST_CATCHES:
        user, location = users.get(email), locations.get(name)
        if user is None or location is None:
            continue
        key = {"user_id": user.id, "location_id": location.id, "species_id": species[fish].id, "caught_at": caught_at}
        if Catch.query.filter_by(**key).first():
            continue
        db.session.add(Catch(weight_kg=weight_kg, length_cm=length_cm, **key))
        created += 1
    db.session.commit()
    return created, len(TEST_CATCHES) - created


# Redosled je bitan: entitet ide posle onih na koje se poziva.
SEEDERS = (
    ("korisnici", seed_users),
    ("lokacije", seed_locations),
    ("ocene", seed_ratings),
    ("komentari", seed_comments),
    ("ulovi", seed_catches),
)


def register_seed_command(app: Flask) -> None:
    @app.cli.command("seed")
    def seed() -> None:
        """Puni bazu test podacima (bezbedno za ponovno pokretanje)."""
        for name, seeder in SEEDERS:
            created, skipped = seeder()
            click.echo("{}: napravljeno {}, vec postoji {}".format(name, created, skipped))
        invalidate_location_caches()  # seed upisuje direktno u bazu, mimo ruta koje ponistavaju kes (#24)
        click.echo("Test nalozi: docs/test-nalozi.md (lozinka za sve: {})".format(TEST_PASSWORD))
