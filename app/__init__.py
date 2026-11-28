from __future__ import annotations

from .config import Config


def create_app(test_config: dict | None = None):
    from flask import Flask
    from .db import close_db, init_database
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    init_database(app.config["DATABASE_PATH"])
    app.teardown_appcontext(close_db)

    from .routes import bp
    app.register_blueprint(bp)
    return app
