"""Ribolovne lokacije: kreiranje, prikaz, izmena, brisanje i slika (#19).

    GET    /locations/species       sifarnik vrsta riba (za formu), javno
    POST   /locations               nova lokacija, samo AUTOR                   -> 201
    GET    /locations/<id>          detalj lokacije, javno                      -> 200 / 404
    PUT    /locations/<id>          izmena (salju se sva polja), samo autor lokacije
    DELETE /locations/<id>          brisanje sa slikom, samo autor lokacije     -> 204
    PUT    /locations/<id>/image    slika lokacije, multipart polje "file", samo autor lokacije

Lista sa filterima i pretragom je zadatak #20.
"""
from __future__ import annotations

from flask import jsonify, request

from ...errors import ForbiddenError, NotFoundError, ValidationError
from ...extensions import db
from ...models.location import DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES, FishSpecies, Location
from ...models.user import Role
from ...validation import Boolean, Choice, Float, Integer, IntegerList, String, validate_request
from ..auth.decorators import current_user, login_required, role_required
from ..uploads import service as uploads
from . import bp
from .serializers import serialize_location, serialize_species

# Ista sema za kreiranje i izmenu.
LOCATION_SCHEMA = {
    "name": String(max_length=150),
    "latitude": Float(min_value=-90, max_value=90),
    "longitude": Float(min_value=-180, max_value=180),
    "water_type": Choice(WATER_TYPES),
    "season": Choice(SEASONS),
    "time_of_day": Choice(TIMES_OF_DAY),
    "trip_duration_hours": Integer(min_value=1, max_value=72),
    "difficulty": Choice(DIFFICULTIES),
    "recommended_anglers": Integer(min_value=1, max_value=20),
    "equipment": String(max_length=2000),
    "technique": String(max_length=2000),
    "species_ids": IntegerList(min_items=1, max_items=10),
    # Oznake su neobavezne; ako se ne posalju, vrednost je false.
    "is_night_fishing": Boolean(required=False),
    "is_free": Boolean(required=False),
    "kid_friendly": Boolean(required=False),
    "permit_required": Boolean(required=False),
}

TAGS = ("is_night_fishing", "is_free", "kid_friendly", "permit_required")


def _get_location(location_id: int) -> Location:
    location = db.session.get(Location, location_id)
    if location is None:
        raise NotFoundError("Lokacija ne postoji.")
    return location


def _get_own_location(location_id: int) -> Location:
    """Lokacija koju sme da menja samo njen autor (drugi korisnik dobija 403)."""
    location = _get_location(location_id)
    if location.author_id != current_user().id:
        raise ForbiddenError("Samo autor lokacije moze da je menja.")
    return location


def _load_species(ids: list) -> list:
    """Vrste iz sifarnika po id-jevima; nepostojeci id je greska validacije."""
    species = FishSpecies.query.filter(FishSpecies.id.in_(ids)).all()
    if len(species) != len(ids):
        raise ValidationError(details={"species_ids": "Izabrana vrsta ribe ne postoji."})
    return species


def _apply(location: Location, data: dict) -> None:
    """Upisuje ociscene podatke iz forme u lokaciju."""
    location.species = _load_species(data.pop("species_ids"))
    for tag in TAGS:
        setattr(location, tag, data.pop(tag, False))  # oznaka koja nije poslata je false
    for field, value in data.items():
        setattr(location, field, value)


@bp.get("/species")
def list_species():
    species = FishSpecies.query.order_by(FishSpecies.name).all()
    return jsonify({"items": [serialize_species(s) for s in species]})


@bp.post("")
@role_required(Role.AUTOR)
def create_location():
    data = validate_request(LOCATION_SCHEMA)
    location = Location(author_id=current_user().id)
    _apply(location, data)
    db.session.add(location)
    db.session.commit()
    return jsonify({"location": serialize_location(location)}), 201


@bp.get("/<int:location_id>")
def get_location(location_id: int):
    return jsonify({"location": serialize_location(_get_location(location_id))})


@bp.put("/<int:location_id>")
@login_required
def update_location(location_id: int):
    location = _get_own_location(location_id)
    data = validate_request(LOCATION_SCHEMA)
    _apply(location, data)
    db.session.commit()
    return jsonify({"location": serialize_location(location)})


@bp.delete("/<int:location_id>")
@login_required
def delete_location(location_id: int):
    location = _get_own_location(location_id)
    image_id = location.image_id
    db.session.delete(location)  # brisu se i veze sa vrstama riba (location_fish)
    db.session.flush()
    uploads.delete_image(image_id)  # slika se brise posle lokacije, da ne pukne spoljni kljuc
    db.session.commit()
    return "", 204


@bp.put("/<int:location_id>/image")
@login_required
def set_location_image(location_id: int):
    location = _get_own_location(location_id)
    uploads.set_image(location, request.files.get(uploads.FILE_FIELD), current_user())
    db.session.commit()
    return jsonify({"location": serialize_location(location)})
