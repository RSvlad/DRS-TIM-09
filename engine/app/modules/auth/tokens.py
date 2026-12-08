"""JWT: izdavanje tokena i greske u jedinstvenom formatu (vidi `app/errors.py`).

`jti` (jedinstveni id tokena) dodaje biblioteka u svaki token; na njega se oslanja crna lista iz zadatka #5.
"""
from flask_jwt_extended import create_access_token

from ...errors import error_response
from ...extensions import jwt
from ...models.user import User
from . import token_blocklist

NOT_LOGGED_IN = "Morate biti prijavljeni."
SESSION_EXPIRED = "Sesija je istekla. Prijavite se ponovo."


def issue_token(user: User) -> str:
    # Uloga se ne stavlja u token: cita se iz baze pri svakom zahtevu (vidi decorators.py).
    return create_access_token(identity=str(user.id))


@jwt.unauthorized_loader
def _missing_token(reason: str):
    return error_response(401, "unauthorized", NOT_LOGGED_IN)


@jwt.invalid_token_loader
def _invalid_token(reason: str):
    return error_response(401, "invalid_token", SESSION_EXPIRED)


@jwt.expired_token_loader
def _expired_token(jwt_header, jwt_payload):
    return error_response(401, "token_expired", SESSION_EXPIRED)


@jwt.token_in_blocklist_loader
def _is_revoked(jwt_header, jwt_payload) -> bool:
    return token_blocklist.is_revoked(jwt_payload["jti"])


@jwt.revoked_token_loader
def _revoked_token(jwt_header, jwt_payload):
    return error_response(401, "token_revoked", SESSION_EXPIRED)
