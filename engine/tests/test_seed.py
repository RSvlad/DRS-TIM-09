"""Seed test lokacija (#19)."""
from app.models import Location, User
from app.seed import seed_locations, seed_users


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
