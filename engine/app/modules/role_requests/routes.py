"""Zahtev za ulogu autora (#14): ribolovac salje zahtev i prati njegov status.

Odobravanje i odbijanje (administrator, imejl o odluci) je #16, a prikaz novih zahteva administratoru
u realnom vremenu #17: obavestenje se salje posle `db.session.commit()` u `create_request`.
"""
from flask import jsonify
from sqlalchemy.exc import IntegrityError

from ...errors import ConflictError, ForbiddenError
from ...extensions import db
from ...models.role_request import RoleRequest, RoleRequestStatus
from ...models.user import Role
from ..auth.decorators import current_user, login_required
from . import bp
from .serializers import role_request

ALREADY_AUTHOR = "Vec imate ulogu autora."
ALREADY_PENDING = "Vec imate zahtev koji ceka odluku administratora."
ONLY_RIBOLOVAC = "Zahtev za ulogu autora moze da posalje samo ribolovac."


def latest_request(user_id: int):
    return (
        RoleRequest.query.filter_by(user_id=user_id)
        .order_by(RoleRequest.created_at.desc(), RoleRequest.id.desc())
        .first()
    )


@bp.get("/me")
@login_required
def get_my_request():
    """Poslednji zahtev prijavljenog korisnika: `{request: {...}}` ili `{request: null}` ako ga nikad nije poslao."""
    req = latest_request(current_user().id)
    return jsonify({"request": role_request(req) if req else None})


@bp.post("")
@login_required
def create_request():
    """Ribolovac salje zahtev za ulogu autora (201). Jedan zahtev na cekanju u isto vreme (inace 409)."""
    user = current_user()
    if user.role == Role.AUTOR:
        raise ConflictError(ALREADY_AUTHOR, code="already_author")
    if user.role != Role.RIBOLOVAC:
        raise ForbiddenError(ONLY_RIBOLOVAC)

    pending = RoleRequest.query.filter_by(user_id=user.id, status=RoleRequestStatus.PENDING).first()
    if pending:
        raise ConflictError(ALREADY_PENDING, code="request_pending")

    req = RoleRequest(user_id=user.id, status=RoleRequestStatus.PENDING)
    db.session.add(req)
    try:
        db.session.commit()
    except IntegrityError:
        # Dva istovremena slanja: jedan zahtev na cekanju garantuje parcijalni indeks u bazi.
        db.session.rollback()
        raise ConflictError(ALREADY_PENDING, code="request_pending")

    return jsonify({"request": role_request(req)}), 201
