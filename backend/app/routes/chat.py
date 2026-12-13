import uuid

from flask import Blueprint, jsonify, request

from app.services.conversation_store import conversation_store
from app.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
    GeminiTimeoutError,
    generate_gemini_response,
    resolve_context_window_size,
)

chat_bp = Blueprint("chat", __name__)


@chat_bp.post("/chat")
def chat():
    """Accept a user message (and optional conversation_id) and return a Gemini response."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a valid JSON object."}), 400

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return (
            jsonify({"error": "Field 'message' is required and must be a non-empty string."}),
            400,
        )
    cleaned_message = message.strip()

    try:
        window_size = resolve_context_window_size()
    except GeminiConfigurationError as exc:
        return jsonify({"error": str(exc)}), 503

    raw_conversation_id = payload.get("conversation_id")
    conversation_id = None
    history = []

    if raw_conversation_id is not None:
        if not isinstance(raw_conversation_id, str) or not raw_conversation_id.strip():
            return (
                jsonify({"error": "Field 'conversation_id' must be a valid UUID string."}),
                400,
            )
        try:
            conversation_id = str(uuid.UUID(raw_conversation_id.strip()))
        except ValueError:
            return (
                jsonify({"error": "Field 'conversation_id' must be a valid UUID string."}),
                400,
            )

        history = conversation_store.get_windowed_history(conversation_id, window_size)
        if history is None:
            return jsonify({"error": "Conversation not found."}), 404

    try:
        reply = generate_gemini_response(
            cleaned_message,
            history=history,
            context_window_messages=window_size,
        )
    except GeminiConfigurationError as exc:
        return jsonify({"error": str(exc)}), 503
    except GeminiTimeoutError as exc:
        return jsonify({"error": str(exc)}), 504
    except GeminiServiceError as exc:
        return jsonify({"error": str(exc)}), 502

    if conversation_id is None:
        conversation_id = conversation_store.create_with_turn(cleaned_message, reply)
    else:
        conversation_store.append_turn(conversation_id, cleaned_message, reply)

    return jsonify({"conversation_id": conversation_id, "response": reply}), 200
