"""Evidencija ulova (#27)."""
from ..extensions import db


class Catch(db.Model):
    __tablename__ = "catches"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False, index=True)
    species_id = db.Column(db.Integer, db.ForeignKey("fish_species.id"), nullable=False, index=True)
    weight_kg = db.Column(db.Float(53), nullable=False)
    length_cm = db.Column(db.Float(53), nullable=False)
    caught_at = db.Column(db.Date, nullable=False)
    image_id = db.Column(db.Integer, db.ForeignKey("images.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now(),
                           onupdate=db.func.now())

    user = db.relationship("User")
    location = db.relationship("Location")
    species = db.relationship("FishSpecies")

    def __repr__(self) -> str:
        return "<Catch {} {}kg>".format(self.id, self.weight_kg)
