"use client";

import { useState } from "react";
import MessageAttachments from "@/components/app/MessageAttachments";
import RouteBadge from "@/components/app/RouteBadge";
import type { ChatMessage } from "@/lib/types/kage";

interface AuditLogProps {
  messages: ChatMessage[];
  embedded?: boolean;
  onDelete?: (id: string) => void;
  onClearAll?: () => void;
}

type AuditEntry = ChatMessage & { auditType: "tool" | "route" | "chat" };

function isAuditEntry(m: ChatMessage) {
  if (m.role === "tool") return true;
  if (m.role === "user") return true;
  if (m.role === "assistant" && (m.route || (m.toolsUsed && m.toolsUsed.length > 0))) {
    return true;
  }
  return false;
}

export default function AuditLog({
  messages,
  embedded,
  onDelete,
  onClearAll,
}: AuditLogProps) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const auditEntries: AuditEntry[] = messages
    .filter(isAuditEntry)
    .map((m) => ({
      ...m,
      auditType:
        m.role === "tool" ? "tool" : m.role === "user" ? "chat" : "route",
    }));

  const toggle = (id: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  if (auditEntries.length === 0) {
    return (
      <div className="rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center dark:border-n-5 dark:bg-n-7/50">
        <p className="text-sm font-semibold text-primary">No activity yet</p>
        <p className="mt-2 text-sm text-muted">
          Send a message or run a tool. Full details will appear here.
        </p>
      </div>
    );
  }

  return (
    <div className={embedded ? "min-h-0" : ""}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted">
          {auditEntries.length} event{auditEntries.length === 1 ? "" : "s"}
        </p>
        {onClearAll && auditEntries.length > 0 && (
          <button
            type="button"
            onClick={onClearAll}
            className="rounded-lg border border-rose-200 px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-rose-700 hover:bg-rose-50 dark:border-rose-900 dark:text-rose-300 dark:hover:bg-rose-950/40"
          >
            Clear audit
          </button>
        )}
      </div>

      <ul className="space-y-3">
        {auditEntries
          .slice()
          .reverse()
          .map((entry) => {
            const isOpen = expanded.has(entry.id);
            return (
              <li
                key={entry.id}
                className="rounded-xl border-2 border-slate-200 bg-white dark:border-n-5 dark:bg-n-7"
              >
                <div className="flex items-start gap-2 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggle(entry.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="mb-2 flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                          entry.auditType === "tool"
                            ? "bg-amber-100 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200"
                            : entry.auditType === "route"
                              ? "bg-violet-100 text-violet-900 dark:bg-violet-950/50 dark:text-violet-200"
                              : "bg-sky-100 text-sky-900 dark:bg-sky-950/50 dark:text-sky-200"
                        }`}
                      >
                        {entry.auditType === "tool"
                          ? "Tool"
                          : entry.auditType === "route"
                            ? "Agent"
                            : "Question"}
                      </span>
                      {entry.route && <RouteBadge route={entry.route} />}
                      <span className="text-xs text-muted">
                        {new Date(entry.timestamp * 1000).toLocaleString()}
                      </span>
                      <span className="text-xs text-muted">{isOpen ? "▾" : "▸"}</span>
                    </div>

                    {entry.toolName && (
                      <p className="text-sm font-semibold text-primary">{entry.toolName}</p>
                    )}

                    {!isOpen && (
                      <p className="line-clamp-2 text-sm text-secondary">{entry.content}</p>
                    )}
                  </button>

                  {onDelete && (
                    <button
                      type="button"
                      onClick={() => onDelete(entry.id)}
                      aria-label="Delete audit entry"
                      className="shrink-0 rounded-lg border border-slate-200 px-2 py-1 text-xs text-muted hover:border-rose-300 hover:text-rose-700 dark:border-n-5"
                    >
                      Delete
                    </button>
                  )}
                </div>

                {isOpen && (
                  <div className="border-t border-slate-100 px-4 py-3 dark:border-n-6">
                    {entry.plan && (
                      <div className="mb-3 rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-n-8">
                        <p className="font-semibold text-primary">Plan: {entry.plan.goal}</p>
                        {entry.plan.steps && entry.plan.steps.length > 0 && (
                          <ol className="mt-2 list-decimal space-y-1 pl-4 text-muted">
                            {entry.plan.steps.map((step, i) => (
                              <li key={`${entry.id}-step-${i}`}>
                                {step.label || step.tool || step.type}
                                {step.tool ? ` (${step.tool})` : ""}
                              </li>
                            ))}
                          </ol>
                        )}
                      </div>
                    )}

                    {entry.routeReason && (
                      <p className="mb-2 text-xs text-muted">
                        <span className="font-semibold">Route reason:</span> {entry.routeReason}
                      </p>
                    )}

                    {entry.toolsUsed && entry.toolsUsed.length > 0 && (
                      <p className="mb-2 text-xs text-muted">
                        <span className="font-semibold">Tools:</span>{" "}
                        {entry.toolsUsed.join(", ")}
                      </p>
                    )}

                    <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm text-secondary dark:bg-n-8">
                      {entry.content || "—"}
                    </pre>

                    <MessageAttachments
                      content={entry.content}
                      attachments={entry.attachments}
                      compact
                    />
                  </div>
                )}
              </li>
            );
          })}
      </ul>
    </div>
  );
}
