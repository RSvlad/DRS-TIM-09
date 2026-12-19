"""Komentari na lokacije (#23): naslov, tekst i slika ulova (opciono). Ostaviti ga moze svaki prijavljen korisnik
(ribolovac, autor i administrator), pa i autor lokacije.

    GET  /locations/<id>/comments   lista komentara, najnoviji prvo, sa paginacijom, javno
    POST /locations/<id>/comments   novi komentar, telo `{"title", "text"}`, samo prijavljen                -> 201

Odgovor liste: `{items, page, per_page, total, pages}`, kao u listi lokacija.
"""
from __future__ import annotations

from flask import jsonify
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from ...extensions import db
from ...models.comment import TEXT_MAX, TITLE_MAX, LocationComment
from ...validation import DEFAULT_PER_PAGE, PAGINATION, String, validate_args, validate_request
from ..auth.decorators import current_user, login_required
from . import bp
from .routes import _get_location
from .serializers import serialize_comment

COMMENT_SCHEMA = {"title": String(max_length=TITLE_MAX), "text": String(max_length=TEXT_MAX)}


@bp.get("/<int:location_id>/comments")
def list_comments(location_id: int):
    _get_location(location_id)
    args = validate_args(PAGINATION)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)

    # `id` kao drugi kljuc daje stabilan redosled i kad komentari imaju isto vreme kreiranja.
    result = (
        LocationComment.query.options(joinedload(LocationComment.user))
        .filter_by(location_id=location_id)
        .order_by(LocationComment.created_at.desc(), LocationComment.id.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return jsonify({
        "items": [serialize_comment(comment) for comment in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
        "pages": result.pages,
    })


@bp.post("/<int:location_id>/comments")
@login_required
def create_comment(location_id: int):
    _get_location(location_id)
    data = validate_request(COMMENT_SCHEMA)

    comment = LocationComment(location_id=location_id, user_id=current_user().id, **data)
    db.session.add(comment)
    try:
        db.session.commit()
    except IntegrityError:
        # Autor je u medjuvremenu obrisao lokaciju (spoljni kljuc): 404, a ne 500.
        db.session.rollback()
        _get_location(location_id)
        raise
    return jsonify({"comment": serialize_comment(comment)}), 201
