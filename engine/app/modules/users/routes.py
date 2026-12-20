"""Profil prijavljenog korisnika (ribolovac, autor i administrator): pregled, izmena podataka i slika profila."""
from flask import jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ...errors import ConflictError, ValidationError
from ...extensions import db
from ...models.user import EMAIL_TAKEN, GENDERS, MAX_AGE_YEARS, Role, User
from ...validation import Choice, Date, Email, Password, String, validate_request
from ..auth import login_attempts
from ..auth.decorators import current_user, login_required
from ..locations.cache import invalidate_location_caches
from ..uploads import service as uploads
from . import bp
from .serializers import profile

WRONG_PASSWORD = "Trenutna lozinka nije ispravna."

# Ista pravila kao pri registraciji. PUT zamenjuje ceo profil, pa su sva polja obavezna.
PROFILE_SCHEMA = {
    "first_name": String(max_length=100),
    "last_name": String(max_length=100),
    "email": Email(),
    "birth_date": Date(not_future=True, max_years_ago=MAX_AGE_YEARS),
    "gender": Choice(GENDERS),
    "country": String(max_length=100),
    "street": String(max_length=150),
    "street_number": String(max_length=20),
    # Promena lozinke je opciona: `new_password` uz `current_password`.
    "current_password": Password(required=False, strength=False, min_length=1),
    "new_password": Password(required=False),
}


def _check_current_password(user: User, password: str) -> None:
    """Provera trenutne lozinke sa istim brojacem neuspeha kao prijava (po imejlu naloga).

    Bez ovoga bi vazeci token omogucio neograniceno pogadjanje lozinke. Tri pogresne lozinke ovde ili
    pri prijavi blokiraju i prijavu i promenu lozinke na 15 minuta (429).
    """
    attempt = login_attempts.start_attempt(user.email)
    if attempt > login_attempts.MAX_FAILED_ATTEMPTS:
        raise login_attempts.blocked_error(user.email)
    if not check_password_hash(user.password_hash, password):
        if attempt >= login_attempts.MAX_FAILED_ATTEMPTS:
            raise login_attempts.blocked_error(user.email)
        raise ValidationError(details={"current_password": WRONG_PASSWORD})
    login_attempts.reset(user.email)


def _invalidate_author_caches(user: User) -> None:
    """Ime i slika autora su u kesiranim listama (popularne lokacije, top autori), pa njihova izmena ponistava kes."""
    if user.role == Role.AUTOR:
        invalidate_location_caches()


@bp.get("/me")
@login_required
def get_me():
    """Podaci profila prijavljenog korisnika: `{user: {...}}`."""
    return jsonify({"user": profile(current_user())})


@bp.put("/me")
@login_required
def update_me():
    """Izmena svih podataka profila. Promena imejla proverava da li je zauzet (409), promena lozinke trazi trenutnu."""
    user = current_user()
    data = validate_request(PROFILE_SCHEMA)

    new_password = data.pop("new_password", None)
    current_password = data.pop("current_password", None)
    if new_password is not None:
        if current_password is None:
            raise ValidationError(details={"current_password": "Unesite trenutnu lozinku."})
        _check_current_password(user, current_password)
        user.password_hash = generate_password_hash(new_password)

    if data["email"] != user.email:
        taken = User.query.filter(User.email == data["email"], User.id != user.id).first()
        if taken:
            raise ConflictError(EMAIL_TAKEN, code="email_taken", details={"email": EMAIL_TAKEN})

    old_name = (user.first_name, user.last_name)
    for name, value in data.items():
        setattr(user, name, value)
    try:
        db.session.commit()
    except IntegrityError:
        # Istovremena promena na isti imejl: unikatnost garantuje baza.
        db.session.rollback()
        raise ConflictError(EMAIL_TAKEN, code="email_taken", details={"email": EMAIL_TAKEN})
    if (user.first_name, user.last_name) != old_name:  # ostala polja nisu u kesiranim listama
        _invalidate_author_caches(user)

    return jsonify({"user": profile(user)})


@bp.put("/me/image")
@login_required
def set_my_image():
    """Dodaje ili menja sliku profila: multipart polje `file`. Stara slika se brise."""
    user = current_user()
    uploads.set_image(user, request.files.get(uploads.FILE_FIELD), user)
    db.session.commit()
    _invalidate_author_caches(user)
    return jsonify({"user": profile(user)})


@bp.delete("/me/image")
@login_required
def delete_my_image():
    """Uklanja sliku profila."""
    user = current_user()
    old_id = user.image_id
    user.image_id = None
    db.session.flush()
    uploads.delete_image(old_id)
    db.session.commit()
    if old_id is not None:
        _invalidate_author_caches(user)
    return jsonify({"user": profile(user)})
