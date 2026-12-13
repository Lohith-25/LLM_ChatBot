import { useEffect, useRef, useState } from "react";

export function ChatInput({ onSend, isLoading, error, onClearError, focusSignal }) {
  const [draft, setDraft] = useState("");
  const textareaRef = useRef(null);

  const adjustHeight = (el) => {
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  };

  useEffect(() => {
    textareaRef.current?.focus();
  }, [focusSignal]);

  const submitMessage = async () => {
    const trimmed = draft.trim();
    if (!trimmed || isLoading) {
      return;
    }

    setDraft("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }

    const result = await onSend(trimmed);
    if (result && !result.ok && !result.aborted) {
      setDraft((current) => current || trimmed);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    void submitMessage();
  };

  const handleKeyDown = (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submitMessage();
    }
  };

  const handleChange = (event) => {
    setDraft(event.target.value);
    adjustHeight(event.target);
    if (error) {
      onClearError();
    }
  };

  const canSend = draft.trim().length > 0 && !isLoading;

  return (
    <div className="composer-wrapper">
      {error && (
        <div className="chat-error" role="alert">
          <span className="chat-error__text">{error}</span>
          <button
            type="button"
            className="chat-error__dismiss"
            onClick={onClearError}
            aria-label="Dismiss error"
          >
            ✕
          </button>
        </div>
      )}

      <form className="composer" onSubmit={handleSubmit}>
        <textarea
          ref={textareaRef}
          className="composer__input"
          rows={1}
          value={draft}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          placeholder="Message LLM-Chatbot..."
          aria-label="Chat message input"
          disabled={isLoading}
        />
        <button
          type="submit"
          className="composer__send"
          disabled={!canSend}
          aria-label="Send message"
        >
          {isLoading ? "Sending..." : "Send"}
        </button>
      </form>

      <p className="composer__hint">Press Enter to send · Shift+Enter for a new line</p>
    </div>
  );
}
