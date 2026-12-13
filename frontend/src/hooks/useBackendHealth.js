import { useCallback, useEffect, useState } from "react";
import { fetchBackendHealth } from "../services/healthService";

async function resolveHealthState(signal) {
  try {
    const data = await fetchBackendHealth(signal);
    return {
      status: data.status === "ok" ? "connected" : "disconnected",
      details: data,
      error: null,
      lastChecked: new Date().toLocaleTimeString(),
    };
  } catch (err) {
    if (err.name === "AbortError") {
      return null;
    }
    return {
      status: "disconnected",
      details: null,
      error: err.message || "Unable to reach backend service",
      lastChecked: new Date().toLocaleTimeString(),
    };
  }
}

/**
 * Tracks backend connectivity via GET /api/health.
 */
export function useBackendHealth() {
  const [state, setState] = useState({
    status: "checking", // "checking" | "connected" | "disconnected"
    details: null,
    error: null,
    lastChecked: null,
  });

  useEffect(() => {
    const controller = new AbortController();

    resolveHealthState(controller.signal).then((nextState) => {
      if (nextState) {
        setState(nextState);
      }
    });

    return () => controller.abort();
  }, []);

  const retry = useCallback(async () => {
    setState((prev) => ({
      ...prev,
      status: "checking",
      error: null,
    }));

    const nextState = await resolveHealthState();
    if (nextState) {
      setState(nextState);
    }
  }, []);

  return {
    ...state,
    retry,
  };
}
