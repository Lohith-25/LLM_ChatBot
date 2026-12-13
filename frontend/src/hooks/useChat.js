import { useCallback, useEffect, useRef, useState } from "react";
import { sendChatMessage } from "../services/chatService";
import {
  deleteConversation,
  ensureSession,
  getConversation,
  listConversations,
  renameConversation,
} from "../services/conversationService";

function createMessageId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function mapStoredMessages(storedMessages = []) {
  return storedMessages.map((item, idx) => ({
    id: `${item.timestamp || "msg"}-${idx}`,
    role: item.role === "model" ? "assistant" : "user",
    content: item.content,
    timestamp: item.timestamp,
  }));
}

/**
 * Manages multi-turn chat, persistent conversation list, search, rename, delete, and restore.
 */
export function useChat() {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isHistoryLoading, setIsHistoryLoading] = useState(true);
  const [isConversationLoading, setIsConversationLoading] = useState(false);
  const [error, setError] = useState(null);
  const [historyError, setHistoryError] = useState(null);

  const chatAbortRef = useRef(null);
  const historyAbortRef = useRef(null);
  const sessionReadyRef = useRef(false);

  const fetchHistory = useCallback(async (query = "") => {
    historyAbortRef.current?.abort();
    const controller = new AbortController();
    historyAbortRef.current = controller;

    try {
      if (!sessionReadyRef.current) {
        await ensureSession(controller.signal);
        sessionReadyRef.current = true;
      }
      const items = await listConversations(query, controller.signal);
      setConversations(items);
      setHistoryError(null);
    } catch (err) {
      if (err.name === "AbortError") {
        return;
      }
      setHistoryError(err.message || "Unable to load conversation history.");
    } finally {
      if (historyAbortRef.current === controller) {
        historyAbortRef.current = null;
        setIsHistoryLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      void fetchHistory(searchQuery);
    }, searchQuery ? 180 : 0);

    return () => {
      clearTimeout(timer);
    };
  }, [fetchHistory, searchQuery]);

  useEffect(() => {
    return () => {
      chatAbortRef.current?.abort();
      historyAbortRef.current?.abort();
    };
  }, []);

  const upsertSidebarSummary = useCallback((id, title) => {
    const now = new Date().toISOString();
    setConversations((prev) => {
      const existing = prev.find((item) => item.conversation_id === id);
      const updatedItem = existing
        ? {
            ...existing,
            title: title || existing.title,
            updated_at: now,
            message_count: (existing.message_count || 0) + 2,
          }
        : {
            conversation_id: id,
            title: title || "New Chat",
            created_at: now,
            updated_at: now,
            message_count: 2,
          };
      return [updatedItem, ...prev.filter((item) => item.conversation_id !== id)];
    });
  }, []);

  const sendMessage = useCallback(
    async (rawText) => {
      const trimmed = rawText.trim();
      if (!trimmed || isLoading || isConversationLoading) {
        return { ok: false, aborted: true };
      }

      chatAbortRef.current?.abort();
      const controller = new AbortController();
      chatAbortRef.current = controller;

      const userMessage = {
        id: createMessageId(),
        role: "user",
        content: trimmed,
      };

      setError(null);
      setIsLoading(true);
      setMessages((prev) => [...prev, userMessage]);

      try {
        if (!sessionReadyRef.current) {
          await ensureSession(controller.signal);
          sessionReadyRef.current = true;
        }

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

        if (!searchQuery.trim()) {
          upsertSidebarSummary(data.conversation_id, data.title);
        } else {
          void fetchHistory(searchQuery);
        }

        return { ok: true, aborted: false };
      } catch (err) {
        if (err.name === "AbortError") {
          return { ok: false, aborted: true };
        }
        setMessages((prev) => prev.filter((msg) => msg.id !== userMessage.id));
        setError(err.message || "Something went wrong. Please try again.");
        return { ok: false, aborted: false };
      } finally {
        if (chatAbortRef.current === controller) {
          chatAbortRef.current = null;
          setIsLoading(false);
        }
      }
    },
    [conversationId, fetchHistory, isConversationLoading, isLoading, searchQuery, upsertSidebarSummary]
  );

  const selectConversation = useCallback(
    async (targetId) => {
      if (!targetId || targetId === conversationId) {
        return;
      }

      chatAbortRef.current?.abort();
      const controller = new AbortController();
      chatAbortRef.current = controller;

      setError(null);
      setIsLoading(false);
      setIsConversationLoading(true);

      try {
        const detail = await getConversation(targetId, controller.signal);
        setConversationId(detail.conversation_id);
        setMessages(mapStoredMessages(detail.messages));
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setError(err.message || "Failed to load conversation.");
      } finally {
        if (chatAbortRef.current === controller) {
          chatAbortRef.current = null;
          setIsConversationLoading(false);
        }
      }
    },
    [conversationId]
  );

  const handleRenameConversation = useCallback(async (targetId, newTitle) => {
    const trimmed = newTitle.trim();
    if (!trimmed) {
      return false;
    }

    try {
      const updated = await renameConversation(targetId, trimmed);
      setConversations((prev) =>
        prev.map((item) =>
          item.conversation_id === targetId
            ? { ...item, title: updated.title, updated_at: updated.updated_at }
            : item
        )
      );
      setHistoryError(null);
      return true;
    } catch (err) {
      setHistoryError(err.message || "Failed to rename conversation.");
      return false;
    }
  }, []);

  const handleDeleteConversation = useCallback(
    async (targetId) => {
      try {
        await deleteConversation(targetId);
        setConversations((prev) => prev.filter((item) => item.conversation_id !== targetId));
        if (targetId === conversationId) {
          chatAbortRef.current?.abort();
          chatAbortRef.current = null;
          setConversationId(null);
          setMessages([]);
          setError(null);
          setIsLoading(false);
        }
        setHistoryError(null);
        return true;
      } catch (err) {
        setHistoryError(err.message || "Failed to delete conversation.");
        return false;
      }
    },
    [conversationId]
  );

  const startNewChat = useCallback(() => {
    chatAbortRef.current?.abort();
    chatAbortRef.current = null;
    setMessages([]);
    setConversationId(null);
    setError(null);
    setIsLoading(false);
    setIsConversationLoading(false);
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const refreshHistory = useCallback(() => {
    void fetchHistory(searchQuery);
  }, [fetchHistory, searchQuery]);

  return {
    messages,
    conversationId,
    conversations,
    searchQuery,
    setSearchQuery,
    isLoading,
    isHistoryLoading,
    isConversationLoading,
    error,
    historyError,
    sendMessage,
    selectConversation,
    renameConversation: handleRenameConversation,
    deleteConversation: handleDeleteConversation,
    startNewChat,
    clearError,
    refreshHistory,
  };
}
