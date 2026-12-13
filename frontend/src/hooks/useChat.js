import { useCallback, useEffect, useRef, useState } from "react";
import { sendChatMessage } from "../services/chatService";

function createMessageId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

/**
 * Manages multi-turn chat state and preserves conversation_id across requests.
 */
export function useChat() {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const abortControllerRef = useRef(null);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  const sendMessage = useCallback(
    async (rawText) => {
      const trimmed = rawText.trim();
      if (!trimmed || isLoading) {
        return { ok: false, aborted: true };
      }

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      const userMessage = {
        id: createMessageId(),
        role: "user",
        content: trimmed,
      };

      setError(null);
      setIsLoading(true);
      setMessages((prev) => [...prev, userMessage]);

      try {
        const data = await sendChatMessage({
          message: trimmed,
          conversationId,
          signal: controller.signal,
        });

        setConversationId(data.conversation_id);
        setMessages((prev) => [
          ...prev,
          {
            id: createMessageId(),
            role: "assistant",
            content: data.response,
          },
        ]);
        return { ok: true, aborted: false };
      } catch (err) {
        if (err.name === "AbortError") {
          return { ok: false, aborted: true };
        }
        // Keep UI aligned with backend memory (failed turns are not persisted on server)
        setMessages((prev) => prev.filter((msg) => msg.id !== userMessage.id));
        setError(err.message || "Something went wrong. Please try again.");
        return { ok: false, aborted: false };
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
          setIsLoading(false);
        }
      }
    },
    [conversationId, isLoading]
  );

  const startNewChat = useCallback(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setMessages([]);
    setConversationId(null);
    setError(null);
    setIsLoading(false);
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  return {
    messages,
    conversationId,
    isLoading,
    error,
    sendMessage,
    startNewChat,
    clearError,
  };
}
