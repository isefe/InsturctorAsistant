import { useMemo, useState } from "react";
import { UI_TEXT } from "../../constants/uiText";
import type { ChatMessage as ChatMessageType } from "../../types";
import { stripInlineCitations } from "../../utils/citations";
import MarkdownContent from "./MarkdownContent";
import SourceButton from "./SourceButton";
import SourcePanel from "./SourcePanel";

type ChatMessageProps = {
  message: ChatMessageType;
};

function ChatMessage({ message }: ChatMessageProps) {
  const [isSourcePanelOpen, setIsSourcePanelOpen] = useState(false);
  const cleanedContent = useMemo(
    () =>
      message.role === "assistant"
        ? stripInlineCitations(message.content)
        : message.content,
    [message.content, message.role],
  );

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-[26px] rounded-br-md bg-slate-900 px-5 py-4 text-sm leading-7 text-white shadow-[0_14px_40px_rgba(15,23,42,0.18)] transition-colors duration-200 dark:bg-slate-700 dark:text-slate-50 dark:shadow-[0_14px_40px_rgba(2,6,23,0.35)]">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="flex justify-start">
        <div className="max-w-[88%] rounded-[28px] rounded-bl-md border border-slate-200/80 bg-white px-5 py-4 shadow-[0_18px_44px_rgba(15,23,42,0.08)] transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900 dark:shadow-[0_18px_44px_rgba(2,6,23,0.35)]">
          <div className="mb-3 flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-2xl bg-slate-100 text-xs font-semibold text-slate-700 transition-colors duration-200 dark:bg-slate-800 dark:text-slate-200">
              AI
            </div>
            <div>
              <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
                {UI_TEXT.assistantLabel}
              </p>
              {message.chosen_courses && message.chosen_courses.length > 0 ? (
                <div className="mt-1 flex flex-wrap gap-2">
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600 transition-colors duration-200 dark:bg-slate-800 dark:text-slate-300">
                    {UI_TEXT.selectedCourses}: {message.chosen_courses.join(", ")}
                  </span>
                </div>
              ) : null}
            </div>
          </div>

          <MarkdownContent content={cleanedContent} />

          {message.chunks && message.chunks.length > 0 ? (
            <div className="mt-5 border-t border-slate-100 pt-4 dark:border-slate-800">
              <SourceButton
                count={message.chunks.length}
                onClick={() => setIsSourcePanelOpen(true)}
              />
            </div>
          ) : null}
        </div>
      </div>

      <SourcePanel
        chunks={message.chunks ?? []}
        isOpen={isSourcePanelOpen}
        onClose={() => setIsSourcePanelOpen(false)}
      />
    </>
  );
}

export default ChatMessage;
