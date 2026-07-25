"use client";

import { useEffect, useRef, useState } from "react";
import RouteBadge from "./RouteBadge";
import MessageAttachments from "./MessageAttachments";
import MarkdownMessage from "./MarkdownMessage";
import type { ChatMessage, PermissionRequest } from "@/lib/types/kage";

interface ChatPanelProps {
  messages: ChatMessage[];
  processing: boolean;
  statusText: string | null;
  onSend: (message: string) => boolean | Promise<boolean>;
  onClear: () => void;
  onStop?: () => void;
  pendingPermission?: PermissionRequest | null;
  onPermission?: (id: string, allow: boolean) => void;
  voiceMode?: boolean;
  voiceListening?: boolean;
  voiceSupported?: boolean;
  onVoiceToggle?: () => void;
  onSpeak?: (text: string) => void;
  onStopSpeak?: () => void;
  onRegenerate?: () => void;
}

function StopIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" fill="none" aria-hidden>
      <rect x="4" y="4" width="8" height="8" rx="1.5" fill="currentColor" />
    </svg>
  );
}

function CopyIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
      <rect x="9" y="9" width="11" height="11" rx="2" stroke="currentColor" strokeWidth="1.75" />
      <path d="M5 15V5a2 2 0 0 1 2-2h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M11 5 6 9H3v6h3l5 4V5Z" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8 8 0 0 1 0 12" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}

function RefreshIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M21 12a9 9 0 1 1-2.6-6.3" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
      <path d="M21 3v6h-6" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function MessageActions({
  content,
  showRegenerate,
  onSpeak,
  onStopSpeak,
  onRegenerate,
}: {
  content: string;
  showRegenerate?: boolean;
  onSpeak?: (text: string) => void;
  onStopSpeak?: () => void;
  onRegenerate?: () => void;
}) {
  const [copied, setCopied] = useState(false);
  if (!content.trim()) return null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="msg-actions mt-2">
      <button type="button" className="msg-action-btn" title={copied ? "Copied" : "Copy"} onClick={() => void copy()}>
        <CopyIcon />
      </button>
      {onSpeak && (
        <button type="button" className="msg-action-btn" title="Read aloud" onClick={() => onSpeak(content)}>
          <SpeakerIcon />
        </button>
      )}
      {onStopSpeak && (
        <button type="button" className="msg-action-btn" title="Stop speaking" onClick={onStopSpeak}>
          <StopIcon />
        </button>
      )}
      {showRegenerate && onRegenerate && (
        <button type="button" className="msg-action-btn" title="Regenerate" onClick={onRegenerate}>
          <RefreshIcon />
        </button>
      )}
    </div>
  );
}

const SUGGESTIONS = [
  "What's the current room temperature and air quality?",
  "Summarize what the camera sees right now.",
  "Explain KAGE's guarded health routing policy.",
];

function SendIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 16 16" fill="none" aria-hidden>
      <path
        d="M8 14V2M8 2L3 7M8 2l5 5"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function MicIcon({ active }: { active?: boolean }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path
        d="M12 15a3 3 0 0 0 3-3V7a3 3 0 1 0-6 0v5a3 3 0 0 0 3 3Z"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill={active ? "currentColor" : "none"}
      />
      <path
        d="M19 11v1a7 7 0 0 1-14 0v-1M12 19v3"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function AssistantAvatar() {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-default surface-muted font-code text-[10px] font-bold text-primary">
      K
    </div>
  );
}

export default function ChatPanel({
  messages,
  processing,
  statusText,
  onSend,
  onClear,
  onStop,
  pendingPermission = null,
  onPermission,
  voiceMode = false,
  voiceListening = false,
  voiceSupported = true,
  onVoiceToggle,
  onSpeak,
  onStopSpeak,
  onRegenerate,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const chatMessages = messages.filter(
    (m) =>
      m.role === "user" ||
      m.role === "assistant" ||
      m.role === "tool" ||
      (m.role === "system" &&
        m.content &&
        !m.content.includes("Connected to KAGE")),
  );
  const isEmpty = chatMessages.length === 0 && !processing;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, processing, statusText]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!input.trim() || processing) return;
    if (onSend(input)) {
      setInput("");
      if (textareaRef.current) textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value);
    e.target.style.height = "auto";
    e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
  };

  return (
    <div className="flex h-full min-w-0 flex-1 flex-col surface">
      {chatMessages.length > 0 && (
        <div className="flex shrink-0 justify-end border-b border-default px-4 py-2 md:px-6">
          <button
            type="button"
            onClick={onClear}
            className="font-code text-[10px] font-bold uppercase tracking-wider text-secondary transition hover:text-primary"
          >
            Clear chat
          </button>
        </div>
      )}

      <div className="chat-scroll flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6 md:px-6 md:py-8">
          {isEmpty && (
            <div className="flex min-h-[40vh] flex-col items-center justify-center text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full border border-default surface-raised font-code text-sm font-bold tracking-wider text-primary">
                KAGE
              </div>
              <h2 className="mb-2 text-xl font-medium text-primary md:text-2xl">
                How can I help today?
              </h2>
              <p className="body-2 mb-8 max-w-md text-muted">
                Ask about ELSA sensors, guarded health guidance, camera scenes,
                or run a tool from the left drawer.
              </p>
              <div className="grid w-full max-w-lg gap-2 sm:grid-cols-1">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => onSend(s)}
                    className="rounded-xl border border-default surface-raised px-4 py-3 text-left text-sm text-secondary transition hover:border-strong hover:surface-muted hover:text-primary"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-6">
            {chatMessages.map((msg, idx) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="group flex justify-end">
                    <div className="max-w-[85%] rounded-3xl border border-default surface-muted px-5 py-3 text-sm leading-relaxed text-primary">
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                      <MessageActions content={msg.content} onSpeak={onSpeak} onStopSpeak={onStopSpeak} />
                    </div>
                  </div>
                );
              }

              const isLastAssistant =
                msg.role === "assistant" &&
                !chatMessages.slice(idx + 1).some((m) => m.role === "assistant");

              return (
                <div key={msg.id} className="group flex gap-3 md:gap-4">
                  <AssistantAvatar />
                  <div className="min-w-0 flex-1 pt-0.5">
                    {msg.role === "tool" && msg.toolName && (
                      <p className="mb-2 font-code text-[10px] font-bold uppercase tracking-wider text-amber-700 dark:text-amber-300">
                        Tool · {msg.toolName}
                      </p>
                    )}
                    {msg.route && msg.role === "assistant" && (
                      <div className="mb-2">
                        <RouteBadge route={msg.route} />
                      </div>
                    )}
                    {msg.disclaimer && (
                      <p className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-800/50 dark:bg-rose-950/40 dark:text-rose-300">
                        {msg.disclaimer}
                      </p>
                    )}
                    <div
                      className={`text-sm leading-relaxed text-primary md:text-base ${
                        msg.role === "system" ? "!text-muted" : ""
                      } ${msg.role === "assistant" && !msg.content && processing ? "text-muted italic" : ""}`}
                    >
                      {msg.content ? (
                        msg.role === "assistant" || msg.role === "tool" ? (
                          <MarkdownMessage content={msg.content} />
                        ) : (
                          <p className="whitespace-pre-wrap">{msg.content}</p>
                        )
                      ) : msg.role === "assistant" && processing ? (
                        <p className="italic text-muted">…</p>
                      ) : null}
                    </div>
                    <MessageAttachments content={msg.content} attachments={msg.attachments} />
                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <p className="mt-3 font-code text-[10px] uppercase tracking-wider text-muted">
                        Tools: {msg.toolsUsed.join(", ")}
                      </p>
                    )}
                    {(msg.role === "assistant" || msg.role === "tool") && (
                      <MessageActions
                        content={msg.content}
                        showRegenerate={isLastAssistant && !processing}
                        onSpeak={onSpeak}
                        onStopSpeak={onStopSpeak}
                        onRegenerate={onRegenerate}
                      />
                    )}
                  </div>
                </div>
              );
            })}

            {processing && (() => {
              const last = chatMessages[chatMessages.length - 1];
              const streaming =
                last?.role === "assistant" && last.content.length > 0;
              if (streaming) return null;
              return (
              <div className="flex gap-3 md:gap-4">
                <AssistantAvatar />
                <div className="flex items-center gap-1.5 pt-2">
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--kage-text-muted)]" />
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--kage-text-muted)] [animation-delay:150ms]" />
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--kage-text-muted)] [animation-delay:300ms]" />
                  <span className="ml-2 text-base text-secondary">
                    {statusText ?? "Thinking…"}
                  </span>
                </div>
              </div>
              );
            })()}
          </div>
          <div ref={bottomRef} className="h-4" />
        </div>
      </div>

      <div className="shrink-0 border-t border-default surface-muted px-4 py-5 md:px-6">
        {pendingPermission && (
          <div className="mx-auto mb-3 w-full max-w-3xl rounded-2xl border-2 border-amber-300 bg-amber-50 px-4 py-3 dark:border-amber-700/60 dark:bg-amber-950/30">
            <p className="text-sm font-semibold text-amber-900 dark:text-amber-200">
              KAGE wants to run{" "}
              <span className="font-code">{pendingPermission.tool}</span>
            </p>
            {Object.keys(pendingPermission.arguments || {}).length > 0 && (
              <pre className="mt-1 max-h-24 overflow-auto rounded-lg surface-muted px-2 py-1 text-xs text-amber-900 dark:text-amber-200">
                {JSON.stringify(pendingPermission.arguments, null, 2)}
              </pre>
            )}
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                onClick={() => onPermission?.(pendingPermission.id, true)}
                className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Allow
              </button>
              <button
                type="button"
                onClick={() => onPermission?.(pendingPermission.id, false)}
                className="rounded-lg border border-amber-400 px-4 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 dark:text-amber-200 dark:hover:bg-amber-900/40"
              >
                Deny
              </button>
            </div>
          </div>
        )}
        <form onSubmit={handleSubmit} className="mx-auto w-full max-w-3xl">
          <label htmlFor="kage-chat-input" className="mb-2 block text-sm font-semibold text-primary">
            Your message
          </label>
          <div className="kage-composer flex items-end gap-3 rounded-2xl px-4 py-3 focus-within:border-[var(--kage-accent)] focus-within:ring-4 focus-within:ring-[var(--kage-accent)]/20">
            <textarea
              id="kage-chat-input"
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={handleInput}
              onKeyDown={handleKeyDown}
              placeholder={
                voiceMode
                  ? voiceListening
                    ? "Listening… speak now"
                    : "Voice mode on — tap mic or type…"
                  : "Type your message here…"
              }
              disabled={processing}
              aria-label="Type your message to KAGE"
              className="max-h-44 min-h-[3.25rem] flex-1 resize-none bg-transparent px-1 py-2 text-base leading-relaxed text-primary outline-none placeholder:text-muted disabled:opacity-60 md:text-lg"
            />
            {voiceSupported && onVoiceToggle && (
              <button
                type="button"
                onClick={onVoiceToggle}
                disabled={processing}
                className={`mb-0.5 flex h-12 w-12 shrink-0 items-center justify-center rounded-xl transition disabled:cursor-not-allowed disabled:opacity-40 ${
                  voiceMode
                    ? voiceListening
                      ? "animate-pulse bg-rose-600 text-white ring-4 ring-rose-400/30"
                      : "kage-btn-solid"
                    : "kage-tile text-primary"
                }`}
                aria-label={
                  voiceMode
                    ? voiceListening
                      ? "Listening — click to turn voice off"
                      : "Voice mode on — click to turn off"
                    : "Turn on voice mode"
                }
                aria-pressed={voiceMode}
              >
                <MicIcon active={voiceMode} />
              </button>
            )}
            {processing && onStop ? (
              <button
                type="button"
                onClick={onStop}
                className="mb-0.5 flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-base font-semibold text-white transition hover:bg-rose-700"
                aria-label="Stop generating"
                title="Stop"
              >
                <StopIcon />
              </button>
            ) : (
              <button
                type="submit"
                disabled={processing || !input.trim()}
                className="kage-btn-solid mb-0.5 flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-base font-semibold transition disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Send message"
              >
                <SendIcon />
              </button>
            )}
          </div>
          <p className="mt-3 text-center text-sm text-secondary">
            Press Enter to send · Shift+Enter for a new line
            {voiceSupported ? " · Mic button for voice mode" : ""}. KAGE is not a
            substitute for professional medical care.
          </p>
        </form>
      </div>
    </div>
  );
}
