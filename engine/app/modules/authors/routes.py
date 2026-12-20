"""Javni profil autora (#25): osnovni podaci, broj lokacija, prosecna ocena i najveci ulov.

Lista lokacija autora ne ide odavde: koristi se `GET /locations?author_id=<id>` (paginacija, prosek, omiljene).
Sve se racuna uzivo, bez kesa (kes je zadatak #24).
"""
from flask import jsonify
from sqlalchemy import func

from ...errors import NotFoundError
from ...extensions import db
from ...models.location import Location
from ...models.rating import LocationRating
from ...models.user import Role, User
from ..catches.records import record_catch
from ..catches.serializers import serialize_catch
from ..uploads.service import image_url
from . import bp


def serialize_author_profile(author: User) -> dict:
    """Samo javni podaci: nikad imejl, datum rodjenja, pol ni adresa."""
    location_count = db.session.query(func.count(Location.id)).filter(Location.author_id == author.id).scalar()
    # Prosek SVIH ocena svih lokacija autora (kao `reports.stats.top_authors`), na 1 decimalu kao ocene lokacija.
    average, rating_count = (
        db.session.query(func.avg(LocationRating.value), func.count(LocationRating.id))
        .join(Location, Location.id == LocationRating.location_id)
        .filter(Location.author_id == author.id)
        .one()
    )
    biggest = record_catch(user_id=author.id)
    return {
        "id": author.id,
        "first_name": author.first_name,
        "last_name": author.last_name,
        "image_url": image_url(author.image_id),
        "joined_at": author.created_at.isoformat(),
        "location_count": location_count,
        "average_rating": round(float(average), 1) if average is not None else None,
        "rating_count": rating_count,
        "biggest_catch": serialize_catch(biggest) if biggest is not None else None,
    }


@bp.get("/<int:author_id>")
def get_author(author_id: int):
    """Javno. 404 i kad korisnik postoji, ali nije autor (ribolovac i administrator nemaju javni profil)."""
    author = db.session.get(User, author_id)
    if author is None or author.role != Role.AUTOR:
        raise NotFoundError("Autor ne postoji.")
    return jsonify({"author": serialize_author_profile(author)})
