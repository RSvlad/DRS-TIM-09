"""Konfiguracija engine-a. Sve vrednosti dolaze iz environment promenljivih (vidi .env.example)."""
from __future__ import annotations

import math
import os
from datetime import timedelta
from typing import Any, Dict, Mapping, Optional

from sqlalchemy.engine import URL

# Bez ovih promenljivih aplikacija ne moze da radi, pa se start prekida sa jasnom porukom.
REQUIRED_VARS = (
    "SECRET_KEY",
    "JWT_SECRET_KEY",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)


class ConfigError(RuntimeError):
    """Nedostaje ili je neispravna konfiguraciona vrednost."""


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigError("Promenljiva {} mora biti ceo broj, a ima vrednost {!r}.".format(name, raw))


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ConfigError("Promenljiva {} mora biti broj, a ima vrednost {!r}.".format(name, raw))
    return value


def _in_range(name: str, value: Any, low: float, high: float) -> Any:
    if not low <= value <= high:
        raise ConfigError("Promenljiva {} mora biti izmedju {} i {}, a ima vrednost {}.".format(name, low, high, value))
    return value


def _fallback_url(env):
    value = env.get("WEATHER_FALLBACK_URL") or "https://api.met.no/weatherapi/locationforecast/2.0/compact"
    return None if value.lower() == "off" else value


def load_config(env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Cita konfiguraciju iz environment-a i vraca je kao dict za `app.config`."""
    env = os.environ if env is None else env

    missing = [name for name in REQUIRED_VARS if not env.get(name)]
    if missing:
        raise ConfigError(
            "Nedostaju obavezne environment promenljive: {}. Vidi .env.example.".format(", ".join(missing))
        )

    # PostgreSQL (ne SQLite). URL.create ispravno obradjuje specijalne karaktere u lozinci.
    database_uri = URL.create(
        "postgresql+psycopg2",
        username=env["DB_USER"],
        password=env["DB_PASSWORD"],
        host=env.get("DB_HOST", "localhost"),
        port=_int(env, "DB_PORT", 5432),
        database=env["DB_NAME"],
    )

    max_image_bytes = _int(env, "MAX_IMAGE_MB", 5) * 1024 * 1024

    # Kes prognoze (#32): svez podatak vazi WEATHER_CACHE_TTL_SECONDS, a poslednji podatak za fallback se cuva
    # WEATHER_CACHE_STALE_SECONDS (mora biti bar koliko i svez, inace fallback ne bi imao sta da vrati).
    weather_cache_ttl = _in_range(
        "WEATHER_CACHE_TTL_SECONDS", _int(env, "WEATHER_CACHE_TTL_SECONDS", 30 * 60), 60, 24 * 3600)
    weather_cache_stale = _in_range(
        "WEATHER_CACHE_STALE_SECONDS", _int(env, "WEATHER_CACHE_STALE_SECONDS", 3 * 24 * 3600),
        weather_cache_ttl, 30 * 24 * 3600)

    # Kes popularnih lokacija i top autora (#24): izmene ga odmah ponistavaju, a TTL je gornja granica starosti.
    popular_locations_ttl = _in_range(
        "POPULAR_LOCATIONS_CACHE_TTL_SECONDS", _int(env, "POPULAR_LOCATIONS_CACHE_TTL_SECONDS", 5 * 60), 10, 24 * 3600)
    top_authors_ttl = _in_range(
        "TOP_AUTHORS_CACHE_TTL_SECONDS", _int(env, "TOP_AUTHORS_CACHE_TTL_SECONDS", 10 * 60), 10, 24 * 3600)

    return {
        "SECRET_KEY": env["SECRET_KEY"],
        "JWT_SECRET_KEY": env["JWT_SECRET_KEY"],
        # Token traje JWT_EXPIRES_MINUTES; nema refresh tokena, posle isteka korisnik se ponovo prijavljuje.
        "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=_int(env, "JWT_EXPIRES_MINUTES", 60)),
        "SQLALCHEMY_DATABASE_URI": database_uri.render_as_string(hide_password=False),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        # Neon gasi bazu posle neaktivnosti: proveriti vezu iz pool-a pre upotrebe.
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        "REDIS_HOST": env.get("REDIS_HOST", "localhost"),
        "REDIS_PORT": _int(env, "REDIS_PORT", 6379),
        # Opciona lozinka Redis-a; prazna vrednost znaci da Redis nema lozinku (lokalni razvoj).
        "REDIS_PASSWORD": env.get("REDIS_PASSWORD") or None,
        "CLIENT_URL": env.get("CLIENT_URL", "http://localhost:5173"),
        # Nacin rada Socket.IO servera: "threading" (flask run) ili "gevent" (gunicorn u Docker-u, gunicorn.conf.py).
        "SOCKETIO_ASYNC_MODE": env.get("SOCKETIO_ASYNC_MODE") or "threading",
        # Imejl (salje ga mail worker, vidi docs/imejl.md). Bez SMTP_HOST poruke se samo ispisuju u log worker-a.
        "SMTP_HOST": env.get("SMTP_HOST") or None,
        "SMTP_PORT": _int(env, "SMTP_PORT", 587),
        "SMTP_USER": env.get("SMTP_USER") or None,
        "SMTP_PASSWORD": env.get("SMTP_PASSWORD") or None,
        "MAIL_FROM": env.get("MAIL_FROM") or None,
        # Najveca dozvoljena slika. Flask odbija vece zahteve (413) pre citanja tela; 1 MB je rezerva za multipart omot.
        "MAX_IMAGE_BYTES": max_image_bytes,
        "MAX_CONTENT_LENGTH": max_image_bytes + 1024 * 1024,
        # Vremenski API (Open-Meteo, bez kljuca) i circuit breaker; vidi docs/vremenski-api.md.
        "WEATHER_API_URL": env.get("WEATHER_API_URL") or "https://api.open-meteo.com/v1/forecast",
        # Rezerva kada Open-Meteo nije dostupan (MET Norway); WEATHER_FALLBACK_URL=off je iskljucuje.
        "WEATHER_FALLBACK_URL": _fallback_url(env),
        # MET vraca vreme u UTC; dani prognoze se racunaju u ovoj zoni.
        "WEATHER_FALLBACK_TIMEZONE": env.get("WEATHER_FALLBACK_TIMEZONE") or "Europe/Belgrade",
        "WEATHER_TIMEOUT_SECONDS": _in_range(
            "WEATHER_TIMEOUT_SECONDS", _float(env, "WEATHER_TIMEOUT_SECONDS", 5.0), 0.5, 60),
        "WEATHER_FORECAST_DAYS": _in_range("WEATHER_FORECAST_DAYS", _int(env, "WEATHER_FORECAST_DAYS", 5), 3, 5),
        "WEATHER_CB_FAILURE_THRESHOLD": _in_range(
            "WEATHER_CB_FAILURE_THRESHOLD", _int(env, "WEATHER_CB_FAILURE_THRESHOLD", 3), 1, 100),
        "WEATHER_CB_RECOVERY_SECONDS": _in_range(
            "WEATHER_CB_RECOVERY_SECONDS", _int(env, "WEATHER_CB_RECOVERY_SECONDS", 60), 1, 24 * 3600),
        "WEATHER_CACHE_TTL_SECONDS": weather_cache_ttl,
        "WEATHER_CACHE_STALE_SECONDS": weather_cache_stale,
        "POPULAR_LOCATIONS_CACHE_TTL_SECONDS": popular_locations_ttl,
        "TOP_AUTHORS_CACHE_TTL_SECONDS": top_authors_ttl,
    }
