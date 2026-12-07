from flask import jsonify
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from ...errors import ConflictError
from ...extensions import db
from ...models.user import Role, User
from ...validation import Choice, Date, Email, Password, String, validate_request
from . import bp

GENDERS = ("muski", "zenski", "drugo")

EMAIL_TAKEN = "Nalog sa ovom imejl adresom vec postoji."


@bp.post("/register")
def register():
    """Registracija: nov korisnik dobija ulogu `ribolovac`, lozinka se cuva hesovana."""
    data = validate_request({
        "first_name": String(max_length=100),
        "last_name": String(max_length=100),
        "email": Email(),
        "password": Password(),
        "birth_date": Date(not_future=True),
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

    return jsonify({"user": {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "role": user.role.value,
    }}), 201
