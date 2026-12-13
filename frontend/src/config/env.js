export const APP_CONFIG = {
  appName: "LLM-Chatbot",
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || "http://localhost:5000").replace(/\/+$/, ""),
};
