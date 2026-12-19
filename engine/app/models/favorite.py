"""Omiljena lokacija (#22): korisnik moze da oznaci lokaciju kao omiljenu, najvise jednom."""
from ..extensions import db


class LocationFavorite(db.Model):
    __tablename__ = "location_favorites"
    __table_args__ = (
        # Jedna omiljena po korisniku i lokaciji; ovaj indeks pokriva i upite po `location_id` (broj omiljenih).
        db.UniqueConstraint("location_id", "user_id", name="uq_location_favorites_location_user"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Brisanjem lokacije ili naloga brisu se i omiljene (vidi pravilo u models/__init__.py).
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
