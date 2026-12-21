from flask import Blueprint

bp = Blueprint("role_requests", __name__, url_prefix="/role-requests")

from . import routes  # noqa: E402,F401
