from flask import Blueprint

bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import report_routes, routes  # noqa: E402,F401
