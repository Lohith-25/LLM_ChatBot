import { APP_CONFIG } from "../config/env";

async function apiRequest(path, options = {}) {
  let response;
  try {
    response = await fetch(`${APP_CONFIG.apiBaseUrl}${path}`, {
      credentials: "include",
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.headers || {}),
      },
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw err;
    }
    throw new Error("Unable to reach the backend server.");
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new Error(data?.error || `Request failed with status ${response.status}.`);
  }

  return data;
}

export async function ensureSession(signal) {
  return apiRequest("/api/session", { method: "POST", signal });
}

export async function listConversations(search = "", signal) {
  const trimmed = search.trim();
  const query = trimmed ? `?q=${encodeURIComponent(trimmed)}` : "";
  const data = await apiRequest(`/api/conversations${query}`, { method: "GET", signal });
  return data.conversations || [];
}

export async function getConversation(conversationId, signal) {
  const data = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`, {
    method: "GET",
    signal,
  });
  return data.conversation;
}

export async function renameConversation(conversationId, title) {
  const data = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  return data.conversation;
}

export async function deleteConversation(conversationId) {
  return apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`, {
    method: "DELETE",
  });
}
