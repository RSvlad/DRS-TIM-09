from flask import Blueprint

bp = Blueprint("catches", __name__, url_prefix="/catches")

from . import routes  # noqa: E402,F401
