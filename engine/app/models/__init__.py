"""Svi modeli se uvoze ovde da bi ih Flask-Migrate video. Novi model: dodati import ispod."""
from .image import Image
from .user import Role, User

__all__ = ["Image", "Role", "User"]
