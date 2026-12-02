import { FormEvent, KeyboardEvent, useRef, useState } from "react";
import { UI_TEXT } from "../../constants/uiText";

type ComposerProps = {
  isLoading: boolean;
  onSend: (value: string) => void | Promise<void>;
};

function Composer({ isLoading, onSend }: ComposerProps) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const resetTextareaHeight = () => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed || isLoading) {
      return;
    }

    onSend(trimmed);
    setValue("");
    resetTextareaHeight();
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    submit();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  const handleInput = (nextValue: string) => {
    setValue(nextValue);

    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(
        textareaRef.current.scrollHeight,
        220,
      )}px`;
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-[28px] border border-slate-200/80 bg-white/95 p-3 shadow-[0_20px_50px_rgba(15,23,42,0.12)] backdrop-blur transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900/95 dark:shadow-[0_20px_50px_rgba(2,6,23,0.4)]"
    >
      <div className="flex items-end gap-3">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(event) => handleInput(event.target.value)}
          onKeyDown={handleKeyDown}
          rows={1}
          disabled={isLoading}
          placeholder={UI_TEXT.inputPlaceholder}
          className="max-h-[220px] min-h-[56px] flex-1 resize-none border-0 bg-transparent px-3 py-3 text-[15px] leading-6 text-slate-800 outline-none placeholder:text-slate-400 disabled:cursor-not-allowed disabled:text-slate-400 dark:text-slate-100 dark:placeholder:text-slate-500 dark:disabled:text-slate-500"
        />
        <button
          type="submit"
          disabled={isLoading || value.trim().length === 0}
          className="inline-flex h-12 items-center justify-center rounded-2xl bg-slate-900 px-5 text-sm font-medium text-white transition-colors duration-200 hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white dark:disabled:bg-slate-700 dark:disabled:text-slate-400"
        >
          {UI_TEXT.send}
        </button>
      </div>
    </form>
  );
}

export default Composer;
