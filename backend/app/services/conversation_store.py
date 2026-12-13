import threading
import uuid
from typing import Optional, Sequence

from google.genai import types

DEFAULT_CONTEXT_WINDOW_MESSAGES = 10


def build_content(role: str, text: str) -> types.Content:
    """Construct an official google-genai Content turn."""
    return types.Content(
        role=role,
        parts=[types.Part.from_text(text=text)],
    )


def validate_context_window(window_size: object) -> int:
    """Validate that the sliding window size is a positive even integer."""
    if isinstance(window_size, bool):
        raise ValueError("CONTEXT_WINDOW_MESSAGES must be a positive even integer.")
    if isinstance(window_size, float) and not window_size.is_integer():
        raise ValueError("CONTEXT_WINDOW_MESSAGES must be a positive even integer.")

    try:
        parsed = int(window_size)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError("CONTEXT_WINDOW_MESSAGES must be a positive even integer.") from exc

    if parsed <= 0 or parsed % 2 != 0:
        raise ValueError("CONTEXT_WINDOW_MESSAGES must be a positive even integer.")

    return parsed


def slice_context_window(
    history: Sequence[types.Content],
    window_size: int = DEFAULT_CONTEXT_WINDOW_MESSAGES,
) -> list[types.Content]:
    """Return the latest window_size messages aligned to complete user-model pairs."""
    validated_size = validate_context_window(window_size)
    if not history:
        return []

    window = list(history[-validated_size:])

    # Ensure the window always starts on a user turn and contains complete (user, model) pairs
    while window and window[0].role != "user":
        window.pop(0)
    if len(window) % 2 != 0:
        window.pop()

    return window


class InMemoryConversationStore:
    """Thread-safe in-memory store mapping conversation IDs to Gemini Content histories."""

    def __init__(self) -> None:
        self._conversations: dict[str, list[types.Content]] = {}
        self._lock = threading.Lock()

    def exists(self, conversation_id: str) -> bool:
        """Return whether a conversation ID exists in memory."""
        with self._lock:
            return conversation_id in self._conversations

    def get_history(self, conversation_id: str) -> Optional[list[types.Content]]:
        """Return a shallow copy of the full conversation history, or None if not found."""
        with self._lock:
            history = self._conversations.get(conversation_id)
            if history is None:
                return None
            return list(history)

    def get_windowed_history(
        self,
        conversation_id: str,
        window_size: int = DEFAULT_CONTEXT_WINDOW_MESSAGES,
    ) -> Optional[list[types.Content]]:
        """Return the latest complete user-model pairs within window_size, or None if missing."""
        validated_size = validate_context_window(window_size)
        history = self.get_history(conversation_id)
        if history is None:
            return None
        return slice_context_window(history, validated_size)

    def create_with_turn(self, user_message: str, model_response: str) -> str:
        """Create a new conversation with a unique UUID and store its initial turn."""
        conversation_id = str(uuid.uuid4())
        turns = [
            build_content("user", user_message),
            build_content("model", model_response),
        ]
        with self._lock:
            while conversation_id in self._conversations:
                conversation_id = str(uuid.uuid4())
            self._conversations[conversation_id] = turns
        return conversation_id

    def append_turn(self, conversation_id: str, user_message: str, model_response: str) -> bool:
        """Append a user/model turn to an existing conversation. Returns False if missing."""
        turns = [
            build_content("user", user_message),
            build_content("model", model_response),
        ]
        with self._lock:
            history = self._conversations.get(conversation_id)
            if history is None:
                return False
            history.extend(turns)
            return True

    def clear(self) -> None:
        """Remove all stored conversations (primarily for test isolation)."""
        with self._lock:
            self._conversations.clear()


conversation_store = InMemoryConversationStore()
