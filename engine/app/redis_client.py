"""Deljeni Redis klijent. Koristiti `get_redis()` svuda gde treba Redis (kes, brojaci, crna lista tokena)."""
from __future__ import annotations

import redis
from flask import Flask, current_app

_EXTENSION_KEY = "redis"


def init_redis(app: Flask) -> None:
    # Kratki timeout-i da nedostupan Redis ne blokira zahtev.
    app.extensions[_EXTENSION_KEY] = redis.Redis(
        host=app.config["REDIS_HOST"],
        port=app.config["REDIS_PORT"],
        password=app.config["REDIS_PASSWORD"],
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def get_redis() -> redis.Redis:
    return current_app.extensions[_EXTENSION_KEY]
