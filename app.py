import os

from flask import Flask

import config
from api import register_blueprints
from api import trash
from db import db
from mount import mount_manager
from scanner import scan_service
from security import configure_security

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def create_app():
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="")

    configure_security(
        app,
        bind_host=config.SERVER_HOST,
        trusted_hosts=config.SERVER_TRUSTED_HOSTS,
        password=os.environ.get("FRAMEKEEPER_PASSWORD"),
    )

    db.init_db()
    scan_service.recover_stale_runs()
    mount_manager.ensure_mounted()
    trash.ensure_plex_ignores()

    register_blueprints(app)

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=config.SERVER_HOST, port=config.SERVER_PORT, threaded=True, debug=False)
