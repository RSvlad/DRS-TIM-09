"""Real-time dogadjaji preko WebSocket-a (Flask-SocketIO). Deljeno za sve module (#17 zahtevi, #30 ulovi).

Konekcija se autentifikuje JWT tokenom iz prijave: klijent ga salje u `auth` (`io(url, {auth: {token}})`).
Token se proverava isto kao na REST rutama (potpis, istek, crna lista posle odjave, postojanje naloga);
neispravan token odbija konekciju (`connect_error` na klijentu, `err.data.code` kao u REST greskama).

Sobe:
    user:<id>   svaka konekcija korisnika (sve kartice); za licna obavestenja, npr. novi ulov na pracenoj lokaciji
    admins      konekcije administratora; npr. novi zahtev za ulogu autora

Slanje iz rute, posle `db.session.commit()` (dogadjaj ne sme da najavi nesto sto je vraceno rollback-om):

    from app import realtime
    realtime.emit_to_admins("role_request_created", {"request": ...})
    realtime.emit_to_user(user_id, "catch_created", {...})

Klijent ne salje dogadjaje serveru; samo prima. Konekcija se zatvara kada token istekne, posle odjave
(`disconnect_token`) i posle brisanja naloga (`disconnect_user`), da zatvoren nalog ne bi i dalje primao podatke.

Ogranicenje: server radi u jednom procesu (Docker: gunicorn sa jednim gevent worker-om, vidi gunicorn.conf.py; lokalno
`flask run` sa `async_mode="threading"`), pa su sobe u memoriji tog procesa.
Za vise procesa engine-a potrebni su `message_queue` (Redis) u `init_realtime` i sticky sesije na proxy-ju.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, Optional

from flask import Flask, current_app, request
from flask_jwt_extended import decode_token
from flask_socketio import ConnectionRefusedError, SocketIO, join_room
from jwt.exceptions import ExpiredSignatureError, PyJWTError

from .errors import ApiError
from .extensions import db

socketio = SocketIO()
logger = logging.getLogger(__name__)

ADMINS_ROOM = "admins"
NAMESPACE = "/"
# Koliko cesto se zatvaraju konekcije ciji je token istekao (sekunde).
EXPIRY_CHECK_SECONDS = 30

# sid -> exp tokena (Unix vreme), za zatvaranje konekcija posle isteka tokena.
_expires_at: Dict[str, int] = {}
_lock = threading.Lock()
_reaper_started = False


def user_room(user_id: int) -> str:
    return "user:{}".format(user_id)


def _token_room(jti: str) -> str:
    return "token:{}".format(jti)


def init_realtime(app: Flask) -> None:
    # WebSocket samo sa origin-a klijenta, kao CORS za REST.
    socketio.init_app(
        app,
        cors_allowed_origins=[app.config["CLIENT_URL"]],
        async_mode=app.config["SOCKETIO_ASYNC_MODE"],
    )


# --- Slanje --------------------------------------------------------------------------------------------------


def _emit(event: str, data: Any, room: str) -> None:
    # Obavestenje je dodatak: greska pri slanju ne sme da obori vec sacuvanu izmenu u HTTP zahtevu.
    try:
        socketio.emit(event, data, to=room, namespace=NAMESPACE)
    except Exception:  # noqa: BLE001
        current_app.logger.exception("Slanje WebSocket dogadjaja %s nije uspelo.", event)


def emit_to_admins(event: str, data: Any) -> None:
    _emit(event, data, ADMINS_ROOM)


def emit_to_user(user_id: int, event: str, data: Any) -> None:
    _emit(event, data, user_room(user_id))


# --- Zatvaranje konekcija ------------------------------------------------------------------------------------


def _disconnect_room(room: str) -> None:
    # Lista se pravi unapred jer disconnect menja sobu; nepostojeca soba daje praznu listu.
    sids = [sid for sid, _ in socketio.server.manager.get_participants(NAMESPACE, room)]
    for sid in sids:
        socketio.server.disconnect(sid, namespace=NAMESPACE)


def disconnect_token(jti: str) -> None:
    """Zatvara konekcije otvorene ovim tokenom (odjava)."""
    _disconnect_room(_token_room(jti))


def disconnect_user(user_id: int) -> None:
    """Zatvara sve konekcije korisnika (brisanje naloga)."""
    _disconnect_room(user_room(user_id))


def _close_expired_loop() -> None:
    while True:
        socketio.sleep(EXPIRY_CHECK_SECONDS)
        now = time.time()
        with _lock:
            expired = [sid for sid, exp in _expires_at.items() if exp <= now]
        for sid in expired:
            # Greska za jednu konekciju (npr. upravo se sama zatvorila) ne sme da zaustavi proveru za ostale.
            try:
                socketio.server.disconnect(sid, namespace=NAMESPACE)
            except Exception:  # noqa: BLE001
                logger.exception("Zatvaranje WebSocket konekcije %s posle isteka tokena nije uspelo.", sid)
                with _lock:
                    _expires_at.pop(sid, None)


def _start_reaper() -> None:
    global _reaper_started
    with _lock:
        if _reaper_started:
            return
        _reaper_started = True
    socketio.start_background_task(_close_expired_loop)


# --- Konekcija -----------------------------------------------------------------------------------------------


def _refuse(message: str, code: str) -> ConnectionRefusedError:
    return ConnectionRefusedError(message, {"code": code})


def _authenticate(auth: Optional[dict]):
    """Korisnik i claims iz tokena u `auth`, ili `ConnectionRefusedError` sa istim kodovima kao REST (401)."""
    from .models.user import User
    from .modules.auth import token_blocklist
    from .modules.auth.tokens import NOT_LOGGED_IN, SESSION_EXPIRED

    token = auth.get("token") if isinstance(auth, dict) else None
    if not token or not isinstance(token, str):
        raise _refuse(NOT_LOGGED_IN, "unauthorized")
    try:
        claims = decode_token(token)
    except ExpiredSignatureError:
        raise _refuse(SESSION_EXPIRED, "token_expired")
    except PyJWTError:
        raise _refuse(SESSION_EXPIRED, "invalid_token")

    try:
        revoked = token_blocklist.is_revoked(claims["jti"])
    except ApiError as err:  # Redis nije dostupan: kao REST, ne prihvata se token koji mozda jeste opozvan
        raise _refuse(err.message, err.code)
    if revoked:
        raise _refuse(SESSION_EXPIRED, "token_revoked")

    try:
        user_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise _refuse(NOT_LOGGED_IN, "unauthorized")
    user = db.session.get(User, user_id)
    if user is None:
        raise _refuse("Nalog vise ne postoji.", "account_not_found")
    return user, claims


@socketio.on("connect")
def _on_connect(auth=None):
    from .models.user import Role

    user, claims = _authenticate(auth)
    sid = request.sid
    join_room(user_room(user.id))
    join_room(_token_room(claims["jti"]))
    if user.role == Role.ADMINISTRATOR:
        join_room(ADMINS_ROOM)
    with _lock:
        _expires_at[sid] = int(claims["exp"])
    _start_reaper()


@socketio.on("disconnect")
def _on_disconnect(*args):
    with _lock:
        _expires_at.pop(request.sid, None)
