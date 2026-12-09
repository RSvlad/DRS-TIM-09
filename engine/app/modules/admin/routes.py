"""Administracija korisnika: lista svih naloga (paginacija, filter po ulozi, pretraga) i brisanje naloga.

Sve rute su samo za administratora (`role_required`, inace 403).

Brisanje naloga brise i sve sto pripada korisniku preko `ondelete="CASCADE"` u bazi (npr. `images.owner_id`).
Novi entitet koji pripada korisniku (lokacije, ulovi, komentari, ocene, zahtevi za ulogu...) treba da ima
spoljni kljuc na `users.id` sa `ondelete="CASCADE"`, inace ce brisanje naloga pasti na spoljnom kljucu.
Token obrisanog korisnika prestaje da vazi odmah: `login_required` ga odbija sa 401 `account_not_found`.
"""
from __future__ import annotations

from typing import Optional, Tuple

from flask import jsonify, request
from sqlalchemy import delete, func, or_

from ...errors import ApiError, ForbiddenError, NotFoundError, ValidationError
from ...extensions import db
from ...models.user import Role, User
from ..auth import login_attempts
from ..auth.decorators import current_user, role_required
from . import bp
from .serializers import admin_user

DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100
MAX_QUERY_LENGTH = 100

USER_NOT_FOUND = "Korisnik ne postoji."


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


def _role_arg() -> Optional[Role]:
    raw = request.args.get("role")
    if not raw:
        return None
    try:
        return Role(raw)
    except ValueError:
        raise ValueError("Dozvoljene vrednosti: {}.".format(", ".join(r.value for r in Role)))


def _search_arg() -> Optional[str]:
    raw = (request.args.get("q") or "").strip()
    if not raw:
        return None
    if len(raw) > MAX_QUERY_LENGTH:
        raise ValueError("Vrednost moze imati najvise {} karaktera.".format(MAX_QUERY_LENGTH))
    return raw


def _list_args() -> Tuple[int, int, Optional[Role], Optional[str]]:
    """Parametri liste iz query stringa; sve greske odjednom kao 422 sa porukom po parametru."""
    parsers = {
        "page": lambda: _int_arg("page", 1, 1),
        "per_page": lambda: _int_arg("per_page", DEFAULT_PER_PAGE, 1, MAX_PER_PAGE),
        "role": _role_arg,
        "q": _search_arg,
    }
    values, errors = {}, {}
    for name, parse in parsers.items():
        try:
            values[name] = parse()
        except ValueError as exc:
            errors[name] = str(exc)
    if errors:
        raise ValidationError(details=errors)
    return values["page"], values["per_page"], values["role"], values["q"]


def _like_pattern(text: str) -> str:
    """Tekst pretrage kao LIKE obrazac: `%`, `_` i `\` iz unosa se traze doslovno."""
    escaped = text.replace("\\", "\\\\").replace("%", "\%").replace("_", "\_")
    return "%{}%".format(escaped)


@bp.get("/users")
@role_required(Role.ADMINISTRATOR)
def list_users():
    """Svi korisnici, najnoviji prvi.

    Parametri (svi opcioni): `page` (od 1), `per_page` (1-100, podrazumevano 20), `role` (ribolovac, autor,
    administrator), `q` (deo imena, prezimena, punog imena ili imejla, bez obzira na velika i mala slova).
    Odgovor: `{users: [...], page, per_page, total, pages}`. Strana posle poslednje vraca praznu listu.
    """
    page, per_page, role, search = _list_args()

    query = User.query
    if role is not None:
        query = query.filter(User.role == role)
    if search is not None:
        pattern = _like_pattern(search)
        full_name = func.concat(User.first_name, " ", User.last_name)
        query = query.filter(or_(
            User.first_name.ilike(pattern, escape="\\"),
            User.last_name.ilike(pattern, escape="\\"),
            full_name.ilike(pattern, escape="\\"),
            User.email.ilike(pattern, escape="\\"),
        ))

    result = query.order_by(User.created_at.desc(), User.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "users": [admin_user(u) for u in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
        "pages": result.pages,
    })


@bp.delete("/users/<int:user_id>")
@role_required(Role.ADMINISTRATOR)
def delete_user(user_id: int):
    """Trajno brise nalog korisnika (ribolovca ili autora). Odgovor 204 bez tela.

    Administrator ne moze da obrise sopstveni nalog ni nalog drugog administratora (403), da sistem ne bi
    ostao bez administratora. Nepostojeci (ili vec obrisan) nalog: 404.
    """
    admin = current_user()
    if user_id == admin.id:
        raise ForbiddenError("Ne mozete obrisati sopstveni nalog.", code="cannot_delete_self")

    user = db.session.get(User, user_id)
    if user is None:
        raise NotFoundError(USER_NOT_FOUND, code="user_not_found")
    if user.role == Role.ADMINISTRATOR:
        raise ForbiddenError("Nalog administratora ne moze da se obrise.", code="cannot_delete_admin")

    email = user.email
    # Brisanje naredbom (a ne `session.delete`) da bi istovremeno brisanje istog naloga dalo 404, a ne gresku.
    deleted = db.session.execute(delete(User).where(User.id == user_id)).rowcount
    db.session.commit()
    if not deleted:
        raise NotFoundError(USER_NOT_FOUND, code="user_not_found")

    # Brojac neuspesnih prijava ne treba da blokira novi nalog sa istim imejlom. Nalog je vec obrisan,
    # pa nedostupan Redis ovde ne obara zahtev (kljuc ionako istice za najvise 15 minuta).
    try:
        login_attempts.reset(email)
    except ApiError:  # 503 iz login_attempts kada Redis nije dostupan
        pass
    return "", 204
