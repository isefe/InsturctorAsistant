import { useEffect, useMemo, useState } from "react";
import { UI_TEXT } from "../constants/uiText";
import type { ChatMessage, Conversation } from "../types";

const STORAGE_KEY = "course-teaching-assistant-conversations";
const ACTIVE_KEY = "course-teaching-assistant-active-conversation";
const DEFAULT_TITLE = UI_TEXT.newChat;
const LEGACY_DEFAULT_TITLE = "New chat";

function nowIso() {
  return new Date().toISOString();
}

function createConversation(title = DEFAULT_TITLE): Conversation {
  const timestamp = nowIso();
  return {
    id: crypto.randomUUID(),
    title,
    createdAt: timestamp,
    updatedAt: timestamp,
    messages: [],
  };
}

function loadConversations(): Conversation[] {
  if (typeof window === "undefined") {
    return [createConversation()];
  }

  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return [createConversation()];
    }

    const parsed = JSON.parse(raw) as Conversation[];
    if (!Array.isArray(parsed) || parsed.length === 0) {
      return [createConversation()];
    }

    return parsed;
  } catch {
    return [createConversation()];
  }
}

function loadActiveConversationId(conversations: Conversation[]) {
  if (typeof window === "undefined") {
    return conversations[0]?.id ?? null;
  }

  const stored = window.localStorage.getItem(ACTIVE_KEY);
  if (stored && conversations.some((conversation) => conversation.id === stored)) {
    return stored;
  }
  return conversations[0]?.id ?? null;
}

function deriveTitleFromMessage(content: string) {
  const compact = content.replace(/\s+/g, " ").trim();
  if (!compact) {
    return DEFAULT_TITLE;
  }
  return compact.length > 42 ? `${compact.slice(0, 42)}...` : compact;
}

function getInitialState() {
  const conversations = loadConversations();
  return {
    conversations,
    activeConversationId: loadActiveConversationId(conversations),
  };
}

export function useConversations() {
  const initialState = getInitialState();
  const [conversations, setConversations] = useState<Conversation[]>(
    initialState.conversations,
  );
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(initialState.activeConversationId);

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
  }, [conversations]);

  useEffect(() => {
    if (activeConversationId) {
      window.localStorage.setItem(ACTIVE_KEY, activeConversationId);
    }
  }, [activeConversationId]);

  const activeConversation = useMemo(
    () =>
      conversations.find(
        (conversation) => conversation.id === activeConversationId,
      ) ?? conversations[0] ?? null,
    [activeConversationId, conversations],
  );

  const createNewConversation = () => {
    const nextConversation = createConversation();
    setConversations((current) => [nextConversation, ...current]);
    setActiveConversationId(nextConversation.id);
    return nextConversation;
  };

  const selectConversation = (conversationId: string) => {
    setActiveConversationId(conversationId);
  };

  const appendMessage = (conversationId: string, message: ChatMessage) => {
    setConversations((current) =>
      current.map((conversation) => {
        if (conversation.id !== conversationId) {
          return conversation;
        }

        const nextMessages = [...conversation.messages, message];
        const nextTitle =
          (conversation.title === DEFAULT_TITLE ||
            conversation.title === LEGACY_DEFAULT_TITLE) &&
          message.role === "user"
            ? deriveTitleFromMessage(message.content)
            : conversation.title;

        return {
          ...conversation,
          title: nextTitle,
          updatedAt: message.createdAt ?? nowIso(),
          messages: nextMessages,
        };
      }),
    );
  };

  const ensureActiveConversation = () => {
    if (activeConversation) {
      return activeConversation;
    }
    return createNewConversation();
  };

  return {
    conversations,
    activeConversation,
    activeConversationId,
    createNewConversation,
    selectConversation,
    appendMessage,
    ensureActiveConversation,
  };
}
