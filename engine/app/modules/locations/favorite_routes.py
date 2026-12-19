"""Omiljene lokacije (#22). Svi putevi su samo za prijavljene korisnike.

    PUT    /locations/<id>/favorite   dodaje lokaciju u omiljene (vec omiljena: nista se ne menja)   -> 200
    DELETE /locations/<id>/favorite   uklanja je iz omiljenih (nije omiljena: nista se ne menja)     -> 204
    GET    /locations/<id>/favorite   `{is_favorite, favorites_count}`
    GET    /locations/favorites       moje omiljene, najskorije dodata prva, isti oblik stavki kao `GET /locations`
    GET    /locations/favorites/ids   `{ids: [...]}` samo id-jevi mojih omiljenih (za srce na karticama liste)

`favorites_count` (broj korisnika kojima je lokacija omiljena) je i u `GET /locations` i `GET /locations/<id>`.
Autor sme da doda i sopstvenu lokaciju. Pozivi su idempotentni, pa dupli klik nije greska.
"""
from __future__ import annotations

from flask import jsonify
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from ...errors import NotFoundError
from ...extensions import db
from ...models.favorite import LocationFavorite
from ...models.location import Location
from ...validation import PAGINATION, DEFAULT_PER_PAGE, validate_args
from ..auth.decorators import current_user, login_required
from . import bp
from .cache import invalidate_location_caches
from .favorites import favorite_counts
from .ratings import rating_summaries
from .routes import _get_location
from .serializers import serialize_location_summary


def _is_favorite(location_id: int, user_id: int) -> bool:
    return db.session.query(
        LocationFavorite.query.filter_by(location_id=location_id, user_id=user_id).exists()
    ).scalar()


def _favorite_body(location_id: int, is_favorite: bool) -> dict:
    return {"is_favorite": is_favorite, "favorites_count": favorite_counts([location_id])[location_id]}


@bp.get("/favorites")
@login_required
def list_favorites():
    """Moje omiljene lokacije. Parametri: `page` (od 1), `per_page` (1-100, podrazumevano 20).

    Odgovor: `{items: [...], page, per_page, total, pages}`; stavke imaju isti oblik kao u `GET /locations`.
    """
    args = validate_args(PAGINATION)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)

    query = (
        Location.query.join(LocationFavorite, LocationFavorite.location_id == Location.id)
        .filter(LocationFavorite.user_id == current_user().id)
        .options(joinedload(Location.author), selectinload(Location.species))
        # `id` kao drugi kljuc daje stabilan redosled i kad su dve lokacije dodate u istoj sekundi.
        .order_by(LocationFavorite.created_at.desc(), LocationFavorite.id.desc())
    )
    result = query.paginate(page=page, per_page=per_page, error_out=False)
    ids = [location.id for location in result.items]
    summaries, counts = rating_summaries(ids), favorite_counts(ids)
    return jsonify({
        "items": [serialize_location_summary(location, summaries[location.id], counts[location.id])
                  for location in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
        "pages": result.pages,
    })


@bp.get("/favorites/ids")
@login_required
def list_favorite_ids():
    rows = (
        db.session.query(LocationFavorite.location_id)
        .filter(LocationFavorite.user_id == current_user().id)
        .order_by(LocationFavorite.created_at.desc(), LocationFavorite.id.desc())
    )
    return jsonify({"ids": [location_id for (location_id,) in rows]})


@bp.get("/<int:location_id>/favorite")
@login_required
def get_favorite(location_id: int):
    _get_location(location_id)
    return jsonify(_favorite_body(location_id, _is_favorite(location_id, current_user().id)))


@bp.put("/<int:location_id>/favorite")
@login_required
def add_favorite(location_id: int):
    _get_location(location_id)
    user_id = current_user().id
    added = False
    if not _is_favorite(location_id, user_id):
        try:
            with db.session.begin_nested():  # savepoint: neuspeh ne ponistava ostatak transakcije
                db.session.add(LocationFavorite(location_id=location_id, user_id=user_id))
            added = True
        except IntegrityError:
            # Insert je pao zato sto je (1) isti korisnik istovremeno (dupli klik) vec dodao lokaciju ili (2) autor je
            # u medjuvremenu obrisao lokaciju. Obicno citanje ne razlikuje ta dva slucaja: na MySQL-u (REPEATABLE
            # READ) snimak transakcije jos vidi lokaciju. Zakljucano citanje uvek vidi poslednje stanje.
            still_there = (
                db.session.query(Location.id).filter(Location.id == location_id).with_for_update(read=True).first()
            )
            if still_there is None:
                raise NotFoundError("Lokacija ne postoji.")
    db.session.commit()
    if added:
        invalidate_location_caches()
    return jsonify(_favorite_body(location_id, True))


@bp.delete("/<int:location_id>/favorite")
@login_required
def remove_favorite(location_id: int):
    _get_location(location_id)
    # Brisanje naredbom (a ne `session.delete`): dva istovremena DELETE-a iste omiljene su oba 204, a ne 500.
    deleted = LocationFavorite.query.filter_by(location_id=location_id, user_id=current_user().id).delete(
        synchronize_session=False)
    db.session.commit()
    if deleted:
        invalidate_location_caches()
    return "", 204
