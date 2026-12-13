import { APP_CONFIG } from "../config/env";

const STATUS_LABELS = {
  checking: "Checking...",
  connected: "Connected",
  disconnected: "Offline",
};

export function ChatHeader({ healthStatus, onRetryHealth, onNewChat, hasMessages }) {
  return (
    <header className="chat-header">
      <div className="chat-header__brand">
        <div className="chat-header__logo" aria-hidden="true">
          AI
        </div>
        <div>
          <h1 className="chat-header__title">{APP_CONFIG.appName}</h1>
          <span className="chat-header__subtitle">Powered by Gemini</span>
        </div>
      </div>

      <div className="chat-header__actions">
        <button
          type="button"
          className={`status-badge status-badge--compact status-badge--${healthStatus}`}
          onClick={onRetryHealth}
          title="Click to refresh backend connection status"
        >
          <span className="status-badge__dot" aria-hidden="true" />
          <span>Backend: {STATUS_LABELS[healthStatus]}</span>
        </button>

        <button
          type="button"
          className="btn-new-chat"
          onClick={onNewChat}
          disabled={!hasMessages}
        >
          + New Chat
        </button>
      </div>
    </header>
  );
}
