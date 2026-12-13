import { APP_CONFIG } from "../config/env";

function mapHttpErrorMessage(status, serverMessage) {
  if (status === 504) {
    return "The AI took too long to respond. Please try again.";
  }
  if (status === 503) {
    return "The AI service is temporarily unavailable or not configured.";
  }
  if (status === 502) {
    return "The AI service encountered an issue. Please try again in a moment.";
  }
  if (status === 404) {
    return "This conversation could not be found. Start a new chat to continue.";
  }
  if (status === 400 && serverMessage) {
    return serverMessage;
  }
  return serverMessage || `Request failed with status ${status}.`;
}

/**
 * Sends a chat message to POST /api/chat and returns the backend response.
 * @param {{ message: string, conversationId?: string | null, signal?: AbortSignal }} params
 * @returns {Promise<{ conversation_id: string, response: string }>}
 */
export async function sendChatMessage({ message, conversationId = null, signal }) {
  const body = { message };
  if (conversationId) {
    body.conversation_id = conversationId;
  }

  let response;
  try {
    response = await fetch(`${APP_CONFIG.apiBaseUrl}/api/chat`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw err;
    }
    throw new Error("Unable to reach the backend server. Please make sure it is running.");
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new Error(mapHttpErrorMessage(response.status, data?.error));
  }

  if (!data || typeof data.response !== "string" || typeof data.conversation_id !== "string") {
    throw new Error("Received an unexpected response format from the server.");
  }

  return data;
}
