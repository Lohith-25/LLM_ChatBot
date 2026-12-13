from flask import Flask

from app.routes.chat import chat_bp
from app.routes.health import health_bp


def register_blueprints(app: Flask) -> None:
    """Register all API blueprints with their URL prefixes."""
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(chat_bp, url_prefix="/api")
