"""Obavestenja pratiocima kada je zabelezen novi ulov (#30)."""
from ...models.location_follow import LocationFollow
from ... import realtime


def catch_notification(catch):
    """Pripremi primaoce i podatke dok je novi ulov jos u transakciji."""
    recipients = [
        user_id for (user_id,) in LocationFollow.query.with_entities(LocationFollow.user_id)
        .filter(LocationFollow.location_id == catch.location_id, LocationFollow.user_id != catch.user_id)
        .all()
    ]
    payload = {
        "catch_id": catch.id,
        "user": {"id": catch.user.id, "first_name": catch.user.first_name, "last_name": catch.user.last_name},
        "species": {"id": catch.species.id, "name": catch.species.name},
        "location": {"id": catch.location.id, "name": catch.location.name},
    }
    return recipients, payload


def send_catch_notification(recipients, payload):
    """Salje se tek kada je ulov trajno sacuvan."""
    for user_id in recipients:
        realtime.emit_to_user(user_id, "catch_created", payload)
