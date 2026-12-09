"""Blueprint-ovi po modulima.

Novi modul: napraviti paket `app/modules/<ime>/` sa `bp = Blueprint(...)` u `__init__.py`
(rute u `routes.py`), pa ga dodati u `register_blueprints`.
"""
from flask import Flask


def register_blueprints(app: Flask) -> None:
    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .health import bp as health_bp
    from .uploads import bp as uploads_bp
    from .users import bp as users_bp

    app.register_blueprint(admin_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(users_bp)
