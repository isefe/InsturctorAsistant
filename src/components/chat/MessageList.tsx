import { useEffect, useRef } from "react";
import type { ChatMessage as ChatMessageType } from "../../types";
import ChatMessage from "./ChatMessage";
import EmptyState from "./EmptyState";
import TypingIndicator from "./TypingIndicator";

type MessageListProps = {
  isLoading: boolean;
  messages: ChatMessageType[];
  prompts: readonly string[];
  onPromptClick: (prompt: string) => void | Promise<void>;
};

function MessageList({
  isLoading,
  messages,
  prompts,
  onPromptClick,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [isLoading, messages]);

  if (messages.length === 0) {
    return <EmptyState prompts={prompts} onPromptClick={onPromptClick} />;
  }

  return (
    <div className="space-y-5 pb-6">
      {messages.map((message) => (
        <ChatMessage key={message.id} message={message} />
      ))}
      {isLoading ? <TypingIndicator /> : null}
      <div ref={bottomRef} />
    </div>
  );
}

export default MessageList;
