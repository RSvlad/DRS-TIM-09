"""MET Norway Locationforecast 2.0: rezervni izvor prognoze kada Open-Meteo nije dostupan (#71).

Gradi adresu zahteva i pretvara odgovor u isti oblik koji daje Open-Meteo, pa kes, ocena i prikaz ne znaju
odakle je podatak. Razlike:

- MET daje vrednosti po satima (kasnije na 6 sati), u UTC-u; dnevne vrednosti se racunaju ovde, po danima u
  zoni WEATHER_FALLBACK_TIMEZONE. Za danasnji dan u obzir ulaze samo preostali sati.
- Brzina vetra je u m/s i pretvara se u km/h.
- `weather_code` (WMO) ne postoji, pa je `None`.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

SOURCE = "met-norway"
# MET blokira zahteve bez prepoznatljivog User-Agent-a sa kontaktom.
USER_AGENT = "ribolov-engine/1.0 https://github.com/RSvlad/DRS-TIM-09"


def build_url(base_url: str, latitude: float, longitude: float) -> str:
    # Uslovi koriscenja: najvise 4 decimale.
    return "{}?{}".format(base_url, urlencode({"lat": round(latitude, 4), "lon": round(longitude, 4)}))


def parse(payload: Any, days: int, timezone_name: str) -> Dict[str, Any]:
    """Vraca `{"timezone", "current", "daily"}`. Neispravan odgovor baca ValueError."""
    try:
        zone = ZoneInfo(timezone_name)
        series = payload["properties"]["timeseries"]
        entries = [_entry(item, zone) for item in series]
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("neocekivan oblik odgovora ({}: {})".format(type(exc).__name__, exc))

    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        by_date.setdefault(entry["time"].strftime("%Y-%m-%d"), []).append(entry)
    dates = sorted(by_date)[:days]
    if len(dates) < min(days, 3):
        raise ValueError("prognoza ima manje od {} dana".format(min(days, 3)))

    first = entries[0]
    return {
        "timezone": timezone_name,
        "current": {
            "time": first["time"].strftime("%Y-%m-%dT%H:%M"),
            "temperature": first["temperature"],
            "wind_speed": first["wind_speed"],
            "wind_direction": first["wind_direction"],
            "pressure": first["pressure"],
            "weather_code": None,
        },
        "daily": [_day(date, by_date[date]) for date in dates],
    }


def _entry(item: Dict[str, Any], zone: ZoneInfo) -> Dict[str, Any]:
    data = item["data"]
    details = data["instant"]["details"]
    moment = datetime.strptime(item["time"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    # Satni zapisi imaju next_1_hours, kasniji (na 6 sati) samo next_6_hours, pa se padavine ne sabiraju dvaput.
    period = data.get("next_1_hours") or data.get("next_6_hours")
    precipitation = None
    if period:
        precipitation = period.get("details", {}).get("precipitation_amount")
    return {
        "time": moment.astimezone(zone),
        "temperature": _number(details["air_temperature"]),
        "wind_speed": round(_number(details["wind_speed"]) * 3.6, 1),
        "wind_direction": _number(details["wind_from_direction"]),
        "pressure": _number(details["air_pressure_at_sea_level"]),
        "precipitation": None if precipitation is None else _number(precipitation),
    }


def _day(date: str, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    temperatures = [e["temperature"] for e in entries]
    rain = [e["precipitation"] for e in entries if e["precipitation"] is not None]
    return {
        "date": date,
        "weather_code": None,
        "temperature_min": min(temperatures),
        "temperature_max": max(temperatures),
        "precipitation": round(sum(rain), 1) if rain else None,
        "wind_speed_max": max(e["wind_speed"] for e in entries),
        "wind_direction": _dominant_direction(entries),
        "pressure": round(sum(e["pressure"] for e in entries) / len(entries), 1),
    }


def _dominant_direction(entries: List[Dict[str, Any]]) -> Optional[int]:
    """Vektorski prosek smera, tezinski po brzini (prosek stepeni bi oko severa dao jug)."""
    x = sum(e["wind_speed"] * math.cos(math.radians(e["wind_direction"])) for e in entries)
    y = sum(e["wind_speed"] * math.sin(math.radians(e["wind_direction"])) for e in entries)
    if math.hypot(x, y) < 1e-6:
        return None
    return int(round(math.degrees(math.atan2(y, x)))) % 360


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("vrednost nije broj: {!r}".format(value))
    return value
