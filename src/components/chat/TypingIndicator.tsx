import { UI_TEXT } from "../../constants/uiText";

function TypingIndicator() {
  return (
    <div className="flex justify-start">
      <div className="rounded-[26px] rounded-bl-md border border-slate-200/80 bg-white px-4 py-4 shadow-sm transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <div className="flex gap-1.5">
            <span className="h-2.5 w-2.5 animate-bounce rounded-full bg-slate-300 [animation-delay:-0.3s] dark:bg-slate-600" />
            <span className="h-2.5 w-2.5 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.15s] dark:bg-slate-500" />
            <span className="h-2.5 w-2.5 animate-bounce rounded-full bg-slate-500 dark:bg-slate-400" />
          </div>
          <span className="text-sm text-slate-500 dark:text-slate-400">
            {UI_TEXT.preparingAnswer}
          </span>
        </div>
      </div>
    </div>
  );
}

export default TypingIndicator;
