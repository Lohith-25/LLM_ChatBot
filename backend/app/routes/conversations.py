import uuid
from typing import Optional

from flask import Blueprint, jsonify, request

from app.services.conversation_store import (
    MAX_TITLE_LENGTH,
    ConversationStoreError,
    get_conversation_store,
)
from app.services.session_auth import get_authenticated_owner_id

conversations_bp = Blueprint("conversations", __name__)


def _parse_uuid(raw_id: str) -> Optional[str]:
    try:
        return str(uuid.UUID(raw_id.strip()))
    except (ValueError, AttributeError):
        return None


@conversations_bp.get("/conversations")
def list_conversations():
    """List the authenticated user's conversations ordered by latest activity."""
    owner_id = get_authenticated_owner_id()
    if owner_id is None:
        return jsonify({"error": "Authentication session required."}), 401

    search = request.args.get("q", "").strip()
    if len(search) > 100:
        return jsonify({"error": "Search query is too long."}), 400

    try:
        items = get_conversation_store().list_conversations(owner_id, search=search or None)
    except ConversationStoreError as exc:
        return jsonify({"error": str(exc)}), 503

    return jsonify({"conversations": items}), 200


@conversations_bp.post("/conversations")
def create_conversation():
    """Create a new empty conversation owned by the current user."""
    owner_id = get_authenticated_owner_id()
    if owner_id is None:
        return jsonify({"error": "Authentication session required."}), 401

    payload = request.get_json(silent=True)
    title = None
    if payload is not None:
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a valid JSON object."}), 400
        if "title" in payload and payload["title"] is not None:
            raw_title = payload["title"]
            if not isinstance(raw_title, str) or not raw_title.strip():
                return jsonify({"error": "Field 'title' must be a non-empty string."}), 400
            if len(raw_title.strip()) > MAX_TITLE_LENGTH:
                return (
                    jsonify(
                        {
                            "error": f"Field 'title' must be at most {MAX_TITLE_LENGTH} characters."
                        }
                    ),
                    400,
                )
            title = raw_title.strip()

    try:
        created = get_conversation_store().create_empty(owner_id, title=title)
    except ConversationStoreError as exc:
        return jsonify({"error": str(exc)}), 503

    return jsonify({"conversation": created}), 201


@conversations_bp.get("/conversations/<conversation_id>")
def get_conversation(conversation_id: str):
    """Retrieve a single conversation and its messages if owned by the current user."""
    owner_id = get_authenticated_owner_id()
    if owner_id is None:
        return jsonify({"error": "Authentication session required."}), 401

    parsed_id = _parse_uuid(conversation_id)
    if parsed_id is None:
        return jsonify({"error": "Invalid conversation_id format."}), 400

    try:
        conversation = get_conversation_store().get_conversation(parsed_id, owner_id)
    except ConversationStoreError as exc:
        return jsonify({"error": str(exc)}), 503

    if conversation is None:
        return jsonify({"error": "Conversation not found."}), 404

    return jsonify({"conversation": conversation}), 200


@conversations_bp.patch("/conversations/<conversation_id>")
def rename_conversation(conversation_id: str):
    """Rename an existing conversation if owned by the current user."""
    owner_id = get_authenticated_owner_id()
    if owner_id is None:
        return jsonify({"error": "Authentication session required."}), 401

    parsed_id = _parse_uuid(conversation_id)
    if parsed_id is None:
        return jsonify({"error": "Invalid conversation_id format."}), 400

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a valid JSON object."}), 400

    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "Field 'title' is required and must be a non-empty string."}), 400

    cleaned_title = " ".join(title.split())
    if len(cleaned_title) > MAX_TITLE_LENGTH:
        return (
            jsonify(
                {"error": f"Field 'title' must be at most {MAX_TITLE_LENGTH} characters."}
            ),
            400,
        )

    try:
        updated = get_conversation_store().rename_conversation(
            parsed_id, owner_id, cleaned_title
        )
    except ConversationStoreError as exc:
        return jsonify({"error": str(exc)}), 503

    if updated is None:
        return jsonify({"error": "Conversation not found."}), 404

    return jsonify({"conversation": updated}), 200


@conversations_bp.delete("/conversations/<conversation_id>")
def delete_conversation(conversation_id: str):
    """Delete a conversation if owned by the current user."""
    owner_id = get_authenticated_owner_id()
    if owner_id is None:
        return jsonify({"error": "Authentication session required."}), 401

    parsed_id = _parse_uuid(conversation_id)
    if parsed_id is None:
        return jsonify({"error": "Invalid conversation_id format."}), 400

    try:
        deleted = get_conversation_store().delete_conversation(parsed_id, owner_id)
    except ConversationStoreError as exc:
        return jsonify({"error": str(exc)}), 503

    if not deleted:
        return jsonify({"error": "Conversation not found."}), 404

    return jsonify({"deleted": True, "conversation_id": parsed_id}), 200
