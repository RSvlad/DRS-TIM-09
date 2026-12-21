"""Seed test lokacija (#19), ocena (#21), komentara (#23) i ulova (#27)."""
from app.extensions import db
from app.models import Catch, Location, LocationComment, LocationRating, Role, User
from app.seed import seed_catches, seed_comments, seed_locations, seed_ratings, seed_users


def test_seed_pravi_lokacije_za_test_autore():
    seed_users()
    created, skipped = seed_locations()
    assert (created, skipped) == (4, 0)
    assert Location.query.count() == 4
    # Svaka lokacija ima autora i bar jednu vrstu ribe.
    for location in Location.query.all():
        assert location.author.email.startswith("autor")
        assert len(location.species) >= 1


def test_seed_se_moze_ponoviti_bez_duplikata():
    seed_users()
    seed_locations()
    created, skipped = seed_locations()
    assert (created, skipped) == (0, 4)
    assert Location.query.count() == 4


def test_seed_bez_autora_ne_pravi_lokacije():
    assert User.query.count() == 0
    assert seed_locations() == (0, 4)


def test_seed_pravi_ocene_bez_ocenjivanja_svojih_lokacija():
    seed_users()
    seed_locations()
    assert seed_ratings() == (10, 0)
    for rating in LocationRating.query.all():
        assert db.session.get(Location, rating.location_id).author_id != rating.user_id


def test_seed_ocena_se_moze_ponoviti_i_ne_menja_postojece():
    seed_users()
    seed_locations()
    seed_ratings()
    rating = LocationRating.query.first()
    rating.value = 1
    assert seed_ratings() == (0, 10)
    assert rating.value == 1
    assert LocationRating.query.count() == 10


def test_seed_bez_lokacija_ne_pravi_ocene():
    seed_users()
    assert seed_ratings() == (0, 10)


def test_seed_pravi_komentare_i_ulove_bez_duplikata():
    seed_users()
    seed_locations()
    assert seed_comments() == (6, 0)
    assert seed_catches() == (8, 0)
    assert seed_comments() == (0, 6)
    assert seed_catches() == (0, 8)
    assert LocationComment.query.count() == 6
    assert Catch.query.count() == 8


def test_seed_ulovi_postuju_pravila_dnevnika():
    seed_users()
    seed_locations()
    seed_catches()
    for catch in Catch.query.all():
        assert catch.user.role != Role.ADMINISTRATOR
        assert catch.species in catch.location.species


def test_seed_bez_lokacija_ne_pravi_komentare_ni_ulove():
    seed_users()
    assert seed_comments() == (0, 6)
    assert seed_catches() == (0, 8)
