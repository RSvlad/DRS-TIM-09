from flask import Blueprint

bp = Blueprint("locations", __name__, url_prefix="/locations")

from . import routes  # noqa: E402,F401
from . import rating_routes  # noqa: E402,F401
from . import favorite_routes  # noqa: E402,F401
from . import comment_routes  # noqa: E402,F401
from . import popular_routes  # noqa: E402,F401
from . import catch_routes  # noqa: E402,F401
from . import weather_routes  # noqa: E402,F401
