"""Prikaz korisnika u odgovorima. `public_user` ide uz prijavu i u zaglavlje klijenta, `profile` na stranicu profila."""
from ...models.user import User
from ..uploads.service import image_url


def public_user(user: User) -> dict:
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "role": user.role.value,
        "image_url": image_url(user.image_id),
    }


def profile(user: User) -> dict:
    """Svi podaci profila (bez lozinke), za vlasnika naloga."""
    return {
        **public_user(user),
        "birth_date": user.birth_date.isoformat(),
        "gender": user.gender,
        "country": user.country,
        "street": user.street,
        "street_number": user.street_number,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
