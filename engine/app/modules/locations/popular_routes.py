"""Najpopularnije lokacije (#24), javno, iz Redis kesa (vidi `cache.py` i docs/redis-kes.md).

    GET /locations/popular?by=rating|favorites&limit=10
"""
from __future__ import annotations

from typing import List

from flask import current_app, jsonify
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from ...extensions import db
from ...models.favorite import LocationFavorite
from ...models.location import Location
from ...models.rating import LocationRating
from ...validation import Choice, QueryInteger, validate_args
from . import bp
from .cache import cached_list
from .favorites import favorite_counts
from .ratings import rating_summaries
from .serializers import serialize_location_summary

MAX_ITEMS = 20  # toliko se kesira; `limit` samo sece kesiranu listu, pa nema posebnog kljuca po limitu
DEFAULT_LIMIT = 10

POPULAR_ARGS = {
    "by": Choice(("rating", "favorites"), required=False),
    "limit": QueryInteger(required=False, min_value=1, max_value=MAX_ITEMS),
}


def _popular_ids(by: str) -> List[int]:
    if by == "favorites":
        model, order = LocationFavorite, (func.count(LocationFavorite.id).desc(),)
    else:
        model, order = LocationRating, (func.avg(LocationRating.value).desc(), func.count(LocationRating.id).desc())
    rows = (
        db.session.query(model.location_id)
        .group_by(model.location_id)
        .order_by(*order, model.location_id)
        .limit(MAX_ITEMS)
    )
    return [location_id for (location_id,) in rows]


def popular_locations(by: str) -> List[dict]:
    """Do MAX_ITEMS najpopularnijih lokacija iz baze, najpopularnija prva."""
    ids = _popular_ids(by)
    if not ids:
        return []
    locations = {
        location.id: location for location in
        Location.query.filter(Location.id.in_(ids)).options(joinedload(Location.author), selectinload(Location.species))
    }
    summaries, counts = rating_summaries(ids), favorite_counts(ids)
    # Lokacija obrisana izmedju dva upita se preskace.
    return [serialize_location_summary(locations[i], summaries[i], counts[i]) for i in ids if i in locations]


@bp.get("/popular")
def list_popular_locations():
    """Parametri (opcioni): `by` (`rating` podrazumevano, ili `favorites`) i `limit` (1-20, podrazumevano 10).

    - `rating`: po prosecnoj oceni, pa po broju ocena; samo ocenjene lokacije
    - `favorites`: po broju omiljenih; samo lokacije koje su nekome omiljene

    Odgovor: `{items: [...], by}`; stavke su kao u `GET /locations`. Zaglavlje `X-Cache` je `HIT` (iz kesa) ili `MISS`.
    """
    args = validate_args(POPULAR_ARGS)
    by = args.get("by", "rating")
    items, hit = cached_list(
        "popular:" + by, current_app.config["POPULAR_LOCATIONS_CACHE_TTL_SECONDS"], lambda: popular_locations(by))
    response = jsonify({"items": items[:args.get("limit", DEFAULT_LIMIT)], "by": by})
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return response
