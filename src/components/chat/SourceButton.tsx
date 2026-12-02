import { UI_TEXT } from "../../constants/uiText";

type SourceButtonProps = {
  count: number;
  onClick: () => void;
};

function SourceButton({ count, onClick }: SourceButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 transition-colors duration-200 hover:border-slate-300 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800"
    >
      {UI_TEXT.viewSources} ({count})
    </button>
  );
}

export default SourceButton;
