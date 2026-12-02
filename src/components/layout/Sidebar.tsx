import type { Conversation, Theme } from "../../types";
import { UI_TEXT } from "../../constants/uiText";
import ThemeToggle from "./ThemeToggle";

type SidebarProps = {
  activeConversationId: string | null;
  conversations: Conversation[];
  onNewChat: () => void;
  onSelectConversation: (conversationId: string) => void;
  theme: Theme;
  onToggleTheme: () => void;
};

function formatPreview(conversation: Conversation) {
  const lastMessage = conversation.messages[conversation.messages.length - 1];
  if (lastMessage) {
    const compact = lastMessage.content.replace(/\s+/g, " ").trim();
    return compact.length > 48 ? `${compact.slice(0, 48)}...` : compact;
  }

  return new Date(conversation.createdAt).toLocaleDateString("en-US", {
    day: "2-digit",
    month: "short",
  });
}

function formatUpdatedAt(date: string) {
  return new Date(date).toLocaleDateString("en-US", {
    day: "2-digit",
    month: "short",
  });
}

function Sidebar({
  activeConversationId,
  conversations,
  onNewChat,
  onSelectConversation,
  theme,
  onToggleTheme,
}: SidebarProps) {
  return (
    <aside className="flex h-full w-full max-w-[280px] flex-col border-r border-slate-200/70 bg-slate-50/90 px-4 py-5 backdrop-blur transition-colors duration-200 dark:border-slate-800/80 dark:bg-slate-950/80">
      <div className="mb-6 px-2">
        <p className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
          {UI_TEXT.appTitle}
        </p>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          {UI_TEXT.appSubtitle}
        </p>
      </div>

      <button
        type="button"
        onClick={onNewChat}
        className="inline-flex items-center justify-center rounded-2xl bg-slate-900 px-4 py-3 text-sm font-medium text-white shadow-sm transition-colors duration-200 hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
      >
        + {UI_TEXT.newChat}
      </button>

      <ThemeToggle theme={theme} onToggle={onToggleTheme} />

      <div className="mt-6 flex-1 overflow-y-auto">
        <div className="mb-3 px-2 text-xs font-semibold uppercase tracking-[0.18em] text-slate-400 dark:text-slate-500">
          {UI_TEXT.recentConversations}
        </div>
        <div className="space-y-2">
          {conversations.map((conversation) => {
            const isActive = conversation.id === activeConversationId;
            return (
              <button
                key={conversation.id}
                type="button"
                onClick={() => onSelectConversation(conversation.id)}
                className={[
                  "w-full rounded-2xl border px-3 py-3 text-left transition-colors duration-200",
                  isActive
                    ? "border-slate-300 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-900/90"
                    : "border-transparent bg-transparent hover:border-slate-200 hover:bg-white/70 dark:hover:border-slate-800 dark:hover:bg-slate-900/60",
                ].join(" ")}
              >
                <div className="flex items-start justify-between gap-3">
                  <p className="line-clamp-1 text-sm font-medium text-slate-800 dark:text-slate-100">
                    {conversation.title}
                  </p>
                  <span className="shrink-0 text-[11px] text-slate-400 dark:text-slate-500">
                    {formatUpdatedAt(conversation.updatedAt)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500 dark:text-slate-400">
                  {formatPreview(conversation)}
                </p>
              </button>
            );
          })}
        </div>
      </div>
    </aside>
  );
}

export default Sidebar;
