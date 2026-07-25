"use client";

import { useCallback, useEffect, useState } from "react";
import { useKageEndpoints } from "@/hooks/useKageEndpoints";
import { kageFetch } from "@/lib/config";
import {
  appendLongtermNote,
  loadLongtermMemory,
  saveLongtermMemory,
} from "@/lib/memory";
import type { SystemStatus } from "@/lib/types/kage";

interface SystemPanelProps {
  wsConnected: boolean;
  elsaConnected: boolean;
}

function StatusRow({
  label,
  live,
  detail,
}: {
  label: string;
  live: boolean;
  detail?: string;
}) {
  return (
    <div className="flex items-start justify-between gap-3 rounded-xl border-default surface-muted px-3 py-3 sm:items-center sm:px-3 sm:py-2.5">
      <div className="min-w-0">
        <p className="text-xs font-semibold text-primary">{label}</p>
        {detail && (
          <p className="mt-0.5 break-all text-[10px] leading-snug text-muted">{detail}</p>
        )}
      </div>
      <span
        className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
          live
            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300"
            : "bg-slate-100 text-n-4 dark:bg-n-7 dark:text-n-3"
        }`}
      >
        {live ? "Online" : "Offline"}
      </span>
    </div>
  );
}

const inputCls =
  "w-full min-w-0 rounded-lg border-default surface px-3 py-2.5 text-sm text-primary outline-none focus:border-color-1";
const btnCls =
  "kage-btn-solid rounded-lg px-4 py-2.5 text-xs font-semibold disabled:opacity-50";

export default function SystemPanel({ wsConnected, elsaConnected }: SystemPanelProps) {
  const { apiUrl, wsUrl } = useKageEndpoints();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [apiLive, setApiLive] = useState(false);
  const [elsaIp, setElsaIp] = useState("192.168.4.1");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const [notes, setNotes] = useState("");
  const [factsText, setFactsText] = useState("{}");
  const [quickNote, setQuickNote] = useState("");
  const [memMsg, setMemMsg] = useState<string | null>(null);
  const [memSaving, setMemSaving] = useState(false);

  const loadLongterm = useCallback(async () => {
    const data = await loadLongtermMemory();
    if (!data.ok) return;
    setNotes(data.notes);
    setFactsText(JSON.stringify(data.facts, null, 2));
  }, []);

  useEffect(() => {
    const load = async () => {
      try {
        const [healthRes, statusRes] = await Promise.all([
          kageFetch("health"),
          kageFetch("status"),
        ]);

        setApiLive(healthRes.ok);

        if (statusRes.ok) {
          const data = await statusRes.json();
          setStatus(data);
          if (data.elsa_ip) setElsaIp(data.elsa_ip);
        }
      } catch {
        setApiLive(false);
      }
    };
    load();
    loadLongterm();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [loadLongterm]);

  const saveElsaIp = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const res = await kageFetch("settings/elsa", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ip: elsaIp }),
      });
      const data = await res.json();
      if (data.ok) {
        setMessage("ELSA IP updated. Re-probing sensors…");
      } else {
        setMessage(data.error ?? "Failed to save");
      }
    } catch {
      setMessage("API unreachable — run npm run dev from kage-web");
    } finally {
      setSaving(false);
    }
  };

  const saveLongterm = async () => {
    setMemSaving(true);
    setMemMsg(null);
    let facts: Record<string, unknown> = {};
    try {
      facts = JSON.parse(factsText || "{}");
    } catch {
      setMemMsg("Facts must be valid JSON.");
      setMemSaving(false);
      return;
    }
    const result = await saveLongtermMemory({ notes, facts });
    if (result.ok) {
      setNotes(String(result.notes ?? notes));
      setFactsText(JSON.stringify(result.facts ?? facts, null, 2));
      setMemMsg("Long-term memory saved.");
    } else {
      setMemMsg(result.error || "Save failed.");
    }
    setMemSaving(false);
  };

  const addQuickNote = async () => {
    const note = quickNote.trim();
    if (!note) return;
    setMemSaving(true);
    setMemMsg(null);
    const result = await appendLongtermNote(note);
    if (result.ok) {
      setQuickNote("");
      setNotes(String(result.notes ?? notes));
      if (result.facts) setFactsText(JSON.stringify(result.facts, null, 2));
      setMemMsg("Note added to long-term memory.");
    } else {
      setMemMsg(result.error || "Add failed.");
    }
    setMemSaving(false);
  };

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <StatusRow label="KAGE API" live={apiLive} detail={apiUrl} />
        <StatusRow label="Agent WebSocket" live={wsConnected} detail={wsUrl} />
        <StatusRow
          label="ELSA sensors"
          live={elsaConnected}
          detail={status?.elsa_source ?? "—"}
        />
        <StatusRow
          label="Ollama LLM"
          live={!!status?.ollama_available}
          detail="localhost:11434"
        />
        <StatusRow
          label="Camera stream"
          live={!!status?.camera_active}
          detail="/video_feed"
        />
      </div>

      <div className="rounded-xl border-default surface-muted p-4">
        <h4 className="font-code text-[10px] font-bold uppercase tracking-wider text-primary">
          Long-term memory
        </h4>
        <p className="mt-1 text-xs text-muted">
          Shared across every session. Chat also auto-saves durable facts (names,
          prefs, people) after turns — you can edit them here anytime.
        </p>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={quickNote}
            onChange={(e) => setQuickNote(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void addQuickNote();
            }}
            className={inputCls}
            placeholder='Quick add: "Aditya is my teammate…"'
          />
          <button
            type="button"
            disabled={memSaving || !quickNote.trim()}
            onClick={() => void addQuickNote()}
            className={btnCls + " shrink-0"}
          >
            Add note
          </button>
        </div>

        <label className="mt-3 block text-[10px] font-bold uppercase tracking-wider text-n-4">
          Notes (markdown)
        </label>
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          rows={5}
          className={inputCls + " mt-1 font-mono text-xs"}
          placeholder="- User prefers concise answers"
        />

        <label className="mt-3 block text-[10px] font-bold uppercase tracking-wider text-n-4">
          Facts (JSON)
        </label>
        <textarea
          value={factsText}
          onChange={(e) => setFactsText(e.target.value)}
          rows={4}
          className={inputCls + " mt-1 font-mono text-xs"}
          placeholder='{"timezone": "UTC+6"}'
        />

        <button
          type="button"
          disabled={memSaving}
          onClick={() => void saveLongterm()}
          className={btnCls + " mt-3 w-full"}
        >
          {memSaving ? "Saving…" : "Save long-term memory"}
        </button>
        {memMsg && (
          <p
            className={`mt-2 text-xs ${
              memMsg.includes("fail") ||
              memMsg.includes("Error") ||
              memMsg.includes("must")
                ? "text-rose-600"
                : "text-emerald-700 dark:text-emerald-400"
            }`}
          >
            {memMsg}
          </p>
        )}
      </div>

      <div className="rounded-xl border-default surface-muted p-4">
        <h4 className="font-code text-[10px] font-bold uppercase tracking-wider text-primary">
          ELSA / Mochi IP
        </h4>
        <p className="mt-1 text-xs text-muted">
          Connect your PC to the ELSA Wi‑Fi AP, then set the sensor node IP (default
          192.168.4.1).
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={elsaIp}
            onChange={(e) => setElsaIp(e.target.value)}
            className={inputCls}
            placeholder="192.168.4.1"
            inputMode="decimal"
          />
          <button
            type="button"
            disabled={saving}
            onClick={saveElsaIp}
            className={btnCls + " shrink-0"}
          >
            Save
          </button>
        </div>
        {message && <p className="mt-2 text-xs text-muted">{message}</p>}
      </div>

      <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900 dark:border-sky-800/50 dark:bg-sky-950/30 dark:text-sky-200">
        <p className="font-semibold">Phone / tablet on same Wi‑Fi</p>
        <p className="mt-1 leading-relaxed">
          Open{" "}
          <code className="break-all rounded bg-white/80 px-1 dark:bg-n-8">
            http://YOUR_PC_IP:3000/app
          </code>{" "}
          on Android or iPhone. API and chat connect through the same host.
        </p>
        {status?.web_ui && (
          <p className="mt-2 break-all font-medium">Phone URL: {status.web_ui}</p>
        )}
        {typeof window !== "undefined" &&
          window.location.hostname !== "localhost" &&
          !status?.web_ui && (
            <p className="mt-2 break-all font-medium">
              This device: http://{window.location.hostname}:3000/app
            </p>
          )}
      </div>
    </div>
  );
}
