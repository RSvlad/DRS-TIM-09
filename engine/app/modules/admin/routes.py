"""Administracija korisnika: lista svih naloga (paginacija, filter po ulozi, pretraga) i brisanje naloga.

Sve rute su samo za administratora (`role_required`, inace 403).

Brisanje naloga brise i sve sto pripada korisniku preko `ondelete="CASCADE"` u bazi (npr. `images.owner_id`,
`role_requests.user_id`). Pravilo za nove modele sa spoljnim kljucem na `users.id` je u `app/models/__init__.py`.
Token obrisanog korisnika prestaje da vazi odmah: `login_required` ga odbija sa 401 `account_not_found`, a njegove
WebSocket konekcije se zatvaraju.
"""
from __future__ import annotations

from flask import jsonify
from sqlalchemy import delete, func, or_
from sqlalchemy.exc import IntegrityError

from ... import realtime
from ...errors import ApiError, ConflictError, ForbiddenError, NotFoundError
from ...extensions import db
from ...models.user import Role, User
from ...models import Catch, Location
from ...validation import DEFAULT_PER_PAGE, PAGINATION, Choice, String, validate_args
from ..auth import login_attempts
from ..auth.decorators import current_user, role_required
from ..locations.cache import invalidate_location_caches
from . import bp
from .serializers import admin_user

MAX_QUERY_LENGTH = 100

LIST_ARGS = {
    **PAGINATION,
    "role": Choice([r.value for r in Role], required=False),
    "q": String(required=False, max_length=MAX_QUERY_LENGTH),
}

USER_NOT_FOUND = "Korisnik ne postoji."


def _other_users_catches_on_locations(user_id: int) -> int:
    return (
        db.session.query(Catch.id).join(Location, Catch.location_id == Location.id)
        .filter(Location.author_id == user_id, Catch.user_id != user_id).count()
    )


def _raise_catches_conflict(count: int) -> None:
    raise ConflictError(
        "Nalog ne moze da se obrise jer su na njegovim lokacijama zabelezeni tudji ulovi.",
        code="user_locations_have_catches", details={"catches": count},
    )


def _like_pattern(text: str) -> str:
    """Tekst pretrage kao LIKE obrazac: `%`, `_` i obrnuta kosa crta iz unosa se traze doslovno."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%{}%".format(escaped)


@bp.get("/users")
@role_required(Role.ADMINISTRATOR)
def list_users():
    """Svi korisnici, najnoviji prvi.

    Parametri (svi opcioni): `page` (od 1), `per_page` (1-100, podrazumevano 20), `role` (ribolovac, autor,
    administrator), `q` (deo imena, prezimena, punog imena ili imejla, bez obzira na velika i mala slova).
    Odgovor: `{users: [...], page, per_page, total, pages}`. Strana posle poslednje vraca praznu listu.
    """
    args = validate_args(LIST_ARGS)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)
    role = Role(args["role"]) if "role" in args else None
    search = args.get("q")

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

    # Zakljucaj nalog i njegove lokacije pre provere ulova i brisanja.
    user = db.session.get(User, user_id, with_for_update=True)
    if user is None:
        raise NotFoundError(USER_NOT_FOUND, code="user_not_found")
    if user.role == Role.ADMINISTRATOR:
        raise ForbiddenError("Nalog administratora ne moze da se obrise.", code="cannot_delete_admin")

    email = user.email
    Location.query.filter(Location.author_id == user_id).with_for_update().all()
    other_catches = _other_users_catches_on_locations(user_id)
    if other_catches:
        _raise_catches_conflict(other_catches)

    # Brisanje naredbom (a ne `session.delete`) da bi istovremeno brisanje istog naloga dalo 404, a ne gresku.
    try:
        # Sopstveni ulovi se brisu pre lokacija zbog RESTRICT spoljnog kljuca.
        db.session.execute(delete(Catch).where(Catch.user_id == user_id))
        deleted = db.session.execute(delete(User).where(User.id == user_id)).rowcount
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # Ako je u medjuvremenu dodat tudji ulov, vrati jasan odgovor.
        other_catches = _other_users_catches_on_locations(user_id)
        if other_catches:
            _raise_catches_conflict(other_catches)
        raise
    if not deleted:
        raise NotFoundError(USER_NOT_FOUND, code="user_not_found")
    invalidate_location_caches()  # nalog nosi lokacije i ocene (ON DELETE CASCADE), pa kes liste vise ne vazi

    realtime.disconnect_user(user_id)  # obrisan nalog ne prima vise WebSocket dogadjaje

    # Brojac neuspesnih prijava ne treba da blokira novi nalog sa istim imejlom. Nalog je vec obrisan,
    # pa nedostupan Redis ovde ne obara zahtev (kljuc ionako istice za najvise 15 minuta).
    try:
        login_attempts.reset(email)
    except ApiError:  # 503 iz login_attempts kada Redis nije dostupan
        pass
    return "", 204
