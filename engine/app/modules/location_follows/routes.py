"""Pracenje ribolovnih lokacija (#29)."""
from flask import jsonify
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from ...errors import NotFoundError
from ...extensions import db
from ...models import Location, LocationFollow
from ...validation import DEFAULT_PER_PAGE, PAGINATION, validate_args
from ..auth.decorators import current_user, login_required
from ..locations.ratings import rating_summaries
from ..locations.serializers import serialize_location_summary
from . import bp


def _require_location(location_id: int) -> None:
    if db.session.get(Location, location_id) is None:
        raise NotFoundError("Lokacija ne postoji.")


@bp.get("/<int:location_id>/follow")
@login_required
def follow_status(location_id: int):
    _require_location(location_id)
    follow = db.session.get(LocationFollow, (current_user().id, location_id))
    return jsonify({"following": follow is not None})


@bp.post("/<int:location_id>/follow")
@login_required
def follow_location(location_id: int):
    _require_location(location_id)
    key = (current_user().id, location_id)
    if db.session.get(LocationFollow, key) is None:
        db.session.add(LocationFollow(user_id=key[0], location_id=key[1]))
        try:
            db.session.commit()
        except IntegrityError:
            # Dva istovremena zahteva mogu pokusati da dodaju istu vezu.
            db.session.rollback()
            if db.session.get(LocationFollow, key) is None:
                _require_location(location_id)  # lokacija je mozda obrisana tokom upisa
                raise
    return jsonify({"following": True})


@bp.delete("/<int:location_id>/follow")
@login_required
def unfollow_location(location_id: int):
    _require_location(location_id)
    follow = db.session.get(LocationFollow, (current_user().id, location_id))
    if follow is not None:
        db.session.delete(follow)
        db.session.commit()
    return jsonify({"following": False})


@bp.get("/following")
@login_required
def followed_locations():
    args = validate_args(PAGINATION)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)
    result = (
        Location.query.join(LocationFollow, LocationFollow.location_id == Location.id)
        .filter(LocationFollow.user_id == current_user().id)
        .options(joinedload(Location.author), selectinload(Location.species))
        .order_by(LocationFollow.created_at.desc(), Location.id.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    summaries = rating_summaries(location.id for location in result.items)
    return jsonify({
        "items": [serialize_location_summary(location, summaries[location.id]) for location in result.items],
        "page": page, "per_page": per_page, "total": result.total, "pages": result.pages,
    })
