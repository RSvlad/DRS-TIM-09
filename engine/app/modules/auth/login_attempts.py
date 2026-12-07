"""Brojanje neuspesnih prijava u Redis-u i blokada naloga.

Kljuc `login:fail:<email>` je brojac neuspesnih pokusaja sa TTL-om od 15 minuta. Svaki neuspeh
dize brojac i obnavlja TTL, pa se brojac sam brise posle 15 minuta bez neuspeha. Kada brojac
dostigne MAX_FAILED_ATTEMPTS, nalog je blokiran dok kljuc ne istekne; pokusaji tokom blokade
ne diraju kljuc, pa blokada ne traje duze od 15 minuta od treceg neuspeha.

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


def register_failure(email: str) -> int:
    """Belezi neuspeh i vraca broj neuspesnih pokusaja."""
    with _redis_guard():
        pipe = get_redis().pipeline()  # MULTI/EXEC: brojac i TTL se menjaju zajedno
        pipe.incr(_key(email))
        pipe.expire(_key(email), BLOCK_SECONDS)
        failed, _ = pipe.execute()
    return int(failed)


def reset(email: str) -> None:
    with _redis_guard():
        get_redis().delete(_key(email))
