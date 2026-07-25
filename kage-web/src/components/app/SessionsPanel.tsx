"use client";

import { useCallback, useEffect, useState } from "react";
import { kageFetch } from "@/lib/config";
import type { ChatMessage } from "@/lib/types/kage";

interface Thread {
  id: string;
  title: string;
  created?: number;
  updated?: number;
}

function formatRelative(ts?: number) {
  if (!ts) return "";
  const ms = ts > 1e12 ? ts : ts * 1000;
  const diff = Date.now() - ms;
  const sec = Math.floor(diff / 1000);
  if (sec < 60) return "Just now";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.floor(hr / 24);
  if (day < 7) return `${day}d ago`;
  try {
    return new Date(ms).toLocaleDateString();
  } catch {
    return "";
  }
}

export interface SessionsPanelProps {
  sessionId: string;
  messages: ChatMessage[];
  processing?: boolean;
  onSwitchSession: (id: string) => void;
  onNewSession: () => void | Promise<string>;
  onDeleteSession?: (id: string) => void | Promise<void>;
  onClearShortTerm?: () => void | Promise<void>;
}

export default function SessionsPanel({
  sessionId,
  messages,
  processing = false,
  onSwitchSession,
  onNewSession,
  onDeleteSession,
}: SessionsPanelProps) {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadThreads = useCallback(async () => {
    try {
      const res = await kageFetch("memory/threads");
      if (res.ok) setThreads((await res.json()).threads ?? []);
    } catch {
      /* offline */
    }
  }, []);

  useEffect(() => {
    void loadThreads();
  }, [loadThreads, sessionId, messages.length, processing]);

  const handleNew = async () => {
    setBusyId("new");
    try {
      await onNewSession();
      await loadThreads();
    } finally {
      setBusyId(null);
    }
  };

  const handleOpen = (id: string) => {
    if (id === sessionId) return;
    onSwitchSession(id);
  };

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm("Delete this chat? History will be removed.")) return;
    setBusyId(id);
    try {
      if (onDeleteSession) {
        await onDeleteSession(id);
      } else {
        await kageFetch(`memory/sessions/${encodeURIComponent(id)}`, {
          method: "DELETE",
        });
      }
      await loadThreads();
    } finally {
      setBusyId(null);
    }
  };

  const startRename = (t: Thread, e: React.MouseEvent) => {
    e.stopPropagation();
    setRenamingId(t.id);
    setRenameValue(t.title || "");
  };

  const saveRename = async (id: string) => {
    const title = renameValue.trim();
    if (!title) {
      setRenamingId(null);
      return;
    }
    setBusyId(id);
    try {
      await kageFetch(`memory/sessions/${encodeURIComponent(id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title }),
      });
      setRenamingId(null);
      await loadThreads();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-3">
      <button
        type="button"
        disabled={busyId === "new"}
        onClick={() => void handleNew()}
        className="kage-btn-solid w-full rounded-xl px-3 py-2.5 text-sm font-semibold disabled:opacity-50"
      >
        {busyId === "new" ? "Creating…" : "New chat"}
      </button>

      <div className="space-y-0.5">
        {threads.length === 0 ? (
          <p className="px-2 py-8 text-center text-sm text-muted">
            No saved chats yet. Send a message — it will show up here.
          </p>
        ) : (
          threads.map((t) => {
            const active = t.id === sessionId;
            const busy = busyId === t.id;
            return (
              <div
                key={t.id}
                role="button"
                tabIndex={0}
                onClick={() => handleOpen(t.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    handleOpen(t.id);
                  }
                }}
                className={`group cursor-pointer rounded-xl px-3 py-2.5 transition ${
                  active
                    ? "bg-[var(--kage-bg-muted)]"
                    : "hover:bg-[var(--kage-bg-muted)]/70"
                }`}
              >
                {renamingId === t.id ? (
                  <div
                    className="flex gap-1"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <input
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void saveRename(t.id);
                        if (e.key === "Escape") setRenamingId(null);
                      }}
                      className="kage-field min-w-0 flex-1 rounded-lg px-2 py-1.5 text-sm outline-none"
                      autoFocus
                    />
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void saveRename(t.id)}
                      className="kage-btn-solid shrink-0 rounded-lg px-2 py-1.5 text-xs font-semibold"
                    >
                      Save
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="flex items-start justify-between gap-2">
                      <p className="line-clamp-2 min-w-0 flex-1 text-sm font-medium text-primary">
                        {t.title || "New chat"}
                      </p>
                      <div className="flex shrink-0 gap-0.5 opacity-0 transition group-hover:opacity-100 group-focus-within:opacity-100">
                        <button
                          type="button"
                          disabled={busy}
                          title="Rename"
                          onClick={(e) => startRename(t, e)}
                          className="rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-muted hover:text-primary"
                        >
                          Rename
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          title="Delete"
                          onClick={(e) => void handleDelete(t.id, e)}
                          className="rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-rose-500 hover:text-rose-600"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                    <p className="mt-0.5 text-[11px] text-muted">
                      {formatRelative(t.updated)}
                      {active ? " · Current" : ""}
                    </p>
                  </>
                )}
              </div>
            );
          })
        )}
      </div>

      <p className="px-1 text-[11px] leading-relaxed text-muted">
        Chats are saved automatically. Long-term memory lives under System.
      </p>
    </div>
  );
}
