"""Deljene instance ekstenzija. Inicijalizuju se u `create_app`."""
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
