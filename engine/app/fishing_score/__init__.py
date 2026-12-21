"""Ocena povoljnosti ribolova (#33). Racunanje obavlja zaseban worker."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Optional

from redis.exceptions import RedisError

from ..errors import ApiError
from ..redis_client import get_redis

QUEUE_KEY = "fishing-score:queue"
JOB_KEY = "fishing-score:job:{}"
PENDING_TTL = 300
RESULT_TTL = 3600
# Promeniti verziju kada se promeni formula, da stari rezultati ne ostanu u upotrebi.
FORMULA_VERSION = 1
_ID_PATTERN = re.compile(r"^[0-9a-f]{64}$")

# Posao i red nastaju zajedno. Isti ulaz ne pravi vise poslova dok rezultat vazi.
_ENQUEUE = """
if redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2], 'NX') then
    redis.call('LPUSH', KEYS[2], ARGV[3])
else
    -- Poslovi iz prethodne verzije nemaju rok obrade ni pouzdan red.
    local raw = redis.call('GET', KEYS[1])
    if raw then
        local job = cjson.decode(raw)
        if not job.queue_version and (job.status == 'queued' or job.status == 'running') then
            job.status = 'queued'
            job.queue_version = 1
            redis.call('SET', KEYS[1], cjson.encode(job), 'EX', ARGV[2])
            redis.call('LPUSH', KEYS[2], ARGV[3])
        end
    end
end
return 1
"""


def _unavailable() -> ApiError:
    return ApiError("Ocena ribolova trenutno nije dostupna.", code="service_unavailable", status_code=503)


def enqueue_scores(forecast: Dict[str, Any]) -> Dict[str, Any]:
    """Zakazuje ocene za dnevnu prognozu iz weather modula i vraca stanje posla."""
    daily = forecast["daily"]
    fields = ("date", "temperature_min", "temperature_max", "wind_speed_max", "pressure")
    days = [{field: day.get(field) for field in fields} for day in daily]
    encoded = json.dumps({"version": FORMULA_VERSION, "daily": days}, sort_keys=True, allow_nan=False)
    job_id = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    job = json.dumps({"id": job_id, "status": "queued", "queue_version": 1, "daily": days})
    try:
        client = get_redis()
        client.eval(_ENQUEUE, 2, JOB_KEY.format(job_id), QUEUE_KEY, job, PENDING_TTL, job_id)
    except RedisError:
        raise _unavailable()
    return get_score_job(job_id) or {"id": job_id, "status": "queued", "scores": None}


def get_score_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Javno stanje posla bez internog ulaza."""
    if not isinstance(job_id, str) or not _ID_PATTERN.fullmatch(job_id):
        return None
    try:
        raw = get_redis().get(JOB_KEY.format(job_id))
    except RedisError:
        raise _unavailable()
    if raw is None:
        return None
    job = json.loads(raw)
    return {"id": job_id, "status": job["status"], "scores": job.get("scores")}
