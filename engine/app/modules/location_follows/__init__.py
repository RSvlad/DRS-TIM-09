from flask import Blueprint

bp = Blueprint("location_follows", __name__, url_prefix="/locations")

from . import routes  # noqa: E402,F401
