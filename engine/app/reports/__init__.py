"""PDF izvestaj za administratora (#18), generisan u zasebnom worker procesu.

Tok jednog izvestaja:

1. Administrator posalje `POST /admin/reports`; ruta upise posao u Redis (`report:job:<id>`, status `queued`),
   stavi njegov id u red `report:queue` i odmah vrati 202 sa id-jem posla.
2. Zaseban proces (`flask --app wsgi report-worker`, u Docker-u servis `reporter`) uzme posao iz reda (BRPOP),
   prikupi podatke iz baze (`stats.report_data`), napravi PDF (`pdf.render_report`) i sacuva ga u Redis
   (`report:pdf:<id>`), pa postavi status `done` (ili `failed` sa porukom greske).
3. Klijent proverava status (`GET /admin/reports/<id>`) i kada je `done` preuzima PDF
   (`GET /admin/reports/<id>/pdf`).

Upiti nad bazom i pravljenje PDF-a nikad ne rade u HTTP zahtevu. Posao i PDF isticu posle JOB_TTL_SECONDS,
pa Redis ne cuva stare izvestaje; izvestaj se uvek moze napraviti ponovo.
"""
from __future__ import annotations

import base64
import re
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

import redis
from redis.exceptions import RedisError

from ..errors import ApiError
from ..redis_client import get_redis

QUEUE_KEY = "report:queue"          # lista id-jeva poslova (LPUSH ovde, BRPOP u worker-u)
JOB_KEY = "report:job:{}"           # hash sa stanjem posla
PDF_KEY = "report:pdf:{}"           # gotov PDF (base64, jer klijent radi sa tekstom)
JOB_TTL_SECONDS = 60 * 60           # posao i PDF se brisu posle sat vremena

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"

_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")

REDIS_UNAVAILABLE = "Izvestaj trenutno ne moze da se napravi. Pokusajte ponovo kasnije."


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _unavailable() -> ApiError:
    return ApiError(REDIS_UNAVAILABLE, code="service_unavailable", status_code=503)


def is_valid_job_id(job_id: str) -> bool:
    return bool(_JOB_ID_RE.match(job_id or ""))


def filename_for(job: Dict[str, str]) -> str:
    """Ime fajla pri preuzimanju, npr. `izvestaj-2026-12-10-1430.pdf` (vreme pravljenja posla, UTC)."""
    try:
        created = datetime.fromisoformat(job["created_at"])
    except (KeyError, ValueError):
        created = datetime.now(timezone.utc)
    return "izvestaj-{}.pdf".format(created.strftime("%Y-%m-%d-%H%M"))


def public_job(job: Dict[str, str]) -> dict:
    """Posao u obliku koji vidi klijent."""
    return {
        "id": job.get("id"),
        "status": job.get("status"),
        "created_at": job.get("created_at"),
        "finished_at": job.get("finished_at") or None,
        "error": job.get("error") or None,
    }


def update_job(client: redis.Redis, job_id: str, **fields: str) -> None:
    """Menja polja posla i obnavlja mu rok trajanja. Koriste je ruta i worker."""
    key = JOB_KEY.format(job_id)
    pipe = client.pipeline()
    pipe.hset(key, mapping=fields)
    pipe.expire(key, JOB_TTL_SECONDS)
    pipe.execute()


def enqueue_report(requested_by_id: int) -> Dict[str, str]:
    """Pravi novi posao i stavlja ga u red. Baca 503 kada Redis nije dostupan."""
    job = {
        "id": uuid.uuid4().hex,
        "status": STATUS_QUEUED,
        "requested_by": str(requested_by_id),
        "created_at": _now(),
    }
    try:
        client = get_redis()
        pipe = client.pipeline()
        pipe.hset(JOB_KEY.format(job["id"]), mapping=job)
        pipe.expire(JOB_KEY.format(job["id"]), JOB_TTL_SECONDS)
        pipe.lpush(QUEUE_KEY, job["id"])
        pipe.execute()
    except RedisError:
        raise _unavailable()
    return job


def get_job(job_id: str) -> Optional[Dict[str, str]]:
    """Stanje posla ili None ako ne postoji (ili je istekao)."""
    if not is_valid_job_id(job_id):
        return None
    try:
        job = get_redis().hgetall(JOB_KEY.format(job_id))
    except RedisError:
        raise _unavailable()
    return job or None


def get_pdf(job_id: str) -> Optional[bytes]:
    """Gotov PDF ili None ako ga nema (posao nije zavrsen ili je istekao)."""
    try:
        encoded = get_redis().get(PDF_KEY.format(job_id))
    except RedisError:
        raise _unavailable()
    return base64.b64decode(encoded) if encoded else None


def store_pdf(client: redis.Redis, job_id: str, data: bytes) -> None:
    """Cuva PDF i oznacava posao kao zavrsen, u jednom koraku (klijent nikad ne vidi `done` bez PDF-a)."""
    key = JOB_KEY.format(job_id)
    pipe = client.pipeline()
    pipe.set(PDF_KEY.format(job_id), base64.b64encode(data).decode("ascii"), ex=JOB_TTL_SECONDS)
    pipe.hset(key, mapping={"status": STATUS_DONE, "finished_at": _now(), "size": str(len(data))})
    pipe.expire(key, JOB_TTL_SECONDS)
    pipe.execute()


def mark_running(client: redis.Redis, job_id: str) -> None:
    update_job(client, job_id, status=STATUS_RUNNING, started_at=_now())


def mark_failed(client: redis.Redis, job_id: str, error: str) -> None:
    update_job(client, job_id, status=STATUS_FAILED, finished_at=_now(), error=error)
