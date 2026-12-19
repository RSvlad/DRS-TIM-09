"""JSON oblik lokacije koji vraca API."""
from __future__ import annotations

from typing import Any, Dict, Optional

from ...models.comment import LocationComment
from ...models.location import FishSpecies, Location
from ..uploads.service import image_url
from .favorites import favorite_counts
from .ratings import RatingSummary, rating_summaries


def serialize_species(species: FishSpecies) -> Dict[str, Any]:
    return {"id": species.id, "name": species.name}


def serialize_comment(comment: LocationComment) -> Dict[str, Any]:
    user = comment.user
    return {
        "id": comment.id,
        "location_id": comment.location_id,
        "title": comment.title,
        "text": comment.text,
        "image_url": image_url(comment.image_id),
        # Za komentatora samo ime i prezime (bez imejla i adrese), kao za autora lokacije.
        "user": {"id": user.id, "first_name": user.first_name, "last_name": user.last_name},
        "created_at": comment.created_at.isoformat(),
    }


def serialize_location(location: Location, rating: Optional[RatingSummary] = None,
                       favorites_count: Optional[int] = None) -> Dict[str, Any]:
    """`rating` (prosek i broj ocena) i `favorites_count` lista dobija unapred za sve lokacije odjednom; inace se citaju
    za ovu lokaciju."""
    author = location.author
    if rating is None:
        rating = rating_summaries([location.id])[location.id]
    if favorites_count is None:
        favorites_count = favorite_counts([location.id])[location.id]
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
        "average_rating": rating["average_rating"],
        "rating_count": rating["rating_count"],
        "favorites_count": favorites_count,
        # Za autora samo ime i prezime (bez imejla i adrese).
        "author": {"id": author.id, "first_name": author.first_name, "last_name": author.last_name},
        "created_at": location.created_at.isoformat(),
        "updated_at": location.updated_at.isoformat(),
    }


# Polja koja su vazna samo na stranici lokacije; lista ih ne vraca (duzi tekstovi, nepotrebni za karticu).
_DETAIL_ONLY_FIELDS = ("equipment", "technique")


def serialize_location_summary(location: Location, rating: Optional[RatingSummary] = None,
                               favorites_count: Optional[int] = None) -> Dict[str, Any]:
    """Laksi oblik za listu: isti kao `serialize_location`, ali bez opreme i tehnike."""
    data = serialize_location(location, rating, favorites_count)
    for field in _DETAIL_ONLY_FIELDS:
        del data[field]
    return data
