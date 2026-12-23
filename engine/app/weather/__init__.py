"""Vremenska prognoza sa Open-Meteo API-ja (#31), uz MET Norway kao rezervu (#71). Vidi docs/vremenski-api.md.

Upotreba u engine-u (kes u Redis-u i fallback, #32):

    from app.weather import get_location_forecast

    result = get_location_forecast(location)
    # {"available", "stale", "from_cache", "message", "forecast"}; nikad ne baca WeatherUnavailable

`fetch_location_forecast` / `fetch_forecast` zovu API direktno (bez kesa) i bacaju `WeatherUnavailable`.
"""
from __future__ import annotations

import json

import click
from flask import Flask

from .circuit_breaker import CLOSED, HALF_OPEN, OPEN, CircuitBreaker, CircuitOpenError
from .cache import clear_cache, get_forecast, get_location_forecast
from .client import (BREAKER_NAME, FALLBACK_BREAKER_NAME, WeatherUnavailable, circuit_breaker, fetch_forecast,
                     fetch_location_forecast)

__all__ = [
    "CLOSED", "HALF_OPEN", "OPEN", "CircuitBreaker", "CircuitOpenError", "WeatherUnavailable",
    "circuit_breaker", "clear_cache", "fetch_forecast", "fetch_location_forecast", "get_forecast",
    "get_location_forecast", "register_weather_commands",
]


def register_weather_commands(app: Flask) -> None:
    @app.cli.group("weather")
    def weather() -> None:
        """Vremenski API (Open-Meteo): provera prognoze, kesa i stanja circuit breaker-a."""

    @weather.command("forecast")
    @click.argument("latitude", type=float)
    @click.argument("longitude", type=float)
    @click.option("--direct", is_flag=True, help="Zove API direktno, bez kesa i fallback-a.")
    def forecast_command(latitude: float, longitude: float, direct: bool) -> None:
        """Prognoza za koordinate, kroz kes kao u aplikaciji (negativne posle `--`, npr. `-- -33.9 18.4`)."""
        try:
            if direct:
                result = fetch_forecast(latitude, longitude)
            else:
                result = get_forecast(latitude, longitude)
            click.echo(json.dumps(result, ensure_ascii=False, indent=2))
        except WeatherUnavailable as exc:
            click.echo("Prognoza nije dostupna ({}).".format(exc.reason), err=True)
        except ValueError as exc:
            raise click.BadParameter(str(exc))
        _echo_state()

    @weather.command("clear-cache")
    def clear_cache_command() -> None:
        """Brise kes prognoze (svez i poslednji podatak za sve lokacije)."""
        click.echo("Obrisano kljuceva: {}".format(clear_cache()))

    @weather.command("status")
    def status_command() -> None:
        """Stanje circuit breaker-a (closed / open / half_open)."""
        _echo_state()

    @weather.command("reset")
    def reset_command() -> None:
        """Rucno zatvara krug (brise stanje breaker-a iz Redis-a)."""
        for name in (BREAKER_NAME, FALLBACK_BREAKER_NAME):
            breaker = circuit_breaker(name)
            breaker.redis.delete(breaker.failures_key, breaker.open_key, breaker.probe_key)
        _echo_state()


def _echo_state() -> None:
    for name in (BREAKER_NAME, FALLBACK_BREAKER_NAME):
        _echo_breaker(circuit_breaker(name))


def _echo_breaker(breaker: CircuitBreaker) -> None:
    state = breaker.state()
    line = "Circuit breaker '{}': {}, uzastopnih gresaka {}/{}".format(
        breaker.name, state, breaker.failures(), breaker.failure_threshold)
    if state == OPEN:
        line += ", half_open za {} s".format(max(int(breaker.redis.ttl(breaker.open_key)), 1))
    click.echo(line, err=True)
