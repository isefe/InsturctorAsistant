import type { ReactNode } from "react";

type ChatLayoutProps = {
  sidebar: ReactNode;
  children: ReactNode;
};

function ChatLayout({ sidebar, children }: ChatLayoutProps) {
  return (
    <div className="min-h-screen bg-page text-ink transition-colors duration-200 dark:bg-slate-950 dark:text-slate-100">
      <div className="mx-auto flex min-h-screen max-w-[1600px]">
        <div className="hidden min-h-screen shrink-0 lg:flex">{sidebar}</div>
        <div className="flex min-h-screen min-w-0 flex-1">{children}</div>
      </div>
    </div>
  );
}

export default ChatLayout;
