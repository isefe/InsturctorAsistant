import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type MarkdownContentProps = {
  content: string;
};

function MarkdownContent({ content }: MarkdownContentProps) {
  return (
    <div className="prose prose-slate dark:prose-invert max-w-none leading-7 transition-colors duration-200 prose-headings:font-semibold prose-headings:tracking-tight prose-headings:text-slate-900 dark:prose-headings:text-slate-100 prose-h1:mb-5 prose-h1:mt-1 prose-h1:text-3xl prose-h1:leading-tight prose-h2:mb-4 prose-h2:mt-10 prose-h2:border-b prose-h2:border-slate-200 prose-h2:pb-3 prose-h2:text-2xl prose-h2:leading-tight dark:prose-h2:border-slate-700 prose-h3:mb-3 prose-h3:mt-8 prose-h3:text-xl prose-h3:leading-snug prose-p:my-4 prose-p:text-[15px] prose-p:leading-7 prose-p:text-slate-700 dark:prose-p:text-slate-300 prose-strong:font-semibold prose-strong:text-slate-950 dark:prose-strong:text-slate-50 prose-em:text-slate-700 dark:prose-em:text-slate-300 prose-ul:my-5 prose-ul:list-disc prose-ul:pl-6 prose-ol:my-5 prose-ol:list-decimal prose-ol:pl-6 prose-li:my-2 prose-li:pl-1 prose-li:text-slate-700 dark:prose-li:text-slate-300 prose-blockquote:my-6 prose-blockquote:rounded-r-2xl prose-blockquote:border-l-4 prose-blockquote:border-slate-300 prose-blockquote:bg-slate-50 prose-blockquote:px-4 prose-blockquote:py-3 prose-blockquote:text-slate-700 dark:prose-blockquote:border-slate-700 dark:prose-blockquote:bg-slate-900/80 dark:prose-blockquote:text-slate-300 prose-code:rounded-md prose-code:bg-slate-100 prose-code:px-1.5 prose-code:py-0.5 prose-code:text-[0.9em] prose-code:font-medium prose-code:text-slate-800 dark:prose-code:bg-slate-800 dark:prose-code:text-slate-100 prose-code:before:content-[''] prose-code:after:content-[''] prose-pre:my-6 prose-pre:overflow-x-auto prose-pre:rounded-2xl prose-pre:bg-slate-950 prose-pre:px-4 prose-pre:py-4 prose-pre:text-slate-100 prose-pre:shadow-inner prose-pre:ring-1 prose-pre:ring-slate-900/40 dark:prose-pre:bg-slate-950 prose-pre:before:hidden prose-pre:after:hidden prose-table:my-6 prose-table:block prose-table:w-full prose-table:overflow-x-auto prose-table:rounded-2xl prose-table:border prose-table:border-slate-200 dark:prose-table:border-slate-700 prose-thead:bg-slate-50 dark:prose-thead:bg-slate-900 prose-th:border prose-th:border-slate-200 dark:prose-th:border-slate-700 prose-th:px-3 prose-th:py-2 prose-th:text-left prose-th:text-xs prose-th:font-semibold prose-th:uppercase prose-th:tracking-wide prose-td:border prose-td:border-slate-200 dark:prose-td:border-slate-700 prose-td:px-3 prose-td:py-2 prose-td:text-sm">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  );
}

export default MarkdownContent;
