"use client";

import { useState } from "react";
import { assetUrl, mergeAttachments, parseAttachmentsFromText } from "@/lib/message-assets";
import type { MessageAttachment } from "@/lib/types/kage";

interface MessageAttachmentsProps {
  content?: string;
  attachments?: MessageAttachment[];
  compact?: boolean;
}

export default function MessageAttachments({
  content,
  attachments,
  compact = false,
}: MessageAttachmentsProps) {
  const [preview, setPreview] = useState<string | null>(null);
  const items = mergeAttachments(attachments, parseAttachmentsFromText(content ?? ""));

  if (items.length === 0) return null;

  return (
    <>
      <div className={`mt-3 flex flex-wrap gap-2 ${compact ? "mt-2" : ""}`}>
        {items.map((att) => {
          const href = att.url?.startsWith("http") ? att.url : assetUrl(att.path);
          if (att.type === "image") {
            return (
              <button
                key={att.path}
                type="button"
                onClick={() => setPreview(href)}
                className="group overflow-hidden rounded-xl border-2 border-slate-200 bg-white dark:border-n-5 dark:bg-n-7"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={href}
                  alt={att.name}
                  className={`object-cover transition group-hover:opacity-90 ${compact ? "h-20 w-28" : "h-32 w-44"}`}
                />
                <p className="truncate px-2 py-1 text-[10px] text-muted">{att.name}</p>
              </button>
            );
          }

          return (
            <a
              key={att.path}
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-xl border-2 border-slate-200 bg-white px-3 py-2 text-sm font-medium text-primary hover:border-slate-400 dark:border-n-5 dark:bg-n-7"
            >
              <span aria-hidden>File</span>
              <span className="max-w-[10rem] truncate">{att.name}</span>
              <span className="text-xs text-muted">Open</span>
            </a>
          );
        })}
      </div>

      {preview && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 p-4"
          role="dialog"
          aria-modal
          onClick={() => setPreview(null)}
        >
          <div className="relative max-h-[90vh] max-w-[90vw]" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              onClick={() => setPreview(null)}
              className="absolute -right-2 -top-2 z-10 flex h-9 w-9 items-center justify-center rounded-full bg-white text-lg shadow dark:bg-n-7"
              aria-label="Close preview"
            >
              ×
            </button>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={preview}
              alt="Preview"
              className="max-h-[85vh] max-w-[85vw] rounded-xl object-contain shadow-2xl"
            />
            <a
              href={preview}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-3 block text-center text-sm text-white underline"
            >
              Open full size in new tab
            </a>
          </div>
        </div>
      )}
    </>
  );
}
