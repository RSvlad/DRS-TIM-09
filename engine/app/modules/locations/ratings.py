"""Zbirni podaci o ocenama lokacija (#21): prosek i broj ocena."""
from __future__ import annotations

from typing import Dict, Iterable, Optional, TypedDict

from sqlalchemy import func

from ...extensions import db
from ...models.rating import LocationRating


class RatingSummary(TypedDict):
    average_rating: Optional[float]  # prosek zaokruzen na 1 decimalu (klijent ga samo formatira), None dok nema ocena
    rating_count: int


def rating_summaries(location_ids: Iterable[int]) -> Dict[int, RatingSummary]:
    """Prosek i broj ocena za sve date lokacije jednim upitom (da lista ne pravi upit po lokaciji).

    Lokacija bez ocena ima `average_rating` None i `rating_count` 0 (ne nulu kao prosek).
    """
    ids = list(location_ids)
    summaries: Dict[int, RatingSummary] = {i: {"average_rating": None, "rating_count": 0} for i in ids}
    if not ids:
        return summaries
    rows = (
        db.session.query(LocationRating.location_id, func.avg(LocationRating.value), func.count(LocationRating.id))
        .filter(LocationRating.location_id.in_(ids))
        .group_by(LocationRating.location_id)
    )
    for location_id, average, count in rows:
        summaries[location_id] = {"average_rating": round(float(average), 1), "rating_count": count}
    return summaries
