"""Pun profil korisnika (bez lozinke), za vlasnika naloga. Javni deo je `auth/serializers.py:public_user`."""
from ...models.user import User
from ..auth.serializers import public_user


def profile(user: User) -> dict:
    return {
        **public_user(user),
        "birth_date": user.birth_date.isoformat(),
        "gender": user.gender,
        "country": user.country,
        "street": user.street,
        "street_number": user.street_number,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
