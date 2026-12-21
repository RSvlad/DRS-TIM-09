"""Javni ulovi i rekord lokacije (#28)."""
from flask import jsonify
from sqlalchemy.orm import joinedload

from ...errors import NotFoundError
from ...extensions import db
from ...models.catch import Catch
from ...models.location import Location
from ...validation import DEFAULT_PER_PAGE, PAGINATION, validate_args
from ..catches.records import record_catch
from ..catches.serializers import serialize_catch
from . import bp


def _require_location(location_id: int) -> None:
    if db.session.get(Location, location_id) is None:
        raise NotFoundError("Lokacija ne postoji.")


@bp.get("/<int:location_id>/catches")
def location_catches(location_id: int):
    _require_location(location_id)
    args = validate_args(PAGINATION)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)
    result = (
        Catch.query.filter_by(location_id=location_id)
        .options(joinedload(Catch.user), joinedload(Catch.species), joinedload(Catch.location))
        .order_by(Catch.caught_at.desc(), Catch.id.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return jsonify({
        "items": [serialize_catch(catch) for catch in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
    })


@bp.get("/<int:location_id>/catches/record")
def location_catch_record(location_id: int):
    _require_location(location_id)
    record = record_catch(location_id=location_id)
    return jsonify({"record": serialize_catch(record) if record is not None else None})
