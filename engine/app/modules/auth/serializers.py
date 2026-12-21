"""Javni prikaz korisnika: ide uz prijavu i registraciju, a klijent ga cuva uz sesiju i prikazuje u zaglavlju.

Ovde je, a ne u modulu `users`, da `auth` ne bi zavisio od `users` (`users` vec koristi `auth` za dekoratore).
Pun profil za vlasnika naloga je `users/serializers.py:profile`.
"""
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
