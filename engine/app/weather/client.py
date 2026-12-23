"""Klijent za Open-Meteo (https://open-meteo.com), uz MET Norway kao rezervu (`metno.py`).
Iskljucivo engine poziva vremenski API.

Svaki poziv ima timeout (WEATHER_TIMEOUT_SECONDS) i ide kroz circuit breaker sa stanjem u Redis-u
(vidi `circuit_breaker.py`). Kada API nije dostupan baca se `WeatherUnavailable` (503), pa pozivalac
moze da prikaze poslednji podatak iz kesa ili poruku da prognoza trenutno nije dostupna
(to radi `cache.get_forecast`, #32).

Kao greska servisa (otvara krug) broje se: timeout, greska konekcije, HTTP 5xx i 429 i neispravan
odgovor. Ostali HTTP 4xx znace da je servis odgovorio, ali da je nas zahtev los: ne otvaraju krug.
"""
from __future__ import annotations

import http.client
import json
import logging
import math
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

from flask import current_app

from ..errors import ApiError
from ..redis_client import get_redis
from . import metno
from .circuit_breaker import CircuitBreaker, CircuitOpenError

log = logging.getLogger(__name__)

BREAKER_NAME = "open-meteo"
FALLBACK_BREAKER_NAME = "met-no"  # rezerva ima svoj krug
USER_AGENT = "ribolov-engine"
MAX_RESPONSE_BYTES = 1024 * 1024  # odgovor za 5 dana ima par KB; vise od ovoga nije ispravan odgovor

CURRENT_VARS = ("temperature_2m", "wind_speed_10m", "wind_direction_10m", "pressure_msl", "weather_code")
DAILY_VARS = (
    "weather_code", "temperature_2m_min", "temperature_2m_max", "precipitation_sum",
    "wind_speed_10m_max", "wind_direction_10m_dominant", "pressure_msl_mean",
)

UNITS = {
    "temperature": "°C",
    "wind_speed": "km/h",
    "wind_direction": "°",  # odakle duva vetar, 0 = sever, 90 = istok
    "pressure": "hPa",      # pritisak sveden na nivo mora, kao u vremenskim izvestajima
    "precipitation": "mm",
}


class WeatherUnavailable(ApiError):
    """Prognoza se trenutno ne moze preuzeti. `reason` kaze zasto (za log i fallback iz kesa)."""

    status_code = 503
    code = "weather_unavailable"
    message = "Vremenska prognoza trenutno nije dostupna."

    def __init__(self, reason: str, message: Optional[str] = None) -> None:
        super().__init__(message)
        self.reason = reason  # timeout | connection | http_error | invalid_response | rejected | circuit_open


class _ServiceFailure(Exception):
    """Greska na strani vremenskog API-ja; broji se u circuit breaker-u."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


class _RequestRejected(Exception):
    """API je odbio nas zahtev (4xx osim 429); servis radi, pa se ne broji kao greska."""


# --- javni API modula ---

def fetch_location_forecast(location: Any) -> Dict[str, Any]:
    """Prognoza za ribolovnu lokaciju (koristi njene koordinate)."""
    return fetch_forecast(location.latitude, location.longitude)


def fetch_forecast(latitude: float, longitude: float) -> Dict[str, Any]:
    """Trenutni uslovi i prognoza po danima za date koordinate.

    Vraca recnik spreman za JSON (i za kes):
    `{"source", "fetched_at", "latitude", "longitude", "timezone", "units", "current": {...}, "daily": [...]}`.
    Ako Open-Meteo nije dostupan, podatak daje MET Norway (`source` kaze koji). Baca `WeatherUnavailable`
    (sa razlogom za Open-Meteo) ako ni rezerva ne uspe ili je iskljucena.
    """
    check_coordinates(latitude, longitude)
    try:
        return _fetch_open_meteo(latitude, longitude)
    except WeatherUnavailable as primary:
        if not current_app.config["WEATHER_FALLBACK_URL"]:
            raise
        try:
            return _fetch_met_norway(latitude, longitude)
        except WeatherUnavailable:
            raise primary


def _fetch_open_meteo(latitude: float, longitude: float) -> Dict[str, Any]:
    config = current_app.config
    days = config["WEATHER_FORECAST_DAYS"]
    url = "{}?{}".format(config["WEATHER_API_URL"], urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join(CURRENT_VARS),
        "daily": ",".join(DAILY_VARS),
        "timezone": "auto",
        "forecast_days": days,
        "wind_speed_unit": "kmh",
    }, safe=","))
    timeout = config["WEATHER_TIMEOUT_SECONDS"]

    def request() -> Dict[str, Any]:
        return _parse(_get_json(url, timeout), latitude, longitude, days)

    return _guarded_call(BREAKER_NAME, request)


def _fetch_met_norway(latitude: float, longitude: float) -> Dict[str, Any]:
    config = current_app.config
    url = metno.build_url(config["WEATHER_FALLBACK_URL"], latitude, longitude)

    def request() -> Dict[str, Any]:
        payload = _get_json(url, config["WEATHER_TIMEOUT_SECONDS"], metno.USER_AGENT)
        try:
            parsed = metno.parse(payload, config["WEATHER_FORECAST_DAYS"], config["WEATHER_FALLBACK_TIMEZONE"])
        except ValueError as exc:
            raise _ServiceFailure("invalid_response", str(exc))
        return _forecast(metno.SOURCE, latitude, longitude, parsed["timezone"], parsed["current"], parsed["daily"])

    return _guarded_call(FALLBACK_BREAKER_NAME, request)


def _guarded_call(name: str, request: Any) -> Dict[str, Any]:
    """Poziv kroz circuit breaker servisa `name`; sve greske postaju `WeatherUnavailable`."""
    try:
        return circuit_breaker(name).call(request, is_failure=lambda exc: isinstance(exc, _ServiceFailure))
    except CircuitOpenError as exc:
        log.info("Prognoza nije trazena od %s, krug je otvoren (jos %s s).", name, exc.retry_after)
        raise WeatherUnavailable("circuit_open")
    except _ServiceFailure as exc:
        log.warning("Vremenski API %s nije dostupan (%s): %s", name, exc.reason, exc)
        raise WeatherUnavailable(exc.reason)
    except _RequestRejected as exc:
        log.error("Vremenski API %s je odbio zahtev: %s", name, exc)
        raise WeatherUnavailable("rejected")


def circuit_breaker(name: str = BREAKER_NAME) -> CircuitBreaker:
    """Breaker za vremenski servis (podrazumevano Open-Meteo) sa podesavanjima iz konfiguracije."""
    config = current_app.config
    return CircuitBreaker(
        get_redis(),
        name,
        failure_threshold=config["WEATHER_CB_FAILURE_THRESHOLD"],
        recovery_seconds=config["WEATHER_CB_RECOVERY_SECONDS"],
        # Proba je zakljucana dok traje jedan poziv (sa rezervom); ako proces padne, brava sama istekne.
        probe_seconds=int(math.ceil(config["WEATHER_TIMEOUT_SECONDS"])) * 2 + 1,
    )


# --- HTTP ---

def _get_json(url: str, timeout: float, user_agent: str = USER_AGENT) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": user_agent})
    try:
        # timeout vazi za uspostavljanje veze i za svako citanje sa socket-a.
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code >= 500 or exc.code == 429:
            raise _ServiceFailure("http_error", "HTTP {}".format(exc.code))
        raise _RequestRejected("HTTP {}: {}".format(exc.code, _error_reason(exc)))
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, socket.timeout):
            raise _ServiceFailure("timeout", "timeout posle {} s".format(timeout))
        raise _ServiceFailure("connection", str(exc.reason))
    except socket.timeout:
        raise _ServiceFailure("timeout", "timeout posle {} s".format(timeout))
    except (OSError, http.client.HTTPException) as exc:
        raise _ServiceFailure("connection", "{}: {}".format(type(exc).__name__, exc))

    if len(body) > MAX_RESPONSE_BYTES:
        raise _ServiceFailure("invalid_response", "odgovor je veci od {} bajtova".format(MAX_RESPONSE_BYTES))
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError:
        raise _ServiceFailure("invalid_response", "odgovor nije JSON")


def _error_reason(exc: urllib.error.HTTPError) -> str:
    """Open-Meteo uz 4xx vraca {"error": true, "reason": "..."}."""
    try:
        return str(json.loads(exc.read(4096).decode("utf-8")).get("reason"))
    except Exception:
        return "bez opisa"


# --- obrada odgovora ---

def _parse(payload: Any, latitude: float, longitude: float, days: int) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise _ServiceFailure("invalid_response", "odgovor nije JSON objekat")
    current = _section(payload, "current")
    daily = _section(payload, "daily")

    dates = daily.get("time")
    if not isinstance(dates, list) or len(dates) < min(days, 3):
        raise _ServiceFailure("invalid_response", "prognoza ima manje od {} dana".format(min(days, 3)))
    dates = dates[:days]
    columns = {}
    for name in DAILY_VARS:
        values = daily.get(name)
        if not isinstance(values, list) or len(values) < len(dates):
            raise _ServiceFailure("invalid_response", "nedostaje daily.{}".format(name))
        columns[name] = values

    zone = payload.get("timezone") if isinstance(payload.get("timezone"), str) else None
    current_out = {
        "time": _text(current.get("time"), "current.time"),
        "temperature": _number(current.get("temperature_2m"), "current.temperature_2m"),
        "wind_speed": _number(current.get("wind_speed_10m"), "current.wind_speed_10m"),
        "wind_direction": _number(current.get("wind_direction_10m"), "current.wind_direction_10m"),
        "pressure": _number(current.get("pressure_msl"), "current.pressure_msl"),
        "weather_code": _number(current.get("weather_code"), "current.weather_code", optional=True),
    }
    # Pojedinacne dnevne vrednosti mogu biti null (Open-Meteo ih nema za svaki dan); obradjuje ih prikaz/ocena.
    daily_out = [
        {
            "date": _text(dates[i], "daily.time"),
            "weather_code": _number(columns["weather_code"][i], "daily.weather_code", optional=True),
            "temperature_min": _number(columns["temperature_2m_min"][i], "daily.temperature_2m_min",
                                       optional=True),
            "temperature_max": _number(columns["temperature_2m_max"][i], "daily.temperature_2m_max",
                                       optional=True),
            "precipitation": _number(columns["precipitation_sum"][i], "daily.precipitation_sum", optional=True),
            "wind_speed_max": _number(columns["wind_speed_10m_max"][i], "daily.wind_speed_10m_max",
                                      optional=True),
            "wind_direction": _number(columns["wind_direction_10m_dominant"][i],
                                      "daily.wind_direction_10m_dominant", optional=True),
            "pressure": _number(columns["pressure_msl_mean"][i], "daily.pressure_msl_mean", optional=True),
        }
        for i in range(len(dates))
    ]
    return _forecast("open-meteo", latitude, longitude, zone, current_out, daily_out)


def _forecast(source: str, latitude: float, longitude: float, zone: Optional[str],
              current: Dict[str, Any], daily: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "source": source,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latitude": latitude,
        "longitude": longitude,
        "timezone": zone,
        "units": dict(UNITS),
        "current": current,
        "daily": daily,
    }


def _section(payload: Dict[str, Any], name: str) -> Dict[str, Any]:
    section = payload.get(name)
    if not isinstance(section, dict):
        raise _ServiceFailure("invalid_response", "nedostaje {}".format(name))
    return section


def _number(value: Any, field: str, optional: bool = False) -> Optional[float]:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise _ServiceFailure("invalid_response", "{} nije broj".format(field))
    return value


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise _ServiceFailure("invalid_response", "{} nije tekst".format(field))
    return value


def check_coordinates(latitude: Any, longitude: Any) -> None:
    for value, limit, name in ((latitude, 90, "latitude"), (longitude, 180, "longitude")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                or not -limit <= value <= limit:
            raise ValueError("Neispravna koordinata {}: {!r}".format(name, value))
