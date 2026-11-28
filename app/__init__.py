from __future__ import annotations

from .config import Config
from .db import init_database


def create_app(test_config: dict | None = None):
    # Import différé : les migrations et services restent testables dans un
    # environnement de maintenance minimal, sans modifier le runtime Flask.
    from flask import Flask
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    init_database(app.config["DATABASE_PATH"])

    from .routes import bp
    app.register_blueprint(bp)
    return app