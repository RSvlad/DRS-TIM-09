"""JSON oblik ulova."""
from __future__ import annotations

from typing import Any, Dict

from ...models.catch import Catch
from ..uploads.service import image_url


def serialize_catch(catch: Catch) -> Dict[str, Any]:
    return {
        "id": catch.id,
        "location_id": catch.location_id,
        "user": {"id": catch.user.id, "first_name": catch.user.first_name, "last_name": catch.user.last_name},
        "species": {"id": catch.species.id, "name": catch.species.name},
        "weight_kg": catch.weight_kg,
        "length_cm": catch.length_cm,
        "caught_at": catch.caught_at.isoformat(),
        "caught_on": catch.caught_at.isoformat(),
        "location": {"id": catch.location.id, "name": catch.location.name},
        "image_url": image_url(catch.image_id),
        "created_at": catch.created_at.isoformat(),
        "updated_at": catch.updated_at.isoformat(),
    }
