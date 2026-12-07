"""Blueprint-ovi po modulima.

Novi modul: napraviti paket `app/modules/<ime>/` sa `bp = Blueprint(...)` u `__init__.py`
(rute u `routes.py`), pa ga dodati u `register_blueprints`.
"""
from flask import Flask


def register_blueprints(app: Flask) -> None:
    from .health import bp as health_bp

    app.register_blueprint(health_bp)
