import { APP_CONFIG } from "../config/env";

const STARTER_PROMPTS = [
  "Explain how REST APIs work in simple terms.",
  "Help me understand async/await in JavaScript with a short example.",
  "What are 3 practical tips for writing cleaner Python code?",
];

export function WelcomeScreen({ onSelectPrompt, disabled }) {
  return (
    <section className="welcome-screen" aria-label="Welcome">
      <div className="welcome-screen__icon" aria-hidden="true">
        ✦
      </div>
      <h2 className="welcome-screen__title">How can I help you today?</h2>
      <p className="welcome-screen__subtitle">
        Welcome to {APP_CONFIG.appName}. Ask programming, technical, educational, or general
        questions to start a conversation.
      </p>

      <div className="welcome-screen__prompts">
        {STARTER_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            className="prompt-chip"
            onClick={() => onSelectPrompt(prompt)}
            disabled={disabled}
          >
            {prompt}
          </button>
        ))}
      </div>
    </section>
  );
}
