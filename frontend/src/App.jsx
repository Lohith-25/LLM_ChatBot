import { useState } from "react";
import { ChatHeader } from "./components/ChatHeader";
import { ChatInput } from "./components/ChatInput";
import { MessageList } from "./components/MessageList";
import { WelcomeScreen } from "./components/WelcomeScreen";
import { useBackendHealth } from "./hooks/useBackendHealth";
import { useChat } from "./hooks/useChat";

function App() {
  const { status: healthStatus, retry: retryHealth } = useBackendHealth();
  const { messages, isLoading, error, sendMessage, startNewChat, clearError } = useChat();
  const [focusSignal, setFocusSignal] = useState(0);

  const handleNewChat = () => {
    startNewChat();
    setFocusSignal((prev) => prev + 1);
  };

  const hasConversation = messages.length > 0 || isLoading || Boolean(error);

  return (
    <div className="chat-layout">
      <ChatHeader
        healthStatus={healthStatus}
        onRetryHealth={retryHealth}
        onNewChat={handleNewChat}
        hasMessages={hasConversation}
      />

      <main className="chat-main">
        <div className="chat-thread">
          {messages.length === 0 && !isLoading ? (
            <WelcomeScreen onSelectPrompt={sendMessage} disabled={isLoading} />
          ) : (
            <MessageList messages={messages} isLoading={isLoading} />
          )}
        </div>
      </main>

      <footer className="chat-footer">
        <ChatInput
          onSend={sendMessage}
          isLoading={isLoading}
          error={error}
          onClearError={clearError}
          focusSignal={focusSignal}
        />
      </footer>
    </div>
  );
}

export default App;
