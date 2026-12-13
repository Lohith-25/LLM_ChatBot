import { useState } from "react";
import { ChatHeader } from "./components/ChatHeader";
import { ChatInput } from "./components/ChatInput";
import { MessageList } from "./components/MessageList";
import { Sidebar } from "./components/Sidebar";
import { WelcomeScreen } from "./components/WelcomeScreen";
import { useBackendHealth } from "./hooks/useBackendHealth";
import { useChat } from "./hooks/useChat";

function App() {
  const { status: healthStatus, retry: retryHealth } = useBackendHealth();
  const {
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
    renameConversation,
    deleteConversation,
    startNewChat,
    clearError,
    refreshHistory,
  } = useChat();

  const [focusSignal, setFocusSignal] = useState(0);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  const handleNewChat = () => {
    startNewChat();
    setFocusSignal((prev) => prev + 1);
  };

  const hasConversation =
    messages.length > 0 || isLoading || isConversationLoading || Boolean(error) || Boolean(conversationId);

  return (
    <div className="app-dashboard">
      <Sidebar
        conversations={conversations}
        activeConversationId={conversationId}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onSelectConversation={selectConversation}
        onNewChat={handleNewChat}
        onRenameConversation={renameConversation}
        onDeleteConversation={deleteConversation}
        isLoading={isHistoryLoading}
        historyError={historyError}
        onRetryHistory={refreshHistory}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
        isMobileOpen={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
      />

      <div className="chat-layout">
        <ChatHeader
          healthStatus={healthStatus}
          onRetryHealth={retryHealth}
          onNewChat={handleNewChat}
          hasMessages={hasConversation}
          isSidebarCollapsed={isSidebarCollapsed}
          onOpenMobileSidebar={() => setIsMobileSidebarOpen(true)}
          onExpandDesktopSidebar={() => setIsSidebarCollapsed(false)}
        />

        <main className="chat-main">
          <div className="chat-thread">
            {isConversationLoading ? (
              <div className="conversation-loading" role="status" aria-live="polite">
                Loading conversation...
              </div>
            ) : messages.length === 0 && !isLoading ? (
              <WelcomeScreen onSelectPrompt={sendMessage} disabled={isLoading} />
            ) : (
              <MessageList messages={messages} isLoading={isLoading} />
            )}
          </div>
        </main>

        <footer className="chat-footer">
          <ChatInput
            onSend={sendMessage}
            isLoading={isLoading || isConversationLoading}
            error={error}
            onClearError={clearError}
            focusSignal={focusSignal}
          />
        </footer>
      </div>
    </div>
  );
}

export default App;
