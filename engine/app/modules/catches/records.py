"""Rekordni (najtezi) ulov: deli ga profil autora (#25) i, kad se doda, stranica lokacije (#28)."""
from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import joinedload

from ...models.catch import Catch


def record_catch(location_id: Optional[int] = None, user_id: Optional[int] = None) -> Optional[Catch]:
    """Najtezi ulov, opciono samo na jednoj lokaciji i/ili samo jednog korisnika; None kad ulova nema.

    Pri jednakoj tezini pobedjuje raniji datum ulova, pa raniji zapis (manji id), da rezultat bude stabilan.
    `user_id` znaci ulov koji je taj korisnik LICNO zabelezio, bez obzira na ciju je lokaciju.
    """
    query = Catch.query.options(joinedload(Catch.species), joinedload(Catch.location), joinedload(Catch.user))
    if location_id is not None:
        query = query.filter(Catch.location_id == location_id)
    if user_id is not None:
        query = query.filter(Catch.user_id == user_id)
    return query.order_by(Catch.weight_kg.desc(), Catch.caught_at.asc(), Catch.id.asc()).first()
