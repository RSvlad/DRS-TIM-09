from flask import jsonify
from flask_jwt_extended import get_jwt
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ...errors import ApiError, ConflictError, UnauthorizedError
from ...extensions import db
from ...models.user import Role, User
from ...validation import Choice, Date, Email, Password, String, validate_request
from . import bp, login_attempts, token_blocklist
from .decorators import login_required
from .tokens import issue_token

GENDERS = ("muski", "zenski", "drugo")
MAX_AGE_YEARS = 120

EMAIL_TAKEN = "Nalog sa ovom imejl adresom vec postoji."
INVALID_CREDENTIALS = "Imejl adresa ili lozinka nisu ispravni."

# Hes nepostojece lozinke: provera se radi i kad nalog ne postoji, da vreme odgovora ne otkriva postojanje naloga.
_DUMMY_HASH = generate_password_hash("nepostojeca-lozinka")


def _public_user(user: User) -> dict:
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "role": user.role.value,
    }


@bp.post("/register")
def register():
    """Registracija: nov korisnik dobija ulogu `ribolovac`, lozinka se cuva hesovana."""
    data = validate_request({
        "first_name": String(max_length=100),
        "last_name": String(max_length=100),
        "email": Email(),
        "password": Password(),
        "birth_date": Date(not_future=True, max_years_ago=MAX_AGE_YEARS),
        "gender": Choice(GENDERS),
        "country": String(max_length=100),
        "street": String(max_length=150),
        "street_number": String(max_length=20),
    })

    if User.query.filter_by(email=data["email"]).first():
        raise ConflictError(EMAIL_TAKEN, code="email_taken", details={"email": EMAIL_TAKEN})

    user = User(
        first_name=data["first_name"],
        last_name=data["last_name"],
        email=data["email"],
        password_hash=generate_password_hash(data["password"]),
        birth_date=data["birth_date"],
        gender=data["gender"],
        country=data["country"],
        street=data["street"],
        street_number=data["street_number"],
        role=Role.RIBOLOVAC,
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        # Istovremena registracija sa istim imejlom: unikatnost garantuje baza.
        db.session.rollback()
        raise ConflictError(EMAIL_TAKEN, code="email_taken", details={"email": EMAIL_TAKEN})

    return jsonify({"user": _public_user(user)}), 201


def _blocked_error(minutes: int) -> ApiError:
    return ApiError(
        "Previse neuspesnih pokusaja prijave. Prijava je blokirana jos {} min.".format(minutes),
        code="login_blocked",
        status_code=429,
    )


@bp.post("/login")
def login():
    """Prijava: vraca `{token, user}`. Tri uzastopna neuspeha (po imejlu) blokiraju prijavu na 15 minuta."""
    data = validate_request({
        "email": Email(),
        "password": Password(strength=False, min_length=1),
    })
    email = data["email"]

    # Pokusaj se rezervise pre provere lozinke (atomarno), da istovremeni zahtevi ne zaobidju blokadu.
    attempt = login_attempts.start_attempt(email)
    if attempt > login_attempts.MAX_FAILED_ATTEMPTS:
        raise _blocked_error(login_attempts.blocked_minutes(email))

    user = User.query.filter_by(email=email).first()
    password_ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, data["password"])
    if user is None or not password_ok:
        if attempt >= login_attempts.MAX_FAILED_ATTEMPTS:
            raise _blocked_error(login_attempts.blocked_minutes(email))
        raise UnauthorizedError(INVALID_CREDENTIALS, code="invalid_credentials")

    login_attempts.reset(email)
    return jsonify({"token": issue_token(user), "user": _public_user(user)})


@bp.post("/logout")
@login_required
def logout():
    """Odjava: token ide na crnu listu do svog isteka, pa vise ne vazi ni na jednom zahtevu. Odgovor 204."""
    claims = get_jwt()
    token_blocklist.revoke(claims["jti"], claims["exp"])
    return "", 204
