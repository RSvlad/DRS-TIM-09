"""Svi modeli se uvoze ovde da bi ih Flask-Migrate video. Novi model: dodati import ispod.

Spoljni kljuc na `users.id`: administrator moze da obrise nalog (`DELETE /admin/users/<id>`), a brisanje ide
direktno u bazi, pa baza mora da zna sta da radi sa redovima koji upucuju na obrisanog korisnika:

- red pripada korisniku (lokacija, ulov, komentar, ocena, omiljena, pracenje, zahtev za ulogu...):
  `db.ForeignKey("users.id", ondelete="CASCADE")`, brise se zajedno sa nalogom;
- red samo pamti ko je nesto uradio, a treba da ostane (npr. `RoleRequest.decided_by_id`):
  `db.ForeignKey("users.id", ondelete="SET NULL")` uz `nullable=True`.

Bez `ondelete` brisanje naloga koji ima takve redove pada na spoljnom kljucu (500). Isto pravilo vazi
i u migraciji (`sa.ForeignKeyConstraint(..., ondelete=...)`); proveriti da ga `flask db migrate` preneo.
"""
from .catch import Catch
from .comment import LocationComment
from .favorite import LocationFavorite
from .image import Image
from .location import FishSpecies, Location, location_fish
from .location_follow import LocationFollow
from .rating import LocationRating
from .role_request import RoleRequest, RoleRequestStatus
from .user import Role, User

__all__ = [
    "Catch", "FishSpecies", "Image", "Location", "LocationComment", "LocationFavorite", "LocationFollow",
    "LocationRating", "Role", "RoleRequest", "RoleRequestStatus", "User", "location_fish",
]
