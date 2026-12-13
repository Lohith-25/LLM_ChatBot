import atexit
import logging
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

from flask import current_app, has_app_context
from google.genai import types
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

DEFAULT_CONTEXT_WINDOW_MESSAGES = 10
DEFAULT_CONVERSATION_TITLE = "New Chat"
MAX_TITLE_LENGTH = 60
PLACEHOLDER_MONGODB_URI = "mongodb+srv://username:password@cluster.mongodb.net/?retryWrites=true&w=majority"


class ConversationStoreError(Exception):
    """Raised when persistent conversation storage cannot complete an operation."""


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def generate_conversation_title(first_message: str) -> str:
    """Derive a concise conversation title from the first user message."""
    normalized = " ".join((first_message or "").split())
    if not normalized:
        return DEFAULT_CONVERSATION_TITLE
    if len(normalized) <= MAX_TITLE_LENGTH:
        return normalized
    clipped = normalized[: MAX_TITLE_LENGTH - 3].rsplit(" ", 1)[0].strip()
    if len(clipped) < 12:
        clipped = normalized[: MAX_TITLE_LENGTH - 3].strip()
    return f"{clipped}..."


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


def _to_summary(doc: dict[str, Any]) -> dict[str, Any]:
    """Convert an internal conversation record into a public summary dict (never exposing owner_id)."""
    messages = doc.get("messages", [])
    return {
        "conversation_id": doc["conversation_id"],
        "title": doc.get("title", DEFAULT_CONVERSATION_TITLE),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "message_count": len(messages),
    }


def _to_detail(doc: dict[str, Any]) -> dict[str, Any]:
    """Convert an internal conversation record into a full public dict (never exposing owner_id)."""
    messages = [
        {
            "role": m["role"],
            "content": m["content"],
            "timestamp": m["timestamp"],
        }
        for m in doc.get("messages", [])
    ]
    return {
        "conversation_id": doc["conversation_id"],
        "title": doc.get("title", DEFAULT_CONVERSATION_TITLE),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "messages": messages,
    }


class InMemoryConversationStore:
    """Thread-safe in-memory store with per-owner isolation, titles, and timestamps."""

    def __init__(self) -> None:
        self._conversations: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def list_conversations(
        self,
        owner_id: str,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        query = (search or "").strip().lower()
        with self._lock:
            matching = [
                doc
                for doc in self._conversations.values()
                if doc["owner_id"] == owner_id
                and (not query or query in doc.get("title", "").lower())
            ]
            matching.sort(key=lambda d: d["updated_at"], reverse=True)
            return [_to_summary(doc) for doc in matching]

    def get_conversation(self, conversation_id: str, owner_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            doc = self._conversations.get(conversation_id)
            if doc is None or doc["owner_id"] != owner_id:
                return None
            return _to_detail(doc)

    def get_history(self, conversation_id: str, owner_id: str) -> Optional[list[types.Content]]:
        with self._lock:
            doc = self._conversations.get(conversation_id)
            if doc is None or doc["owner_id"] != owner_id:
                return None
            return [build_content(m["role"], m["content"]) for m in doc["messages"]]

    def get_windowed_history(
        self,
        conversation_id: str,
        owner_id: str,
        window_size: int = DEFAULT_CONTEXT_WINDOW_MESSAGES,
    ) -> Optional[list[types.Content]]:
        validated_size = validate_context_window(window_size)
        history = self.get_history(conversation_id, owner_id)
        if history is None:
            return None
        return slice_context_window(history, validated_size)

    def create_empty(self, owner_id: str, title: Optional[str] = None) -> dict[str, Any]:
        conversation_id = str(uuid.uuid4())
        now = utc_now_iso()
        clean_title = (title or "").strip() or DEFAULT_CONVERSATION_TITLE
        doc = {
            "conversation_id": conversation_id,
            "owner_id": owner_id,
            "title": clean_title[:MAX_TITLE_LENGTH],
            "messages": [],
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            while conversation_id in self._conversations:
                conversation_id = str(uuid.uuid4())
            doc["conversation_id"] = conversation_id
            self._conversations[conversation_id] = doc
            return _to_detail(doc)

    def create_with_turn(
        self,
        owner_id: str,
        user_message: str,
        model_response: str,
    ) -> dict[str, Any]:
        conversation_id = str(uuid.uuid4())
        now = utc_now_iso()
        doc = {
            "conversation_id": conversation_id,
            "owner_id": owner_id,
            "title": generate_conversation_title(user_message),
            "messages": [
                {"role": "user", "content": user_message, "timestamp": now},
                {"role": "model", "content": model_response, "timestamp": now},
            ],
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            while conversation_id in self._conversations:
                conversation_id = str(uuid.uuid4())
            doc["conversation_id"] = conversation_id
            self._conversations[conversation_id] = doc
            return _to_summary(doc)

    def append_turn(
        self,
        conversation_id: str,
        owner_id: str,
        user_message: str,
        model_response: str,
    ) -> Optional[dict[str, Any]]:
        now = utc_now_iso()
        turns = [
            {"role": "user", "content": user_message, "timestamp": now},
            {"role": "model", "content": model_response, "timestamp": now},
        ]
        with self._lock:
            doc = self._conversations.get(conversation_id)
            if doc is None or doc["owner_id"] != owner_id:
                return None
            if not doc["messages"] and doc.get("title") == DEFAULT_CONVERSATION_TITLE:
                doc["title"] = generate_conversation_title(user_message)
            doc["messages"].extend(turns)
            doc["updated_at"] = now
            return _to_summary(doc)

    def rename_conversation(
        self,
        conversation_id: str,
        owner_id: str,
        new_title: str,
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            doc = self._conversations.get(conversation_id)
            if doc is None or doc["owner_id"] != owner_id:
                return None
            doc["title"] = new_title
            doc["updated_at"] = utc_now_iso()
            return _to_summary(doc)

    def delete_conversation(self, conversation_id: str, owner_id: str) -> bool:
        with self._lock:
            doc = self._conversations.get(conversation_id)
            if doc is None or doc["owner_id"] != owner_id:
                return False
            del self._conversations[conversation_id]
            return True

    def clear(self) -> None:
        with self._lock:
            self._conversations.clear()


class MongoConversationStore:
    """MongoDB Atlas persistent store with per-owner isolation, titles, and timestamps."""

    def __init__(
        self,
        mongodb_uri: str,
        db_name: str,
        collection_name: str,
        *,
        client: Optional[MongoClient] = None,
    ) -> None:
        self._client = client or MongoClient(
            mongodb_uri,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=10000,
        )
        self._collection = self._client[db_name][collection_name]
        self._indexes_ready = False
        self._index_lock = threading.Lock()

    def _ensure_indexes(self) -> None:
        if self._indexes_ready:
            return
        with self._index_lock:
            if self._indexes_ready:
                return
            try:
                self._collection.create_index([("conversation_id", ASCENDING)], unique=True)
                self._collection.create_index(
                    [("owner_id", ASCENDING), ("updated_at", DESCENDING)]
                )
                self._indexes_ready = True
            except PyMongoError as exc:
                logger.error("Failed to initialize MongoDB indexes: %s", type(exc).__name__)
                raise ConversationStoreError(
                    "Conversation storage is temporarily unavailable."
                ) from exc

    def list_conversations(
        self,
        owner_id: str,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        self._ensure_indexes()
        query: dict[str, Any] = {"owner_id": owner_id}
        cleaned_search = (search or "").strip()
        if cleaned_search:
            query["title"] = {"$regex": re.escape(cleaned_search), "$options": "i"}

        try:
            cursor = self._collection.find(
                query,
                {"_id": 0, "owner_id": 0},
            ).sort("updated_at", DESCENDING)
            return [_to_summary(doc) for doc in cursor]
        except PyMongoError as exc:
            logger.error("MongoDB list_conversations failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def get_conversation(self, conversation_id: str, owner_id: str) -> Optional[dict[str, Any]]:
        self._ensure_indexes()
        try:
            doc = self._collection.find_one(
                {"conversation_id": conversation_id, "owner_id": owner_id},
                {"_id": 0, "owner_id": 0},
            )
            return _to_detail(doc) if doc else None
        except PyMongoError as exc:
            logger.error("MongoDB get_conversation failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def get_history(self, conversation_id: str, owner_id: str) -> Optional[list[types.Content]]:
        detail = self.get_conversation(conversation_id, owner_id)
        if detail is None:
            return None
        return [build_content(m["role"], m["content"]) for m in detail["messages"]]

    def get_windowed_history(
        self,
        conversation_id: str,
        owner_id: str,
        window_size: int = DEFAULT_CONTEXT_WINDOW_MESSAGES,
    ) -> Optional[list[types.Content]]:
        validated_size = validate_context_window(window_size)
        history = self.get_history(conversation_id, owner_id)
        if history is None:
            return None
        return slice_context_window(history, validated_size)

    def create_empty(self, owner_id: str, title: Optional[str] = None) -> dict[str, Any]:
        self._ensure_indexes()
        conversation_id = str(uuid.uuid4())
        now = utc_now_iso()
        clean_title = (title or "").strip() or DEFAULT_CONVERSATION_TITLE
        doc = {
            "conversation_id": conversation_id,
            "owner_id": owner_id,
            "title": clean_title[:MAX_TITLE_LENGTH],
            "messages": [],
            "created_at": now,
            "updated_at": now,
        }
        try:
            self._collection.insert_one(dict(doc))
            return _to_detail(doc)
        except PyMongoError as exc:
            logger.error("MongoDB create_empty failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def create_with_turn(
        self,
        owner_id: str,
        user_message: str,
        model_response: str,
    ) -> dict[str, Any]:
        self._ensure_indexes()
        conversation_id = str(uuid.uuid4())
        now = utc_now_iso()
        doc = {
            "conversation_id": conversation_id,
            "owner_id": owner_id,
            "title": generate_conversation_title(user_message),
            "messages": [
                {"role": "user", "content": user_message, "timestamp": now},
                {"role": "model", "content": model_response, "timestamp": now},
            ],
            "created_at": now,
            "updated_at": now,
        }
        try:
            self._collection.insert_one(dict(doc))
            return _to_summary(doc)
        except PyMongoError as exc:
            logger.error("MongoDB create_with_turn failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def append_turn(
        self,
        conversation_id: str,
        owner_id: str,
        user_message: str,
        model_response: str,
    ) -> Optional[dict[str, Any]]:
        self._ensure_indexes()
        now = utc_now_iso()
        turns = [
            {"role": "user", "content": user_message, "timestamp": now},
            {"role": "model", "content": model_response, "timestamp": now},
        ]
        try:
            existing = self._collection.find_one(
                {"conversation_id": conversation_id, "owner_id": owner_id},
                {"_id": 0, "title": 1, "messages": 1},
            )
            if existing is None:
                return None

            update_set: dict[str, Any] = {"updated_at": now}
            if (
                not existing.get("messages")
                and existing.get("title") == DEFAULT_CONVERSATION_TITLE
            ):
                update_set["title"] = generate_conversation_title(user_message)

            updated = self._collection.find_one_and_update(
                {"conversation_id": conversation_id, "owner_id": owner_id},
                {"$push": {"messages": {"$each": turns}}, "$set": update_set},
                projection={"_id": 0, "owner_id": 0},
                return_document=True,
            )
            return _to_summary(updated) if updated else None
        except PyMongoError as exc:
            logger.error("MongoDB append_turn failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def rename_conversation(
        self,
        conversation_id: str,
        owner_id: str,
        new_title: str,
    ) -> Optional[dict[str, Any]]:
        self._ensure_indexes()
        try:
            updated = self._collection.find_one_and_update(
                {"conversation_id": conversation_id, "owner_id": owner_id},
                {"$set": {"title": new_title, "updated_at": utc_now_iso()}},
                projection={"_id": 0, "owner_id": 0},
                return_document=True,
            )
            return _to_summary(updated) if updated else None
        except PyMongoError as exc:
            logger.error("MongoDB rename_conversation failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def delete_conversation(self, conversation_id: str, owner_id: str) -> bool:
        self._ensure_indexes()
        try:
            result = self._collection.delete_one(
                {"conversation_id": conversation_id, "owner_id": owner_id}
            )
            return result.deleted_count > 0
        except PyMongoError as exc:
            logger.error("MongoDB delete_conversation failed: %s", type(exc).__name__)
            raise ConversationStoreError(
                "Conversation storage is temporarily unavailable."
            ) from exc

    def close(self) -> None:
        self._client.close()


_in_memory_store = InMemoryConversationStore()
_mongo_store_cache: dict[tuple[str, str, str], MongoConversationStore] = {}
_store_lock = threading.Lock()


def get_conversation_store() -> InMemoryConversationStore | MongoConversationStore:
    """Return MongoConversationStore when MONGODB_URI is configured, else InMemoryConversationStore."""
    config = current_app.config if has_app_context() else {}
    uri = (config.get("MONGODB_URI") or "").strip()
    if not uri or uri == PLACEHOLDER_MONGODB_URI:
        return _in_memory_store

    db_name = (config.get("MONGODB_DB_NAME") or "llm_chatbot").strip() or "llm_chatbot"
    collection_name = (
        config.get("MONGODB_COLLECTION") or "conversations"
    ).strip() or "conversations"
    cache_key = (uri, db_name, collection_name)

    with _store_lock:
        store = _mongo_store_cache.get(cache_key)
        if store is None:
            store = MongoConversationStore(uri, db_name, collection_name)
            _mongo_store_cache[cache_key] = store
        return store


def clear_conversation_stores() -> None:
    """Clear in-memory store and close cached MongoDB clients (for tests and shutdown)."""
    _in_memory_store.clear()
    with _store_lock:
        stores = list(_mongo_store_cache.values())
        _mongo_store_cache.clear()
    for store in stores:
        try:
            store.close()
        except Exception as exc:
            logger.debug("Ignoring error closing Mongo client: %s", type(exc).__name__)


atexit.register(clear_conversation_stores)

# Backward-compatible alias used in unit tests
conversation_store = _in_memory_store
