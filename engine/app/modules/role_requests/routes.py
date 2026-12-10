"""Zahtev za ulogu autora.

Ribolovac salje zahtev i prati njegov status (#14). Administrator pregleda zahteve i odobrava ih ili odbija
uz obavezan razlog (#16); podnosilac o odluci dobija imejl preko mail worker-a (`app/mail`), posle commit-a.
Prikaz novih zahteva administratoru u realnom vremenu je #17: obavestenje se salje posle `db.session.commit()`
u `create_request`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from flask import jsonify, request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from ...errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ...extensions import db
from ...mail import send_email_async
from ...models.role_request import RoleRequest, RoleRequestStatus
from ...models.user import Role
from ...validation import String, validate_request
from ..auth.decorators import current_user, login_required, role_required
from . import bp
from .serializers import admin_role_request, role_request

ALREADY_AUTHOR = "Vec imate ulogu autora."
ALREADY_PENDING = "Vec imate zahtev koji ceka odluku administratora."
ONLY_RIBOLOVAC = "Zahtev za ulogu autora moze da posalje samo ribolovac."
REQUEST_NOT_FOUND = "Zahtev ne postoji."
ALREADY_DECIDED = "O ovom zahtevu je vec odluceno."

DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100
MAX_REASON_LENGTH = 1000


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


# --- Administrator (#16) ---------------------------------------------------------------------------------------


def _int_arg(name: str, default: int, min_value: int, max_value: Optional[int] = None) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError("Vrednost mora biti ceo broj.")
    if value < min_value:
        raise ValueError("Vrednost ne moze biti manja od {}.".format(min_value))
    if max_value is not None and value > max_value:
        raise ValueError("Vrednost ne moze biti veca od {}.".format(max_value))
    return value


def _status_arg() -> Optional[RoleRequestStatus]:
    raw = request.args.get("status")
    if not raw:
        return None
    try:
        return RoleRequestStatus(raw)
    except ValueError:
        raise ValueError("Dozvoljene vrednosti: {}.".format(", ".join(s.value for s in RoleRequestStatus)))


def _list_args() -> Tuple[int, int, Optional[RoleRequestStatus]]:
    """Parametri liste iz query stringa; sve greske odjednom kao 422 sa porukom po parametru."""
    parsers = {
        "page": lambda: _int_arg("page", 1, 1),
        "per_page": lambda: _int_arg("per_page", DEFAULT_PER_PAGE, 1, MAX_PER_PAGE),
        "status": _status_arg,
    }
    values, errors = {}, {}
    for name, parse in parsers.items():
        try:
            values[name] = parse()
        except ValueError as exc:
            errors[name] = str(exc)
    if errors:
        raise ValidationError(details=errors)
    return values["page"], values["per_page"], values["status"]


@bp.get("")
@role_required(Role.ADMINISTRATOR)
def list_requests():
    """Zahtevi svih korisnika, za administratora.

    Parametri (svi opcioni): `status` (pending, approved, rejected; bez njega svi), `page` (od 1),
    `per_page` (1-100, podrazumevano 20). Zahtevi na cekanju idu od najstarijeg (redom kojim su stigli),
    ostali od najnovijeg. Odgovor: `{requests: [...], page, per_page, total, pages}`.
    """
    page, per_page, status = _list_args()

    query = RoleRequest.query.options(joinedload(RoleRequest.user), joinedload(RoleRequest.decided_by))
    if status is not None:
        query = query.filter(RoleRequest.status == status)
    if status == RoleRequestStatus.PENDING:
        order = (RoleRequest.created_at.asc(), RoleRequest.id.asc())
    else:
        order = (RoleRequest.created_at.desc(), RoleRequest.id.desc())

    result = query.order_by(*order).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "requests": [admin_role_request(r) for r in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
        "pages": result.pages,
    })


def _pending_for_update(request_id: int) -> RoleRequest:
    """Zahtev na cekanju, zakljucan do kraja transakcije: dva administratora ne mogu istovremeno da odluce o istom."""
    req = RoleRequest.query.filter_by(id=request_id).with_for_update().populate_existing().first()
    if req is None:
        raise NotFoundError(REQUEST_NOT_FOUND, code="request_not_found")
    if req.status != RoleRequestStatus.PENDING:
        db.session.rollback()
        raise ConflictError(ALREADY_DECIDED, code="already_decided")
    return req


def _decide(req: RoleRequest, status: RoleRequestStatus, reason: Optional[str] = None) -> None:
    req.status = status
    req.rejection_reason = reason
    req.decided_at = datetime.now(timezone.utc)
    req.decided_by_id = current_user().id


def _decision_response(req: RoleRequest, email_queued: bool):
    # `email_queued` je False kada Redis nije dostupan: odluka je sacuvana, ali imejl nije poslat.
    return jsonify({"request": admin_role_request(req), "email_queued": email_queued})


@bp.post("/<int:request_id>/approve")
@role_required(Role.ADMINISTRATOR)
def approve_request(request_id: int):
    """Odobrava zahtev: korisnik dobija ulogu autora i imejl o odluci. Vec odlucen zahtev: 409 `already_decided`."""
    req = _pending_for_update(request_id)
    _decide(req, RoleRequestStatus.APPROVED)
    user = req.user
    if user.role == Role.RIBOLOVAC:
        user.role = Role.AUTOR  # uloga se cita iz baze pri svakom zahtevu, pa vazi odmah
    db.session.commit()

    queued = send_email_async(
        user.email,
        "Zahtev za ulogu autora je odobren",
        "Zdravo {},\n\n"
        "vas zahtev za ulogu autora je odobren. Od sada mozete da objavljujete ribolovne lokacije na platformi.\n\n"
        "Platforma Ribolov".format(user.first_name),
    )
    return _decision_response(req, queued)


@bp.post("/<int:request_id>/reject")
@role_required(Role.ADMINISTRATOR)
def reject_request(request_id: int):
    """Odbija zahtev uz obavezan razlog (`{"reason": "..."}`, do 1000 karaktera); korisnik dobija imejl sa razlogom.

    Bez razloga: 422. Vec odlucen zahtev: 409 `already_decided`. Korisnik posle odbijanja moze da posalje novi zahtev.
    """
    reason = validate_request({"reason": String(max_length=MAX_REASON_LENGTH)})["reason"]
    req = _pending_for_update(request_id)
    _decide(req, RoleRequestStatus.REJECTED, reason)
    db.session.commit()

    user = req.user
    queued = send_email_async(
        user.email,
        "Zahtev za ulogu autora je odbijen",
        "Zdravo {},\n\n"
        "vas zahtev za ulogu autora je odbijen.\n\n"
        "Razlog: {}\n\n"
        "Novi zahtev mozete da posaljete sa stranice svog profila.\n\n"
        "Platforma Ribolov".format(user.first_name, reason),
    )
    return _decision_response(req, queued)
