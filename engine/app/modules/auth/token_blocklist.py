"""Crna lista JWT tokena u Redis-u (odjava).

Kljuc `jwt:blocklist:<jti>` postoji dok token ne istekne: TTL je preostalo trajanje tokena, pa se
lista sama cisti i ne raste. Proveru za svaki zasticeni zahtev radi `flask_jwt_extended`
(vidi `tokens.py`). Ako Redis nije dostupan, zahtev se odbija (503) umesto da se opozvan token
tiho prihvati.
"""
from __future__ import annotations

import math
import time
from contextlib import contextmanager
from typing import Iterator

from redis.exceptions import RedisError

from ...errors import ApiError
from ...redis_client import get_redis


@contextmanager
def _redis_guard() -> Iterator[None]:
    try:
        yield
    except RedisError:
        raise ApiError(
            "Usluga trenutno nije dostupna. Pokusajte ponovo kasnije.",
            code="service_unavailable",
            status_code=503,
        )


def _key(jti: str) -> str:
    return "jwt:blocklist:{}".format(jti)


def revoke(jti: str, expires_at: int) -> None:
    """Stavlja token na crnu listu do trenutka isteka (`exp`, Unix vreme u sekundama)."""
    ttl = math.ceil(expires_at - time.time())
    if ttl <= 0:
        return  # vec istekao, nema sta da se cuva
    with _redis_guard():
        get_redis().set(_key(jti), "1", ex=ttl)


def is_revoked(jti: str) -> bool:
    with _redis_guard():
        return bool(get_redis().exists(_key(jti)))
