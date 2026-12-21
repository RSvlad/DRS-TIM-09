"""Javni profil autora (#25) i top lista autora (#24).

    GET /authors/<id>       osnovni podaci, broj lokacija, prosecna ocena i najveci ulov
    GET /authors/top        najbolji autori po prosecnoj oceni, iz Redis kesa (vidi docs/redis-kes.md)

Lista lokacija autora ne ide odavde: koristi se `GET /locations?author_id=<id>` (paginacija, prosek, omiljene).
Profil se racuna uzivo, bez kesa.
"""
from typing import List

from flask import current_app, jsonify
from sqlalchemy import func

from ...errors import NotFoundError
from ...extensions import db
from ...models.location import Location
from ...models.rating import LocationRating
from ...models.user import Role, User
from ...reports.stats import top_author_rows
from ...validation import QueryInteger, validate_args
from ..catches.records import record_catch
from ..catches.serializers import serialize_catch
from ..locations.cache import cached_list
from ..uploads.service import image_url
from . import bp

MAX_TOP_AUTHORS = 20  # toliko se kesira; `limit` samo sece kesiranu listu
DEFAULT_TOP_AUTHORS = 10

TOP_ARGS = {"limit": QueryInteger(required=False, min_value=1, max_value=MAX_TOP_AUTHORS)}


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


def public_top_authors() -> List[dict]:
    """Do MAX_TOP_AUTHORS najboljih autora iz baze. Samo javni podaci (bez imejla, za razliku od PDF izvestaja)."""
    return [
        {
            "id": user.id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "image_url": image_url(user.image_id),
            "average_rating": round(float(average), 1),
            "rating_count": rating_count,
            "location_count": location_count,
        }
        for user, average, rating_count, location_count in top_author_rows(MAX_TOP_AUTHORS)
    ]


@bp.get("/top")
def list_top_authors():
    """Javno. Parametar `limit` (1-20, podrazumevano 10). Samo autori sa bar jednom ocenom; redosled: prosek svih
    ocena njihovih lokacija, pa broj ocena. Odgovor: `{items: [...]}`; zaglavlje `X-Cache` je `HIT` ili `MISS`.
    """
    args = validate_args(TOP_ARGS)
    items, hit = cached_list("authors:top", current_app.config["TOP_AUTHORS_CACHE_TTL_SECONDS"], public_top_authors)
    response = jsonify({"items": items[:args.get("limit", DEFAULT_TOP_AUTHORS)]})
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return response


@bp.get("/<int:author_id>")
def get_author(author_id: int):
    """Javno. 404 i kad korisnik postoji, ali nije autor (ribolovac i administrator nemaju javni profil)."""
    author = db.session.get(User, author_id)
    if author is None or author.role != Role.AUTOR:
        raise NotFoundError("Autor ne postoji.")
    return jsonify({"author": serialize_author_profile(author)})


@bp.get("/<int:author_id>/catches/record")
def author_catch_record(author_id: int):
    """Najveci ulov koji je autor licno zabelezio."""
    author = db.session.get(User, author_id)
    if author is None or author.role != Role.AUTOR:
        raise NotFoundError("Autor ne postoji.")
    record = record_catch(user_id=author_id)
    return jsonify({"record": serialize_catch(record) if record is not None else None})
