"""Odvojeni proces za racunanje dnevnih ocena iz Redis reda."""
from __future__ import annotations

import json
import logging
import signal
import time
from typing import Any

import click
import redis
from flask import Flask
from redis.exceptions import RedisError

from . import JOB_KEY, PENDING_TTL, QUEUE_KEY, RESULT_TTL, enqueue_scores, get_score_job
from .algorithm import score_days

log = logging.getLogger(__name__)
POLL_SECONDS = 2


class ScoreWorker:
    def __init__(self, client: redis.Redis) -> None:
        self.redis = client
        self.running = True

    def stop(self, *_: Any) -> None:
        self.running = False

    def process(self, job_id: str) -> None:
        key = JOB_KEY.format(job_id)
        raw = self.redis.get(key)
        if raw is None:
            return
        job = json.loads(raw)
        if job["status"] != "queued":
            return
        job["status"] = "running"
        self.redis.set(key, json.dumps(job), ex=PENDING_TTL)
        try:
            scores = score_days(job["daily"])
        except (ValueError, TypeError, KeyError):
            log.exception("Ocena za posao %s nije izracunata.", job_id)
            result = {"id": job_id, "status": "failed", "scores": None}
        else:
            result = {"id": job_id, "status": "done", "scores": scores}
        self.redis.set(key, json.dumps(result), ex=RESULT_TTL)

    def run(self) -> None:
        while self.running:
            try:
                item = self.redis.brpop(QUEUE_KEY, timeout=POLL_SECONDS)
                if item is not None:
                    self.process(item[1])
            except RedisError:
                log.exception("Redis nije dostupan pri racunanju ocene.")
                # Kratka pauza omogucava gasenje procesa i kad Redis ne radi.
                for _ in range(10):
                    if not self.running:
                        break
                    time.sleep(0.2)
            except (ValueError, TypeError, KeyError):
                log.exception("Neispravan posao za ocenu ribolova.")


def register_score_commands(app: Flask) -> None:
    @app.cli.command("fishing-score-worker")
    def score_worker() -> None:
        """Pokrece worker koji racuna ocene prognoze."""
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        client = redis.Redis(
            host=app.config["REDIS_HOST"], port=app.config["REDIS_PORT"],
            password=app.config["REDIS_PASSWORD"], decode_responses=True,
            socket_connect_timeout=5, socket_timeout=POLL_SECONDS + 5,
        )
        worker = ScoreWorker(client)
        signal.signal(signal.SIGTERM, worker.stop)
        log.info("Worker za ocenu ribolova je pokrenut.")
        try:
            worker.run()
        except KeyboardInterrupt:
            worker.stop()
        finally:
            client.close()

    @app.cli.group("fishing-score")
    def fishing_score() -> None:
        """Zakazivanje i provera ocena prognoze."""

    @fishing_score.command("submit")
    @click.argument("latitude", type=float)
    @click.argument("longitude", type=float)
    def submit(latitude: float, longitude: float) -> None:
        """Preuzima prognozu za koordinate i zakazuje dnevne ocene."""
        from ..weather import get_forecast

        try:
            result = get_forecast(latitude, longitude)
        except ValueError as exc:
            raise click.BadParameter(str(exc))
        if not result["available"]:
            raise click.ClickException(result["message"])
        click.echo(json.dumps(enqueue_scores(result["forecast"]), ensure_ascii=False, indent=2))

    @fishing_score.command("status")
    @click.argument("job_id")
    def status(job_id: str) -> None:
        """Prikazuje stanje i rezultat zakazanog posla."""
        result = get_score_job(job_id)
        if result is None:
            raise click.ClickException("Posao ne postoji ili je istekao.")
        click.echo(json.dumps(result, ensure_ascii=False, indent=2))
