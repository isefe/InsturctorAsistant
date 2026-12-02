import { useState } from "react";
import { sendChatMessage } from "./api";
import Composer from "./components/chat/Composer";
import MessageList from "./components/chat/MessageList";
import ChatLayout from "./components/layout/ChatLayout";
import Sidebar from "./components/layout/Sidebar";
import { UI_TEXT } from "./constants/uiText";
import { useConversations } from "./hooks/useConversations";
import { useTheme } from "./hooks/useTheme";
import type { ChatApiResponse, ChatMessage } from "./types";

function buildAssistantMessage(data: ChatApiResponse): ChatMessage {
  const createdAt = new Date().toISOString();

  if (data.error) {
    return {
      id: crypto.randomUUID(),
      role: "assistant",
      content: `${UI_TEXT.assistantErrorPrefix} ${data.error}`,
      chunks: data.chunks,
      chosen_courses: data.chosen_courses,
      error: data.error,
      createdAt,
    };
  }

  return {
    id: crypto.randomUUID(),
    role: "assistant",
    content: data.answer,
    chunks: data.chunks,
    chosen_courses: data.chosen_courses,
    error: null,
    createdAt,
  };
}

function App() {
  const {
    conversations,
    activeConversation,
    activeConversationId,
    createNewConversation,
    selectConversation,
    appendMessage,
    ensureActiveConversation,
  } = useConversations();
  const { theme, toggleTheme } = useTheme();
  const [loadingConversationId, setLoadingConversationId] = useState<
    string | null
  >(null);

  const isLoading = loadingConversationId !== null;

  const handleSendMessage = async (content: string) => {
    const trimmed = content.trim();
    if (!trimmed || isLoading) {
      return;
    }

    const conversation = ensureActiveConversation();
    const createdAt = new Date().toISOString();
    const userMessage: ChatMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content: trimmed,
      createdAt,
    };

    const nextHistory = [...conversation.messages, userMessage];
    appendMessage(conversation.id, userMessage);
    setLoadingConversationId(conversation.id);

    try {
      const response = await sendChatMessage(trimmed, nextHistory);
      appendMessage(conversation.id, buildAssistantMessage(response));
    } catch {
      appendMessage(conversation.id, {
        id: crypto.randomUUID(),
        role: "assistant",
        content: `${UI_TEXT.assistantErrorPrefix} ${UI_TEXT.backendConnectionError}`,
        chunks: [],
        chosen_courses: [],
        error: UI_TEXT.backendConnectionError,
        createdAt: new Date().toISOString(),
      });
    } finally {
      setLoadingConversationId(null);
    }
  };

  const activeMessages = activeConversation?.messages ?? [];

  return (
    <ChatLayout
      sidebar={
        <Sidebar
          activeConversationId={activeConversationId}
          conversations={conversations}
          onNewChat={createNewConversation}
          onSelectConversation={selectConversation}
          theme={theme}
          onToggleTheme={toggleTheme}
        />
      }
    >
      <div className="flex min-h-screen min-w-0 flex-1 flex-col bg-[radial-gradient(circle_at_top,_rgba(255,255,255,0.95),_rgba(243,244,246,0.9)_45%,_rgba(235,239,244,0.95)_100%)] transition-colors duration-200 dark:bg-[radial-gradient(circle_at_top,_rgba(30,41,59,0.7),_rgba(15,23,42,0.92)_48%,_rgba(2,6,23,0.98)_100%)]">
        <div className="border-b border-white/70 bg-white/65 backdrop-blur transition-colors duration-200 dark:border-slate-800/80 dark:bg-slate-950/60">
          <div className="mx-auto flex w-full max-w-5xl items-center justify-between px-5 py-5 lg:px-8">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400 dark:text-slate-500">
                {UI_TEXT.activeConversation}
              </p>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
                {activeConversation?.title ?? UI_TEXT.newChat}
              </h1>
            </div>
            <button
              type="button"
              onClick={createNewConversation}
              className="rounded-2xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors duration-200 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-slate-600 dark:hover:bg-slate-800 lg:hidden"
            >
              + {UI_TEXT.newChat}
            </button>
          </div>
        </div>

        <main className="flex-1 px-4 py-6 lg:px-8">
          <div className="mx-auto flex h-full w-full max-w-5xl flex-col">
            <div className="mx-auto flex w-full max-w-[850px] flex-1 flex-col">
              <MessageList
                isLoading={loadingConversationId === activeConversation?.id}
                messages={activeMessages}
                prompts={UI_TEXT.examplePrompts}
                onPromptClick={handleSendMessage}
              />
            </div>
          </div>
        </main>

        <div className="sticky bottom-0 border-t border-white/70 bg-page/80 px-4 py-4 backdrop-blur transition-colors duration-200 dark:border-slate-800/80 dark:bg-slate-950/75 lg:px-8">
          <div className="mx-auto w-full max-w-[850px]">
            <Composer onSend={handleSendMessage} isLoading={isLoading} />
          </div>
        </div>
      </div>
    </ChatLayout>
  );
}

export default App;
