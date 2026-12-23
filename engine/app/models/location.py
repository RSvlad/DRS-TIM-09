"""Ribolovna lokacija (#19) i sifarnik vrsta riba.

Ciljna riba: lokacija ima jednu ili vise vrsta iz sifarnika `fish_species`, preko vezne tabele `location_fish`.
Isti sifarnik koriste i ulovi (#27), pa je vrsta ista u lokaciji, ulovu i PDF izvestaju.
Oznake (nocni ribolov, besplatno, pogodno za decu, potrebna dozvola) su obicne boolean kolone.
"""
from ..extensions import db

# Dozvoljene vrednosti (cuvaju se kao tekst, proveru radi validacija u ruti).
WATER_TYPES = ("reka", "jezero", "kanal", "akumulacija", "bara", "sljuncara", "more")
SEASONS = ("prolece", "leto", "jesen", "zima", "cela_godina")
TIMES_OF_DAY = ("jutro", "dan", "vece", "noc", "ceo_dan")
DIFFICULTIES = ("pocetnik", "srednji", "napredni")

# Pocetni sadrzaj sifarnika (isti spisak upisuje migracija lokacija).
FISH_SPECIES = (
    "saran", "som", "smudj", "stuka", "pastrmka", "klen", "deverika",
    "babuska", "bucov", "grgec", "keciga", "linjak", "mrena", "amur",
)

# Vezna tabela lokacija <-> vrsta ribe. Brisanje lokacije brise i njene veze.
location_fish = db.Table(
    "location_fish",
    db.Column("location_id", db.Integer, db.ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True),
    db.Column("species_id", db.Integer, db.ForeignKey("fish_species.id"), primary_key=True),
)


class FishSpecies(db.Model):
    __tablename__ = "fish_species"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)

    def __repr__(self) -> str:
        return "<FishSpecies {} {}>".format(self.id, self.name)


class Location(db.Model):
    __tablename__ = "locations"

    id = db.Column(db.Integer, primary_key=True)
    # Autor lokacije; brisanje naloga brise i njegove lokacije (vidi models/__init__.py).
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    # Float(53) = dvostruka preciznost i na PostgreSQL-u (double precision) i na MySQL-u (DOUBLE; goli Float je tamo 4 bajta).
    latitude = db.Column(db.Float(53), nullable=False)   # -90..90
    longitude = db.Column(db.Float(53), nullable=False)  # -180..180
    water_type = db.Column(db.String(20), nullable=False)
    season = db.Column(db.String(20), nullable=False)
    time_of_day = db.Column(db.String(20), nullable=False)
    trip_duration_hours = db.Column(db.Integer, nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)
    recommended_anglers = db.Column(db.Integer, nullable=False)
    equipment = db.Column(db.Text, nullable=False)  # oprema i mamci
    technique = db.Column(db.Text, nullable=False)  # koraci / tehnika

    # Oznake
    is_night_fishing = db.Column(db.Boolean, nullable=False, default=False)
    is_free = db.Column(db.Boolean, nullable=False, default=False)
    kid_friendly = db.Column(db.Boolean, nullable=False, default=False)
    permit_required = db.Column(db.Boolean, nullable=False, default=False)

    # Slika preko upload servisa (modules/uploads/service.py).
    image_id = db.Column(db.Integer, db.ForeignKey("images.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now(),
                           onupdate=db.func.now())

    author = db.relationship("User")
    species = db.relationship("FishSpecies", secondary=location_fish, order_by="FishSpecies.name")

    def __repr__(self) -> str:
        return "<Location {} {}>".format(self.id, self.name)
