import { APP_CONFIG } from "../config/env";

/**
 * Queries the Flask backend health-check endpoint.
 * @param {AbortSignal} [signal]
 * @returns {Promise<{status: string, app?: string, version?: string}>}
 */
export async function fetchBackendHealth(signal) {
  const response = await fetch(`${APP_CONFIG.apiBaseUrl}/api/health`, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return response.json();
}
