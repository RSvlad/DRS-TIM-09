"""Vremenska prognoza i ocena uslova za lokaciju (#34)."""
from flask import jsonify

from ...errors import ApiError, NotFoundError
from ...extensions import db
from ...fishing_score import enqueue_scores
from ...models.location import Location
from ...weather import get_forecast
from . import bp


@bp.get("/<int:location_id>/forecast")
def location_forecast(location_id: int):
    """Javna prognoza lokacije, uz ocenu koju racuna fishing-scorer worker."""
    location = db.session.get(Location, location_id)
    if location is None:
        raise NotFoundError("Lokacija ne postoji.")

    latitude = location.latitude
    longitude = location.longitude
    # Release the connection before the potentially slow external weather request.
    db.session.close()
    result = get_forecast(latitude, longitude)
    response = {
        "available": result["available"],
        "stale": result["stale"],
        "from_cache": result["from_cache"],
        "message": result["message"],
        "forecast": result["forecast"],
        "score_status": "unavailable" if not result["available"] else "queued",
        "scores": None,
        "score_message": None,
    }
    if not result["available"]:
        response["score_message"] = result["message"]
        return jsonify(response)

    try:
        job = enqueue_scores(result["forecast"])
    except ApiError:
        response["score_status"] = "unavailable"
        response["score_message"] = "Ocena ribolova trenutno nije dostupna."
        return jsonify(response)

    response["score_status"] = job["status"]
    if job["status"] == "done":
        response["scores"] = job["scores"]
    elif job["status"] == "failed":
        response["score_message"] = "Ocena ribolova nije mogla da se izracuna."
    return jsonify(response)
