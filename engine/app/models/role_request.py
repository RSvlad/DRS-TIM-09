import enum

from ..extensions import db


class RoleRequestStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RoleRequest(db.Model):
    """Zahtev ribolovca za ulogu autora. Odluku (odobravanje/odbijanje) donosi administrator
    (`modules/role_requests/routes.py`, #16).

    Korisnik moze imati najvise jedan zahtev na cekanju (`pending`); to garantuje i parcijalni
    unikatni indeks u bazi, ne samo provera u ruti. Odbijen korisnik moze da posalje novi zahtev,
    a stari ostaju kao istorija.
    """

    __tablename__ = "role_requests"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(
        db.Enum(
            RoleRequestStatus,
            values_callable=lambda statuses: [s.value for s in statuses],
            native_enum=False,
            length=20,
            validate_strings=True,
            name="role_request_status",
        ),
        nullable=False,
        default=RoleRequestStatus.PENDING,
    )
    # Obavezan pri odbijanju (#16), inace prazan.
    rejection_reason = db.Column(db.Text, nullable=True)
    # Administrator koji je doneo odluku; ostaje NULL ako je njegov nalog kasnije obrisan.
    decided_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Brisanje naloga (#15): zahteve korisnika brise baza (`ON DELETE CASCADE` na `user_id`), a `decided_by_id`
    # postaje NULL. Zato `User` namerno nema obrnutu relaciju ka zahtevima; ako se doda, mora imati
    # `passive_deletes=True`, inace bi ORM pri brisanju korisnika postavio `user_id = NULL` (NOT NULL greska).
    user = db.relationship("User", foreign_keys=[user_id])
    decided_by = db.relationship("User", foreign_keys=[decided_by_id])

    __table_args__ = (
        db.Index(
            "uq_role_requests_user_pending",
            "user_id",
            unique=True,
            postgresql_where=db.text("status = 'pending'"),
            sqlite_where=db.text("status = 'pending'"),  # samo za lokalne testove; projekat koristi PostgreSQL
        ),
    )

    def __repr__(self) -> str:
        return "<RoleRequest {} user={} {}>".format(self.id, self.user_id, self.status.value)
