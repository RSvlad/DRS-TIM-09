"""Vremenska prognoza sa Open-Meteo API-ja (#31). Vidi docs/vremenski-api.md.

Upotreba u engine-u:

    from app.weather import WeatherUnavailable, fetch_location_forecast

    try:
        forecast = fetch_location_forecast(location)
    except WeatherUnavailable:
        ...  # poslednji podatak iz kesa ili poruka da prognoza nije dostupna
"""
from __future__ import annotations

import json

import click
from flask import Flask

from .circuit_breaker import CLOSED, HALF_OPEN, OPEN, CircuitBreaker, CircuitOpenError
from .client import WeatherUnavailable, circuit_breaker, fetch_forecast, fetch_location_forecast

__all__ = [
    "CLOSED", "HALF_OPEN", "OPEN", "CircuitBreaker", "CircuitOpenError", "WeatherUnavailable",
    "circuit_breaker", "fetch_forecast", "fetch_location_forecast", "register_weather_commands",
]


def register_weather_commands(app: Flask) -> None:
    @app.cli.group("weather")
    def weather() -> None:
        """Vremenski API (Open-Meteo): provera prognoze i stanja circuit breaker-a."""

    @weather.command("forecast")
    @click.argument("latitude", type=float)
    @click.argument("longitude", type=float)
    def forecast_command(latitude: float, longitude: float) -> None:
        """Preuzima prognozu za koordinate (negativne posle `--`, npr. `-- -33.9 18.4`)."""
        try:
            click.echo(json.dumps(fetch_forecast(latitude, longitude), ensure_ascii=False, indent=2))
        except WeatherUnavailable as exc:
            click.echo("Prognoza nije dostupna ({}).".format(exc.reason), err=True)
        except ValueError as exc:
            raise click.BadParameter(str(exc))
        _echo_state()

    @weather.command("status")
    def status_command() -> None:
        """Stanje circuit breaker-a (closed / open / half_open)."""
        _echo_state()

    @weather.command("reset")
    def reset_command() -> None:
        """Rucno zatvara krug (brise stanje breaker-a iz Redis-a)."""
        breaker = circuit_breaker()
        breaker.redis.delete(breaker.failures_key, breaker.open_key, breaker.probe_key)
        _echo_state()


def _echo_state() -> None:
    breaker = circuit_breaker()
    state = breaker.state()
    line = "Circuit breaker '{}': {}, uzastopnih gresaka {}/{}".format(
        breaker.name, state, breaker.failures(), breaker.failure_threshold)
    if state == OPEN:
        line += ", half_open za {} s".format(max(int(breaker.redis.ttl(breaker.open_key)), 1))
    click.echo(line, err=True)
