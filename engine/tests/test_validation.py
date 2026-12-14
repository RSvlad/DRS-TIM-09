"""Nova polja validacije: Float, Boolean, IntegerList, QueryBoolean, QueryIntegerList."""
import pytest

from app.errors import ValidationError
from app.validation import (
    MAX_PAGE, PAGINATION, Boolean, Float, IntegerList, QueryBoolean, QueryInteger, QueryIntegerList, String, validate,
)


def test_float_prihvata_ceo_i_decimalni_broj():
    data = validate({"lat": 45, "lon": 20.5}, {"lat": Float(), "lon": Float()})
    assert data == {"lat": 45.0, "lon": 20.5}


@pytest.mark.parametrize("value", ["45", True, [1]])
def test_float_odbija_sve_sto_nije_broj(value):
    with pytest.raises(ValidationError):
        validate({"lat": value}, {"lat": Float()})


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_float_odbija_nan_i_beskonacnost(value):
    # JSON (Flask get_json) prihvata NaN i Infinity; sa granicama bi NaN prosao, jer su poredjenja sa NaN uvek False.
    with pytest.raises(ValidationError):
        validate({"lat": value}, {"lat": Float(min_value=-90, max_value=90)})
    with pytest.raises(ValidationError):
        validate({"lat": value}, {"lat": Float()})


def test_float_odbija_ogroman_ceo_broj_umesto_overflow_greske():
    # Ceo JSON broj od ~400 cifara je Python int; float() nad njim baca OverflowError (bila bi 500 umesto 422).
    with pytest.raises(ValidationError) as err:
        validate({"lat": 10 ** 400}, {"lat": Float(min_value=-90, max_value=90)})
    assert "lat" in err.value.details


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


@pytest.mark.parametrize("text, expected", [("true", True), ("false", False), ("TRUE", True), (" False ", False)])
def test_query_boolean_prihvata_true_i_false(text, expected):
    assert validate({"x": text}, {"x": QueryBoolean()}) == {"x": expected}


@pytest.mark.parametrize("text", ["1", "0", "da", "yes", "truee"])
def test_query_boolean_odbija_ostalo(text):
    with pytest.raises(ValidationError):
        validate({"x": text}, {"x": QueryBoolean()})


def test_query_integer_list_cita_brojeve_odvojene_zarezom_bez_duplikata():
    assert validate({"x": "3, 1,3,2"}, {"x": QueryIntegerList()}) == {"x": [3, 1, 2]}
    assert validate({"x": "7"}, {"x": QueryIntegerList()}) == {"x": [7]}


@pytest.mark.parametrize("text", ["a", "1,,2", "1,", ",1", "1.5", "0", "-3", "1_0", "+3", "\u0663", "1 2"])
def test_query_integer_list_odbija_nevalidne_vrednosti(text):
    with pytest.raises(ValidationError):
        validate({"x": text}, {"x": QueryIntegerList()})


@pytest.mark.parametrize("text", ["1_0", "+3", "\u0663", "1.5", "abc"])
def test_query_integer_prihvata_samo_ascii_cifre(text):
    # int() inace prihvata `1_0` (10), `+3` i cifre drugih pisama (arapska tri), a to nisu "celi brojevi" iz docstring-a.
    with pytest.raises(ValidationError):
        validate({"x": text}, {"x": QueryInteger()})


def test_query_integer_prihvata_obican_ceo_broj_i_razmake():
    assert validate({"x": " 12 "}, {"x": QueryInteger()}) == {"x": 12}


def test_query_integer_ogranicava_gornju_granicu():
    with pytest.raises(ValidationError):
        validate({"x": "101"}, {"x": QueryInteger(max_value=100)})


def test_pagination_ima_gornju_granicu_za_page():
    assert validate({"page": str(MAX_PAGE)}, PAGINATION) == {"page": MAX_PAGE}
    with pytest.raises(ValidationError) as err:
        validate({"page": str(MAX_PAGE + 1)}, PAGINATION)
    assert "page" in err.value.details


def test_query_integer_list_ogranicava_broj_stavki():
    with pytest.raises(ValidationError):
        validate({"x": "1,2,3"}, {"x": QueryIntegerList(max_items=2)})


def test_string_odbija_nul_znak():
    # PostgreSQL ne prihvata NUL u tekstu: bez ove provere bi upit/upis bio 500 umesto 422.
    with pytest.raises(ValidationError) as err:
        validate({"name": "ab\x00cd"}, {"name": String()})
    assert "name" in err.value.details


def test_string_sa_min_length_nula_prihvata_samo_razmake_kao_prazan_tekst():
    assert validate({"q": "   "}, {"q": String(min_length=0)}) == {"q": ""}
