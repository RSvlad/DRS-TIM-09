"""Dekoratori za zasticene rute. Koriste ih svi moduli.

    from app.modules.auth.decorators import current_user, login_required, role_required
    from app.models.user import Role

    @bp.get("/moje")
    @login_required
    def moje():
        return jsonify({"id": current_user().id})

    @bp.delete("/lokacije/<int:id>")
    @role_required(Role.AUTOR, Role.ADMINISTRATOR)
    def obrisi(id): ...

Uloga i postojanje naloga citaju se iz baze pri svakom zahtevu, ne iz tokena, pa promena uloge
ili brisanje naloga vaze odmah. Redosled dekoratora: `@bp.route(...)` iznad `@login_required`/`@role_required`.
"""
from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import g
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from ...errors import ForbiddenError, UnauthorizedError
from ...extensions import db
from ...models.user import Role, User
from .tokens import NOT_LOGGED_IN


def current_user() -> User:
    """Prijavljeni korisnik; moze se zvati samo iz rute zasticene sa `@login_required` ili `@role_required`."""
    return g.current_user


def _load_current_user() -> User:
    verify_jwt_in_request()  # nedostajuci, neispravan ili istekao token: 401 u jedinstvenom formatu
    try:
        user_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        raise UnauthorizedError(NOT_LOGGED_IN)
    user = db.session.get(User, user_id)
    if user is None:
        raise UnauthorizedError("Nalog vise ne postoji.", code="account_not_found")
    return user


def login_required(fn: Callable) -> Callable:
    @wraps(fn)
    def wrapper(*args, **kwargs):
        g.current_user = _load_current_user()
        return fn(*args, **kwargs)

    return wrapper


def role_required(*roles: Role) -> Callable:
    """Dozvoljava pristup samo korisnicima sa jednom od navedenih uloga (inace 403)."""
    if not roles:
        raise ValueError("role_required zahteva najmanje jednu ulogu.")

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = _load_current_user()
            if user.role not in roles:
                raise ForbiddenError()
            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator
