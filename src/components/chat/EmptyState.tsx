import { UI_TEXT } from "../../constants/uiText";

type EmptyStateProps = {
  prompts: readonly string[];
  onPromptClick: (prompt: string) => void | Promise<void>;
};

function EmptyState({ prompts, onPromptClick }: EmptyStateProps) {
  return (
    <div className="flex flex-1 items-center justify-center py-12">
      <div className="w-full max-w-3xl rounded-[32px] border border-white/70 bg-white/75 px-8 py-10 shadow-[0_24px_80px_rgba(15,23,42,0.08)] backdrop-blur transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900/80 dark:shadow-[0_24px_80px_rgba(2,6,23,0.35)]">
        <div className="max-w-2xl">
          <p className="text-sm font-semibold uppercase tracking-[0.22em] text-slate-400 dark:text-slate-500">
            {UI_TEXT.emptyStateEyebrow}
          </p>
          <h2 className="mt-4 text-4xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            {UI_TEXT.emptyStateTitle}
          </h2>
          <p className="mt-4 text-base leading-7 text-slate-600 dark:text-slate-400">
            {UI_TEXT.emptyStateSubtitle}
          </p>
        </div>

        <div className="mt-8 grid gap-3 md:grid-cols-3">
          {prompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onPromptClick(prompt)}
              className="rounded-[24px] border border-slate-200 bg-slate-50 p-5 text-left text-sm leading-6 text-slate-700 shadow-sm transition-colors duration-200 hover:-translate-y-0.5 hover:border-slate-300 hover:bg-white hover:shadow-[0_16px_40px_rgba(15,23,42,0.08)] dark:border-slate-800 dark:bg-slate-950/70 dark:text-slate-300 dark:hover:border-slate-700 dark:hover:bg-slate-900"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

export default EmptyState;
