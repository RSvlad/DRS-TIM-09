"""Komentar na lokaciju (#23): naslov, tekst i slika ulova (opciono). Ostavlja ga svaki prijavljen korisnik."""
from ..extensions import db

TITLE_MAX = 150
TEXT_MAX = 2000


class LocationComment(db.Model):
    __tablename__ = "location_comments"
    __table_args__ = (
        # Lista komentara jedne lokacije, najnoviji prvo.
        db.Index("ix_location_comments_location_created", "location_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Brisanjem lokacije ili naloga brisu se i komentari (vidi pravilo u models/__init__.py).
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(TITLE_MAX), nullable=False)
    text = db.Column(db.Text, nullable=False)
    # Slika ulova preko upload servisa (modules/uploads/service.py).
    image_id = db.Column(db.Integer, db.ForeignKey("images.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    user = db.relationship("User")

    def __repr__(self) -> str:
        return "<LocationComment {} location={} user={}>".format(self.id, self.location_id, self.user_id)
