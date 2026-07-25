import { ReactNode } from "react";

interface ConsolePanelProps {
  title: string;
  tag?: string;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}

export default function ConsolePanel({
  title,
  tag,
  action,
  className = "",
  children,
}: ConsolePanelProps) {
  return (
    <div
      className={`rounded-xl border-default surface p-4 md:p-5 ${className}`}
    >
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          {tag && <p className="tagline mb-1 text-[10px] text-muted">{tag}</p>}
          <h3 className="font-code text-xs font-bold uppercase tracking-wider text-primary">
            {title}
          </h3>
        </div>
        {action}
      </div>
      {children}
    </div>
  );
}
