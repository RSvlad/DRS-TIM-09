"""Worker proces koji salje imejlove iz reda u Redis-u. Pokretanje: `flask --app wsgi mail-worker`.

Tok poruke:
1. `send_email_async` je stavi u `mail:queue` (LPUSH).
2. Worker je uzme (BRPOP, ceka najvise POLL_SECONDS) i posalje preko SMTP-a.
3. Privremena greska (server nedostupan, timeout, 4xx): poruka ide u `mail:retry` sa vremenom sledeceg
   pokusaja (30 s, 60 s, 120 s, 240 s). Posle MAX_ATTEMPTS pokusaja ide u `mail:failed`.
4. Trajna greska (nepostojeca adresa, 5xx, pogresna lozinka za SMTP): poruka odmah ide u `mail:failed`.

Poruke kojima je doslo vreme se iz `mail:retry` vracaju u red Lua skriptom (atomarno), pa moze da radi
i vise worker-a istovremeno bez duplog slanja. `mail:failed` cuva poslednjih FAILED_KEEP poruka sa razlogom.
"""
from __future__ import annotations

import json
import logging
import signal
import time
from typing import Any, Dict

import click
import redis
from flask import Flask
from redis.exceptions import RedisError

from . import FAILED_KEY, QUEUE_KEY, RETRY_KEY, send_email_async
from .sender import PermanentMailError, SmtpSettings, TemporaryMailError, send

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 30
POLL_SECONDS = 2            # koliko dugo BRPOP ceka; ujedno i koliko cesto se proveravaju ponovni pokusaji
REDIS_DOWN_PAUSE_SECONDS = 5
STOP_CHECK_SECONDS = 0.2    # koliko cesto pauza proverava da li je stigao zahtev za gasenje
FAILED_KEEP = 1000
REQUEUE_BATCH = 100

# Prebacuje poruke ciji je pokusaj na redu iz sorted set-a nazad u red, u jednom atomarnom koraku.
_REQUEUE_DUE = """
local due = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, tonumber(ARGV[2]))
for _, item in ipairs(due) do
    redis.call('ZREM', KEYS[1], item)
    redis.call('LPUSH', KEYS[2], item)
end
return #due
"""


def retry_delay(attempts: int) -> int:
    """Pauza pre sledeceg pokusaja posle `attempts` neuspelih: 30, 60, 120, 240 sekundi."""
    return RETRY_BASE_SECONDS * 2 ** (attempts - 1)


class MailWorker:
    def __init__(self, client: redis.Redis, settings: SmtpSettings) -> None:
        self.redis = client
        self.settings = settings
        self.requeue_due = client.register_script(_REQUEUE_DUE)
        self.running = True

    def stop(self, *_: Any) -> None:
        self.running = False

    def run(self) -> None:
        while self.running:
            try:
                self.requeue_due(keys=[RETRY_KEY, QUEUE_KEY], args=[time.time(), REQUEUE_BATCH])
                item = self.redis.brpop(QUEUE_KEY, timeout=POLL_SECONDS)
            except RedisError as err:
                if self.running:
                    log.error("Redis nije dostupan (%s), novi pokusaj za %s s.", err, REDIS_DOWN_PAUSE_SECONDS)
                    self._pause(REDIS_DOWN_PAUSE_SECONDS)
                continue
            if item is not None:
                self.process(item[1])

    def _pause(self, seconds: float) -> None:
        """Pauza koja se prekida cim stigne zahtev za gasenje.

        Obican time.sleep bi posle SIGTERM-a odspavao do kraja, pa bi Docker (10 s) ubio proces (exit 137).
        """
        deadline = time.monotonic() + seconds
        while self.running and time.monotonic() < deadline:
            time.sleep(STOP_CHECK_SECONDS)

    def process(self, raw: str) -> None:
        try:
            message: Dict[str, Any] = json.loads(raw)
            message["attempts"] = int(message.get("attempts", 0)) + 1
            recipients = ", ".join(message["to"])
        except (ValueError, KeyError, TypeError) as err:
            log.error("Neispravna poruka u redu, preskace se: %s", err)
            self._fail({"raw": raw}, "neispravna poruka: {}".format(err))
            return

        try:
            send(self.settings, message)
        except PermanentMailError as err:
            log.error("Imejl %s za %s nije poslat (trajna greska): %s", message["id"], recipients, err)
            self._fail(message, str(err))
            return
        except TemporaryMailError as err:
            if message["attempts"] >= MAX_ATTEMPTS:
                log.error("Imejl %s za %s nije poslat ni posle %s pokusaja: %s",
                          message["id"], recipients, MAX_ATTEMPTS, err)
                self._fail(message, str(err))
            else:
                delay = retry_delay(message["attempts"])
                log.warning("Imejl %s za %s nije poslat (pokusaj %s/%s): %s. Novi pokusaj za %s s.",
                            message["id"], recipients, message["attempts"], MAX_ATTEMPTS, err, delay)
                self._store(lambda: self.redis.zadd(RETRY_KEY, {json.dumps(message): time.time() + delay}),
                            message)
            return
        except Exception as err:  # noqa: BLE001 - jedna losa poruka ne sme da obori worker
            log.exception("Imejl %s za %s nije poslat (neocekivana greska).", message.get("id"), recipients)
            self._fail(message, "neocekivana greska: {}: {}".format(type(err).__name__, err))
            return
        log.info("Imejl %s poslat: %s, \"%s\"", message["id"], recipients, message["subject"])

    def _fail(self, message: Dict[str, Any], reason: str) -> None:
        entry = dict(message, error=reason, failed_at=time.time())

        def push() -> None:
            pipe = self.redis.pipeline()
            pipe.lpush(FAILED_KEY, json.dumps(entry))
            pipe.ltrim(FAILED_KEY, 0, FAILED_KEEP - 1)
            pipe.execute()

        self._store(push, message)

    @staticmethod
    def _store(write, message: Dict[str, Any]) -> None:
        try:
            write()
        except RedisError:
            # Poruka je vec izvadjena iz reda; ostaje samo zapis u logu.
            log.exception("Imejl %s nije sacuvan za ponovni pokusaj / pregled (Redis nije dostupan).",
                          message.get("id"))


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


def register_mail_commands(app: Flask) -> None:
    @app.cli.command("mail-worker")
    def mail_worker() -> None:
        """Pokrece worker koji salje imejlove iz reda (radi dok se ne zaustavi)."""
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        settings = SmtpSettings.from_config(app.config)
        problem = settings.problem()
        if problem:
            raise click.ClickException(problem)

        worker = MailWorker(_worker_redis(app), settings)
        signal.signal(signal.SIGTERM, worker.stop)  # docker stop
        if settings.enabled:
            log.info("Mail worker pokrenut (SMTP %s:%s).", settings.host, settings.port)
        else:
            log.info("Mail worker pokrenut bez SMTP_HOST: imejlovi se samo ispisuju u log.")
        try:
            worker.run()
        except KeyboardInterrupt:
            pass
        log.info("Mail worker zaustavljen.")

    @app.cli.command("mail-test")
    @click.argument("to")
    def mail_test(to: str) -> None:
        """Stavlja probni imejl u red (salje ga pokrenut mail-worker)."""
        if not send_email_async(to, "Probna poruka", "Ovo je probna poruka platforme za ribolov."):
            raise click.ClickException("Poruka nije stavljena u red: Redis nije dostupan.")
        click.echo("Probna poruka za {} je u redu.".format(to))

    @app.cli.command("mail-status")
    @click.option("--failed", "show_failed", default=0, show_default=True,
                  help="Koliko poslednjih neposlatih poruka ispisati.")
    def mail_status(show_failed: int) -> None:
        """Broj poruka u redu, na cekanju za ponovni pokusaj i neposlatih."""
        client = _worker_redis(app)
        click.echo("u redu: {}, ponovni pokusaj: {}, neposlato: {}".format(
            client.llen(QUEUE_KEY), client.zcard(RETRY_KEY), client.llen(FAILED_KEY)))
        for raw in client.lrange(FAILED_KEY, 0, show_failed - 1) if show_failed > 0 else []:
            entry: Dict[str, Any] = json.loads(raw)
            click.echo("- {} {}: {}".format(entry.get("to"), entry.get("subject"), entry.get("error")))
