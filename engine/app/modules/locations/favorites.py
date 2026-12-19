"""Broj omiljenih po lokaciji (#22)."""
from __future__ import annotations

from typing import Dict, Iterable

from sqlalchemy import func

from ...extensions import db
from ...models.favorite import LocationFavorite


def favorite_counts(location_ids: Iterable[int]) -> Dict[int, int]:
    """Broj korisnika kojima je lokacija omiljena, za sve date lokacije jednim upitom (lista ne pravi upit po lokaciji).

    Lokacija koju niko nije oznacio ima 0.
    """
    ids = list(location_ids)
    counts: Dict[int, int] = {i: 0 for i in ids}
    if not ids:
        return counts
    rows = (
        db.session.query(LocationFavorite.location_id, func.count(LocationFavorite.id))
        .filter(LocationFavorite.location_id.in_(ids))
        .group_by(LocationFavorite.location_id)
    )
    for location_id, count in rows:
        counts[location_id] = count
    return counts
