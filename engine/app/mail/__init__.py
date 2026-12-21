"""Slanje imejlova u zasebnom worker procesu (detalji i obrazlozenje: docs/imejl.md).

Ruta samo upise poruku u red u Redis-u i odmah nastavlja; poruku salje zaseban proces
(`flask --app wsgi mail-worker`, u Docker-u servis `mailer`), pa SMTP nikad ne blokira HTTP zahtev.

Upotreba (npr. posle odluke o zahtevu za ulogu ili novog komentara):

    from app.mail import send_email_async

    db.session.commit()                                  # prvo sacuvati promenu, pa onda obavestiti
    send_email_async(user.email, "Zahtev odobren", "Vas zahtev za ulogu autora je odobren.")

`send_email_async` ne baca izuzetak kada Redis nije dostupan: greska ide u log i vraca se False,
jer neposlato obavestenje ne sme da obori zahtev koji je vec uspeo.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from typing import Iterable, List, Union

from flask import current_app
from redis.exceptions import RedisError

from ..redis_client import get_redis

# Kljucevi u Redis-u.
QUEUE_KEY = "mail:queue"      # lista poruka koje cekaju slanje (LPUSH ovde, BRPOP u worker-u)
RETRY_KEY = "mail:retry"      # sorted set: poruka -> vreme sledeceg pokusaja (unix sekunde)
FAILED_KEY = "mail:failed"    # lista poruka koje nisu poslate ni posle svih pokusaja (za pregled)

Recipients = Union[str, Iterable[str]]

_LINE_BREAKS = re.compile(r"[\r\n]+")


def _normalize_recipients(to: Recipients) -> List[str]:
    items = [to] if isinstance(to, str) else list(to)
    recipients = [item.strip() for item in items if item and item.strip()]
    if not recipients:
        raise ValueError("Imejl mora imati bar jednog primaoca.")
    if any("\r" in item or "\n" in item for item in recipients):
        raise ValueError("Adresa primaoca ne sme da sadrzi novi red.")
    return recipients


def build_message(to: Recipients, subject: str, body: str) -> dict:
    """Poruka u obliku u kom se cuva u redu."""
    # Novi red u naslovu (npr. iz naslova objave) se menja razmakom: zaglavlje imejla ga ne dozvoljava.
    subject = _LINE_BREAKS.sub(" ", subject or "").strip()
    if not subject:
        raise ValueError("Imejl mora imati naslov.")
    return {
        "id": uuid.uuid4().hex,
        "to": _normalize_recipients(to),
        "subject": subject,
        "body": body or "",
        "attempts": 0,
        "created_at": time.time(),
    }


def send_email_async(to: Recipients, subject: str, body: str) -> bool:
    """Stavlja imejl u red za slanje i odmah se vraca.

    `to` je jedna adresa ili lista adresa, `body` je obican tekst. Vraca True ako je poruka u redu,
    False ako Redis nije dostupan (greska je u logu). Neispravni argumenti (bez primaoca ili naslova)
    su greska u kodu i bacaju ValueError.
    """
    message = build_message(to, subject, body)
    try:
        get_redis().lpush(QUEUE_KEY, json.dumps(message))
    except RedisError:
        current_app.logger.exception("Imejl %s za %s nije stavljen u red (Redis nije dostupan).",
                                     message["id"], ", ".join(message["to"]))
        return False
    return True
