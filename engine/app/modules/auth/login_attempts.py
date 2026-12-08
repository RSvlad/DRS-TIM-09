"""Brojanje neuspesnih prijava u Redis-u i blokada naloga.

Kljuc `login:fail:<email>` je brojac pokusaja sa TTL-om od 15 minuta. Pokusaj se broji (INCR) pre
provere lozinke, pa istovremeni zahtevi ne mogu da zaobidju limit; uspesna prijava brise brojac.
Kada neuspesnih pokusaja bude MAX_FAILED_ATTEMPTS, nalog je blokiran dok kljuc ne istekne; pokusaji
tokom blokade ne obnavljaju TTL, pa blokada ne traje duze od 15 minuta od treceg neuspeha.

Blokada je po nalogu (imejl), ne po IP adresi, i broji se i imejl koji ne postoji, da se ne bi
otkrivalo koji nalozi postoje. Ako Redis nije dostupan, prijava nije moguca (503): blokada se
nikad ne ukida tiho.
"""
from __future__ import annotations

import math
from contextlib import contextmanager
from typing import Iterator

from redis.exceptions import RedisError

from ...errors import ApiError
from ...redis_client import get_redis

MAX_FAILED_ATTEMPTS = 3
BLOCK_SECONDS = 15 * 60


@contextmanager
def _redis_guard() -> Iterator[None]:
    try:
        yield
    except RedisError:
        raise ApiError(
            "Prijava trenutno nije moguca. Pokusajte ponovo kasnije.",
            code="service_unavailable",
            status_code=503,
        )


def _key(email: str) -> str:
    return "login:fail:{}".format(email)


def blocked_minutes(email: str) -> int:
    """Koliko minuta (zaokruzeno navise) je nalog jos blokiran; 0 ako nije blokiran."""
    with _redis_guard():
        redis = get_redis()
        failed = int(redis.get(_key(email)) or 0)
        if failed < MAX_FAILED_ATTEMPTS:
            return 0
        seconds = redis.ttl(_key(email))
    return max(1, math.ceil(max(seconds, 0) / 60))


def blocked_error(email: str) -> ApiError:
    """Greska 429 sa preostalim vremenom blokade; koriste je prijava i promena lozinke."""
    return ApiError(
        "Previse neuspesnih pokusaja prijave. Prijava je blokirana jos {} min.".format(blocked_minutes(email)),
        code="login_blocked",
        status_code=429,
    )


def start_attempt(email: str) -> int:
    """Atomarno rezervise pokusaj prijave pre provere lozinke i vraca njegov redni broj.

    Svaki istovremeni zahtev dobija svoj broj (INCR), pa najvise MAX_FAILED_ATTEMPTS zahteva stigne do
    provere lozinke. TTL se obnavlja samo dok pokusaj jos sme da se proveri; pokusaji preko limita ne
    produzavaju blokadu. Uspesna prijava brise brojac (`reset`).
    """
    with _redis_guard():
        redis = get_redis()
        attempt = int(redis.incr(_key(email)))
        if attempt <= MAX_FAILED_ATTEMPTS or redis.ttl(_key(email)) < 0:
            redis.expire(_key(email), BLOCK_SECONDS)
    return attempt


def reset(email: str) -> None:
    with _redis_guard():
        get_redis().delete(_key(email))
