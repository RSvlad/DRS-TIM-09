"""Komentari na lokacije (#23): naslov, tekst i slika ulova (opciono). Ostaviti ga moze svaki prijavljen korisnik
(ribolovac, autor i administrator), pa i autor lokacije.

    GET  /locations/<id>/comments   lista komentara, najnoviji prvo, sa paginacijom, javno
    POST /locations/<id>/comments   novi komentar, telo `{"title", "text"}`, samo prijavljen                -> 201
    PUT  /locations/<id>/comments/<comment_id>/image   slika ulova, multipart polje "file", samo autor komentara

Odgovor liste: `{items, page, per_page, total, pages}`, kao u listi lokacija.
Novi komentar salje imejl autoru lokacije (ko, koja lokacija, tekst) preko reda za imejlove; autor koji komentarise
sopstvenu lokaciju ne dobija imejl.
"""
from __future__ import annotations

from typing import Optional, Tuple

from flask import current_app, jsonify, request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from sqlalchemy.orm.exc import StaleDataError

from ...errors import ForbiddenError, NotFoundError
from ...extensions import db
from ...mail import send_email_async
from ...models.comment import TEXT_MAX, TITLE_MAX, LocationComment
from ...models.location import Location
from ...models.user import User
from ...validation import DEFAULT_PER_PAGE, PAGINATION, String, validate_args, validate_request
from ..auth.decorators import current_user, login_required
from ..uploads import service as uploads
from . import bp
from .routes import _get_location
from .serializers import serialize_comment

COMMENT_SCHEMA = {"title": String(max_length=TITLE_MAX), "text": String(max_length=TEXT_MAX)}
COMMENT_NOT_FOUND = "Komentar ne postoji."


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


def _author_notice(location: Location, commenter: User, data: dict) -> Optional[Tuple[str, str, str]]:
    """Imejl autoru lokacije o novom komentaru: (adresa, naslov, telo), ili None kada autor sam komentarise (#23).

    Sadrzaj se sastavlja PRE commit-a, dok su podaci lokacije jos ucitani (posle commit-a bi ih
    trebalo ponovo citati, a lokacija je u medjuvremenu mogla da bude obrisana).
    """
    if location.author_id == commenter.id:
        return None
    author = location.author
    body = (
        "Zdravo {},\n\n"
        'na vasoj lokaciji "{}" je ostavljen novi komentar.\n\n'
        "Od: {} {}\n"
        "Naslov: {}\n\n"
        "{}\n\n"
        "Lokacija: {}/locations/{}\n\n"
        "Platforma Ribolov"
    ).format(
        author.first_name, location.name, commenter.first_name, commenter.last_name, data["title"], data["text"],
        current_app.config["CLIENT_URL"].rstrip("/"), location.id,
    )
    return author.email, 'Novi komentar na lokaciji "{}"'.format(location.name), body


@bp.post("/<int:location_id>/comments")
@login_required
def create_comment(location_id: int):
    location = _get_location(location_id)
    data = validate_request(COMMENT_SCHEMA)
    commenter = current_user()
    notice = _author_notice(location, commenter, data)

    comment = LocationComment(location_id=location_id, user_id=commenter.id, **data)
    db.session.add(comment)
    try:
        db.session.commit()
    except IntegrityError:
        # Autor je u medjuvremenu obrisao lokaciju (spoljni kljuc): 404, a ne 500.
        db.session.rollback()
        _get_location(location_id)
        raise
    if notice:
        # Preko reda u Redis-u, pa ne blokira zahtev; neposlat imejl ne obara komentar koji je vec sacuvan.
        send_email_async(*notice)
    return jsonify({"comment": serialize_comment(comment)}), 201


@bp.put("/<int:location_id>/comments/<int:comment_id>/image")
@login_required
def set_comment_image(location_id: int, comment_id: int):
    """Slika ulova uz komentar: multipart polje "file". Samo korisnik koji je ostavio komentar; nova slika menja staru."""
    _get_location(location_id)
    comment = LocationComment.query.filter_by(id=comment_id, location_id=location_id).first()
    if comment is None:
        raise NotFoundError(COMMENT_NOT_FOUND)
    user = current_user()
    if comment.user_id != user.id:
        raise ForbiddenError("Samo autor komentara moze da mu doda sliku.")

    try:
        uploads.set_image(comment, request.files.get(uploads.FILE_FIELD), user)
        db.session.commit()
    except (StaleDataError, IntegrityError):
        # Lokacija (pa i komentar) je obrisana dok se slika slala.
        db.session.rollback()
        raise NotFoundError(COMMENT_NOT_FOUND)
    return jsonify({"comment": serialize_comment(comment)})
