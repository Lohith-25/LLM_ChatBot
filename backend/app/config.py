import os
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


class Config:
    """Base application configuration loaded from environment variables."""

    APP_NAME = "LLM-Chatbot"
    APP_VERSION = "0.1.0"
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    PORT = int(os.getenv("BACKEND_PORT", "5000"))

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
