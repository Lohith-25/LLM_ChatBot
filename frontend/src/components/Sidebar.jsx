import { useState } from "react";

export function Sidebar({
  conversations,
  activeConversationId,
  searchQuery,
  onSearchChange,
  onSelectConversation,
  onNewChat,
  onRenameConversation,
  onDeleteConversation,
  isLoading,
  historyError,
  onRetryHistory,
  isCollapsed,
  onToggleCollapse,
  isMobileOpen,
  onCloseMobile,
}) {
  const [editingId, setEditingId] = useState(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const startRename = (item) => {
    setConfirmDeleteId(null);
    setEditingId(item.conversation_id);
    setEditingTitle(item.title || "");
  };

  const cancelRename = () => {
    setEditingId(null);
    setEditingTitle("");
  };

  const saveRename = async (id) => {
    const trimmed = editingTitle.trim();
    if (!trimmed || busyId) {
      return;
    }
    setBusyId(id);
    const ok = await onRenameConversation(id, trimmed);
    setBusyId(null);
    if (ok) {
      setEditingId(null);
      setEditingTitle("");
    }
  };

  const confirmDelete = async (id) => {
    if (busyId) {
      return;
    }
    setBusyId(id);
    await onDeleteConversation(id);
    setBusyId(null);
    setConfirmDeleteId(null);
  };

  return (
    <>
      {isMobileOpen && (
        <div
          className="sidebar-backdrop"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`sidebar ${isCollapsed ? "sidebar--collapsed" : ""} ${
          isMobileOpen ? "sidebar--mobile-open" : ""
        }`}
        aria-label="Conversation history"
      >
        <div className="sidebar__top">
          <button
            type="button"
            className="sidebar__new-chat"
            onClick={() => {
              onNewChat();
              onCloseMobile();
            }}
          >
            + New Chat
          </button>

          <button
            type="button"
            className="sidebar__icon-btn sidebar__collapse-btn"
            onClick={onToggleCollapse}
            title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            ☰
          </button>

          <button
            type="button"
            className="sidebar__icon-btn sidebar__mobile-close"
            onClick={onCloseMobile}
            title="Close sidebar"
            aria-label="Close sidebar"
          >
            ✕
          </button>
        </div>

        <div className="sidebar__search">
          <input
            type="search"
            className="sidebar__search-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            aria-label="Search conversations"
          />
          {searchQuery && (
            <button
              type="button"
              className="sidebar__search-clear"
              onClick={() => onSearchChange("")}
              aria-label="Clear search"
            >
              ✕
            </button>
          )}
        </div>

        <div className="sidebar__list" role="list">
          {historyError && (
            <div className="sidebar__status-box">
              <p className="sidebar__error-text">{historyError}</p>
              <button type="button" className="sidebar__retry-btn" onClick={onRetryHistory}>
                Retry
              </button>
            </div>
          )}

          {isLoading && conversations.length === 0 ? (
            <p className="sidebar__empty">Loading conversations...</p>
          ) : conversations.length === 0 ? (
            <p className="sidebar__empty">
              {searchQuery.trim() ? "No matching conversations." : "No conversations yet."}
            </p>
          ) : (
            conversations.map((item) => {
              const id = item.conversation_id;
              const isActive = id === activeConversationId;
              const isEditing = id === editingId;
              const isConfirmingDelete = id === confirmDeleteId;
              const isBusy = id === busyId;

              return (
                <div
                  key={id}
                  role="listitem"
                  className={`sidebar-item ${isActive ? "sidebar-item--active" : ""}`}
                >
                  {isEditing ? (
                    <div className="sidebar-item__edit">
                      <input
                        type="text"
                        className="sidebar-item__input"
                        value={editingTitle}
                        maxLength={60}
                        autoFocus
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            void saveRename(id);
                          } else if (e.key === "Escape") {
                            cancelRename();
                          }
                        }}
                        aria-label="Conversation title"
                        disabled={isBusy}
                      />
                      <button
                        type="button"
                        className="sidebar-item__mini-btn"
                        onClick={() => void saveRename(id)}
                        disabled={!editingTitle.trim() || isBusy}
                        aria-label="Save title"
                        title="Save"
                      >
                        ✓
                      </button>
                      <button
                        type="button"
                        className="sidebar-item__mini-btn"
                        onClick={cancelRename}
                        disabled={isBusy}
                        aria-label="Cancel rename"
                        title="Cancel"
                      >
                        ✕
                      </button>
                    </div>
                  ) : isConfirmingDelete ? (
                    <div className="sidebar-item__confirm">
                      <span className="sidebar-item__confirm-label">Delete?</span>
                      <div className="sidebar-item__confirm-actions">
                        <button
                          type="button"
                          className="sidebar-item__confirm-yes"
                          onClick={() => void confirmDelete(id)}
                          disabled={isBusy}
                        >
                          Yes
                        </button>
                        <button
                          type="button"
                          className="sidebar-item__confirm-no"
                          onClick={() => setConfirmDeleteId(null)}
                          disabled={isBusy}
                        >
                          No
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <button
                        type="button"
                        className="sidebar-item__select"
                        onClick={() => {
                          void onSelectConversation(id);
                          onCloseMobile();
                        }}
                        aria-current={isActive ? "true" : undefined}
                        title={item.title}
                      >
                        <span className="sidebar-item__title">{item.title}</span>
                      </button>
                      <div className="sidebar-item__actions">
                        <button
                          type="button"
                          className="sidebar-item__action-btn"
                          onClick={() => startRename(item)}
                          aria-label={`Rename ${item.title}`}
                          title="Rename"
                        >
                          ✎
                        </button>
                        <button
                          type="button"
                          className="sidebar-item__action-btn sidebar-item__action-btn--danger"
                          onClick={() => {
                            setEditingId(null);
                            setConfirmDeleteId(id);
                          }}
                          aria-label={`Delete ${item.title}`}
                          title="Delete"
                        >
                          🗑
                        </button>
                      </div>
                    </>
                  )}
                </div>
              );
            })
          )}
        </div>
      </aside>
    </>
  );
}
