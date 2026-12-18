"""Ocena lokacije (#21): ceo broj 1-5, jedan korisnik daje najvise jednu ocenu po lokaciji."""
from ..extensions import db

MIN_RATING = 1
MAX_RATING = 5


class LocationRating(db.Model):
    __tablename__ = "location_ratings"
    __table_args__ = (
        # Jedna ocena po korisniku i lokaciji; ovaj indeks pokriva i upite po `location_id`.
        db.UniqueConstraint("location_id", "user_id", name="uq_location_ratings_location_user"),
        # Granice i u bazi, ne samo u validaciji.
        db.CheckConstraint("value BETWEEN {} AND {}".format(MIN_RATING, MAX_RATING), name="ck_location_ratings_value"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Brisanjem lokacije ili naloga brisu se i ocene (vidi pravilo u models/__init__.py).
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    value = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now(),
                           onupdate=db.func.now())
