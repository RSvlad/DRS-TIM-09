"""Brojke za administratorski pregled (`GET /admin/stats`) i PDF izvestaj (#18).

Vrednost `None` znaci da podatak jos ne postoji na platformi (modul jos nije napravljen), a ne nulu:
pregled i PDF tada pisu "jos nije dostupno" umesto da prikazu netacnu nulu.

Lokacije (#19) i ocene (#21) se citaju iz baze. Ulovi (#27) jos ne postoje, pa `most_caught_species` i `catch_count`
vracaju None; kada se model doda, menja se samo telo tih funkcija (ocekivani oblik rezultata je opisan uz svaku);
ruta, worker, PDF i UI ostaju isti.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import func

from ..extensions import db
from ..models.location import Location
from ..models.rating import LocationRating
from ..models.user import Role, User

TOP_AUTHORS_LIMIT = 5


def user_counts() -> Dict[str, int]:
    """Broj korisnika po ulozi. `total` su korisnici platforme (ribolovci i autori), bez administratora."""
    counts = {role.value: 0 for role in Role}
    for role, count in db.session.query(User.role, func.count(User.id)).group_by(User.role):
        counts[role.value] = count
    return {
        "ribolovac": counts[Role.RIBOLOVAC.value],
        "autor": counts[Role.AUTOR.value],
        "administrator": counts[Role.ADMINISTRATOR.value],
        "total": counts[Role.RIBOLOVAC.value] + counts[Role.AUTOR.value],
    }


def location_count() -> int:
    """Ukupan broj lokacija na platformi."""
    return db.session.query(func.count(Location.id)).scalar()


def top_authors(limit: int = TOP_AUTHORS_LIMIT) -> List[dict]:
    """Najbolji autori po prosecnoj oceni svojih lokacija, najbolji prvi.

    Svaki element: `{"id", "first_name", "last_name", "email", "average_rating" (float, 1-5),
    "rating_count", "location_count"}`. Ulaze samo autori koji imaju bar jednu ocenjenu lokaciju; pri istoj
    prosecnoj oceni prednost ima autor sa vise ocena, pa autor sa manjim id-jem. Prosek je prosek svih ocena svih
    lokacija autora (ne prosek proseka lokacija), a `location_count` je broj svih njegovih lokacija, i neocenjenih.
    Prazna lista znaci da jos nema ocena. Ako #24 uvede kes top liste autora, ovde moze da se koristi isti upit.
    """
    average = func.avg(LocationRating.value)
    rating_count = func.count(LocationRating.id)
    # Broj svih lokacija po autoru, posebnim upitom: spajanje sa ocenama bi brojalo samo ocenjene lokacije.
    locations_per_author = (
        db.session.query(Location.author_id.label("author_id"), func.count(Location.id).label("location_count"))
        .group_by(Location.author_id)
        .subquery()
    )
    rows = (
        db.session.query(User, average, rating_count, locations_per_author.c.location_count)
        .join(Location, Location.author_id == User.id)
        .join(LocationRating, LocationRating.location_id == Location.id)
        .join(locations_per_author, locations_per_author.c.author_id == User.id)
        .group_by(User.id, locations_per_author.c.location_count)
        .order_by(average.desc(), rating_count.desc(), User.id)
        .limit(limit)
    )
    return [
        {
            "id": user.id, "first_name": user.first_name, "last_name": user.last_name, "email": user.email,
            "average_rating": round(float(avg), 2), "rating_count": count, "location_count": locations,
        }
        for user, avg, count, locations in rows
    ]


def most_caught_species() -> Optional[dict]:
    """Najcesce ulovljena vrsta ribe: `{"species": str, "count": int}`, ili `{}` ako jos nema ulova.

    TODO(#27): `SELECT species, COUNT(*) FROM catches GROUP BY species ORDER BY COUNT(*) DESC, species LIMIT 1`.
    """
    return None


def catch_count() -> Optional[int]:
    """Ukupan broj zabelezenih ulova.

    TODO(#27): `return db.session.query(func.count(Catch.id)).scalar()`
    """
    return None


def overview() -> dict:
    """Brojke za stranicu pregleda: korisnici po ulozi i ukupan broj lokacija."""
    return {
        "users": user_counts(),
        "locations": {"total": location_count()},
    }


def report_data(requested_by: Optional[User] = None) -> dict:
    """Svi podaci za PDF izvestaj. Poziva se samo iz worker procesa."""
    return {
        "generated_at": datetime.now(timezone.utc),
        "requested_by": "{} {}".format(requested_by.first_name, requested_by.last_name) if requested_by else None,
        "users": user_counts(),
        "locations_total": location_count(),
        "top_authors": top_authors(),
        "most_caught_species": most_caught_species(),
        "catches_total": catch_count(),
    }
