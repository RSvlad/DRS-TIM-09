"""Worker proces koji pravi PDF izvestaje. Pokretanje: `flask --app wsgi report-worker` (u Docker-u servis `reporter`).

Uzima id posla iz `report:queue` (BRPOP), prikuplja podatke iz baze, pravi PDF i cuva ga u Redis (vidi
`app/reports/__init__.py`). Upiti nad bazom i reportlab rade u ovom procesu, pa ni veliki izvestaj ne
zauzima HTTP server. Vise worker-a moze da radi istovremeno: BRPOP svakom poslu daje tacno jednog.
"""
from __future__ import annotations

import logging
import signal
import time
from typing import Any

import click
import redis
from flask import Flask
from redis.exceptions import RedisError

from ..extensions import db
from ..models.user import User
from . import JOB_KEY, QUEUE_KEY, STATUS_QUEUED, mark_failed, mark_running, store_pdf
from .stats import report_data

log = logging.getLogger(__name__)

POLL_SECONDS = 2            # koliko dugo BRPOP ceka pre nove provere da li treba stati
REDIS_DOWN_PAUSE_SECONDS = 5
STOP_CHECK_SECONDS = 0.2
FAILED_MESSAGE = "Izvestaj nije napravljen zbog greske na serveru. Pokusajte ponovo."


class ReportWorker:
    def __init__(self, client: redis.Redis) -> None:
        self.redis = client
        self.running = True

    def stop(self, *_: Any) -> None:
        self.running = False

    def run(self) -> None:
        while self.running:
            try:
                item = self.redis.brpop(QUEUE_KEY, timeout=POLL_SECONDS)
            except RedisError as err:
                if self.running:
                    log.error("Redis nije dostupan (%s), novi pokusaj za %s s.", err, REDIS_DOWN_PAUSE_SECONDS)
                    self._pause(REDIS_DOWN_PAUSE_SECONDS)
                continue
            if item is not None:
                self.process(item[1])

    def _pause(self, seconds: float) -> None:
        # Pauza koja se prekida cim stigne SIGTERM (vidi isto u app/mail/worker.py).
        deadline = time.monotonic() + seconds
        while self.running and time.monotonic() < deadline:
            time.sleep(STOP_CHECK_SECONDS)

    def process(self, job_id: str) -> None:
        try:
            job = self.redis.hgetall(JOB_KEY.format(job_id))
            if not job or job.get("status") != STATUS_QUEUED:
                log.warning("Posao %s ne postoji (istekao je) ili je vec obradjen, preskace se.", job_id)
                return
            mark_running(self.redis, job_id)
        except RedisError:
            log.exception("Posao %s nije preuzet (Redis nije dostupan).", job_id)
            return

        started = time.monotonic()
        try:
            # reportlab se ucitava tek u worker-u, pa engine (koji samo registruje ovu komandu) ne zavisi od njega.
            from .pdf import render_report

            requested_by = None
            if job.get("requested_by", "").isdigit():
                requested_by = db.session.get(User, int(job["requested_by"]))
            data = report_data(requested_by)
            pdf = render_report(data)
        except Exception:  # noqa: BLE001 - jedan neuspeo izvestaj ne sme da obori worker
            log.exception("Izvestaj %s nije napravljen.", job_id)
            self._fail(job_id)
            return
        finally:
            # Svaki posao radi sa svezom sesijom: bez otvorene transakcije izmedju poslova i sa svezim podacima.
            db.session.remove()

        try:
            store_pdf(self.redis, job_id, pdf)
        except RedisError:
            log.exception("Izvestaj %s je napravljen, ali nije sacuvan (Redis nije dostupan).", job_id)
            return
        log.info("Izvestaj %s napravljen (%s B, %.2f s).", job_id, len(pdf), time.monotonic() - started)

    def _fail(self, job_id: str) -> None:
        try:
            mark_failed(self.redis, job_id, FAILED_MESSAGE)
        except RedisError:
            log.exception("Greska za posao %s nije upisana (Redis nije dostupan).", job_id)


def _worker_redis(app: Flask) -> redis.Redis:
    # Poseban klijent: BRPOP blokira do POLL_SECONDS, pa socket timeout mora biti duzi od toga.
    return redis.Redis(
        host=app.config["REDIS_HOST"],
        port=app.config["REDIS_PORT"],
        password=app.config["REDIS_PASSWORD"],
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=POLL_SECONDS + 5,
    )


def register_report_commands(app: Flask) -> None:
    @app.cli.command("report-worker")
    def report_worker() -> None:
        """Pokrece worker koji pravi PDF izvestaje iz reda (radi dok se ne zaustavi)."""
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        worker = ReportWorker(_worker_redis(app))
        signal.signal(signal.SIGTERM, worker.stop)  # docker stop
        log.info("Report worker pokrenut.")
        try:
            worker.run()
        except KeyboardInterrupt:
            pass
        click.echo("Report worker zaustavljen.")
