# LLM Chatbot – Gemini Powered AI Assistant

A full-stack conversational AI web application built with **React + Vite** on the frontend and **Python + Flask** on the backend, integrated with the **Google Gemini API** via the official `google-genai` SDK.

---

## 1. Project Overview

**LLM Chatbot** (`LLM-Chatbot`) provides a ChatGPT-style conversational interface backed by a modular Flask REST API. It supports multi-turn conversations in memory, sliding-window context management, configurable assistant behavior via Gemini's `system_instruction`, cached SDK client reuse, strict input/configuration validation, and clean error handling.

---

## 2. Features

- **Real Google Gemini Integration**: Powered by `google-genai` (`gemini-3.5-flash-lite` by default) with cached `genai.Client` reuse across requests.
- **Multi-Turn Conversation Memory**: Assigns a unique UUID (`uuid.uuid4()`) to each conversation and retains isolated per-conversation histories in memory.
- **Sliding Context-Window Management**: Sends only the latest `CONTEXT_WINDOW_MESSAGES` (default `10`, representing 5 complete user–assistant pairs) to Gemini while keeping the full history in memory.
- **Configurable System Prompt / Personality**: Uses `GEMINI_SYSTEM_PROMPT` (or a general-purpose assistant default) passed through Gemini's official `system_instruction` configuration.
- **ChatGPT-Style React Interface**:
  - Welcome screen with starter prompt chips when no messages exist
  - Right-aligned user messages and left-aligned AI responses
  - Auto-resizing input with `Enter` to send and `Shift+Enter` for a new line
  - Typing indicator while waiting for a response and auto-scroll to the latest message
  - **+ New Chat** button to start a fresh conversation
  - Live backend connectivity badge (`GET /api/health`) and dismissible error alerts
- **Hardened Error Handling & Security**: Server-side API key loading from root `.env`, restricted CORS origins, safe HTTP error codes (`400`, `404`, `502`, `503`, `504`), and sanitized JSON error responses without stack trace or secret leakage.

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19, Vite 8, Modern CSS (no Tailwind CSS), Oxlint |
| **Backend** | Python 3, Flask 3.1, Flask-CORS 5.0, python-dotenv 1.0 |
| **AI SDK** | `google-genai` 3.9 (`gemini-3.5-flash-lite`) |
| **Testing** | Python `unittest` (`app.test_client()` + mocked SDK), Oxlint, Vite build |

---

## 4. Architecture and Project Structure

```text
LLM_chatBot/
├── .env.example                           # Environment variable template (placeholders only)
├── .gitignore                             # Excludes .env, .venv, node_modules, dist, logs
├── README.md                              # Project documentation
├── backend/
│   ├── requirements.txt                   # Pinned Python dependencies
│   ├── run.py                             # Flask development server entry point
│   ├── app/
│   │   ├── __init__.py                    # Application factory (create_app), CORS, JSON error handlers
│   │   ├── config.py                      # Loads root .env and defines Config & DEFAULT_SYSTEM_PROMPT
│   │   ├── extensions.py                  # Shared Flask extensions (CORS)
│   │   ├── routes/
│   │   │   ├── __init__.py                # Registers blueprints under /api
│   │   │   ├── health.py                  # GET /api/health
│   │   │   └── chat.py                    # POST /api/chat
│   │   └── services/
│   │       ├── conversation_store.py      # Thread-safe in-memory store & sliding window helpers
│   │       └── gemini_service.py          # Cached genai.Client, GenerateContentConfig, error mapping
│   └── tests/
│       └── test_chat.py                   # Unit & integration tests (memory, window, prompt, security)
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx                        # Main ChatGPT-style layout shell
        ├── main.jsx                       # React root mount
        ├── config/
        │   └── env.js                     # App name and VITE_API_BASE_URL configuration
        ├── services/
        │   ├── chatService.js             # POST /api/chat client & HTTP error mapping
        │   └── healthService.js           # GET /api/health client
        ├── hooks/
        │   ├── useChat.js                 # Conversation state, conversation_id tracking, AbortController
        │   └── useBackendHealth.js        # Backend health polling & manual refresh
        ├── components/
        │   ├── ChatHeader.jsx             # App title, backend status badge, New Chat button
        │   ├── WelcomeScreen.jsx          # Initial empty-state view with starter prompts
        │   ├── MessageList.jsx            # Right/left aligned bubbles, loader, auto-scroll
        │   └── ChatInput.jsx              # Auto-resizing composer, Enter/Shift+Enter, error banner
        └── styles/
            └── global.css                 # Responsive dark UI styles with CSS custom properties
```

### How Core Backend Features Work

- **Conversation Memory (`conversation_store.py`)**:
  - `InMemoryConversationStore` maps each UUID `conversation_id` to a list of official `google.genai.types.Content` objects (`role="user"` and `role="model"`, built with `types.Part.from_text`).
  - Turns are stored atomically **only after** Gemini returns a valid response; failed API requests never leave orphaned user messages or empty conversations in memory.
  - Because storage is in-memory, conversations persist across requests during a backend run and reset when the Flask server restarts.
- **Context-Window Management (`conversation_store.py` & `gemini_service.py`)**:
  - `CONTEXT_WINDOW_MESSAGES` (default `10`) must be a positive, even integer (`validate_context_window`).
  - On each follow-up turn, `slice_context_window` selects only the latest `N` stored messages aligned to complete `(user, model)` pairs and sends them with the new user message, while `InMemoryConversationStore` retains the complete un-truncated history.
- **Configurable System Prompt (`config.py` & `gemini_service.py`)**:
  - `Config.GEMINI_SYSTEM_PROMPT` reads `GEMINI_SYSTEM_PROMPT` from `.env` or falls back to `DEFAULT_SYSTEM_PROMPT` (friendly, professional, clear explanations adapted to the user's level, and avoiding fabricated facts).
  - `generate_gemini_response` passes this string via `types.GenerateContentConfig(max_output_tokens=..., system_instruction=...)`.

---

## 5. Prerequisites

- **Python** 3.10+ (tested on Python 3.13)
- **Node.js** 18+ and **npm** (tested on Node.js 22 / npm 10)
- A **Google Gemini API key** from [Google AI Studio](https://aistudio.google.com/)

---

## 6. Backend Installation and Setup

From the project root (`d:\LLM_chatBot`):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(On macOS/Linux, use `source .venv/bin/activate` and `pip install -r requirements.txt`.)*

---

## 7. Frontend Installation and Setup

From the project root (`d:\LLM_chatBot`):

```powershell
cd frontend
npm install
```

---

## 8. Environment Variable Configuration

Create a `.env` file in the **project root** (`d:\LLM_chatBot\.env`) by copying `.env.example`:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set your actual `GEMINI_API_KEY`:

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *(required)* | Google Gemini API key (placeholder values are rejected with HTTP `503`) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID passed to `generate_content` |
| `GEMINI_MAX_OUTPUT_TOKENS` | `512` | Positive integer cap passed via `GenerateContentConfig.max_output_tokens` |
| `GEMINI_TIMEOUT_SECONDS` | `60` | Positive integer request timeout (in seconds, converted to ms for the SDK; `attempts=1`, no retries) |
| `CONTEXT_WINDOW_MESSAGES` | `10` | Positive **even** integer controlling how many recent history messages are sent to Gemini |
| `GEMINI_SYSTEM_PROMPT` | `DEFAULT_SYSTEM_PROMPT` | Optional custom assistant instruction passed via `system_instruction` |
| `FLASK_DEBUG` | `false` | Enables/disables Flask debug mode |
| `BACKEND_PORT` | `5000` | Port used by `backend/run.py` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed origins for `/api/*` (wildcard `*` is disallowed) |

Optional frontend environment variable (configured in `frontend/.env` if targeting a non-default backend URL):
- `VITE_API_BASE_URL` (defaults to `http://localhost:5000`)

---

## 9. How to Run the Application

Run the backend and frontend in separate terminals:

**Terminal 1 – Start the Flask Backend** (default `http://localhost:5000`):
```powershell
cd d:\LLM_chatBot\backend
.\.venv\Scripts\python.exe run.py
```

**Terminal 2 – Start the React Frontend** (default `http://localhost:5173`):
```powershell
cd d:\LLM_chatBot\frontend
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## 10. API Endpoint Documentation

### `GET /api/health`

Checks backend readiness.

**Response (`200 OK`)**:
```json
{
  "status": "ok",
  "app": "LLM-Chatbot",
  "version": "0.1.0"
}
```

---

### `POST /api/chat`

Sends a user message to Gemini, optionally continuing an existing conversation.

**Request Body (`application/json`)**:
```json
{
  "conversation_id": "optional-uuid-string",
  "message": "Hello, explain REST APIs simply."
}
```
- `message` *(required)*: Non-empty string.
- `conversation_id` *(optional)*: Existing conversation UUID. Omit or pass `null` to start a new conversation.

**Success Response (`200 OK`)**:
```json
{
  "conversation_id": "99771bf7-aaf4-46a6-835f-ee51711b21f2",
  "response": "An API is like a messenger..."
}
```

**Error Responses**:

| Status | Cause | Example Response |
|---|---|---|
| `400 Bad Request` | Invalid JSON, missing/blank/non-string `message`, or invalid `conversation_id` | `{"error": "Field 'message' is required and must be a non-empty string."}` |
| `404 Not Found` | Well-formed UUID `conversation_id` does not exist in memory | `{"error": "Conversation not found."}` |
| `502 Bad Gateway` | Upstream Gemini API error, empty output, or unexpected failure | `{"error": "Failed to generate a response from the Gemini API."}` |
| `503 Service Unavailable` | Missing/placeholder `GEMINI_API_KEY` or invalid Gemini/window config | `{"error": "GEMINI_API_KEY is not configured."}` |
| `504 Gateway Timeout` | Gemini request exceeded `GEMINI_TIMEOUT_SECONDS` | `{"error": "Gemini API request timed out after 60 seconds."}` |

---

## 11. Testing Instructions

### Backend Unit & Integration Tests
Runs 18 `unittest` cases covering health check, UUID creation, input/ID validation, multi-turn SDK history, sliding context window (`<10`, `10`, `>10`, pair integrity), system prompt configuration, CORS, and error/security handling (with mocked `genai.Client`):

```powershell
cd d:\LLM_chatBot\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Frontend Lint and Production Build

```powershell
cd d:\LLM_chatBot\frontend
npm run lint
npm run build
```

---

## 12. Security Considerations

- **API Key Isolation**: `GEMINI_API_KEY` is read solely on the backend from root `.env`, never committed (`.env` and `.env.*` are listed in `.gitignore`, while `.env.example` contains placeholders only), and never returned in API responses or logs.
- **No Stack Trace Leakage**: Global Flask error handlers (`HTTPException`, `Exception`) return sanitized JSON responses, and service logs record only exception class names rather than tracebacks or raw credentials.
- **CORS Restriction**: `/api/*` endpoints accept requests only from explicitly configured `CORS_ORIGINS`, filtering out wildcard `*`.
- **Production Hardening Notes**:
  - Run behind a production WSGI server (e.g., Gunicorn or Waitress) and HTTPS reverse proxy rather than Flask's development server (`run.py`), with `FLASK_DEBUG=false`.
  - Add authentication, rate limiting, a maximum message character limit, and conversation eviction or persistent storage if deploying publicly.
