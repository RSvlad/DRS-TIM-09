"""Vremenski API klijent (#31): timeout, obrada odgovora i circuit breaker; kes i fallback (#32).

Testovi ne zovu pravi Open-Meteo niti Redis: `urlopen` se zamenjuje laznim, a Redis malom
implementacijom u memoriji sa satom koji test pomera (TTL kljuceva).
"""
from __future__ import annotations

import io
import json
import socket
import urllib.error
from types import SimpleNamespace

import pytest

from app.config import ConfigError, load_config
from app.weather import CLOSED, HALF_OPEN, OPEN, CircuitBreaker, CircuitOpenError, WeatherUnavailable
from app.weather import cache as weather_cache
from app.weather import client as weather_client
from fakes import BrokenRedis, FakeRedis


@pytest.fixture
def fake_redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(weather_client, "get_redis", lambda: fake)
    monkeypatch.setattr(weather_cache, "get_redis", lambda: fake)
    return fake


def make_breaker(redis_client, threshold=3, recovery=60):
    return CircuitBreaker(redis_client, "test", failure_threshold=threshold, recovery_seconds=recovery,
                          probe_seconds=11)


class Boom(Exception):
    pass


def fail():
    raise Boom()


def ok():
    return "ok"


# --- circuit breaker ---

def test_breaker_opens_after_threshold_and_stops_calling():
    redis = FakeRedis()
    breaker = make_breaker(redis)
    for _ in range(3):
        assert breaker.state() == CLOSED
        with pytest.raises(Boom):
            breaker.call(fail)
    assert breaker.state() == OPEN

    calls = []
    with pytest.raises(CircuitOpenError) as info:
        breaker.call(lambda: calls.append(1))
    assert calls == []
    assert info.value.retry_after == 60


def test_success_resets_consecutive_failures():
    breaker = make_breaker(FakeRedis())
    for _ in range(2):
        with pytest.raises(Boom):
            breaker.call(fail)
    assert breaker.call(ok) == "ok"
    for _ in range(2):
        with pytest.raises(Boom):
            breaker.call(fail)
    assert breaker.state() == CLOSED
    assert breaker.failures() == 2


def test_half_open_allows_single_probe_and_success_closes():
    redis = FakeRedis()
    breaker = make_breaker(redis)
    for _ in range(3):
        with pytest.raises(Boom):
            breaker.call(fail)
    redis.advance(59)
    assert breaker.state() == OPEN
    redis.advance(1)
    assert breaker.state() == HALF_OPEN

    def probe():
        # Dok proba traje, drugi zahtev (drugi proces) ne sme do API-ja.
        with pytest.raises(CircuitOpenError):
            breaker.call(ok)
        return "ok"

    assert breaker.call(probe) == "ok"
    assert breaker.state() == CLOSED
    assert breaker.failures() == 0
    assert redis.get(breaker.probe_key) is None


def test_failed_probe_reopens_for_full_recovery_time():
    redis = FakeRedis()
    breaker = make_breaker(redis, recovery=30)
    for _ in range(3):
        with pytest.raises(Boom):
            breaker.call(fail)
    redis.advance(30)
    with pytest.raises(Boom):
        breaker.call(fail)
    assert breaker.state() == OPEN
    assert redis.ttl(breaker.open_key) == 30
    assert redis.get(breaker.probe_key) is None
    redis.advance(30)
    assert breaker.state() == HALF_OPEN


def test_threshold_and_recovery_are_configurable():
    redis = FakeRedis()
    breaker = make_breaker(redis, threshold=1, recovery=5)
    with pytest.raises(Boom):
        breaker.call(fail)
    assert breaker.state() == OPEN
    redis.advance(5)
    assert breaker.state() == HALF_OPEN


def test_abandoned_probe_lock_expires():
    redis = FakeRedis()
    breaker = make_breaker(redis, threshold=1)
    with pytest.raises(Boom):
        breaker.call(fail)
    redis.advance(60)
    redis.set(breaker.probe_key, "1", ex=breaker.probe_seconds)  # proces pao usred probe
    with pytest.raises(CircuitOpenError):
        breaker.call(ok)
    redis.advance(breaker.probe_seconds)
    assert breaker.call(ok) == "ok"
    assert breaker.state() == CLOSED


def test_non_failure_exception_counts_as_success():
    breaker = make_breaker(FakeRedis(), threshold=1)
    with pytest.raises(ValueError):
        breaker.call(lambda: int("x"), is_failure=lambda exc: isinstance(exc, Boom))
    assert breaker.state() == CLOSED


def test_redis_down_does_not_block_calls():
    breaker = make_breaker(BrokenRedis())
    assert breaker.call(ok) == "ok"
    with pytest.raises(Boom):
        breaker.call(fail)


# --- Open-Meteo klijent ---

def open_meteo_payload(days=5):
    dates = ["2026-12-{:02d}".format(13 + i) for i in range(days)]
    return {
        "latitude": 44.82, "longitude": 20.47, "timezone": "Europe/Belgrade",
        "current": {"time": "2026-12-13T12:30", "interval": 900, "temperature_2m": 7.8, "wind_speed_10m": 14.4,
                    "wind_direction_10m": 220, "pressure_msl": 1019.9, "weather_code": 0},
        "daily": {
            "time": dates,
            "weather_code": [3] * days,
            "temperature_2m_min": [1.2] * days,
            "temperature_2m_max": [8.4] * (days - 1) + [None],
            "precipitation_sum": [0.0] * days,
            "wind_speed_10m_max": [16.6] * days,
            "wind_direction_10m_dominant": [213] * days,
            "pressure_msl_mean": [1019.6] * days,
        },
    }


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self, limit=-1):
        return self.body if limit < 0 else self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def urlopen(monkeypatch):
    """Lazni urlopen: `urlopen.result` je odgovor (bytes ili dict) ili izuzetak koji se baca."""
    state = SimpleNamespace(result=open_meteo_payload(), calls=[])

    def fake(request, timeout=None):
        state.calls.append(SimpleNamespace(url=request.full_url, timeout=timeout))
        if isinstance(state.result, BaseException):
            raise state.result
        body = state.result if isinstance(state.result, bytes) else json.dumps(state.result).encode()
        return FakeResponse(body)

    monkeypatch.setattr(weather_client.urllib.request, "urlopen", fake)
    return state


def http_error(code, body=b""):
    return urllib.error.HTTPError("https://api.open-meteo.com/v1/forecast", code, "err", {}, io.BytesIO(body))


def test_fetch_forecast_parses_response(app, fake_redis, urlopen):
    forecast = weather_client.fetch_forecast(44.82, 20.46)

    assert forecast["source"] == "open-meteo"
    assert (forecast["latitude"], forecast["longitude"]) == (44.82, 20.46)
    assert forecast["timezone"] == "Europe/Belgrade"
    assert forecast["current"] == {"time": "2026-12-13T12:30", "temperature": 7.8, "wind_speed": 14.4,
                                   "wind_direction": 220, "pressure": 1019.9, "weather_code": 0}
    assert len(forecast["daily"]) == 5
    assert forecast["daily"][0] == {"date": "2026-12-13", "weather_code": 3, "temperature_min": 1.2,
                                    "temperature_max": 8.4, "precipitation": 0.0, "wind_speed_max": 16.6,
                                    "wind_direction": 213, "pressure": 1019.6}
    assert forecast["daily"][4]["temperature_max"] is None
    json.dumps(forecast)  # mora moci u kes

    (call,) = urlopen.calls
    assert call.timeout == app.config["WEATHER_TIMEOUT_SECONDS"]
    assert call.url.startswith(app.config["WEATHER_API_URL"] + "?")
    for part in ("latitude=44.82", "longitude=20.46", "forecast_days=5", "timezone=auto",
                 "current=temperature_2m,wind_speed_10m,wind_direction_10m,pressure_msl,weather_code",
                 "pressure_msl_mean"):
        assert part in call.url


def test_forecast_days_from_config(app, fake_redis, urlopen, monkeypatch):
    monkeypatch.setitem(app.config, "WEATHER_FORECAST_DAYS", 3)
    monkeypatch.setitem(app.config, "WEATHER_TIMEOUT_SECONDS", 1.5)
    urlopen.result = open_meteo_payload(days=5)
    forecast = weather_client.fetch_forecast(44.82, 20.46)
    assert [day["date"] for day in forecast["daily"]] == ["2026-12-13", "2026-12-14", "2026-12-15"]
    assert "forecast_days=3" in urlopen.calls[0].url
    assert urlopen.calls[0].timeout == 1.5


def test_fetch_location_forecast_uses_location_coordinates(app, fake_redis, urlopen):
    weather_client.fetch_location_forecast(SimpleNamespace(latitude=45.25, longitude=-19.5))
    assert "latitude=45.25" in urlopen.calls[0].url and "longitude=-19.5" in urlopen.calls[0].url


@pytest.mark.parametrize("error, reason", [
    (urllib.error.URLError(socket.timeout("timed out")), "timeout"),
    (socket.timeout("timed out"), "timeout"),
    (urllib.error.URLError(ConnectionRefusedError()), "connection"),
    (ConnectionResetError(), "connection"),
    (http_error(500), "http_error"),
    (http_error(429), "http_error"),
    (b"<html>nije json</html>", "invalid_response"),
    ({"current": {}}, "invalid_response"),
    (dict(open_meteo_payload(), current=dict(open_meteo_payload()["current"], temperature_2m=None)),
     "invalid_response"),
])
def test_service_failures_raise_and_count(app, fake_redis, urlopen, error, reason):
    urlopen.result = error
    with pytest.raises(WeatherUnavailable) as info:
        weather_client.fetch_forecast(44.82, 20.46)
    assert info.value.reason == reason
    assert info.value.status_code == 503
    assert weather_client.circuit_breaker().failures() == 1


def test_rejected_request_does_not_count(app, fake_redis, urlopen):
    urlopen.result = http_error(400, b'{"error": true, "reason": "Latitude must be in range"}')
    with pytest.raises(WeatherUnavailable) as info:
        weather_client.fetch_forecast(44.82, 20.46)
    assert info.value.reason == "rejected"
    assert weather_client.circuit_breaker().failures() == 0


def test_open_circuit_skips_api(app, fake_redis, urlopen):
    urlopen.result = urllib.error.URLError(socket.timeout("timed out"))
    for _ in range(app.config["WEATHER_CB_FAILURE_THRESHOLD"]):
        with pytest.raises(WeatherUnavailable):
            weather_client.fetch_forecast(44.82, 20.46)
    assert weather_client.circuit_breaker().state() == OPEN
    calls = len(urlopen.calls)

    urlopen.result = open_meteo_payload()
    with pytest.raises(WeatherUnavailable) as info:
        weather_client.fetch_forecast(44.82, 20.46)
    assert info.value.reason == "circuit_open"
    assert len(urlopen.calls) == calls

    # Posle vremena oporavka probni poziv uspeva i zatvara krug.
    fake_redis.advance(app.config["WEATHER_CB_RECOVERY_SECONDS"])
    assert weather_client.circuit_breaker().state() == HALF_OPEN
    assert weather_client.fetch_forecast(44.82, 20.46)["current"]["temperature"] == 7.8
    assert weather_client.circuit_breaker().state() == CLOSED


def test_unavailable_is_api_error_503():
    # Ruta koja je ne uhvati vraca uredan JSON 503 (error handler za ApiError).
    from app.errors import ApiError
    assert issubclass(WeatherUnavailable, ApiError)
    err = WeatherUnavailable("timeout")
    assert (err.status_code, err.code, err.message) == (503, "weather_unavailable",
                                                         "Vremenska prognoza trenutno nije dostupna.")


@pytest.mark.parametrize("lat, lon", [(91, 0), (0, -181), (float("nan"), 0), (True, 0), ("44", 20)])
def test_invalid_coordinates_rejected(app, fake_redis, urlopen, lat, lon):
    with pytest.raises(ValueError):
        weather_client.fetch_forecast(lat, lon)
    assert urlopen.calls == []


# --- konfiguracija ---

BASE_ENV = {"SECRET_KEY": "s", "JWT_SECRET_KEY": "j", "DB_NAME": "d", "DB_USER": "u", "DB_PASSWORD": "p"}


def test_weather_config_defaults():
    config = load_config(BASE_ENV)
    assert config["WEATHER_API_URL"] == "https://api.open-meteo.com/v1/forecast"
    assert config["WEATHER_TIMEOUT_SECONDS"] == 5.0
    assert config["WEATHER_FORECAST_DAYS"] == 5
    assert config["WEATHER_CB_FAILURE_THRESHOLD"] == 3
    assert config["WEATHER_CB_RECOVERY_SECONDS"] == 60
    assert config["WEATHER_CACHE_TTL_SECONDS"] == 1800
    assert config["WEATHER_CACHE_STALE_SECONDS"] == 3 * 24 * 3600


def test_weather_config_overrides():
    config = load_config(dict(BASE_ENV, WEATHER_TIMEOUT_SECONDS="2.5", WEATHER_FORECAST_DAYS="3",
                              WEATHER_CB_FAILURE_THRESHOLD="5", WEATHER_CB_RECOVERY_SECONDS="120",
                              WEATHER_CACHE_TTL_SECONDS="600", WEATHER_CACHE_STALE_SECONDS="600"))
    assert config["WEATHER_TIMEOUT_SECONDS"] == 2.5
    assert config["WEATHER_FORECAST_DAYS"] == 3
    assert config["WEATHER_CB_FAILURE_THRESHOLD"] == 5
    assert config["WEATHER_CB_RECOVERY_SECONDS"] == 120
    assert config["WEATHER_CACHE_TTL_SECONDS"] == 600
    assert config["WEATHER_CACHE_STALE_SECONDS"] == 600


@pytest.mark.parametrize("name, value", [
    ("WEATHER_TIMEOUT_SECONDS", "0"), ("WEATHER_TIMEOUT_SECONDS", "nan"), ("WEATHER_TIMEOUT_SECONDS", "abc"),
    ("WEATHER_FORECAST_DAYS", "2"), ("WEATHER_FORECAST_DAYS", "6"),
    ("WEATHER_CB_FAILURE_THRESHOLD", "0"), ("WEATHER_CB_RECOVERY_SECONDS", "0"),
    ("WEATHER_CACHE_TTL_SECONDS", "59"), ("WEATHER_CACHE_TTL_SECONDS", "86401"),
    ("WEATHER_CACHE_STALE_SECONDS", "1799"),  # kraci od podrazumevanog TTL-a svezeg podatka
])
def test_weather_config_rejects_bad_values(name, value):
    with pytest.raises(ConfigError):
        load_config(dict(BASE_ENV, **{name: value}))


def test_stale_must_not_be_shorter_than_fresh_ttl():
    with pytest.raises(ConfigError):
        load_config(dict(BASE_ENV, WEATHER_CACHE_TTL_SECONDS="3600", WEATHER_CACHE_STALE_SECONDS="3000"))


# --- kes i fallback (#32) ---

TIMEOUT = urllib.error.URLError(socket.timeout("timed out"))


def test_cache_miss_calls_api_and_stores_both_keys(app, fake_redis, urlopen):
    result = weather_cache.get_forecast(44.82, 20.46)

    assert (result["available"], result["stale"], result["from_cache"], result["message"]) == (
        True, False, False, None)
    assert result["forecast"]["current"]["temperature"] == 7.8
    assert len(urlopen.calls) == 1
    json.dumps(result)

    suffix = "44.8200:20.4600"
    assert fake_redis.ttl("weather:forecast:" + suffix) == app.config["WEATHER_CACHE_TTL_SECONDS"]
    assert fake_redis.ttl("weather:last:" + suffix) == app.config["WEATHER_CACHE_STALE_SECONDS"]
    assert json.loads(fake_redis.get("weather:forecast:" + suffix)) == result["forecast"]


def test_cache_hit_does_not_call_api(app, fake_redis, urlopen):
    first = weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"] - 1)
    second = weather_cache.get_forecast(44.82, 20.46)

    assert len(urlopen.calls) == 1
    assert second["from_cache"] is True and second["stale"] is False
    assert second["forecast"] == first["forecast"]


def test_fresh_cache_expires_after_ttl(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"])
    result = weather_cache.get_forecast(44.82, 20.46)
    assert len(urlopen.calls) == 2
    assert result["from_cache"] is False


def test_api_down_returns_last_cached_as_stale(app, fake_redis, urlopen):
    fresh = weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"])
    urlopen.result = TIMEOUT

    result = weather_cache.get_forecast(44.82, 20.46)

    assert result["available"] is True
    assert result["stale"] is True
    assert result["from_cache"] is True
    assert result["message"] == weather_cache.STALE_MESSAGE
    assert result["forecast"] == fresh["forecast"]  # fetched_at kaze koliko je star
    assert len(urlopen.calls) == 3  # Open-Meteo, pa rezerva MET Norway


def test_open_circuit_serves_stale_without_calling_api(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"])
    urlopen.result = TIMEOUT
    for _ in range(app.config["WEATHER_CB_FAILURE_THRESHOLD"]):
        assert weather_cache.get_forecast(44.82, 20.46)["stale"] is True
    assert weather_client.circuit_breaker().state() == OPEN
    calls = len(urlopen.calls)

    result = weather_cache.get_forecast(44.82, 20.46)
    assert result["stale"] is True
    assert len(urlopen.calls) == calls


def test_api_down_and_no_cache_returns_unavailable(app, fake_redis, urlopen):
    urlopen.result = http_error(503)
    result = weather_cache.get_forecast(44.82, 20.46)
    assert result == {"available": False, "stale": False, "from_cache": False,
                      "message": "Vremenska prognoza trenutno nije dostupna.", "forecast": None}


def test_last_value_expires_after_stale_ttl(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_STALE_SECONDS"])
    urlopen.result = TIMEOUT
    assert weather_cache.get_forecast(44.82, 20.46)["available"] is False


def test_successful_refresh_replaces_last_value(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"])
    payload = open_meteo_payload()
    payload["current"]["temperature_2m"] = 3.1
    urlopen.result = payload
    weather_cache.get_forecast(44.82, 20.46)

    fake_redis.advance(app.config["WEATHER_CACHE_TTL_SECONDS"])
    urlopen.result = TIMEOUT
    result = weather_cache.get_forecast(44.82, 20.46)
    assert result["stale"] is True
    assert result["forecast"]["current"]["temperature"] == 3.1


def test_cache_key_is_per_coordinates(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    weather_cache.get_forecast(45.25, 19.85)
    assert len(urlopen.calls) == 2
    # Razlika ispod 4. decimale je ista tacka (isti kljuc), kao i -0.0 i 0.0.
    weather_cache.get_forecast(44.820001, 20.459999)
    assert len(urlopen.calls) == 2
    assert weather_cache.cache_suffix(-0.00001, 0.0) == weather_cache.cache_suffix(0.0, 0.0) == "0.0000:0.0000"


def test_get_location_forecast_uses_location_coordinates(app, fake_redis, urlopen):
    result = weather_cache.get_location_forecast(SimpleNamespace(latitude=45.25, longitude=-19.5))
    assert result["available"] is True
    assert fake_redis.get("weather:forecast:45.2500:-19.5000") is not None


def test_corrupt_cache_entry_is_ignored(app, fake_redis, urlopen):
    fake_redis.set("weather:forecast:44.8200:20.4600", "nije json")
    result = weather_cache.get_forecast(44.82, 20.46)
    assert result["from_cache"] is False
    assert len(urlopen.calls) == 1


def test_redis_down_still_fetches_from_api(app, monkeypatch, urlopen):
    broken = BrokenRedis()
    monkeypatch.setattr(weather_client, "get_redis", lambda: broken)
    monkeypatch.setattr(weather_cache, "get_redis", lambda: broken)
    result = weather_cache.get_forecast(44.82, 20.46)
    assert (result["available"], result["stale"], result["from_cache"]) == (True, False, False)

    urlopen.result = TIMEOUT
    assert weather_cache.get_forecast(44.82, 20.46)["available"] is False


@pytest.mark.parametrize("lat, lon", [(91, 0), (float("nan"), 0), ("44", 20)])
def test_cached_forecast_rejects_invalid_coordinates(app, fake_redis, urlopen, lat, lon):
    with pytest.raises(ValueError):
        weather_cache.get_forecast(lat, lon)
    assert urlopen.calls == []


def test_clear_cache_removes_only_weather_keys(app, fake_redis, urlopen):
    weather_cache.get_forecast(44.82, 20.46)
    weather_cache.get_forecast(45.25, 19.85)
    fake_redis.set("circuit:open-meteo:failures", "1")
    assert weather_cache.clear_cache() == 4
    assert fake_redis.get("circuit:open-meteo:failures") == "1"
    assert weather_cache.get_forecast(44.82, 20.46)["from_cache"] is False


# --- rezerva: MET Norway (#71) ---

def met_payload(days=6):
    """Dva zapisa po danu (UTC 10h i 23h); 23h UTC je u Beogradu vec sledeci dan."""
    def item(day, hour, temperature, wind, direction, rain):
        details = {"air_temperature": temperature, "wind_speed": wind, "wind_from_direction": direction,
                   "air_pressure_at_sea_level": 1010.0 + hour / 10}
        return {"time": "2026-12-{:02d}T{:02d}:00:00Z".format(day, hour),
                "data": {"instant": {"details": details},
                         "next_1_hours": {"details": {"precipitation_amount": rain}}}}

    series = []
    for day in range(13, 13 + days):
        series += [item(day, 10, 5.0, 2.0, 350.0, 0.5), item(day, 23, 1.0, 2.0, 10.0, 0.2)]
    return {"properties": {"timeseries": series}}


@pytest.fixture
def both_apis(monkeypatch):
    """Lazni urlopen sa posebnim odgovorom za Open-Meteo i za MET Norway."""
    state = SimpleNamespace(open_meteo=http_error(429), met=met_payload(), calls=[])

    def fake(request, timeout=None):
        state.calls.append(request)
        result = state.met if "met.no" in request.full_url else state.open_meteo
        if isinstance(result, BaseException):
            raise result
        return FakeResponse(json.dumps(result).encode())

    monkeypatch.setattr(weather_client.urllib.request, "urlopen", fake)
    return state


def test_met_norway_is_used_when_open_meteo_fails(app, fake_redis, both_apis):
    forecast = weather_client.fetch_forecast(44.820012, 20.46)

    assert forecast["source"] == "met-norway"
    assert forecast["timezone"] == "Europe/Belgrade"
    assert forecast["current"]["wind_speed"] == 7.2  # m/s -> km/h
    assert len(forecast["daily"]) == 5
    # 14.12. u Beogradu: 13.12. u 23h UTC i 14.12. u 10h UTC.
    assert forecast["daily"][1] == {"date": "2026-12-14", "weather_code": None, "temperature_min": 1.0,
                                    "temperature_max": 5.0, "precipitation": 0.7, "wind_speed_max": 7.2,
                                    "wind_direction": 0, "pressure": 1011.6}
    met = both_apis.calls[-1]
    assert "lat=44.82&lon=20.46" in met.full_url
    assert "github.com/RSvlad/DRS-TIM-09" in met.get_header("User-agent")


def test_open_circuit_of_primary_still_uses_fallback(app, fake_redis, both_apis):
    for _ in range(app.config["WEATHER_CB_FAILURE_THRESHOLD"] + 2):
        assert weather_client.fetch_forecast(44.82, 20.46)["source"] == "met-norway"
    assert weather_client.circuit_breaker().state() == OPEN
    assert weather_client.circuit_breaker("met-no").state() == CLOSED


@pytest.mark.parametrize("met", [http_error(403), http_error(500), {"properties": {}}, met_payload(days=1)])
def test_both_sources_failing_reports_primary_reason(app, fake_redis, both_apis, met):
    both_apis.met = met
    with pytest.raises(WeatherUnavailable) as info:
        weather_client.fetch_forecast(44.82, 20.46)
    assert info.value.reason == "http_error"


def test_fallback_can_be_disabled(app, fake_redis, both_apis, monkeypatch):
    assert load_config(dict(BASE_ENV, WEATHER_FALLBACK_URL="off"))["WEATHER_FALLBACK_URL"] is None
    monkeypatch.setitem(app.config, "WEATHER_FALLBACK_URL", None)
    with pytest.raises(WeatherUnavailable):
        weather_client.fetch_forecast(44.82, 20.46)
    assert len(both_apis.calls) == 1
