"""Ocene lokacija (#21). Ocena je ceo broj 1-5; svaki korisnik ima najvise jednu ocenu po lokaciji.

    GET    /locations/<id>/rating   prosek, broj ocena i moja ocena (`my_rating`, null ako je nemam)   samo prijavljen
    PUT    /locations/<id>/rating   daje ili menja moju ocenu, telo `{"value": 1-5}`                    -> 200
    DELETE /locations/<id>/rating   brise moju ocenu                                                    -> 204 / 404

Autor ne moze da oceni sopstvenu lokaciju (403). Prosek i broj ocena su i u `GET /locations` i `GET /locations/<id>`.
"""
from __future__ import annotations

from typing import Optional

from flask import jsonify
from sqlalchemy.exc import IntegrityError

from ...errors import ForbiddenError, NotFoundError
from ...extensions import db
from ...models.location import Location
from ...models.rating import MAX_RATING, MIN_RATING, LocationRating
from ...validation import Integer, validate_request
from ..auth.decorators import current_user, login_required
from . import bp
from .cache import invalidate_location_caches
from .ratings import rating_summaries
from .routes import _get_location

RATING_SCHEMA = {"value": Integer(min_value=MIN_RATING, max_value=MAX_RATING)}


def _find_rating(location_id: int, user_id: int) -> Optional[LocationRating]:
    return LocationRating.query.filter_by(location_id=location_id, user_id=user_id).first()


def _rating_body(location_id: int, user_id: int) -> dict:
    """Odgovor svih ruta ocene: prosek, broj ocena i ocena prijavljenog korisnika."""
    mine = _find_rating(location_id, user_id)
    return {**rating_summaries([location_id])[location_id], "my_rating": mine.value if mine else None}


def _get_rateable_location(location_id: int) -> Location:
    """Lokacija koju korisnik sme da oceni: postoji i nije njegova."""
    location = _get_location(location_id)
    if location.author_id == current_user().id:
        raise ForbiddenError("Autor ne moze da oceni sopstvenu lokaciju.")
    return location


@bp.get("/<int:location_id>/rating")
@login_required
def get_rating(location_id: int):
    _get_location(location_id)
    return jsonify(_rating_body(location_id, current_user().id))


@bp.put("/<int:location_id>/rating")
@login_required
def set_rating(location_id: int):
    _get_rateable_location(location_id)
    user_id = current_user().id
    value = validate_request(RATING_SCHEMA)["value"]

    rating = _find_rating(location_id, user_id)
    unchanged = rating is not None and rating.value == value
    if rating is not None:
        rating.value = value
    else:
        try:
            with db.session.begin_nested():  # savepoint: neuspeh ne ponistava ostatak transakcije
                db.session.add(LocationRating(location_id=location_id, user_id=user_id, value=value))
        except IntegrityError:
            # Insert je pao zato sto je (1) isti korisnik istovremeno (dupli klik) vec upisao ocenu ili (2) autor je
            # u medjuvremenu obrisao lokaciju. Ponovno citanje ne sme da odluci: na MySQL-u (REPEATABLE READ) snimak
            # transakcije ne vidi red koji je drugi zahtev upravo upisao. UPDATE uvek radi nad poslednjim upisanim
            # redom; ako nije promenio nista, ocene nema jer lokacije vise nema.
            changed = LocationRating.query.filter_by(location_id=location_id, user_id=user_id).update(
                {"value": value}, synchronize_session=False)
            if not changed:
                raise NotFoundError("Lokacija ne postoji.")
    db.session.commit()
    if not unchanged:
        invalidate_location_caches()
    return jsonify(_rating_body(location_id, user_id))


@bp.delete("/<int:location_id>/rating")
@login_required
def delete_rating(location_id: int):
    _get_location(location_id)
    # Brisanje naredbom (a ne `session.delete`): dva istovremena DELETE-a iste ocene daju 204 i 404, a ne 500.
    deleted = LocationRating.query.filter_by(location_id=location_id, user_id=current_user().id).delete(
        synchronize_session=False)
    if not deleted:
        raise NotFoundError("Niste ocenili ovu lokaciju.")
    db.session.commit()
    invalidate_location_caches()
    return "", 204
