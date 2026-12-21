from __future__ import annotations

from dotenv import find_dotenv, load_dotenv
from flask import Flask
from flask_cors import CORS

from .config import load_config
from .errors import register_error_handlers
from .extensions import db, jwt, migrate
from .modules import register_blueprints
from .realtime import init_realtime
from .redis_client import init_redis


def create_app() -> Flask:
    # .env je u korenu repozitorijuma; trazi se od radnog foldera nagore.
    load_dotenv(find_dotenv(usecwd=True))

    app = Flask(__name__)
    app.config.from_mapping(load_config())

    db.init_app(app)
    from . import models  # noqa: F401  (registruje modele za migracije)
    migrate.init_app(app, db)
    jwt.init_app(app)
    init_redis(app)

    # CORS samo za origin klijenta. X-Cache (kes lista, #24) mora da se navede da bi ga JavaScript klijenta video.
    CORS(app, origins=[app.config["CLIENT_URL"]], expose_headers=["X-Cache"])
    # WebSocket (Socket.IO) na istom portu kao REST; vidi app/realtime.py.
    init_realtime(app)

    register_error_handlers(app)
    register_blueprints(app)

    from .seed import register_seed_command
    register_seed_command(app)

    from .mail.worker import register_mail_commands
    register_mail_commands(app)

    from .reports.worker import register_report_commands
    register_report_commands(app)

    from .weather import register_weather_commands
    register_weather_commands(app)

    from .fishing_score.worker import register_score_commands
    register_score_commands(app)
    return app
