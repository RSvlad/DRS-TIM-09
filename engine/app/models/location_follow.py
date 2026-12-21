"""Veza korisnika i lokacije koju prati."""
from ..extensions import db


class LocationFollow(db.Model):
    __tablename__ = "location_follows"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    location_id = db.Column(
        db.Integer, db.ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
