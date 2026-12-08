import enum

from ..extensions import db


class Role(str, enum.Enum):
    RIBOLOVAC = "ribolovac"
    AUTOR = "autor"
    ADMINISTRATOR = "administrator"


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    birth_date = db.Column(db.Date, nullable=False)
    gender = db.Column(db.String(20), nullable=False)
    country = db.Column(db.String(100), nullable=False)
    street = db.Column(db.String(150), nullable=False)
    street_number = db.Column(db.String(20), nullable=False)
    role = db.Column(
        db.Enum(
            Role,
            values_callable=lambda roles: [r.value for r in roles],
            native_enum=False,
            length=20,
            validate_strings=True,
        ),
        nullable=False,
        default=Role.RIBOLOVAC,
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    def __repr__(self) -> str:
        return "<User {} {}>".format(self.id, self.email)
