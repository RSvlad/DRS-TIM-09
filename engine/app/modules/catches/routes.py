"""Dnevnik ulova: korisnik upravlja samo svojim zapisima."""
from flask import jsonify, request

from ...errors import ForbiddenError, NotFoundError, ValidationError
from ...extensions import db
from ...models.catch import Catch
from ...models.location import FishSpecies, Location
from ...models.user import Role
from ...validation import Date, Float, Integer, validate_request
from ..auth.decorators import current_user, login_required, role_required
from ..uploads import service as uploads
from . import bp
from .serializers import serialize_catch


class PositiveFloat(Float):
    def clean(self, value):
        number = super().clean(value)
        if number <= 0:
            raise ValueError("Vrednost mora biti veca od 0.")
        return number


CATCH_SCHEMA = {
    "species_id": Integer(min_value=1),
    "location_id": Integer(min_value=1),
    "weight_kg": PositiveFloat(),
    "length_cm": PositiveFloat(),
    "caught_at": Date(not_future=True),
}


def _get_own_catch(catch_id: int) -> Catch:
    catch = db.session.get(Catch, catch_id)
    if catch is None:
        raise NotFoundError("Ulov ne postoji.")
    if catch.user_id != current_user().id:
        raise ForbiddenError("Mozete da vidite i menjate samo svoje ulove.")
    return catch


def _apply(catch: Catch, data: dict) -> None:
    species = db.session.get(FishSpecies, data["species_id"])
    if species is None:
        raise ValidationError(details={"species_id": "Izabrana vrsta ribe ne postoji."})
    location = db.session.get(Location, data["location_id"])
    if location is None:
        raise ValidationError(details={"location_id": "Izabrana lokacija ne postoji."})
    catch.species = species
    catch.location = location
    catch.weight_kg = data["weight_kg"]
    catch.length_cm = data["length_cm"]
    catch.caught_at = data["caught_at"]


@bp.get("")
@login_required
def list_my_catches():
    """Lista ulova prijavljenog korisnika, najnoviji prvo."""
    catches = (Catch.query.filter_by(user_id=current_user().id)
               .order_by(Catch.caught_at.desc(), Catch.id.desc()).all())
    return jsonify({"items": [serialize_catch(catch) for catch in catches]})


@bp.post("")
@role_required(Role.RIBOLOVAC, Role.AUTOR)
def create_catch():
    data = validate_request(CATCH_SCHEMA)
    catch = Catch(user_id=current_user().id)
    _apply(catch, data)
    db.session.add(catch)
    db.session.commit()
    return jsonify({"catch": serialize_catch(catch)}), 201


@bp.get("/<int:catch_id>")
@login_required
def get_catch(catch_id: int):
    return jsonify({"catch": serialize_catch(_get_own_catch(catch_id))})


@bp.put("/<int:catch_id>")
@login_required
def update_catch(catch_id: int):
    catch = _get_own_catch(catch_id)
    _apply(catch, validate_request(CATCH_SCHEMA))
    db.session.commit()
    return jsonify({"catch": serialize_catch(catch)})


@bp.delete("/<int:catch_id>")
@login_required
def delete_catch(catch_id: int):
    catch = _get_own_catch(catch_id)
    image_id = catch.image_id
    db.session.delete(catch)
    db.session.flush()
    uploads.delete_image(image_id)
    db.session.commit()
    return "", 204


@bp.put("/<int:catch_id>/image")
@login_required
def set_catch_image(catch_id: int):
    catch = _get_own_catch(catch_id)
    uploads.set_image(catch, request.files.get(uploads.FILE_FIELD), current_user())
    db.session.commit()
    return jsonify({"catch": serialize_catch(catch)})


@bp.delete("/<int:catch_id>/image")
@login_required
def delete_catch_image(catch_id: int):
    catch = _get_own_catch(catch_id)
    old_id = catch.image_id
    catch.image_id = None
    db.session.flush()
    uploads.delete_image(old_id)
    db.session.commit()
    return jsonify({"catch": serialize_catch(catch)})
