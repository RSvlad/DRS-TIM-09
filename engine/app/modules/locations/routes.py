"""Ribolovne lokacije: lista, kreiranje, prikaz, izmena, brisanje i slika (#19, #20).

    GET    /locations/species       sifarnik vrsta riba (za formu), javno
    GET    /locations               lista sa paginacijom, pretragom i filterima, javno (vidi `list_locations`)
    POST   /locations               nova lokacija, samo AUTOR                   -> 201
    GET    /locations/<id>          detalj lokacije, javno                      -> 200 / 404
    PUT    /locations/<id>          izmena (salju se sva polja), samo autor lokacije
    DELETE /locations/<id>          brisanje sa slikom, samo autor lokacije     -> 204
    PUT    /locations/<id>/image    slika lokacije, multipart polje "file", samo autor lokacije

Ocene lokacija (#21) su u `rating_routes.py`: /locations/<id>/rating.
Komentari (#23) su u `comment_routes.py`: /locations/<id>/comments.
Najpopularnije lokacije (#24, kes) su u `popular_routes.py`: /locations/popular.
"""
from __future__ import annotations

from flask import jsonify, request
from sqlalchemy.orm import joinedload, selectinload

from ...errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ...extensions import db
from ...models.comment import LocationComment
from ...models.location import DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES, FishSpecies, Location
from ...models.catch import Catch
from ...models.user import Role
from ...validation import (
    DEFAULT_PER_PAGE, PAGINATION, Boolean, Choice, Float, Integer, IntegerList, QueryBoolean, QueryInteger,
    QueryIntegerList, String, validate_args, validate_request,
)
from ..auth.decorators import current_user, login_required, role_required
from ..uploads import service as uploads
from . import bp
from .cache import invalidate_location_caches
from .favorites import favorite_counts
from .ratings import rating_summaries
from .serializers import serialize_location, serialize_location_summary, serialize_species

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

# Parametri liste (svi opcioni). Paginacija je ista kao u ostalim listama.
LIST_ARGS = {
    **PAGINATION,
    "q": String(required=False, min_length=0, max_length=100),  # samo razmaci = prazna pretraga, ne greska
    "water_type": Choice(WATER_TYPES, required=False),
    "difficulty": Choice(DIFFICULTIES, required=False),
    "species_id": QueryIntegerList(required=False, max_items=10),
    "author_id": QueryInteger(required=False, min_value=1),
    **{tag: QueryBoolean(required=False) for tag in TAGS},
}


def _name_pattern(text: str) -> str:
    """LIKE obrazac za "naziv sadrzi tekst"; `%`, `_` i `\\` iz teksta se traze doslovno."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%{}%".format(escaped)


def _get_location(location_id: int) -> Location:
    location = db.session.get(Location, location_id)
    if location is None:
        raise NotFoundError("Lokacija ne postoji.")
    return location


def _get_own_location(location_id: int, *, for_update: bool = False) -> Location:
    """Lokacija koju sme da menja samo njen autor (drugi korisnik dobija 403)."""
    query = Location.query.filter_by(id=location_id)
    if for_update:
        query = query.with_for_update()
    location = query.first()
    if location is None:
        raise NotFoundError("Lokacija ne postoji.")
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


@bp.get("")
def list_locations():
    """Lista lokacija, najnovije prvo. Svi parametri su opcioni i kombinuju se sa I:

    - `page` (od 1), `per_page` (1-100, podrazumevano 20)
    - `q`: naziv sadrzi tekst (bez obzira na velika/mala slova); prazan `q` ili `q` sa samim razmacima ne filtrira
    - `water_type`, `difficulty`: tacno jedna vrednost
    - `species_id`: lista id-jeva odvojenih zarezom (`1,4`) ili ponovljen parametar (`species_id=1&species_id=4`);
      lokacija mora imati BILO KOJU od vrsta
    - `author_id`: samo lokacije tog autora
    - `is_night_fishing`, `is_free`, `kid_friendly`, `permit_required`: `true` = samo lokacije sa tom oznakom,
      `false` = samo bez nje; ako parametar nije poslat, oznaka se ne filtrira

    Odgovor: `{items: [...], page, per_page, total, pages}`; strana posle poslednje vraca praznu listu.
    Stavke nemaju `equipment` i `technique` (to je samo u detalju).
    """
    args = validate_args(LIST_ARGS)
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)

    query = Location.query.options(joinedload(Location.author), selectinload(Location.species))
    if args.get("q"):  # prazan q (i q sa samim razmacima) se ne filtrira
        query = query.filter(Location.name.ilike(_name_pattern(args["q"]), escape="\\"))
    for field in ("water_type", "difficulty", "author_id"):
        if field in args:
            query = query.filter(getattr(Location, field) == args[field])
    if "species_id" in args:
        query = query.filter(Location.species.any(FishSpecies.id.in_(args["species_id"])))
    for tag in TAGS:
        if tag in args:
            query = query.filter(getattr(Location, tag) == args[tag])

    # `id` kao drugi kljuc daje stabilan redosled i kad lokacije imaju isto vreme kreiranja.
    result = query.order_by(Location.created_at.desc(), Location.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    # Prosek, broj ocena i broj omiljenih za celu stranicu po jednim upitom, ne po lokaciji.
    ids = [location.id for location in result.items]
    summaries, counts = rating_summaries(ids), favorite_counts(ids)
    return jsonify({
        "items": [serialize_location_summary(location, summaries[location.id], counts[location.id])
                  for location in result.items],
        "page": page,
        "per_page": per_page,
        "total": result.total,
        "pages": result.pages,
    })


@bp.post("")
@role_required(Role.AUTOR)
def create_location():
    data = validate_request(LOCATION_SCHEMA)
    location = Location(author_id=current_user().id)
    _apply(location, data)
    db.session.add(location)
    db.session.commit()
    invalidate_location_caches()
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
    invalidate_location_caches()
    return jsonify({"location": serialize_location(location)})


@bp.delete("/<int:location_id>")
@login_required
def delete_location(location_id: int):
    # Zakljucavanje reda sprecava da se novi ulov veze za lokaciju izmedju provere i brisanja.
    location = _get_own_location(location_id, for_update=True)
    catch_count = Catch.query.filter_by(location_id=location.id).count()
    if catch_count:
        raise ConflictError(
            "Lokacija ne moze da se obrise dok su za nju zabelezeni ulovi.",
            code="location_has_catches",
            details={"catches": catch_count},
        )
    image_id = location.image_id
    # Slike ulova uz komentare pripadaju komentatorima, ne autoru, pa se ne brisu kaskadno: kad komentari nestanu
    # sa lokacijom, njihove slike bi ostale u tabeli `images` bez ikoga ko ih koristi.
    comment_image_ids = [
        row.image_id for row in
        db.session.query(LocationComment.image_id)
        .filter(LocationComment.location_id == location_id, LocationComment.image_id.isnot(None))
    ]
    db.session.delete(location)  # brisu se i veze sa vrstama riba (location_fish) i komentari (ON DELETE CASCADE)
    db.session.flush()
    uploads.delete_image(image_id)  # slika se brise posle lokacije, da ne pukne spoljni kljuc
    for comment_image_id in comment_image_ids:
        uploads.delete_image(comment_image_id)
    db.session.commit()
    invalidate_location_caches()
    return "", 204


@bp.put("/<int:location_id>/image")
@login_required
def set_location_image(location_id: int):
    location = _get_own_location(location_id)
    uploads.set_image(location, request.files.get(uploads.FILE_FIELD), current_user())
    db.session.commit()
    invalidate_location_caches()
    return jsonify({"location": serialize_location(location)})
