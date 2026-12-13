from flask import Blueprint, jsonify

from app.services.session_auth import get_or_create_owner_id

session_bp = Blueprint("session", __name__)


@session_bp.route("/session", methods=["GET", "POST"])
def ensure_session():
    """Ensure the browser has a valid signed HttpOnly owner session cookie."""
    get_or_create_owner_id()
    return jsonify({"authenticated": True}), 200
