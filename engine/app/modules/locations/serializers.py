"""JSON oblik lokacije koji vraca API."""
from __future__ import annotations

from typing import Any, Dict

from ...models.location import FishSpecies, Location
from ..uploads.service import image_url


def serialize_species(species: FishSpecies) -> Dict[str, Any]:
    return {"id": species.id, "name": species.name}


def serialize_location(location: Location) -> Dict[str, Any]:
    author = location.author
    return {
        "id": location.id,
        "name": location.name,
        "latitude": location.latitude,
        "longitude": location.longitude,
        "water_type": location.water_type,
        "season": location.season,
        "time_of_day": location.time_of_day,
        "trip_duration_hours": location.trip_duration_hours,
        "difficulty": location.difficulty,
        "recommended_anglers": location.recommended_anglers,
        "equipment": location.equipment,
        "technique": location.technique,
        "species": [serialize_species(s) for s in location.species],
        # Oznake
        "is_night_fishing": location.is_night_fishing,
        "is_free": location.is_free,
        "kid_friendly": location.kid_friendly,
        "permit_required": location.permit_required,
        "image_url": image_url(location.image_id),
        # Za autora samo ime i prezime (bez imejla i adrese).
        "author": {"id": author.id, "first_name": author.first_name, "last_name": author.last_name},
        "created_at": location.created_at.isoformat(),
        "updated_at": location.updated_at.isoformat(),
    }


# Polja koja su vazna samo na stranici lokacije; lista ih ne vraca (duzi tekstovi, nepotrebni za karticu).
_DETAIL_ONLY_FIELDS = ("equipment", "technique")


def serialize_location_summary(location: Location) -> Dict[str, Any]:
    """Laksi oblik za listu: isti kao `serialize_location`, ali bez opreme i tehnike."""
    data = serialize_location(location)
    for field in _DETAIL_ONLY_FIELDS:
        del data[field]
    return data
