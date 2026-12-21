"""Korisnik u administratorskoj listi: javni podaci i datum registracije (bez adrese, datuma rodjenja i lozinke)."""
from ...models.user import User
from ..auth.serializers import public_user


def admin_user(user: User) -> dict:
    return {
        **public_user(user),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
