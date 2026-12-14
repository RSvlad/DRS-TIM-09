"""Server-side validacija ulaza.

Upotreba u ruti:

    from app.validation import String, Email, Date, validate_request

    data = validate_request({
        "email": Email(),
        "first_name": String(max_length=100),
        "birth_date": Date(not_future=True),
        "street_number": String(required=False, max_length=20),
    })

`validate_request` cita JSON telo, proverava sva polja i vraca ociscene vrednosti
(samo polja iz seme; nepoznata polja se ignorisu). Neobavezno polje koje nije poslato
ne ulazi u rezultat. Ako ima gresaka baca `ValidationError` (HTTP 422) sa porukom po polju.

Parametri iz query stringa (liste sa paginacijom i filterima) idu kroz `validate_args`, isto po semi.
Vrednosti u query stringu su uvek tekst, pa se za brojeve koristi `QueryInteger`:

    from app.validation import DEFAULT_PER_PAGE, PAGINATION, Choice, validate_args

    args = validate_args({**PAGINATION, "status": Choice(["pending", "approved"], required=False)})
    page, per_page = args.get("page", 1), args.get("per_page", DEFAULT_PER_PAGE)
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Dict, Iterable, Mapping

from flask import request

from .errors import ValidationError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Ceo broj iz query stringa: samo ASCII cifre (int() inace prihvata i `1_0`, `+3` i cifre drugih pisama).
_QUERY_INT_RE = re.compile(r"-?[0-9]+")


class Field:
    def __init__(self, required: bool = True) -> None:
        self.required = required

    def clean(self, value: Any) -> Any:
        raise NotImplementedError


class String(Field):
    def __init__(self, required: bool = True, min_length: int = 1, max_length: int = 255,
                 pattern: str = None, pattern_message: str = "Vrednost nije u ispravnom formatu.") -> None:
        super().__init__(required)
        self.min_length = min_length
        self.max_length = max_length
        self.pattern = re.compile(pattern) if pattern else None
        self.pattern_message = pattern_message

    def clean(self, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Vrednost mora biti tekst.")
        if "\x00" in value:  # PostgreSQL ne prihvata NUL znak u tekstu (bila bi 500 umesto 422)
            raise ValueError("Vrednost sadrzi nedozvoljen znak.")
        value = value.strip()
        if len(value) < self.min_length:
            raise ValueError("Vrednost mora imati najmanje {} karaktera.".format(self.min_length))
        if len(value) > self.max_length:
            raise ValueError("Vrednost moze imati najvise {} karaktera.".format(self.max_length))
        if self.pattern and not self.pattern.match(value):
            raise ValueError(self.pattern_message)
        return value


class Email(String):
    def __init__(self, required: bool = True, max_length: int = 255) -> None:
        super().__init__(required, max_length=max_length)

    def clean(self, value: Any) -> str:
        value = super().clean(value).lower()
        if not _EMAIL_RE.match(value):
            raise ValueError("Imejl adresa nije ispravna.")
        return value


class Password(Field):
    """Lozinka: najmanje 8 karaktera, malo i veliko slovo i cifra. Ne skracuje se (razmaci su deo lozinke).

    `strength=False` (prijava) proverava samo tip i duzinu: pravila jacine vaze pri izboru lozinke,
    ne pri unosu postojece.
    """

    def __init__(self, required: bool = True, min_length: int = 8, max_length: int = 128,
                 strength: bool = True) -> None:
        super().__init__(required)
        self.min_length = min_length
        self.max_length = max_length
        self.strength = strength

    def clean(self, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Lozinka mora biti tekst.")
        if len(value) < self.min_length:
            raise ValueError("Lozinka mora imati najmanje {} karaktera.".format(self.min_length))
        if len(value) > self.max_length:
            raise ValueError("Lozinka moze imati najvise {} karaktera.".format(self.max_length))
        if self.strength and not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
            raise ValueError("Lozinka mora sadrzati malo slovo, veliko slovo i cifru.")
        return value


class Integer(Field):
    def __init__(self, required: bool = True, min_value: int = None, max_value: int = None) -> None:
        super().__init__(required)
        self.min_value = min_value
        self.max_value = max_value

    def clean(self, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Vrednost mora biti ceo broj.")
        if self.min_value is not None and value < self.min_value:
            raise ValueError("Vrednost ne moze biti manja od {}.".format(self.min_value))
        if self.max_value is not None and value > self.max_value:
            raise ValueError("Vrednost ne moze biti veca od {}.".format(self.max_value))
        return value


class QueryInteger(Integer):
    """Ceo broj iz query stringa (`?page=2`): tekst se pretvara u broj, pa vaze ista ogranicenja kao za `Integer`."""

    def clean(self, value: Any) -> int:
        if isinstance(value, str):
            if not _QUERY_INT_RE.fullmatch(value.strip()):
                raise ValueError("Vrednost mora biti ceo broj.")
            value = int(value.strip())
        return super().clean(value)


class QueryBoolean(Field):
    """Logicka vrednost iz query stringa: samo tekst `true` ili `false` (bez obzira na velika/mala slova)."""

    def clean(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return value.strip().lower() == "true"
        raise ValueError("Vrednost mora biti true ili false.")


class QueryIntegerList(Field):
    """Lista celih brojeva iz query stringa, odvojenih zarezom (`?species_id=1,4,7`).

    Ponovljen parametar (`?species_id=1&species_id=4`) isto je sto i `?species_id=1,4`: `validate_args` spaja vrednosti.
    Duplikati se uklanjaju, redosled ostaje.
    """

    def __init__(self, required: bool = True, min_value: int = 1, max_items: int = 20) -> None:
        super().__init__(required)
        self.min_value = min_value
        self.max_items = max_items

    def clean(self, value: Any) -> list:
        if not isinstance(value, str):
            raise ValueError("Vrednost mora biti lista celih brojeva odvojenih zarezom.")
        numbers = []
        for part in value.split(","):
            part = part.strip()
            if not _QUERY_INT_RE.fullmatch(part):
                raise ValueError("Vrednost mora biti lista celih brojeva odvojenih zarezom.")
            number = int(part)
            if number < self.min_value:
                raise ValueError("Brojevi ne mogu biti manji od {}.".format(self.min_value))
            numbers.append(number)
        unique = list(dict.fromkeys(numbers))
        if len(unique) > self.max_items:
            raise ValueError("Moze se navesti najvise {}.".format(self.max_items))
        return unique


class Float(Field):
    """Decimalni broj (prihvata i ceo broj iz JSON-a, npr. 45 ili 45.25)."""

    def __init__(self, required: bool = True, min_value: float = None, max_value: float = None) -> None:
        super().__init__(required)
        self.min_value = min_value
        self.max_value = max_value

    def clean(self, value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Vrednost mora biti broj.")
        try:
            value = float(value)
        except OverflowError:  # ceo JSON broj od stotinak cifara je Python int, ali ne staje u float
            raise ValueError("Vrednost mora biti broj.")
        # NaN i beskonacnost (JSON ih prihvata) zaobilaze provere granica, jer su sva poredjenja sa NaN False.
        if not math.isfinite(value):
            raise ValueError("Vrednost mora biti broj.")
        if self.min_value is not None and value < self.min_value:
            raise ValueError("Vrednost ne moze biti manja od {}.".format(self.min_value))
        if self.max_value is not None and value > self.max_value:
            raise ValueError("Vrednost ne moze biti veca od {}.".format(self.max_value))
        return value


class Boolean(Field):
    """Samo JSON true/false (ne "true", 1 i slicno)."""

    def clean(self, value: Any) -> bool:
        if not isinstance(value, bool):
            raise ValueError("Vrednost mora biti true ili false.")
        return value


class IntegerList(Field):
    """Lista celih brojeva (npr. id-jevi vrsta riba). Duplikati se uklanjaju, redosled ostaje."""

    def __init__(self, required: bool = True, min_items: int = 1, max_items: int = 20) -> None:
        super().__init__(required)
        self.min_items = min_items
        self.max_items = max_items

    def clean(self, value: Any) -> list:
        if not isinstance(value, list) or any(isinstance(v, bool) or not isinstance(v, int) for v in value):
            raise ValueError("Vrednost mora biti lista celih brojeva.")
        unique = list(dict.fromkeys(value))
        if len(unique) < self.min_items:
            raise ValueError("Izaberite najmanje {}.".format(self.min_items))
        if len(unique) > self.max_items:
            raise ValueError("Moze se izabrati najvise {}.".format(self.max_items))
        return unique


class Date(Field):
    """Datum u formatu YYYY-MM-DD."""

    def __init__(self, required: bool = True, not_future: bool = False, max_years_ago: int = None) -> None:
        super().__init__(required)
        self.not_future = not_future
        self.max_years_ago = max_years_ago

    def clean(self, value: Any) -> date:
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise ValueError("Datum mora biti u formatu GGGG-MM-DD.")
        if self.not_future and parsed > date.today():
            raise ValueError("Datum ne moze biti u buducnosti.")
        if self.max_years_ago is not None:
            today = date.today()
            try:
                oldest = today.replace(year=today.year - self.max_years_ago)
            except ValueError:  # 29. februar
                oldest = today.replace(year=today.year - self.max_years_ago, day=28)
            if parsed < oldest:
                raise ValueError("Datum ne moze biti stariji od {} godina.".format(self.max_years_ago))
        return parsed


class Choice(Field):
    def __init__(self, choices: Iterable[Any], required: bool = True) -> None:
        super().__init__(required)
        self.choices = list(choices)

    def clean(self, value: Any) -> Any:
        if value not in self.choices:
            raise ValueError("Dozvoljene vrednosti: {}.".format(", ".join(str(c) for c in self.choices)))
        return value


def validate(data: Any, schema: Mapping[str, Field]) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("Telo zahteva mora biti JSON objekat.")

    cleaned: Dict[str, Any] = {}
    errors: Dict[str, str] = {}
    for name, field in schema.items():
        value = data.get(name)
        if value is None or value == "":
            if field.required:
                errors[name] = "Polje je obavezno."
            continue
        try:
            cleaned[name] = field.clean(value)
        except ValueError as exc:
            errors[name] = str(exc)

    if errors:
        raise ValidationError(details=errors)
    return cleaned


def validate_request(schema: Mapping[str, Field]) -> Dict[str, Any]:
    return validate(request.get_json(silent=True), schema)


def validate_args(schema: Mapping[str, Field]) -> Dict[str, Any]:
    """Kao `validate_request`, ali za query string.

    Za ponovljen parametar uzima se prva vrednost, osim za `QueryIntegerList`, gde se sve vrednosti spajaju zarezom
    (`?species_id=1&species_id=4` -> `1,4`).
    """
    args: Dict[str, Any] = {}
    for name in request.args:
        values = request.args.getlist(name)
        field = schema.get(name)
        args[name] = ",".join(values) if isinstance(field, QueryIntegerList) else values[0]
    return validate(args, schema)


# Paginacija lista: `page` od 1 do MAX_PAGE, `per_page` od 1 do MAX_PER_PAGE. Oba su opciona (podrazumevano 1 i
# DEFAULT_PER_PAGE); strana posle poslednje nije greska, vraca praznu listu. Gornja granica za `page` treba jer se
# OFFSET racuna kao (page - 1) * per_page, a preveliki broj ne staje u bigint (PostgreSQL bi vratio gresku, tj. 500).
DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100
MAX_PAGE = 10 ** 6
PAGINATION = {
    "page": QueryInteger(required=False, min_value=1, max_value=MAX_PAGE),
    "per_page": QueryInteger(required=False, min_value=1, max_value=MAX_PER_PAGE),
}
