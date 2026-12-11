"""Nova polja validacije: Float, Boolean, IntegerList."""
import pytest

from app.errors import ValidationError
from app.validation import Boolean, Float, IntegerList, validate


def test_float_prihvata_ceo_i_decimalni_broj():
    data = validate({"lat": 45, "lon": 20.5}, {"lat": Float(), "lon": Float()})
    assert data == {"lat": 45.0, "lon": 20.5}


@pytest.mark.parametrize("value", ["45", True, [1]])
def test_float_odbija_sve_sto_nije_broj(value):
    with pytest.raises(ValidationError):
        validate({"lat": value}, {"lat": Float()})


def test_float_proverava_granice():
    with pytest.raises(ValidationError) as err:
        validate({"lat": 90.5}, {"lat": Float(min_value=-90, max_value=90)})
    assert "lat" in err.value.details


def test_boolean_prihvata_samo_true_false():
    assert validate({"x": False}, {"x": Boolean()}) == {"x": False}
    with pytest.raises(ValidationError):
        validate({"x": "true"}, {"x": Boolean()})


def test_integer_list_uklanja_duplikate():
    assert validate({"ids": [3, 1, 3]}, {"ids": IntegerList()}) == {"ids": [3, 1]}


@pytest.mark.parametrize("value", [[], [1, "2"], [True], "1,2"])
def test_integer_list_odbija_neispravnu_listu(value):
    with pytest.raises(ValidationError):
        validate({"ids": value}, {"ids": IntegerList(min_items=1)})


def test_integer_list_najvise_stavki():
    with pytest.raises(ValidationError):
        validate({"ids": [1, 2, 3]}, {"ids": IntegerList(max_items=2)})
