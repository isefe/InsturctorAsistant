import { UI_TEXT } from "../../constants/uiText";
import type { ChunkSource } from "../../types";

type SourcePanelProps = {
  chunks: ChunkSource[];
  isOpen: boolean;
  onClose: () => void;
};

function formatScore(score?: number) {
  if (typeof score !== "number") {
    return null;
  }
  return score.toFixed(3);
}

function SourcePanel({ chunks, isOpen, onClose }: SourcePanelProps) {
  if (!isOpen) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm transition-colors duration-200 dark:bg-slate-950/60">
      <div className="flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-[0_30px_100px_rgba(15,23,42,0.24)] transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900 dark:shadow-[0_30px_100px_rgba(2,6,23,0.5)]">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div>
            <h3 className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              {UI_TEXT.retrievedSources}
            </h3>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {UI_TEXT.retrievedSourcesSubtitle}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-600 transition-colors duration-200 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {UI_TEXT.close}
          </button>
        </div>

        <div className="overflow-y-auto px-5 py-5">
          <div className="space-y-4">
            {chunks.map((chunk) => (
              <article
                key={`${chunk.citation_id}-${chunk.chunk_id ?? chunk.chunk_index ?? "chunk"}`}
                className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4 shadow-sm transition-colors duration-200 dark:border-slate-800 dark:bg-slate-950/60"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {UI_TEXT.chunkLabels.citation} {chunk.citation_id}
                    {chunk.course_code
                      ? ` - ${UI_TEXT.chunkLabels.course} ${chunk.course_code}`
                      : ""}
                    {typeof chunk.chunk_index === "number"
                      ? ` - ${UI_TEXT.chunkLabels.chunkIndex} ${chunk.chunk_index}`
                      : ""}
                  </h4>
                  {formatScore(chunk.score) ? (
                    <span className="rounded-full bg-white px-2.5 py-1 text-xs font-medium text-slate-600 ring-1 ring-slate-200 transition-colors duration-200 dark:bg-slate-800 dark:text-slate-200 dark:ring-slate-700">
                      {UI_TEXT.chunkLabels.score} {formatScore(chunk.score)}
                    </span>
                  ) : null}
                </div>

                <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-500 dark:text-slate-400">
                  {chunk.course_id ? (
                    <span className="rounded-full bg-white px-2.5 py-1 ring-1 ring-slate-200 transition-colors duration-200 dark:bg-slate-800 dark:ring-slate-700">
                      {UI_TEXT.chunkLabels.courseId} {chunk.course_id}
                    </span>
                  ) : null}
                  {chunk.chunk_id ? (
                    <span className="rounded-full bg-white px-2.5 py-1 ring-1 ring-slate-200 transition-colors duration-200 dark:bg-slate-800 dark:ring-slate-700">
                      {UI_TEXT.chunkLabels.chunkId} {chunk.chunk_id}
                    </span>
                  ) : null}
                </div>

                <div className="mt-4 max-h-56 overflow-y-auto rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 text-slate-700 transition-colors duration-200 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
                    {UI_TEXT.chunkLabels.text}
                  </p>
                  <p className="whitespace-pre-wrap">
                    {chunk.text || UI_TEXT.chunkLabels.emptyText}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default SourcePanel;
