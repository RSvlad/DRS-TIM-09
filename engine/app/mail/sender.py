"""Slanje jedne poruke preko SMTP-a. Koristi ga samo worker (`worker.py`), nikad HTTP zahtev.

Podesavanja dolaze iz environment-a (vidi .env.example): SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
MAIL_FROM. Port 465 koristi SSL od pocetka (SMTP_SSL), ostali portovi STARTTLS. Ako server ne nudi STARTTLS,
poruka se salje samo bez prijave (SMTP_USER); sa prijavom se odbija, da lozinka ne bi isla u otvorenom tekstu.
Bez SMTP_HOST poruka se samo ispisuje u log worker-a (lokalni razvoj bez mejl servera).
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Any, Mapping, Optional

log = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15
SSL_PORT = 465


class PermanentMailError(Exception):
    """Greska posle koje ponovni pokusaj nema smisla (npr. nepostojeca adresa, odbijena prijava na server)."""


class TemporaryMailError(Exception):
    """Greska koja moze da prodje sama (server nedostupan, timeout, privremeno odbijanje 4xx)."""


@dataclass(frozen=True)
class SmtpSettings:
    host: Optional[str]
    port: int
    user: Optional[str]
    password: Optional[str]
    sender: Optional[str]

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "SmtpSettings":
        return cls(
            host=config.get("SMTP_HOST"),
            port=config.get("SMTP_PORT", 587),
            user=config.get("SMTP_USER"),
            password=config.get("SMTP_PASSWORD"),
            # Bez MAIL_FROM posiljalac je nalog kojim se prijavljuje na server.
            sender=config.get("MAIL_FROM") or config.get("SMTP_USER"),
        )

    @property
    def enabled(self) -> bool:
        return bool(self.host)

    def problem(self) -> Optional[str]:
        """Opis greske u podesavanjima ili None kada su ispravna."""
        if not self.enabled:
            return None
        if not self.sender:
            return "Podesen je SMTP_HOST, ali nedostaje MAIL_FROM (ili SMTP_USER)."
        if self.user and not self.password:
            return "Podesen je SMTP_USER, ali nedostaje SMTP_PASSWORD."
        return None


def _build(settings: SmtpSettings, message: Mapping[str, Any]) -> EmailMessage:
    sender = settings.sender or "ribolov@localhost"
    email = EmailMessage()
    email["From"] = sender
    email["To"] = ", ".join(message["to"])
    email["Subject"] = message["subject"]
    email["Date"] = formatdate(localtime=True)
    # Domen posiljaoca umesto imena racunara (koje bi se inace videlo u zaglavlju).
    email["Message-ID"] = make_msgid(idstring=message["id"], domain=sender.rpartition("@")[2] or "localhost")
    email.set_content(message["body"])
    return email


def _deliver(settings: SmtpSettings, email: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.port == SSL_PORT:
        server = smtplib.SMTP_SSL(settings.host, settings.port, timeout=SMTP_TIMEOUT_SECONDS, context=context)
    else:
        server = smtplib.SMTP(settings.host, settings.port, timeout=SMTP_TIMEOUT_SECONDS)
    with server:
        server.ehlo()
        if settings.port != SSL_PORT:
            if server.has_extn("starttls"):
                server.starttls(context=context)
                server.ehlo()
            elif settings.user:
                # Bez TLS-a bi se lozinka poslala u otvorenom tekstu (npr. kada neko ukloni STARTTLS iz odgovora).
                raise PermanentMailError(
                    "Server ne nudi STARTTLS, pa se prijava (SMTP_USER) ne salje u otvorenom tekstu.")
        if settings.user:
            server.login(settings.user, settings.password or "")
        refused = server.send_message(email)
    if refused:
        # Poruka je predata serveru za ostale primaoce; odbijeni se samo beleze.
        log.warning("Server je odbio deo primalaca: %s", ", ".join(refused))


def send(settings: SmtpSettings, message: Mapping[str, Any]) -> None:
    """Salje poruku ili baca PermanentMailError / TemporaryMailError."""
    email = _build(settings, message)

    if not settings.enabled:
        log.info("SMTP_HOST nije podesen, imejl se samo ispisuje.\nZa: %s\nNaslov: %s\n\n%s",
                 email["To"], email["Subject"], message["body"])
        return

    try:
        _deliver(settings, email)
    except smtplib.SMTPRecipientsRefused as err:
        # Svi primaoci su odbijeni: 4xx (npr. 451 greylisting) moze da prodje, ostalo je trajno.
        if any(400 <= code < 500 for code, _ in err.recipients.values()):
            raise TemporaryMailError(str(err)) from err
        raise PermanentMailError(str(err)) from err
    except smtplib.SMTPNotSupportedError as err:
        raise PermanentMailError(str(err)) from err
    except smtplib.SMTPResponseException as err:  # ukljucuje SMTPSenderRefused
        # 5xx je trajno odbijanje (npr. 535 pogresna lozinka), 4xx privremeno (npr. 421 server zauzet).
        if 500 <= err.smtp_code < 600:
            raise PermanentMailError("{} {}".format(err.smtp_code, err.smtp_error)) from err
        raise TemporaryMailError("{} {}".format(err.smtp_code, err.smtp_error)) from err
    except (smtplib.SMTPException, OSError) as err:
        # Prekinuta veza, timeout, nedostupan server, DNS, SSL...
        raise TemporaryMailError("{}: {}".format(type(err).__name__, err)) from err
