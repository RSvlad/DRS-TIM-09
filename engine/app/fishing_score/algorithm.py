"""Heuristicka dnevna ocena uslova za ribolov. Formula je opisana u docs/ocena-ribolova.md."""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Dict, List, Optional


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _plateau(value: float, low: float, ideal_low: float, ideal_high: float, high: float) -> float:
    """100 u idealnom opsegu, linearno do 0 na spoljnim granicama."""
    if value < low or value > high:
        return 0.0
    if value < ideal_low:
        return 100 * (value - low) / (ideal_low - low)
    if value > ideal_high:
        return 100 * (high - value) / (high - ideal_high)
    return 100.0


def category(score: int) -> str:
    if score < 40:
        return "nepovoljni"
    if score < 70:
        return "umereni"
    return "povoljni"


def _recommendation(group: str) -> str:
    return {
        "nepovoljni": "Uslovi su nepovoljni. Razmotrite drugi dan za ribolov.",
        "umereni": "Uslovi su umereni. Pratite promene vremena pre polaska.",
        "povoljni": "Uslovi su povoljni za planiranje ribolova.",
    }[group]


def score_days(days: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Racuna ocenu za svaki dan; nepotpuni podaci daju null ocenu."""
    results = []
    previous_date = None
    previous_pressure = None
    for day in days:
        day_date = date.fromisoformat(day["date"])
        low = _number(day.get("temperature_min"))
        high = _number(day.get("temperature_max"))
        wind = _number(day.get("wind_speed_max"))
        pressure = _number(day.get("pressure"))
        result = {"date": day["date"], "score": None, "category": None,
                  "recommendation": "Nema dovoljno vremenskih podataka za ocenu."}
        if (low is not None and high is not None and low <= high and wind is not None and wind >= 0
                and pressure is not None and pressure > 0):
            temperature_score = _plateau((low + high) / 2, 0, 15, 24, 40)
            wind_score = _plateau(wind, 0, 0, 8, 40)
            pressure_score = _plateau(pressure, 980, 1010, 1025, 1050)
            trend_score = 60.0
            if previous_date is not None and (day_date - previous_date).days == 1 and previous_pressure is not None:
                change = abs(pressure - previous_pressure)
                trend_score = _plateau(change, 0, 0, 2, 10)
            score = round(0.40 * temperature_score + 0.35 * wind_score
                          + 0.175 * pressure_score + 0.075 * trend_score)
            group = category(score)
            result.update(score=score, category=group, recommendation=_recommendation(group))
        results.append(result)
        previous_date = day_date
        previous_pressure = pressure if pressure is not None and pressure > 0 else None
    return results
