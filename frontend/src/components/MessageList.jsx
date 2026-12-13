import { useEffect, useRef } from "react";

export function MessageList({ messages, isLoading }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  return (
    <div className="message-list" role="log" aria-live="polite" aria-label="Conversation">
      {messages.map((msg) => {
        const isUser = msg.role === "user";
        return (
          <div
            key={msg.id}
            className={`message-row ${isUser ? "message-row--user" : "message-row--assistant"}`}
          >
            {!isUser && (
              <div className="message-avatar" aria-hidden="true">
                AI
              </div>
            )}
            <div
              className={`message-bubble ${
                isUser ? "message-bubble--user" : "message-bubble--assistant"
              }`}
            >
              <div className="message-content">{msg.content}</div>
            </div>
          </div>
        );
      })}

      {isLoading && (
        <div className="message-row message-row--assistant">
          <div className="message-avatar" aria-hidden="true">
            AI
          </div>
          <div className="message-bubble message-bubble--assistant message-bubble--loading">
            <div className="typing-indicator" aria-label="Gemini is generating a response">
              <span className="typing-dot" />
              <span className="typing-dot" />
              <span className="typing-dot" />
            </div>
          </div>
        </div>
      )}

      <div ref={bottomRef} className="message-list__anchor" />
    </div>
  );
}
