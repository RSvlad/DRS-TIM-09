"""Svi modeli se uvoze ovde da bi ih Flask-Migrate video. Novi model: dodati import ispod."""
from .user import Role, User

__all__ = ["Role", "User"]
