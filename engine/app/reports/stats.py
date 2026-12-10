"""Brojke za administratorski pregled (`GET /admin/stats`) i PDF izvestaj (#18).

Vrednost `None` znaci da podatak jos ne postoji na platformi (modul jos nije napravljen), a ne nulu:
pregled i PDF tada pisu "jos nije dostupno" umesto da prikazu netacnu nulu.

Lokacije, ocene i ulovi dolaze iz zadataka #19 (Location), #21 (ocene) i #27 (Catch). Dok tih modela nema,
`location_count`, `top_authors`, `most_caught_species` i `catch_count` vracaju None. Kada se modeli dodaju,
menja se samo telo tih funkcija (ocekivani oblik rezultata je opisan uz svaku); ruta, worker, PDF i UI ostaju isti.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import func

from ..extensions import db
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


def location_count() -> Optional[int]:
    """Ukupan broj lokacija na platformi.

    TODO(#19): `return db.session.query(func.count(Location.id)).scalar()`
    """
    return None


def top_authors(limit: int = TOP_AUTHORS_LIMIT) -> Optional[List[dict]]:
    """Najbolji autori po prosecnoj oceni svojih lokacija, najbolji prvi.

    Svaki element: `{"id", "first_name", "last_name", "email", "average_rating" (float, 1-5),
    "rating_count", "location_count"}`. Ulaze samo autori koji imaju bar jednu ocenjenu lokaciju; pri istoj
    prosecnoj oceni prednost ima autor sa vise ocena. Prazna lista znaci da jos nema ocena.

    TODO(#19, #21): AVG(ocena) nad svim ocenama lokacija autora, GROUP BY autor, ORDER BY prosek DESC,
    broj ocena DESC, LIMIT `limit`. Ako #24 uvede kes top liste autora, ovde moze da se koristi isti upit.
    """
    return None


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
