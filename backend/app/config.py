import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from the project root .env file if present
ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

DEFAULT_SYSTEM_PROMPT = (
    "You are a friendly, professional, clear, and helpful general-purpose AI assistant. "
    "Handle programming, technical, educational, and general questions accurately. "
    "Explain complex topics in simple language and adapt your explanations to the user's level. "
    "Do not invent facts; if you are uncertain or do not know, clearly say so."
)

PLACEHOLDER_SECRET_KEY = "replace_with_a_long_random_secret_key"


def _resolve_secret_key() -> str:
    raw = os.getenv("FLASK_SECRET_KEY", "").strip()
    if not raw or raw == PLACEHOLDER_SECRET_KEY:
        return secrets.token_hex(32)
    return raw


class Config:
    """Base application configuration loaded from environment variables."""

    APP_NAME = "LLM-Chatbot"
    APP_VERSION = "0.1.0"
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    PORT = int(os.getenv("BACKEND_PORT", "5000"))

    # Signed HttpOnly session cookie settings for private conversation ownership
    SECRET_KEY = _resolve_secret_key()
    SESSION_COOKIE_NAME = "llm_chatbot_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)

    # Comma-separated list of allowed frontend origins (wildcard '*' disallowed)
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip() and origin.strip() != "*"
    ]

    # Google Gemini configuration
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = (
        os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite"
    )
    GEMINI_MAX_OUTPUT_TOKENS = int(
        os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "512").strip() or "512"
    )
    GEMINI_TIMEOUT_SECONDS = int(
        os.getenv("GEMINI_TIMEOUT_SECONDS", "60").strip() or "60"
    )
    CONTEXT_WINDOW_MESSAGES = int(
        os.getenv("CONTEXT_WINDOW_MESSAGES", "10").strip() or "10"
    )
    GEMINI_SYSTEM_PROMPT = (
        os.getenv("GEMINI_SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT).strip()
        or DEFAULT_SYSTEM_PROMPT
    )

    # MongoDB Atlas persistence configuration
    MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
    MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "llm_chatbot").strip() or "llm_chatbot"
    MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION", "conversations").strip() or "conversations"
