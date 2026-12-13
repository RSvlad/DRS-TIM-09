"""Kes prognoze u Redis-u i fallback kada vremenski API nije dostupan (#32).

Za svaku lokaciju (koordinate zaokruzene na 4 decimale, oko 11 m) cuvaju se dva kljuca sa istim podatkom:

- `weather:forecast:<lat>:<lon>`  svez podatak; TTL = WEATHER_CACHE_TTL_SECONDS. Dok postoji, API se ne zove.
- `weather:last:<lat>:<lon>`      poslednji uspesno preuzet podatak; TTL = WEATHER_CACHE_STALE_SECONDS.
                                  Cita se samo kada API nije dostupan (prikaz uz napomenu da mozda nije aktuelan).

Tok `get_forecast`:
1. svez podatak u kesu -> vraca se odmah;
2. inace poziv API-ja (timeout + circuit breaker); uspeh se upisuje u oba kljuca;
3. API nije dostupan -> poslednji podatak (`stale: true`), a ako ga nema `available: false` i poruka.

`get_forecast` ne baca `WeatherUnavailable`: ruta vraca 200 sa ovim rezultatom, pa ostatak stranice radi normalno.
Ako Redis nije dostupan, kes se preskace (poziva se API), a problem se upisuje u log.

Invalidacija: podatak zavisi samo od koordinata, a one su deo kljuca. Kada autor promeni koordinate lokacije,
koristi se novi kljuc, a stari sam istekne. Zato nema rucne invalidacije; TTL ogranicava starost podatka.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from flask import current_app
from redis.exceptions import RedisError

from ..redis_client import get_redis
from .client import WeatherUnavailable, check_coordinates, fetch_forecast

log = logging.getLogger(__name__)

FRESH_PREFIX = "weather:forecast:"
LAST_PREFIX = "weather:last:"

STALE_MESSAGE = ("Vremenski servis trenutno nije dostupan. Prikazan je poslednji sacuvan podatak, "
                 "koji mozda nije aktuelan.")
UNAVAILABLE_MESSAGE = WeatherUnavailable.message


def get_location_forecast(location: Any) -> Dict[str, Any]:
    """Prognoza za ribolovnu lokaciju (njene koordinate), uz kes i fallback."""
    return get_forecast(location.latitude, location.longitude)


def get_forecast(latitude: float, longitude: float) -> Dict[str, Any]:
    """Prognoza za koordinate, uz kes i fallback. Vraca recnik spreman za JSON:

    `{"available", "stale", "from_cache", "message", "forecast"}`

    - svez podatak:      available=True,  stale=False, message=None
    - poslednji iz kesa: available=True,  stale=True,  message=STALE_MESSAGE
    - nema podatka:      available=False, stale=False, message=UNAVAILABLE_MESSAGE, forecast=None

    `forecast` ima oblik koji vraca `fetch_forecast`; `forecast.fetched_at` kaze kada je preuzet.
    Neispravne koordinate bacaju `ValueError` (kao `fetch_forecast`).
    """
    check_coordinates(latitude, longitude)
    suffix = cache_suffix(latitude, longitude)

    cached = _read(FRESH_PREFIX + suffix)
    if cached is not None:
        return _result(cached, from_cache=True)

    try:
        forecast = fetch_forecast(latitude, longitude)
    except WeatherUnavailable as exc:
        last = _read(LAST_PREFIX + suffix)
        if last is not None:
            log.info("Prognoza za %s nije dostupna (%s); vraca se poslednji podatak od %s.",
                     suffix, exc.reason, last.get("fetched_at"))
            return _result(last, from_cache=True, stale=True)
        log.info("Prognoza za %s nije dostupna (%s), a u kesu nema podatka.", suffix, exc.reason)
        return {"available": False, "stale": False, "from_cache": False, "message": UNAVAILABLE_MESSAGE,
                "forecast": None}

    _write(suffix, forecast)
    return _result(forecast, from_cache=False)


def cache_suffix(latitude: float, longitude: float) -> str:
    """`<lat>:<lon>` sa 4 decimale; `+ 0.0` pretvara -0.0 u 0.0 da ista tacka ne bi imala dva kljuca."""
    return "{:.4f}:{:.4f}".format(round(latitude, 4) + 0.0, round(longitude, 4) + 0.0)


def clear_cache() -> int:
    """Brise sve kljuceve kesa prognoze (svezi i poslednji podatak). Vraca broj obrisanih kljuceva."""
    redis = get_redis()
    removed = 0
    for prefix in (FRESH_PREFIX, LAST_PREFIX):
        keys = list(redis.scan_iter(match=prefix + "*", count=500))
        if keys:
            removed += int(redis.delete(*keys))
    return removed


def _result(forecast: Dict[str, Any], *, from_cache: bool, stale: bool = False) -> Dict[str, Any]:
    return {"available": True, "stale": stale, "from_cache": from_cache,
            "message": STALE_MESSAGE if stale else None, "forecast": forecast}


def _read(key: str) -> Optional[Dict[str, Any]]:
    try:
        raw = get_redis().get(key)
    except RedisError:
        log.warning("Kes prognoze: Redis nije dostupan, kljuc %s nije procitan.", key, exc_info=True)
        return None
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        value = None
    if not isinstance(value, dict) or not isinstance(value.get("daily"), list):
        log.warning("Kes prognoze: kljuc %s nema ispravan podatak, preskace se.", key)
        return None
    return value


def _write(suffix: str, forecast: Dict[str, Any]) -> None:
    config = current_app.config
    raw = json.dumps(forecast, ensure_ascii=False)
    try:
        pipe = get_redis().pipeline()
        pipe.set(LAST_PREFIX + suffix, raw, ex=config["WEATHER_CACHE_STALE_SECONDS"])
        pipe.set(FRESH_PREFIX + suffix, raw, ex=config["WEATHER_CACHE_TTL_SECONDS"])
        pipe.execute()
    except RedisError:
        log.warning("Kes prognoze: Redis nije dostupan, podatak za %s nije sacuvan.", suffix, exc_info=True)
