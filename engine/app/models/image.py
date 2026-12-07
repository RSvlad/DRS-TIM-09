from ..extensions import db


class Image(db.Model):
    """Otpremljena slika. Cuva se u bazi (BYTEA) da radi isto u Docker-u, na vise racunara i na hostingu bez trajnog diska.

    Entiteti koji koriste sliku (korisnik, lokacija, ulov, komentar) cuvaju `image_id` i salju klijentu
    `/uploads/<id>` (vidi `modules/uploads/service.py`).
    """

    __tablename__ = "images"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content_type = db.Column(db.String(50), nullable=False)
    data = db.deferred(db.Column(db.LargeBinary, nullable=False))  # ne ucitava se pri listanju metapodataka
    size = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    def __repr__(self) -> str:
        return "<Image {} owner={}>".format(self.id, self.owner_id)
